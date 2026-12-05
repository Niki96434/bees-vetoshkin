"""Mock-адаптеры внешних ФГИС (ВетИС «Цербер»/«Хорриот» и шлюз ЕПГУ)."""

import logging
from dataclasses import dataclass

from app.models import AlertStatus, Apiary, RiskAlert

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class VetisSyncResult:
    """Результат имитации синхронизации с ФГИС «ВетИС»."""

    source: str
    stationary_apiaries_count: int


class VetisMockClient:
    """Mock-клиент ФГИС «ВетИС» (компоненты «Цербер» и «Хорриот»)."""

    def check_stationary_registry(self, apiaries: list[Apiary]) -> VetisSyncResult:
        """Имитирует проверку реестра стационарных пасек в ВетИС."""
        stationary_count = sum(1 for item in apiaries if not item.is_nomadic)
        logger.info("VetisMockClient: проверено стационарных пасек: %d", stationary_count)
        return VetisSyncResult(
            source="ФГИС «ВетИС» (Цербер/Хорриот Mock)",
            stationary_apiaries_count=stationary_count,
        )


class EpguMockNotifier:
    """Mock-адаптер шлюза уведомлений ЕПГУ для пчеловодов."""

    def send_alert(self, alert: RiskAlert, apiary: Apiary) -> AlertStatus:
        """Имитирует отправку адресного предупреждения на ЕПГУ и возвращает статус SENT."""
        logger.info(
            "EpguMockNotifier: отправка уведомления для %s (СНИЛС %s), план #%d, расстояние %.3f км",
            apiary.owner_name,
            apiary.owner_snils_mask,
            alert.plan_id,
            alert.distance_km,
        )
        return AlertStatus.SENT
