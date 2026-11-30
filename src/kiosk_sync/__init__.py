"""Offline-resilient kiosk punch ingestion and payroll batch export."""

from kiosk_sync.reconciler import (
    PayrollLine,
    PunchEvent,
    SiteConfig,
    build_payroll_export_batch,
    deduplicate_punches,
    reconcile_shifts,
)
from kiosk_sync.rules import CountryRulePack, load_country_pack

__all__ = [
    "__version__",
    "PayrollLine",
    "PunchEvent",
    "SiteConfig",
    "CountryRulePack",
    "load_country_pack",
    "deduplicate_punches",
    "reconcile_shifts",
    "build_payroll_export_batch",
]
__version__ = "0.1.0"

