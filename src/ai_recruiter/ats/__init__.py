"""ATS source adapters. STUBS — interface only, see individual files."""

from .base import BaseATSSource
from .greenhouse import GreenhouseSource
from .lever import LeverSource
from .workable import WorkableSource

ATS_SOURCES: dict[str, type[BaseATSSource]] = {
    "greenhouse": GreenhouseSource,
    "lever": LeverSource,
    "workable": WorkableSource,
}

__all__ = [
    "ATS_SOURCES",
    "BaseATSSource",
    "GreenhouseSource",
    "LeverSource",
    "WorkableSource",
]
