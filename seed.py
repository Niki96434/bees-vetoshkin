"""Скрипт наполнения БД демонстрационными данными (3 поля, 5 пасек, 4 плана)."""

import argparse
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import (
    Apiary,
    ApplicationMethod,
    ApplicationPlace,
    ApplicationPlan,
    PlanStatus,
)


def seed_data(db: Session, reset: bool = False) -> dict[str, int]:
    """Загружает 12 демонстрационных записей в БД. Возвращает количество созданных объектов."""
    if reset:
        db.query(ApplicationPlan).delete()
        db.query(Apiary).delete()
        db.query(ApplicationPlace).delete()
        db.commit()

    existing_places = db.scalar(select(ApplicationPlace.id).limit(1))
    if existing_places is not None:
        return {"places": 0, "apiaries": 0, "plans": 0}

    # 3 поля (ЕФГИС ЗСН, EPSG:4326, Краснодарский край)
    places = [
        ApplicationPlace(
            name="[ДЕМО] Поле №1 «Северное»",
            cadastral_number="23:43:0101001:101",
            crop="Рапс озимый",
            polygon_wkt="POLYGON((38.995 45.045, 39.005 45.045, 39.005 45.055, 38.995 45.055, 38.995 45.045))",
        ),
        ApplicationPlace(
            name="[ДЕМО] Поле №2 «Южное»",
            cadastral_number="23:43:0101002:202",
            crop="Подсолнечник",
            polygon_wkt="POLYGON((39.040 45.010, 39.052 45.010, 39.052 45.020, 39.040 45.020, 39.040 45.010))",
        ),
        ApplicationPlace(
            name="[ДЕМО] Поле №3 «Восточное»",
            cadastral_number="23:43:0101003:303",
            crop="Сады яблоневые",
            polygon_wkt="POLYGON((39.110 45.045, 39.122 45.045, 39.122 45.055, 39.110 45.055, 39.110 45.045))",
        ),
    ]
    db.add_all(places)
    db.flush()

    # 5 пасек на разном удалении от Поля №1 (~1.2 км, ~2.4 км, ~4.2 км, ~6.0 км, ~12.0 км)
    apiaries = [
        Apiary(
            owner_name="[ДЕМО] КФХ «Медовый Спас» (стационарная, ~1.2 км)",
            owner_snils_mask="***-***-*** 01",
            latitude=45.050,
            longitude=39.020,
            is_nomadic=False,
            hives_count=45,
        ),
        Apiary(
            owner_name="[ДЕМО] ЛПХ Петров И.С. (стационарная, ~2.4 км)",
            owner_snils_mask="***-***-*** 02",
            latitude=45.050,
            longitude=39.035,
            is_nomadic=False,
            hives_count=20,
        ),
        Apiary(
            owner_name="[ДЕМО] ЛПХ Сидорова М.А. (стационарная, ~4.2 км)",
            owner_snils_mask="***-***-*** 03",
            latitude=45.050,
            longitude=39.058,
            is_nomadic=False,
            hives_count=30,
        ),
        Apiary(
            owner_name="[ДЕМО] ИП Кочевой А.В. (кочевая, ~6.0 км)",
            owner_snils_mask="***-***-*** 04",
            latitude=45.050,
            longitude=39.081,
            is_nomadic=True,
            hives_count=60,
        ),
        Apiary(
            owner_name="[ДЕМО] СПК «Заря» (стационарная, ~12.0 км)",
            owner_snils_mask="***-***-*** 05",
            latitude=45.050,
            longitude=39.157,
            is_nomadic=False,
            hives_count=80,
        ),
    ]
    db.add_all(apiaries)
    db.flush()

    today = date.today()
    # 4 плана разных статусов и классов опасности
    plans = [
        ApplicationPlan(
            place_id=places[0].id,
            pat_name="[ДЕМО] Децис Профи (1 класс, наземный)",
            danger_class=1,
            application_method=ApplicationMethod.GROUND,
            planned_start_date=today + timedelta(days=10),
            planned_end_date=today + timedelta(days=12),
            flight_restriction_days=5,
            status=PlanStatus.DRAFT,
        ),
        ApplicationPlan(
            place_id=places[0].id,
            pat_name="[ДЕМО] Би-58 Новый (1 класс, авиация)",
            danger_class=1,
            application_method=ApplicationMethod.AERIAL,
            planned_start_date=today + timedelta(days=7),
            planned_end_date=today + timedelta(days=8),
            flight_restriction_days=6,
            status=PlanStatus.ACTUAL,
        ),
        ApplicationPlan(
            place_id=places[1].id,
            pat_name="[ДЕМО] Актара (2 класс, дрон)",
            danger_class=2,
            application_method=ApplicationMethod.DRONE,
            planned_start_date=today + timedelta(days=3),
            planned_end_date=today + timedelta(days=4),
            flight_restriction_days=3,
            status=PlanStatus.DRAFT,
        ),
        ApplicationPlan(
            place_id=places[2].id,
            pat_name="[ДЕМО] Скор (3 класс, наземный)",
            danger_class=3,
            application_method=ApplicationMethod.GROUND,
            planned_start_date=today - timedelta(days=10),
            planned_end_date=today - timedelta(days=8),
            flight_restriction_days=1,
            status=PlanStatus.COMPLETED,
        ),
    ]
    db.add_all(plans)
    db.commit()

    return {"places": len(places), "apiaries": len(apiaries), "plans": len(plans)}


def main() -> None:
    """Точка входа CLI для наполнения БД."""
    parser = argparse.ArgumentParser(description="Наполнение saturn_bees.db демонстрационными данными")
    parser.add_argument("--reset", action="store_true", help="Очистить существующие данные перед загрузкой")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        counts = seed_data(db, reset=args.reset)
    print(f"Демонстрационные данные загружены: {counts}")


if __name__ == "__main__":
    main()
