"""Strategy specification: the YAML schema and its typed representation.

A strategy is data, not code.  That keeps every rule auditable by a human *and*
machine-readable for an LLM, and it makes it impossible for a strategy file to
peek at future bars.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

VALID_OPS = {
    "gt",
    "gte",
    "lt",
    "lte",
    "eq",
    "ne",
    "cross_up",
    "cross_down",
    "between",
    "touch",
    "near_atr",
    "rising",
    "falling",
}
VALID_SIDES = {"long", "short"}
VALID_STOPS = {"atr", "swing", "percent", "level"}


@dataclass(frozen=True)
class Condition:
    left: str
    op: str
    right: Any = None
    optional: bool = False
    note: str = ""

    @staticmethod
    def from_obj(obj: dict[str, Any]) -> "Condition":
        unknown = set(obj) - {"left", "op", "right", "optional", "note"}
        if unknown:
            raise ValueError(f"unknown condition keys: {sorted(unknown)}")
        op = str(obj["op"])
        if op not in VALID_OPS:
            raise ValueError(f"unknown op {op!r}; valid: {sorted(VALID_OPS)}")
        return Condition(
            left=str(obj["left"]),
            op=op,
            right=obj.get("right"),
            optional=bool(obj.get("optional", False)),
            note=str(obj.get("note", "")),
        )

    def describe(self) -> str:
        symbols = {
            "gt": ">",
            "gte": ">=",
            "lt": "<",
            "lte": "<=",
            "eq": "==",
            "ne": "!=",
            "cross_up": "crosses above",
            "cross_down": "crosses below",
            "between": "between",
            "touch": "is touched by the bar",
            "near_atr": "is within N*ATR of close",
            "rising": "is rising over N bars",
            "falling": "is falling over N bars",
        }
        right = "" if self.right is None else f" {self.right}"
        return f"{self.left} {symbols[self.op]}{right}".strip()


@dataclass(frozen=True)
class RuleSet:
    all: tuple[Condition, ...] = ()
    any: tuple[Condition, ...] = ()
    none: tuple[Condition, ...] = ()

    @staticmethod
    def from_obj(obj: dict[str, Any] | None) -> "RuleSet":
        if not obj:
            return RuleSet()
        unknown = set(obj) - {"all", "any", "none"}
        if unknown:
            raise ValueError(f"unknown rule keys: {sorted(unknown)}")
        return RuleSet(
            all=tuple(Condition.from_obj(c) for c in obj.get("all", []) or []),
            any=tuple(Condition.from_obj(c) for c in obj.get("any", []) or []),
            none=tuple(Condition.from_obj(c) for c in obj.get("none", []) or []),
        )

    def is_empty(self) -> bool:
        return not (self.all or self.any or self.none)

    def conditions(self) -> tuple[Condition, ...]:
        return self.all + self.any + self.none


@dataclass(frozen=True)
class Target:
    r: float
    portion: float


@dataclass(frozen=True)
class Risk:
    stop_type: str = "atr"
    stop_atr_mult: float = 1.5
    stop_lookback: int = 10
    stop_buffer_atr: float = 0.25
    stop_percent: float = 1.0
    stop_level: str = ""
    targets: tuple[Target, ...] = (Target(1.5, 1.0),)
    breakeven_at_r: float | None = None
    trail_atr_mult: float | None = None
    trail_activate_r: float = 1.0
    time_stop_bars: int = 24
    max_leverage: float = 10.0
    risk_pct: float = 2.0

    @staticmethod
    def from_obj(obj: dict[str, Any] | None) -> "Risk":
        obj = obj or {}
        known = {
            "stop_type",
            "stop_atr_mult",
            "stop_lookback",
            "stop_buffer_atr",
            "stop_percent",
            "stop_level",
            "targets",
            "breakeven_at_r",
            "trail_atr_mult",
            "trail_activate_r",
            "time_stop_bars",
            "max_leverage",
            "risk_pct",
        }
        unknown = set(obj) - known
        if unknown:
            raise ValueError(f"unknown risk keys: {sorted(unknown)}")
        stop_type = str(obj.get("stop_type", "atr"))
        if stop_type not in VALID_STOPS:
            raise ValueError(f"stop_type must be one of {sorted(VALID_STOPS)}")
        stop_level = str(obj.get("stop_level", ""))
        if stop_type == "level" and not stop_level:
            raise ValueError("stop_type 'level' requires stop_level (a feature name)")
        targets = tuple(
            Target(float(t["r"]), float(t["portion"])) for t in obj.get("targets", []) or []
        ) or (Target(1.5, 1.0),)
        total = sum(t.portion for t in targets)
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"target portions must sum to 1.0 (got {total})")
        breakeven = obj.get("breakeven_at_r")
        trail = obj.get("trail_atr_mult")
        return Risk(
            stop_type=stop_type,
            stop_atr_mult=float(obj.get("stop_atr_mult", 1.5)),
            stop_lookback=int(obj.get("stop_lookback", 10)),
            stop_buffer_atr=float(obj.get("stop_buffer_atr", 0.25)),
            stop_percent=float(obj.get("stop_percent", 1.0)),
            stop_level=stop_level,
            targets=targets,
            breakeven_at_r=None if breakeven is None else float(breakeven),
            trail_atr_mult=None if trail is None else float(trail),
            trail_activate_r=float(obj.get("trail_activate_r", 1.0)),
            time_stop_bars=int(obj.get("time_stop_bars", 24)),
            max_leverage=float(obj.get("max_leverage", 10.0)),
            risk_pct=float(obj.get("risk_pct", 2.0)),
        )


@dataclass(frozen=True)
class StrategySpec:
    id: str
    side: str
    timeframe: str
    name_en: str
    name_ar: str
    family: str
    entry: RuleSet
    risk: Risk
    exit_rules: RuleSet = field(default_factory=RuleSet)
    hours_utc: tuple[int, ...] = tuple(range(24))
    days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    basis: str = ""
    basis_ar: str = ""
    playbook_en: tuple[str, ...] = ()
    playbook_ar: tuple[str, ...] = ()
    path: str = ""

    @property
    def direction(self) -> int:
        return 1 if self.side == "long" else -1

    @staticmethod
    def from_obj(obj: dict[str, Any], path: str = "") -> "StrategySpec":
        known = {
            "id",
            "side",
            "timeframe",
            "name_en",
            "name_ar",
            "family",
            "entry",
            "exit",
            "risk",
            "session",
            "basis",
            "basis_ar",
            "playbook_en",
            "playbook_ar",
        }
        unknown = set(obj) - known
        if unknown:
            raise ValueError(f"unknown strategy keys: {sorted(unknown)}")
        side = str(obj["side"]).lower()
        if side not in VALID_SIDES:
            raise ValueError(f"side must be long or short (got {side!r})")
        session = obj.get("session") or {}
        hours = tuple(int(h) for h in session.get("hours_utc", range(24)))
        if any(h < 0 or h > 23 for h in hours):
            raise ValueError("session hours must be 0..23")
        days = tuple(int(d) for d in session.get("days", range(7)))
        entry = RuleSet.from_obj(obj.get("entry"))
        if entry.is_empty():
            raise ValueError("strategy must define entry rules")
        return StrategySpec(
            id=str(obj["id"]),
            side=side,
            timeframe=str(obj.get("timeframe", "15min")),
            name_en=str(obj.get("name_en", obj["id"])),
            name_ar=str(obj.get("name_ar", "")),
            family=str(obj.get("family", "")),
            entry=entry,
            exit_rules=RuleSet.from_obj(obj.get("exit")),
            risk=Risk.from_obj(obj.get("risk")),
            hours_utc=hours,
            days=days,
            basis=str(obj.get("basis", "")),
            basis_ar=str(obj.get("basis_ar", "")),
            playbook_en=tuple(obj.get("playbook_en", []) or []),
            playbook_ar=tuple(obj.get("playbook_ar", []) or []),
            path=path,
        )


def load_spec(path: str | Path) -> StrategySpec:
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        obj = yaml.safe_load(handle)
    if not isinstance(obj, dict):
        raise ValueError(f"{path}: expected a YAML mapping")
    return StrategySpec.from_obj(obj, path=str(path))


def load_all(directory: str | Path = "strategies") -> list[StrategySpec]:
    """Load every ``*.yaml`` under ``directory`` (recursively), sorted by id."""
    root = Path(directory)
    if not root.exists():
        raise FileNotFoundError(f"strategy directory not found: {root}")
    specs = [load_spec(p) for p in sorted(root.rglob("*.yaml"))]
    seen: set[str] = set()
    for spec in specs:
        if spec.id in seen:
            raise ValueError(f"duplicate strategy id: {spec.id}")
        seen.add(spec.id)
    return sorted(specs, key=lambda s: s.id)
