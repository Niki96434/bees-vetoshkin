"""Бизнес-логика управления планами применения ПАТ и генерации предупреждений."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Apiary, ApplicationPlan, PlanStatus, RiskAlert
from app.services.geo import calculate_buffer_radius_km, find_affected_apiaries
from app.services.integrations import EpguMockNotifier, VetisMockClient


class PlanBusinessError(ValueError):
    """Ошибка нарушения бизнес-правил работы с планом применения."""


def validate_five_day_rule(
    current_danger_class: int,
    new_danger_class: int | None,
    effective_start_date: date,
    today: date | None = None,
) -> None:
    """Запрещает повышение класса опасности (меньшее число = выше опасность), если до старта < 5 дней."""
    if new_danger_class is None or new_danger_class >= current_danger_class:
        return

    reference_date = today or date.today()
    days_until_start = (effective_start_date - reference_date).days
    if days_until_start < 5:
        raise PlanBusinessError(
            "Запрещено повышать класс опасности ПАТ менее чем за 5 календарных дней "
            f"до начала обработки (осталось дней: {days_until_start})"
        )


def publish_plan(db: Session, plan: ApplicationPlan) -> list[RiskAlert]:
    """Публикует план (DRAFT -> ACTUAL), строит буфер и генерирует уведомления RiskAlert."""
    if plan.status != PlanStatus.DRAFT:
        raise PlanBusinessError(
            f"Опубликовать можно только план в статусе DRAFT (текущий статус: {plan.status.value})"
        )

    buffer_radius_km = calculate_buffer_radius_km(plan.danger_class, plan.application_method)
    apiaries = list(db.scalars(select(Apiary)).all())

    vetis_client = VetisMockClient()
    vetis_client.check_stationary_registry(apiaries)

    affected = find_affected_apiaries(
        polygon_wkt=plan.place.polygon_wkt,
        apiaries=apiaries,
        buffer_radius_km=buffer_radius_km,
    )

    notifier = EpguMockNotifier()
    created_alerts: list[RiskAlert] = []
    plan.status = PlanStatus.ACTUAL

    for item in affected:
        message = (
            f"ВНИМАНИЕ! Запланирована обработка ПАТ «{plan.pat_name}» "
            f"({plan.danger_class} класс опасности, способ: {plan.application_method.value}) "
            f"на участке «{plan.place.name}» в период с {plan.planned_start_date} по {plan.planned_end_date}. "
            f"Расстояние до пасеки: {item.distance_km:.2f} км (буфер {buffer_radius_km:.2f} км). "
            f"Рекомендуемый срок изоляции пчёл: {plan.flight_restriction_days} дн."
        )
        alert = RiskAlert(
            plan_id=plan.id,
            apiary_id=item.apiary.id,
            buffer_radius_km=buffer_radius_km,
            distance_km=item.distance_km,
            message=message,
        )
        alert.status = notifier.send_alert(alert, item.apiary)
        db.add(alert)
        created_alerts.append(alert)

    db.commit()
    for alert in created_alerts:
        db.refresh(alert)

    return created_alerts
