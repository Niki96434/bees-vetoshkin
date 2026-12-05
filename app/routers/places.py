"""Роутер мест применения пестицидов (кэш полигонов из ЕФГИС ЗСН)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationPlace
from app.schemas import ApplicationPlaceCreate, ApplicationPlaceRead

router = APIRouter(prefix="/places", tags=["Places"])


@router.get("", response_model=list[ApplicationPlaceRead])
def list_places(db: Session = Depends(get_db)) -> list[ApplicationPlace]:
    """Возвращает список всех мест применения."""
    return list(db.scalars(select(ApplicationPlace).order_by(ApplicationPlace.id)).all())


@router.post("", response_model=ApplicationPlaceRead, status_code=status.HTTP_201_CREATED)
def create_place(
    payload: ApplicationPlaceCreate,
    db: Session = Depends(get_db),
) -> ApplicationPlace:
    """Регистрирует новое место применения (поле с WKT-полигоном)."""
    existing = db.scalar(
        select(ApplicationPlace).where(
            ApplicationPlace.cadastral_number == payload.cadastral_number
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Поле с кадастровым номером {payload.cadastral_number} уже существует",
        )

    place = ApplicationPlace(**payload.model_dump())
    db.add(place)
    db.commit()
    db.refresh(place)
    return place
