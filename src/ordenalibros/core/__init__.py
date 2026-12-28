"""Everything OrdenaLibros does without a window: scan, classify, plan, copy and export."""

from . import offline, refresh
from .api import analyze
from .copier import check_destination, copy, find_duplicates, free_space, present, space_needed
from .corrections import EDITABLE_FIELDS, apply_edit, forget_corrections, restore, save_corrections
from .covers import cover
from .export import EXPORTERS, export
from .genres import GENRES
from .model import (
    Book,
    Cancelled,
    Confidence,
    CopyItem,
    CopyProgress,
    CopyReport,
    CopyStatus,
    LookupFailed,
    ScanResult,
    Suggestion,
)
from .online import lookup
from .stats import stats
from .templates import FIELDS, PATTERNS, plan, validate_pattern

__all__ = [
    "EDITABLE_FIELDS",
    "EXPORTERS",
    "FIELDS",
    "GENRES",
    "PATTERNS",
    "Book",
    "Cancelled",
    "Confidence",
    "CopyItem",
    "CopyProgress",
    "CopyReport",
    "CopyStatus",
    "LookupFailed",
    "ScanResult",
    "Suggestion",
    "analyze",
    "apply_edit",
    "check_destination",
    "copy",
    "cover",
    "export",
    "find_duplicates",
    "forget_corrections",
    "free_space",
    "lookup",
    "offline",
    "plan",
    "present",
    "refresh",
    "restore",
    "save_corrections",
    "space_needed",
    "stats",
    "validate_pattern",
]
