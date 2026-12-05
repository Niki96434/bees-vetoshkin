"""Роутер журнала предупреждений и сводной отчётности для инспектора."""

import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import ApplicationMethod, ApplicationPlan, PlanStatus, RiskAlert
from app.schemas import RiskAlertRead, RiskSummaryCriticalThreat, RiskSummaryReport

router = APIRouter(tags=["Alerts & Reports"])


@router.get("/alerts", response_model=list[RiskAlertRead])
def list_alerts(
    plan_id: int | None = Query(default=None, ge=1),
    apiary_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
) -> list[RiskAlert]:
    """Возвращает журнал сгенерированных предупреждений для пчеловодов."""
    stmt = select(RiskAlert).order_by(RiskAlert.id.desc())
    if plan_id is not None:
        stmt = stmt.where(RiskAlert.plan_id == plan_id)
    if apiary_id is not None:
        stmt = stmt.where(RiskAlert.apiary_id == apiary_id)
    return list(db.scalars(stmt).all())


@router.get("/reports/risk-summary", response_model=RiskSummaryReport)
def get_risk_summary(
    export_format: str = Query(default="json", alias="format", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
) -> RiskSummaryReport | StreamingResponse:
    """Сводный отчёт о рисках для инспектора (JSON или CSV)."""
    total_plans = db.scalar(select(func.count(ApplicationPlan.id))) or 0
    actual_plans = (
        db.scalar(
            select(func.count(ApplicationPlan.id)).where(
                ApplicationPlan.status == PlanStatus.ACTUAL
            )
        )
        or 0
    )
    total_alerts = db.scalar(select(func.count(RiskAlert.id))) or 0
    affected_apiaries_count = (
        db.scalar(select(func.count(func.distinct(RiskAlert.apiary_id)))) or 0
    )

    critical_stmt = (
        select(ApplicationPlan)
        .options(joinedload(ApplicationPlan.place), joinedload(ApplicationPlan.alerts))
        .where(
            (ApplicationPlan.danger_class == 1)
            | (ApplicationPlan.application_method.in_([ApplicationMethod.AERIAL, ApplicationMethod.DRONE]))
        )
        .order_by(ApplicationPlan.planned_start_date)
    )
    critical_plans = list(db.scalars(critical_stmt).unique().all())

    critical_threats = [
        RiskSummaryCriticalThreat(
            plan_id=plan.id,
            pat_name=plan.pat_name,
            place_name=plan.place.name,
            danger_class=plan.danger_class,
            application_method=plan.application_method,
            planned_start_date=plan.planned_start_date,
            planned_end_date=plan.planned_end_date,
            status=plan.status,
            affected_apiaries_count=len({alert.apiary_id for alert in plan.alerts}),
        )
        for plan in critical_plans
    ]

    if export_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "plan_id",
                "pat_name",
                "place_name",
                "danger_class",
                "application_method",
                "planned_start_date",
                "planned_end_date",
                "status",
                "affected_apiaries_count",
            ]
        )
        for threat in critical_threats:
            writer.writerow(
                [
                    threat.plan_id,
                    threat.pat_name,
                    threat.place_name,
                    threat.danger_class,
                    threat.application_method.value,
                    threat.planned_start_date.isoformat(),
                    threat.planned_end_date.isoformat(),
                    threat.status.value,
                    threat.affected_apiaries_count,
                ]
            )
        buffer.seek(0)
        return StreamingResponse(
            iter([buffer.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=risk-summary.csv"},
        )

    return RiskSummaryReport(
        total_plans=total_plans,
        actual_plans=actual_plans,
        total_alerts=total_alerts,
        affected_apiaries_count=affected_apiaries_count,
        critical_threats=critical_threats,
    )
