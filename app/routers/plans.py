"""Роутер планов применения пестицидов и агрохимикатов."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import ApplicationPlace, ApplicationPlan, PlanStatus, RiskAlert
from app.schemas import (
    ApplicationPlanCreate,
    ApplicationPlanRead,
    ApplicationPlanUpdate,
    RiskAlertRead,
)
from app.services.plans import PlanBusinessError, publish_plan, validate_five_day_rule

router = APIRouter(prefix="/plans", tags=["Plans"])


@router.get("", response_model=list[ApplicationPlanRead])
def list_plans(
    plan_status: PlanStatus | None = Query(default=None, alias="status"),
    danger_class: int | None = Query(default=None, ge=1, le=3),
    pat_name: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ApplicationPlan]:
    """Возвращает планы применения с фильтрацией по статусу, классу опасности и названию ПАТ."""
    stmt = select(ApplicationPlan).order_by(ApplicationPlan.id)
    if plan_status is not None:
        stmt = stmt.where(ApplicationPlan.status == plan_status)
    if danger_class is not None:
        stmt = stmt.where(ApplicationPlan.danger_class == danger_class)
    plans = list(db.scalars(stmt).all())
    if pat_name:
        needle = pat_name.casefold()
        plans = [plan for plan in plans if needle in plan.pat_name.casefold()]
    return plans


@router.post("", response_model=ApplicationPlanRead, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: ApplicationPlanCreate,
    db: Session = Depends(get_db),
) -> ApplicationPlan:
    """Создаёт черновик плана применения (статус DRAFT)."""
    place = db.get(ApplicationPlace, payload.place_id)
    if place is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Место применения с id={payload.place_id} не найдено",
        )

    plan = ApplicationPlan(**payload.model_dump(), status=PlanStatus.DRAFT)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/{plan_id}", response_model=ApplicationPlanRead)
def update_plan(
    plan_id: int,
    payload: ApplicationPlanUpdate,
    db: Session = Depends(get_db),
) -> ApplicationPlan:
    """Редактирует план применения с проверкой правила 5 дней и корректности дат."""
    plan = db.get(ApplicationPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="План применения не найден")

    updates = payload.model_dump(exclude_unset=True)
    if "place_id" in updates and db.get(ApplicationPlace, updates["place_id"]) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Место применения с id={updates['place_id']} не найдено",
        )

    effective_start = updates.get("planned_start_date", plan.planned_start_date)
    effective_end = updates.get("planned_end_date", plan.planned_end_date)
    if effective_end < effective_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="planned_end_date должна быть >= planned_start_date",
        )

    try:
        validate_five_day_rule(
            current_danger_class=plan.danger_class,
            new_danger_class=updates.get("danger_class"),
            effective_start_date=effective_start,
        )
    except PlanBusinessError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if "status" in updates:
        target_status = updates["status"]
        if target_status != plan.status:
            if target_status == PlanStatus.ACTUAL:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Для публикации плана используйте POST /api/v1/plans/{id}/publish",
                )
            if not (plan.status == PlanStatus.ACTUAL and target_status == PlanStatus.COMPLETED):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Недопустимый переход статуса: {plan.status.value} -> {target_status.value}",
                )

    for field, value in updates.items():
        setattr(plan, field, value)

    db.commit()
    db.refresh(plan)
    return plan


@router.post("/{plan_id}/publish", response_model=list[RiskAlertRead])
def publish_application_plan(
    plan_id: int,
    db: Session = Depends(get_db),
) -> list[RiskAlert]:
    """Переводит план в статус ACTUAL, строит буферную зону и генерирует предупреждения."""
    stmt = (
        select(ApplicationPlan)
        .options(joinedload(ApplicationPlan.place))
        .where(ApplicationPlan.id == plan_id)
    )
    plan = db.scalar(stmt)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="План применения не найден")

    try:
        return publish_plan(db, plan)
    except PlanBusinessError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: int, db: Session = Depends(get_db)) -> Response:
    """Удаляет план применения (разрешено только в статусе DRAFT)."""
    plan = db.get(ApplicationPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="План применения не найден")

    if plan.status != PlanStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Удаление разрешено только для планов в статусе DRAFT (текущий: {plan.status.value})",
        )

    db.delete(plan)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
