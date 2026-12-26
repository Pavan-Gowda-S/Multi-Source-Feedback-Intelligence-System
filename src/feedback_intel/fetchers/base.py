"""Base abstractions and shared retry utilities for feedback fetchers."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Callable, TypeVar

from feedback_intel.models import FetchResult

logger = logging.getLogger(__name__)
T = TypeVar("T")


class BaseFetcher(ABC):
    """Abstract base class for all feedback source fetchers."""

    source_name: str = "Unknown"

    @abstractmethod
    def fetch(self, **kwargs) -> FetchResult:
        """Fetch feedback items and return a structured FetchResult."""


def retry_with_backoff(
    fn: Callable[[], T],
    *,
    retries: int = 3,
    base_delay: float = 1.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
) -> T:
    """Execute a callable with exponential backoff on transient failures."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except exceptions as exc:
            last_error = exc
            if attempt == retries:
                break
            delay = base_delay * (2**attempt)
            logger.warning(
                "Attempt %d/%d failed (%s); retrying in %.1fs",
                attempt + 1,
                retries + 1,
                exc,
                delay,
            )
            time.sleep(delay)
    assert last_error is not None
    raise last_error
