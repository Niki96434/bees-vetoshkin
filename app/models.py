"""ORM-модели базы данных ФГИС «Сатурн»: превентивная защита пчёл."""

from datetime import date, datetime, timezone
from enum import StrEnum

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ApplicationMethod(StrEnum):
    """Способ применения пестицидов и агрохимикатов."""

    GROUND = "GROUND"
    AERIAL = "AERIAL"
    DRONE = "DRONE"


class PlanStatus(StrEnum):
    """Жизненный цикл плана применения ПАТ."""

    DRAFT = "DRAFT"
    ACTUAL = "ACTUAL"
    COMPLETED = "COMPLETED"


class AlertStatus(StrEnum):
    """Статус доставки предупреждения пчеловоду."""

    QUEUED = "QUEUED"
    SENT = "SENT"


class ApplicationPlace(Base):
    """Место применения (кэш полигонов полей из ЕФГИС ЗСН)."""

    __tablename__ = "application_places"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    cadastral_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    crop: Mapped[str] = mapped_column(String(128), nullable=False)
    polygon_wkt: Mapped[str] = mapped_column(Text, nullable=False)

    plans: Mapped[list["ApplicationPlan"]] = relationship(
        "ApplicationPlan",
        back_populates="place",
        cascade="all, delete-orphan",
    )


class ApplicationPlan(Base):
    """План применения ПАТ (из ФГИС «Сатурн»)."""

    __tablename__ = "application_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    place_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("application_places.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pat_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    danger_class: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    application_method: Mapped[ApplicationMethod] = mapped_column(
        Enum(ApplicationMethod, native_enum=False),
        nullable=False,
    )
    planned_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    planned_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    flight_restriction_days: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, native_enum=False),
        nullable=False,
        default=PlanStatus.DRAFT,
        index=True,
    )

    place: Mapped["ApplicationPlace"] = relationship("ApplicationPlace", back_populates="plans")
    alerts: Mapped[list["RiskAlert"]] = relationship(
        "RiskAlert",
        back_populates="plan",
        cascade="all, delete-orphan",
    )


class Apiary(Base):
    """Пасека (кэш ВетИС «Цербер»/«Хорриот» или кочевая пасека)."""

    __tablename__ = "apiaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_snils_mask: Mapped[str] = mapped_column(String(32), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    is_nomadic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    hives_count: Mapped[int] = mapped_column(Integer, nullable=False)

    alerts: Mapped[list["RiskAlert"]] = relationship(
        "RiskAlert",
        back_populates="apiary",
        cascade="all, delete-orphan",
    )


class RiskAlert(Base):
    """Уведомление о риске для пасеки при публикации плана применения."""

    __tablename__ = "risk_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plan_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("application_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    apiary_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("apiaries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    buffer_radius_km: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, native_enum=False),
        nullable=False,
        default=AlertStatus.QUEUED,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    plan: Mapped["ApplicationPlan"] = relationship("ApplicationPlan", back_populates="alerts")
    apiary: Mapped["Apiary"] = relationship("Apiary", back_populates="alerts")
