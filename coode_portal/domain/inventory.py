"""Business rules for evaluation of the C35 demonstration component."""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

CONTROL = "C35"
ADVISORY_ID = "COODE-DEMO-001"
COMPONENT = "checkout-demo"
PATCHED_VERSION = (2, 0, 0)
MAX_EVIDENCE_AGE = timedelta(days=1)
DEMO_VERSIONS = {"affected": "1.0.0", "patched": "2.0.0", "unknown": ""}


class Status(StrEnum):
    APPLIES = "applies"
    DISCARDED = "discarded"
    UNKNOWN = "unknown"


class Outcome(StrEnum):
    STALE = "stale"
    UNKNOWN_VERSION = "unknown_version"
    AFFECTED = "affected"
    PATCHED = "patched"

    @property
    def status(self):
        return {
            Outcome.STALE: Status.UNKNOWN, Outcome.UNKNOWN_VERSION: Status.UNKNOWN,
            Outcome.AFFECTED: Status.APPLIES, Outcome.PATCHED: Status.DISCARDED,
        }[self]


class Transition(StrEnum):
    UNCHANGED = "unchanged"
    OPEN = "open"
    CLOSE = "close"
    KEEP_OPEN = "keep_open"


@dataclass(frozen=True)
class Snapshot:
    event_id: UUID
    observed_at: datetime
    version: str


class InvalidReading(ValueError):
    pass


class InventoryConflict(Exception):
    pass


def parse_snapshot(data: dict, now: datetime) -> Snapshot:
    if not isinstance(data, dict):
        raise InvalidReading("The observation must be a JSON object.")
    try:
        event_id = UUID(data["event_id"])
        observed_at = datetime.fromisoformat(data["observed_at"])
        version = data.get("version", "")
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise InvalidReading("Provide a UUID event_id and an observed_at timestamp with a time zone.") from error
    if observed_at.utcoffset() is None or observed_at > now:
        raise InvalidReading("The observation timestamp must be valid, include a time zone, and not be in the future.")
    if data.get("component") != COMPONENT or not isinstance(version, str) or len(version) > 32:
        raise InvalidReading("The source accepts checkout-demo and a version string of up to 32 characters.")
    return Snapshot(event_id, observed_at, version.strip())


def assess(version: str, observed_at: datetime, now: datetime) -> Outcome:
    if now - observed_at > MAX_EVIDENCE_AGE:
        return Outcome.STALE
    if not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", version):
        return Outcome.UNKNOWN_VERSION
    if tuple(map(int, version.split("."))) < PATCHED_VERSION:
        return Outcome.AFFECTED
    return Outcome.PATCHED


def case_transition(status: Status, has_open_alert: bool) -> Transition:
    if status is Status.APPLIES and not has_open_alert:
        return Transition.OPEN
    if status is Status.DISCARDED and has_open_alert:
        return Transition.CLOSE
    if status is Status.UNKNOWN and has_open_alert:
        return Transition.KEEP_OPEN
    return Transition.UNCHANGED
