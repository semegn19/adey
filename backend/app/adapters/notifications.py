"""Notification & SMS adapter interface with honest prototype simulation (NFR-010, NFR-011)."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class NotificationResult:
    """Outcome of a notification dispatch attempt."""

    delivered: bool
    is_simulated: bool
    channel: str
    detail: str


class NotificationAdapter(ABC):
    """Abstract interface for sending discreet notifications or SMS alerts."""

    @abstractmethod
    async def send(
        self,
        *,
        recipient: str,
        channel: str,
        message: str,
        discreet: bool = True,
    ) -> NotificationResult:
        """Attempt delivery to a recipient and report honest status."""


class SimulatedNotificationAdapter(NotificationAdapter):
    """Prototype adapter that records simulated delivery without calling external carriers."""

    NEUTRAL_FALLBACK = "Your period might come today. Don't forget your pads!"

    async def send(
        self,
        *,
        recipient: str,
        channel: str,
        message: str,
        discreet: bool = True,
    ) -> NotificationResult:
        outbound = self.NEUTRAL_FALLBACK if discreet else message
        # Never log raw phone numbers or sensitive payloads (NFR-004)
        logger.info(
            "Simulated notification dispatched via channel=%s discreet=%s len=%d",
            channel,
            discreet,
            len(outbound),
        )
        return NotificationResult(
            delivered=True,
            is_simulated=True,
            channel=channel,
            detail="Simulated delivery (prototype adapter; no external SMS/push sent).",
        )
