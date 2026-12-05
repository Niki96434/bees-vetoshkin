"""Роутер пасек (стационарных из ВетИС и кочевых)."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Apiary
from app.schemas import ApiaryCreate, ApiaryRead

router = APIRouter(prefix="/apiaries", tags=["Apiaries"])


@router.get("", response_model=list[ApiaryRead])
def list_apiaries(
    is_nomadic: bool | None = Query(default=None, description="Фильтр по типу пасеки (кочевая/стационарная)"),
    search: str | None = Query(default=None, description="Поиск по имени владельца"),
    db: Session = Depends(get_db),
) -> list[Apiary]:
    """Возвращает список пасек с возможностью фильтрации по типу и поиска по владельцу."""
    stmt = select(Apiary).order_by(Apiary.id)
    if is_nomadic is not None:
        stmt = stmt.where(Apiary.is_nomadic == is_nomadic)
    apiaries = list(db.scalars(stmt).all())
    if search:
        needle = search.casefold()
        apiaries = [apiary for apiary in apiaries if needle in apiary.owner_name.casefold()]
    return apiaries


@router.post("", response_model=ApiaryRead, status_code=status.HTTP_201_CREATED)
def create_apiary(
    payload: ApiaryCreate,
    db: Session = Depends(get_db),
) -> Apiary:
    """Регистрирует новую пасеку (в т.ч. кочевую)."""
    apiary = Apiary(**payload.model_dump())
    db.add(apiary)
    db.commit()
    db.refresh(apiary)
    return apiary


@router.delete("/{apiary_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_apiary(apiary_id: int, db: Session = Depends(get_db)) -> Response:
    """Удаляет пасеку по идентификатору."""
    apiary = db.get(Apiary, apiary_id)
    if apiary is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пасека не найдена")

    db.delete(apiary)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
