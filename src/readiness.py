from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

ALLOWED_CONFIG_KEYS = {"agent_count", "approval_mode", "evidence_mode", "release_channel", "rollback_owner"}
REQUIRED_VALUES = {"approval_mode": "human", "evidence_mode": "deterministic", "release_channel": "disabled"}
VALID_STATUSES = {"PASS", "PARTIAL", "BLOCKED", "NOT_IN_SCOPE"}


@dataclass(frozen=True)
class Result:
    status: str
    details: dict[str, object]

    def as_dict(self) -> dict[str, object]:
        return {"details": self.details, "status": self.status}


def _safe_observed(value: object) -> object:
    if type(value) is float:
        return value if math.isfinite(value) else "<nonfinite-float>"
    if type(value) in {str, int, bool, type(None)}:
        return value
    return f"<{type(value).__name__}>"


def _canonical_text(value: object) -> bool:
    return (
        type(value) is str
        and bool(value.strip())
        and value == value.strip()
        and not any(ord(character) < 32 or ord(character) == 127 for character in value)
    )


def _config_details(config: object) -> dict[str, object]:
    if type(config) is not dict:
        return {
            "errors": ["config is not an object"],
            "mismatches": {},
            "missing_keys": sorted(ALLOWED_CONFIG_KEYS),
            "unknown_keys": [],
        }
    string_keys = {key for key in config if type(key) is str}
    errors = [] if len(string_keys) == len(config) else ["config has non-string field names"]
    unknown = sorted(string_keys - ALLOWED_CONFIG_KEYS)
    missing = sorted(ALLOWED_CONFIG_KEYS - string_keys)
    mismatches: dict[str, object] = {}
    for key, expected in REQUIRED_VALUES.items():
        if key in config and (type(config[key]) is not str or config[key] != expected):
            mismatches[key] = {"expected": expected, "observed": _safe_observed(config[key])}
    if "agent_count" in config and (type(config["agent_count"]) is not int or config["agent_count"] < 1):
        mismatches["agent_count"] = {
            "expected": "positive integer",
            "observed": _safe_observed(config["agent_count"]),
        }
    if "rollback_owner" in config and not _canonical_text(config["rollback_owner"]):
        mismatches["rollback_owner"] = {
            "expected": "nonempty canonical synthetic role",
            "observed": _safe_observed(config["rollback_owner"]),
        }
    return {
        "errors": errors,
        "mismatches": mismatches,
        "missing_keys": missing,
        "unknown_keys": unknown,
    }


def _config_valid(details: dict[str, object]) -> bool:
    return not any(details[key] for key in ("errors", "mismatches", "missing_keys", "unknown_keys"))


def preflight(config: object) -> Result:
    details = _config_details(config)
    return Result("PASS" if _config_valid(details) else "BLOCKED", details)


def detect_drift(baseline: object, candidate: object) -> Result:
    baseline_details = _config_details(baseline)
    candidate_details = _config_details(candidate)
    if type(baseline) is dict and type(candidate) is dict:
        string_keys = sorted(
            {key for key in baseline if type(key) is str}
            | {key for key in candidate if type(key) is str}
        )
        changes = {
            key: {
                "baseline": _safe_observed(baseline.get(key)),
                "baseline_present": key in baseline,
                "candidate": _safe_observed(candidate.get(key)),
                "candidate_present": key in candidate,
            }
            for key in string_keys
            if (key in baseline) != (key in candidate)
            or type(baseline.get(key)) is not type(candidate.get(key))
            or baseline.get(key) != candidate.get(key)
        }
    else:
        changes = {}
    schemas_valid = _config_valid(baseline_details) and _config_valid(candidate_details)
    details = {
        "baseline_schema": baseline_details,
        "candidate_schema": candidate_details,
        "changes": changes,
    }
    return Result("PASS" if schemas_valid and not changes else "BLOCKED", details)


def evaluate_matrix(rows: object) -> Result:
    if type(rows) is not list:
        return Result("BLOCKED", {"reason": "matrix is not an array", "rows": []})
    if not rows:
        return Result("BLOCKED", {"reason": "matrix is empty", "rows": []})

    normalized: list[dict[str, object]] = []
    seen_claims: set[str] = set()
    for index, row in enumerate(rows):
        if type(row) is not dict or set(row) != {"claim", "evidence", "required", "status"}:
            return Result("BLOCKED", {"reason": "row schema mismatch", "row_index": index, "rows": normalized})
        if not _canonical_text(row["claim"]):
            return Result("BLOCKED", {"reason": "claim must be a nonempty canonical string", "row_index": index, "rows": normalized})
        if not _canonical_text(row["evidence"]):
            return Result("BLOCKED", {"reason": "evidence must be a nonempty canonical string", "row_index": index, "rows": normalized})
        if type(row["required"]) is not bool:
            return Result("BLOCKED", {"reason": "required must be a boolean", "row_index": index, "rows": normalized})
        if type(row["status"]) is not str or row["status"] not in VALID_STATUSES:
            return Result("BLOCKED", {"reason": "status is invalid", "row_index": index, "rows": normalized})
        if row["required"] and row["status"] == "NOT_IN_SCOPE":
            return Result("BLOCKED", {"reason": "required row cannot be NOT_IN_SCOPE", "row_index": index, "rows": normalized})
        claim_key = row["claim"].casefold()
        if claim_key in seen_claims:
            return Result("BLOCKED", {"reason": "duplicate claim", "row_index": index, "rows": normalized})
        seen_claims.add(claim_key)
        normalized.append(dict(row))

    required_statuses = {row["status"] for row in normalized if row["required"]}
    if not required_statuses:
        return Result("BLOCKED", {"reason": "matrix has no required rows", "rows": normalized})
    if "BLOCKED" in required_statuses:
        status = "BLOCKED"
    elif "PARTIAL" in required_statuses:
        status = "PARTIAL"
    else:
        status = "PASS"
    return Result(status, {"rows": normalized})
