"""Statutory country rule pack loader and parameter resolver."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass(frozen=True)
class StatutoryRule:
    rule_id: str
    what: str
    values: dict[str, float | int]
    source_url: str
    checked_on: str


@dataclass(frozen=True)
class CountryRulePack:
    country_code: str
    statute_name: str
    ordinary_daily_hours: float
    unpaid_break_threshold_h: float
    unpaid_break_min: int
    rounding_increment_min: int
    max_daily_working_hours: float = 12.0
    max_spreadover_hours: float | None = None
    rules: tuple[StatutoryRule, ...] = field(default_factory=tuple)


def _resolve_packs_dir() -> Path:
    # 1. Search relative to current working directory
    cwd_candidate = Path.cwd() / "packs"
    if cwd_candidate.is_dir():
        return cwd_candidate
    # 2. Search upwards from this file location
    parent = Path(__file__).resolve().parent
    for _ in range(4):
        candidate = parent / "packs"
        if candidate.is_dir():
            return candidate
        parent = parent.parent
    return cwd_candidate


def load_country_pack(country: str) -> CountryRulePack:
    """Load and validate declarative statutory rules for a specified country code.

    Raises:
        ValueError: If country pack JSON does not exist or is malformed.
    """
    normalized = country.strip().lower()
    packs_dir = _resolve_packs_dir()
    pack_file = packs_dir / normalized / "rules.json"

    if not pack_file.is_file():
        available = sorted([p.name for p in packs_dir.iterdir() if p.is_dir()]) if packs_dir.is_dir() else []
        raise ValueError(
            f"unsupported country pack: '{country}'. Available country packs: {available}"
        )

    with open(pack_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    defaults = data.get("defaults", {})
    rules_raw = data.get("rules", [])
    parsed_rules = tuple(
        StatutoryRule(
            rule_id=r["id"],
            what=r["what"],
            values=r["values"],
            source_url=r["source_url"],
            checked_on=r["checked_on"],
        )
        for r in rules_raw
    )

    return CountryRulePack(
        country_code=data.get("country_code", normalized),
        statute_name=data.get("statute_name", "Statutory Regulations"),
        ordinary_daily_hours=float(defaults.get("ordinary_daily_hours", 8.0)),
        unpaid_break_threshold_h=float(defaults.get("unpaid_break_threshold_h", 5.0)),
        unpaid_break_min=int(defaults.get("unpaid_break_min", 30)),
        rounding_increment_min=int(defaults.get("rounding_increment_min", 15)),
        max_daily_working_hours=float(defaults.get("max_daily_working_hours", 12.0)),
        max_spreadover_hours=(
            float(defaults["max_spreadover_hours"])
            if defaults.get("max_spreadover_hours") is not None
            else None
        ),
        rules=parsed_rules,
    )
