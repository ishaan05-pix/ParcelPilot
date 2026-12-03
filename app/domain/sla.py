from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from app.core.config import settings
from app.domain.agreement_rules import AgreementOverrides


DEFAULT_TARGETS = {
    "Enterprise": {"P1": (30, "minutes"), "P2": (2, "hours"), "P3": (1, "business_days")},
    "Growth": {"P1": (2, "business_hours"), "P2": (4, "business_hours"), "P3": (2, "business_days")},
    "Standard": {"P1": (4, "business_hours"), "P2": (1, "business_day"), "P3": (2, "business_days")},
}


@dataclass(frozen=True)
class SLAResult:
    severity: str
    target_value: int
    target_unit: str
    elapsed_minutes: float
    breached: bool
    risk: bool
    reason: str
    business_time: bool = False


@dataclass(frozen=True)
class BusinessCalendar:
    """Support business hours. The source pack does not define them, so they are configurable.

    Defaults: Monday–Friday, 09:00–18:00 local (dataset) time. One business day is one full
    business window of business time.
    """

    start: time = time(9, 0)
    end: time = time(18, 0)
    weekdays: frozenset[int] = frozenset({0, 1, 2, 3, 4})

    @property
    def day_minutes(self) -> float:
        return (datetime.combine(datetime.min, self.end) - datetime.combine(datetime.min, self.start)).total_seconds() / 60

    def business_minutes_between(self, start: datetime, end: datetime) -> float:
        if end <= start:
            return 0.0
        total = 0.0
        day = start.date()
        while day <= end.date():
            if day.weekday() in self.weekdays:
                window_start = datetime.combine(day, self.start)
                window_end = datetime.combine(day, self.end)
                lo = max(start, window_start)
                hi = min(end, window_end)
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60
            day += timedelta(days=1)
        return total


def default_calendar() -> BusinessCalendar:
    return BusinessCalendar(start=settings.business_hours_start, end=settings.business_hours_end, weekdays=settings.business_weekdays)


def target_for(plan: str, severity: str, agreement: AgreementOverrides | None = None) -> tuple[int, str, bool]:
    if agreement and severity in agreement.sla_targets:
        return agreement.sla_targets[severity] + (True,)
    value, unit = DEFAULT_TARGETS.get(plan, DEFAULT_TARGETS["Standard"])[severity]
    return value, unit, False


def is_business_unit(unit: str) -> bool:
    return unit.startswith("business")


def target_minutes(value: int, unit: str, calendar: BusinessCalendar) -> float:
    if "day" in unit:
        return value * calendar.day_minutes
    if "hour" in unit:
        return value * 60
    return float(value)


def calculate_sla(
    plan: str,
    severity: str,
    created_at: datetime,
    reference_time: datetime,
    agreement: AgreementOverrides | None = None,
    calendar: BusinessCalendar | None = None,
) -> SLAResult:
    calendar = calendar or default_calendar()
    value, unit, override = target_for(plan, severity, agreement)
    business = is_business_unit(unit)
    if business:
        # Business-hour/day targets only accrue during support business hours.
        elapsed = calendar.business_minutes_between(created_at, reference_time)
    else:
        # Plain minutes/hours targets (e.g. Enterprise P1 "30 minutes, 24x7") run on wall-clock time.
        elapsed = max(0.0, (reference_time - created_at).total_seconds() / 60)
    limit = target_minutes(value, unit, calendar)
    breached = elapsed > limit
    risk = elapsed >= limit * 0.8
    reason = "Active customer agreement target applied." if override else "Current support policy plan target applied."
    if business:
        reason += " Business-hour targets count only support business hours."
    return SLAResult(severity, value, unit, elapsed, breached, risk, reason, business)
