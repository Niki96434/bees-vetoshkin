"""Обязательные тест-кейсы из docs/sdd.md для модуля превентивной защиты пчёл."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.models import ApplicationMethod
from app.services.geo import calculate_buffer_radius_km

FIELD_WKT = (
    "POLYGON ((38.990 45.000, 39.010 45.000, 39.010 45.010, 38.990 45.010, 38.990 45.000))"
)


def _create_place(
    client: TestClient,
    name: str = "Поле Северное",
    cadastral_number: str = "23:43:0101001:10",
    crop: str = "Рапс яровой",
    polygon_wkt: str = FIELD_WKT,
) -> dict:
    response = client.post(
        "/api/v1/places",
        json={
            "name": name,
            "cadastral_number": cadastral_number,
            "crop": crop,
            "polygon_wkt": polygon_wkt,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_apiary(
    client: TestClient,
    owner_name: str,
    latitude: float,
    longitude: float,
    is_nomadic: bool = False,
    hives_count: int = 20,
    owner_snils_mask: str = "***-***-*** 12",
) -> dict:
    response = client.post(
        "/api/v1/apiaries",
        json={
            "owner_name": owner_name,
            "owner_snils_mask": owner_snils_mask,
            "latitude": latitude,
            "longitude": longitude,
            "is_nomadic": is_nomadic,
            "hives_count": hives_count,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_plan(
    client: TestClient,
    place_id: int,
    pat_name: str = "Имидаклоприд Супер",
    danger_class: int = 1,
    application_method: str = "GROUND",
    days_ahead: int = 10,
    duration_days: int = 2,
    flight_restriction_days: int = 4,
) -> dict:
    start_date = date.today() + timedelta(days=days_ahead)
    end_date = start_date + timedelta(days=duration_days)
    response = client.post(
        "/api/v1/plans",
        json={
            "place_id": place_id,
            "pat_name": pat_name,
            "danger_class": danger_class,
            "application_method": application_method,
            "planned_start_date": start_date.isoformat(),
            "planned_end_date": end_date.isoformat(),
            "flight_restriction_days": flight_restriction_days,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_publish_plan_generates_risk_alerts(client: TestClient) -> None:
    """Кейс 1: Создание и публикация плана (DRAFT -> ACTUAL) и генерация RiskAlert."""
    place = _create_place(client)

    # ~2.2 км от северной границы поля (45.010 + 0.020) — внутри буфера 5.0 км
    near_apiary = _create_apiary(
        client,
        owner_name="Иванов И.И.",
        latitude=45.030,
        longitude=39.000,
    )
    # ~22 км от границы поля — вне буфера 5.0 км
    _create_apiary(
        client,
        owner_name="Петров П.П.",
        latitude=45.210,
        longitude=39.000,
    )

    plan = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Би-58 Новый",
        danger_class=1,
        application_method="GROUND",
        flight_restriction_days=5,
    )
    assert plan["status"] == "DRAFT"

    publish_resp = client.post(f"/api/v1/plans/{plan['id']}/publish")
    assert publish_resp.status_code == 200, publish_resp.text
    alerts = publish_resp.json()

    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["plan_id"] == plan["id"]
    assert alert["apiary_id"] == near_apiary["id"]
    assert alert["buffer_radius_km"] == 5.0
    assert 0.0 < alert["distance_km"] < 5.0
    assert alert["status"] == "SENT"
    assert "Би-58 Новый" in alert["message"]
    assert "5 дн." in alert["message"]

    # Статус плана перешёл в ACTUAL, повторная публикация запрещена
    plans_resp = client.get("/api/v1/plans", params={"status": "ACTUAL"})
    assert plans_resp.status_code == 200
    assert [p["id"] for p in plans_resp.json()] == [plan["id"]]

    republish_resp = client.post(f"/api/v1/plans/{plan['id']}/publish")
    assert republish_resp.status_code == 400

    # Журнал предупреждений и сводный отчёт обновились
    alerts_resp = client.get("/api/v1/alerts", params={"plan_id": plan["id"]})
    assert alerts_resp.status_code == 200
    assert len(alerts_resp.json()) == 1

    summary_resp = client.get("/api/v1/reports/risk-summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_plans"] == 1
    assert summary["actual_plans"] == 1
    assert summary["total_alerts"] == 1
    assert summary["affected_apiaries_count"] == 1
    assert len(summary["critical_threats"]) == 1
    assert summary["critical_threats"][0]["plan_id"] == plan["id"]


def test_filter_plans_and_apiaries(client: TestClient) -> None:
    """Кейс 2: Поиск и фильтрация планов (status, danger_class, pat_name) и пасек."""
    place = _create_place(client)

    plan_1 = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Имидаклоприд Про",
        danger_class=1,
        application_method="GROUND",
    )
    plan_2 = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Дельтаметрин Лайт",
        danger_class=2,
        application_method="GROUND",
    )
    plan_3 = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Фипронил Экстра",
        danger_class=3,
        application_method="DRONE",
    )

    # Публикуем только первый план -> status=ACTUAL
    assert client.post(f"/api/v1/plans/{plan_1['id']}/publish").status_code == 200

    resp_actual = client.get("/api/v1/plans", params={"status": "ACTUAL"})
    assert resp_actual.status_code == 200
    assert [p["id"] for p in resp_actual.json()] == [plan_1["id"]]

    resp_draft = client.get("/api/v1/plans", params={"status": "DRAFT"})
    assert resp_draft.status_code == 200
    assert {p["id"] for p in resp_draft.json()} == {plan_2["id"], plan_3["id"]}

    resp_class_2 = client.get("/api/v1/plans", params={"danger_class": 2})
    assert resp_class_2.status_code == 200
    assert [p["id"] for p in resp_class_2.json()] == [plan_2["id"]]

    resp_pat = client.get("/api/v1/plans", params={"pat_name": "имида"})
    assert resp_pat.status_code == 200
    assert [p["id"] for p in resp_pat.json()] == [plan_1["id"]]

    # Фильтрация и поиск пасек
    stationary = _create_apiary(
        client,
        owner_name="Сидоров Алексей",
        latitude=45.020,
        longitude=39.000,
        is_nomadic=False,
    )
    nomadic = _create_apiary(
        client,
        owner_name="Кочевник Виктор",
        latitude=45.030,
        longitude=39.000,
        is_nomadic=True,
    )

    resp_nomadic = client.get("/api/v1/apiaries", params={"is_nomadic": True})
    assert resp_nomadic.status_code == 200
    assert [a["id"] for a in resp_nomadic.json()] == [nomadic["id"]]

    resp_stationary = client.get("/api/v1/apiaries", params={"is_nomadic": False})
    assert resp_stationary.status_code == 200
    assert [a["id"] for a in resp_stationary.json()] == [stationary["id"]]

    resp_search = client.get("/api/v1/apiaries", params={"search": "кочевник"})
    assert resp_search.status_code == 200
    assert [a["id"] for a in resp_search.json()] == [nomadic["id"]]


def test_invalid_input_five_day_rule_and_delete_actual_forbidden(client: TestClient) -> None:
    """Кейс 3: Валидация ввода, правило 5 дней при повышении класса и запрет удаления ACTUAL."""
    # Невалидный WKT-полигон
    bad_place = client.post(
        "/api/v1/places",
        json={
            "name": "Битое поле",
            "cadastral_number": "23:43:0000000:99",
            "crop": "Подсолнечник",
            "polygon_wkt": "INVALID WKT",
        },
    )
    assert bad_place.status_code == 422

    # Невалидные координаты пасеки
    bad_apiary = client.post(
        "/api/v1/apiaries",
        json={
            "owner_name": "Ошибка Координат",
            "owner_snils_mask": "***-***-*** 00",
            "latitude": 95.0,
            "longitude": 39.0,
            "is_nomadic": False,
            "hives_count": 10,
        },
    )
    assert bad_apiary.status_code == 422

    place = _create_place(client)
    start_date = date.today() + timedelta(days=10)

    # Неверный класс опасности (допустимы 1..3)
    bad_class = client.post(
        "/api/v1/plans",
        json={
            "place_id": place["id"],
            "pat_name": "Тест ПАТ",
            "danger_class": 4,
            "application_method": "GROUND",
            "planned_start_date": start_date.isoformat(),
            "planned_end_date": start_date.isoformat(),
            "flight_restriction_days": 2,
        },
    )
    assert bad_class.status_code == 422

    # Дата окончания раньше даты начала
    bad_dates = client.post(
        "/api/v1/plans",
        json={
            "place_id": place["id"],
            "pat_name": "Тест ПАТ",
            "danger_class": 2,
            "application_method": "GROUND",
            "planned_start_date": start_date.isoformat(),
            "planned_end_date": (start_date - timedelta(days=1)).isoformat(),
            "flight_restriction_days": 2,
        },
    )
    assert bad_dates.status_code == 422

    # Правило 5 дней: до старта 3 дня -> запрещено повышать класс опасности (с 3 на 1)
    near_plan = _create_plan(
        client,
        place_id=place["id"],
        danger_class=3,
        days_ahead=3,
    )
    raise_danger = client.patch(
        f"/api/v1/plans/{near_plan['id']}",
        json={"danger_class": 1},
    )
    assert raise_danger.status_code == 400

    # Запрет удаления плана в статусе ACTUAL, но DRAFT удалять можно
    draft_for_delete = _create_plan(client, place_id=place["id"], danger_class=3, days_ahead=10)
    del_draft = client.delete(f"/api/v1/plans/{draft_for_delete['id']}")
    assert del_draft.status_code == 204

    assert client.post(f"/api/v1/plans/{near_plan['id']}/publish").status_code == 200
    del_actual = client.delete(f"/api/v1/plans/{near_plan['id']}")
    assert del_actual.status_code == 400


def test_geo_accuracy_ground_vs_aerial_buffer_multiplier(client: TestClient) -> None:
    """Кейс 4: Точность гео-алгоритма в метрической СК — GROUND (5.0 км) vs AERIAL (7.0 км)."""
    assert calculate_buffer_radius_km(1, ApplicationMethod.GROUND) == 5.0
    assert calculate_buffer_radius_km(1, ApplicationMethod.AERIAL) == 7.0
    assert calculate_buffer_radius_km(2, ApplicationMethod.DRONE) == 4.2

    place = _create_place(client)

    # Пасека на расстоянии ~6.0 км к северу от границы поля (45.010 + 0.054):
    # вне буфера GROUND (5.0 км), но внутри буфера AERIAL (5.0 * 1.4 = 7.0 км).
    borderline_apiary = _create_apiary(
        client,
        owner_name="Пограничный Пчеловод",
        latitude=45.064,
        longitude=39.000,
    )

    ground_plan = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Наземный Препарат",
        danger_class=1,
        application_method="GROUND",
    )
    ground_publish = client.post(f"/api/v1/plans/{ground_plan['id']}/publish")
    assert ground_publish.status_code == 200
    assert ground_publish.json() == []

    aerial_plan = _create_plan(
        client,
        place_id=place["id"],
        pat_name="Авиа Препарат",
        danger_class=1,
        application_method="AERIAL",
    )
    aerial_publish = client.post(f"/api/v1/plans/{aerial_plan['id']}/publish")
    assert aerial_publish.status_code == 200
    aerial_alerts = aerial_publish.json()

    assert len(aerial_alerts) == 1
    alert = aerial_alerts[0]
    assert alert["apiary_id"] == borderline_apiary["id"]
    assert alert["buffer_radius_km"] == 7.0
    assert 5.5 <= alert["distance_km"] <= 6.5


def test_web_ui_and_csv_report(client: TestClient) -> None:
    """Проверка отдачи минимального веб-интерфейса (/ui), статики и экспорта отчёта в CSV."""
    health = client.get("/")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ui_resp = client.get("/ui", headers={"Origin": "null"})
    assert ui_resp.status_code == 200
    assert "text/html" in ui_resp.headers["content-type"]
    assert "ФГИС «Сатурн»" in ui_resp.text
    assert "/api/v1/plans" in ui_resp.text
    assert ui_resp.headers.get("access-control-allow-origin") == "*"

    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200

    place = _create_place(client)
    plan = _create_plan(client, place_id=place["id"], danger_class=1, application_method="AERIAL")

    # Запрет перевода DRAFT -> ACTUAL / COMPLETED через PATCH (минуя publish)
    bad_actual = client.patch(f"/api/v1/plans/{plan['id']}", json={"status": "ACTUAL"})
    assert bad_actual.status_code == 400
    bad_completed = client.patch(f"/api/v1/plans/{plan['id']}", json={"status": "COMPLETED"})
    assert bad_completed.status_code == 400

    assert client.post(f"/api/v1/plans/{plan['id']}/publish").status_code == 200

    # Разрешён перевод ACTUAL -> COMPLETED через PATCH
    completed = client.patch(f"/api/v1/plans/{plan['id']}", json={"status": "COMPLETED"})
    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"

    csv_resp = client.get("/api/v1/reports/risk-summary", params={"format": "csv"})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "plan_id,pat_name,place_name" in csv_resp.text
    assert plan["pat_name"] in csv_resp.text
