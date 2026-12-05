"""Pydantic v2 схемы для валидации входных и выходных данных API."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shapely import wkt
from shapely.errors import ShapelyError
from shapely.geometry import MultiPolygon, Polygon

from app.models import AlertStatus, ApplicationMethod, PlanStatus


class ApplicationPlaceBase(BaseModel):
    """Базовая схема места применения (поля из ЕФГИС ЗСН)."""

    name: str = Field(..., min_length=1, max_length=255)
    cadastral_number: str = Field(..., min_length=1, max_length=64)
    crop: str = Field(..., min_length=1, max_length=128)
    polygon_wkt: str = Field(..., min_length=1)

    @field_validator("polygon_wkt")
    @classmethod
    def validate_polygon_wkt(cls, value: str) -> str:
        """Проверяет, что WKT-строка является валидным непустым полигоном."""
        try:
            geom = wkt.loads(value)
        except ShapelyError as exc:
            raise ValueError(f"Некорректный WKT-полигон: {exc}") from exc

        if not isinstance(geom, (Polygon, MultiPolygon)):
            raise ValueError("Геометрия должна быть типа Polygon или MultiPolygon")
        if geom.is_empty or not geom.is_valid:
            raise ValueError("Полигон пустой или геометрически некорректный")
        return value


class ApplicationPlaceCreate(ApplicationPlaceBase):
    """Схема создания места применения."""


class ApplicationPlaceRead(ApplicationPlaceBase):
    """Схема чтения места применения."""

    model_config = ConfigDict(from_attributes=True)

    id: int


class ApiaryBase(BaseModel):
    """Базовая схема пасеки (стационарной или кочевой)."""

    owner_name: str = Field(..., min_length=1, max_length=255)
    owner_snils_mask: str = Field(..., min_length=1, max_length=32)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    is_nomadic: bool = False
    hives_count: int = Field(..., ge=1)


class ApiaryCreate(ApiaryBase):
    """Схема регистрации пасеки."""


class ApiaryRead(ApiaryBase):
    """Схема чтения пасеки."""

    model_config = ConfigDict(from_attributes=True)

    id: int


class ApplicationPlanBase(BaseModel):
    """Базовая схема плана применения ПАТ."""

    place_id: int = Field(..., ge=1)
    pat_name: str = Field(..., min_length=1, max_length=255)
    danger_class: int = Field(..., ge=1, le=3)
    application_method: ApplicationMethod
    planned_start_date: date
    planned_end_date: date
    flight_restriction_days: int = Field(..., ge=0)

    @model_validator(mode="after")
    def validate_dates(self) -> "ApplicationPlanBase":
        """Проверяет, что дата окончания не раньше даты начала."""
        if self.planned_end_date < self.planned_start_date:
            raise ValueError("planned_end_date должна быть >= planned_start_date")
        return self


class ApplicationPlanCreate(ApplicationPlanBase):
    """Схема создания черновика плана применения."""


class ApplicationPlanUpdate(BaseModel):
    """Схема частичного обновления плана применения."""

    place_id: int | None = Field(default=None, ge=1)
    pat_name: str | None = Field(default=None, min_length=1, max_length=255)
    danger_class: int | None = Field(default=None, ge=1, le=3)
    application_method: ApplicationMethod | None = None
    planned_start_date: date | None = None
    planned_end_date: date | None = None
    flight_restriction_days: int | None = Field(default=None, ge=0)
    status: PlanStatus | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "ApplicationPlanUpdate":
        """Проверяет даты, если переданы обе границы периода."""
        if (
            self.planned_start_date is not None
            and self.planned_end_date is not None
            and self.planned_end_date < self.planned_start_date
        ):
            raise ValueError("planned_end_date должна быть >= planned_start_date")
        return self


class ApplicationPlanRead(ApplicationPlanBase):
    """Схема чтения плана применения."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: PlanStatus


class RiskAlertRead(BaseModel):
    """Схема чтения предупреждения о риске для пасеки."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    apiary_id: int
    buffer_radius_km: float
    distance_km: float
    message: str
    status: AlertStatus
    created_at: datetime


class RiskSummaryCriticalThreat(BaseModel):
    """Элемент списка критических угроз (1 класс опасности / авиаобработка)."""

    plan_id: int
    pat_name: str
    place_name: str
    danger_class: int
    application_method: ApplicationMethod
    planned_start_date: date
    planned_end_date: date
    status: PlanStatus
    affected_apiaries_count: int


class RiskSummaryReport(BaseModel):
    """Сводный отчёт о рисках для инспектора."""

    total_plans: int
    actual_plans: int
    total_alerts: int
    affected_apiaries_count: int
    critical_threats: list[RiskSummaryCriticalThreat]
