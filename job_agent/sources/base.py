from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone

from ..models import JobPost


class JobSource(ABC):
    name = "source"

    def __init__(self, settings: dict):
        self.settings = settings

    @abstractmethod
    def collect(self, warnings: list[str]) -> list[JobPost]:
        raise NotImplementedError


def utc_now() -> datetime:
    return datetime.now(timezone.utc)

