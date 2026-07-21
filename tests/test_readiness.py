from __future__ import annotations

import json
from pathlib import Path
import unittest

from src.readiness import detect_drift, evaluate_matrix, preflight

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class ReadinessTests(unittest.TestCase):
    def test_preflight_passes_only_complete_safe_mock(self) -> None:
        result = preflight(load(ROOT / "fixtures/config-match.json"))
        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.details, {
            "errors": [], "mismatches": {}, "missing_keys": [], "unknown_keys": []
        })

    def test_preflight_blocks_automatic_approval_with_exact_mismatch(self) -> None:
        result = preflight(load(ROOT / "fixtures/config-drift.json"))
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["mismatches"], {
            "approval_mode": {"expected": "human", "observed": "automatic"}
        })

    def test_preflight_rejects_boolean_or_nonpositive_agent_count(self) -> None:
        for value in (True, False, 0, -1, 1.0, float("nan"), float("inf"), "2", None):
            with self.subTest(value=value):
                config = load(ROOT / "fixtures/config-match.json")
                config["agent_count"] = value
                result = preflight(config)
                self.assertEqual(result.status, "BLOCKED")
                self.assertIn("agent_count", result.details["mismatches"])

    def test_preflight_rejects_unknown_missing_and_non_string_fields(self) -> None:
        config = load(ROOT / "fixtures/config-match.json")
        config.pop("evidence_mode")
        config["extra"] = "value"
        config[7] = "value"
        result = preflight(config)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["errors"], ["config has non-string field names"])
        self.assertEqual(result.details["missing_keys"], ["evidence_mode"])
        self.assertEqual(result.details["unknown_keys"], ["extra"])

    def test_preflight_rejects_non_object_and_blank_owner(self) -> None:
        for config in (None, [], "config", True):
            with self.subTest(config=config):
                result = preflight(config)
                self.assertEqual(result.status, "BLOCKED")
                self.assertEqual(result.details["errors"], ["config is not an object"])
        for owner in ("", "   ", " padded", True, 7):
            with self.subTest(owner=owner):
                config = load(ROOT / "fixtures/config-match.json")
                config["rollback_owner"] = owner
                result = preflight(config)
                self.assertEqual(result.status, "BLOCKED")
                self.assertIn("rollback_owner", result.details["mismatches"])

    def test_matching_valid_config_has_no_drift(self) -> None:
        baseline = load(ROOT / "fixtures/config-baseline.json")
        result = detect_drift(baseline, load(ROOT / "fixtures/config-match.json"))
        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.details["changes"], {})

    def test_changed_or_malformed_config_blocks_with_change(self) -> None:
        baseline = load(ROOT / "fixtures/config-baseline.json")
        result = detect_drift(baseline, load(ROOT / "fixtures/config-drift.json"))
        self.assertEqual(result.status, "BLOCKED")
        self.assertIn("approval_mode", result.details["changes"])
        self.assertIn("approval_mode", result.details["candidate_schema"]["mismatches"])

    def test_drift_comparison_is_type_sensitive_for_boolean_and_integer(self) -> None:
        baseline = load(ROOT / "fixtures/config-baseline.json")
        baseline["agent_count"] = 1
        candidate = dict(baseline)
        candidate["agent_count"] = True
        result = detect_drift(baseline, candidate)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["changes"]["agent_count"]["baseline"], 1)
        self.assertIs(result.details["changes"]["agent_count"]["candidate"], True)

    def test_missing_key_differs_from_explicit_null(self) -> None:
        result = detect_drift({"rollback_owner": None}, {})
        self.assertEqual(result.status, "BLOCKED")
        change = result.details["changes"]["rollback_owner"]
        self.assertTrue(change["baseline_present"])
        self.assertFalse(change["candidate_present"])

    def test_non_object_drift_inputs_block_without_exception(self) -> None:
        for baseline, candidate in ((None, {}), ({}, []), (True, True)):
            with self.subTest(baseline=baseline, candidate=candidate):
                self.assertEqual(detect_drift(baseline, candidate).status, "BLOCKED")

    def test_example_statuses_and_reasoning(self) -> None:
        for expected in ("PASS", "PARTIAL", "BLOCKED"):
            rows = load(ROOT / f"examples/{expected.lower()}.json")["rows"]
            result = evaluate_matrix(rows)
            self.assertEqual(result.status, expected)
            self.assertEqual(result.details["rows"], rows)

    def test_empty_or_non_array_matrix_blocks_with_exact_reason(self) -> None:
        self.assertEqual(evaluate_matrix([]).details["reason"], "matrix is empty")
        for rows in (None, {}, "rows", True):
            with self.subTest(rows=rows):
                result = evaluate_matrix(rows)
                self.assertEqual(result.status, "BLOCKED")
                self.assertEqual(result.details["reason"], "matrix is not an array")

    def test_matrix_with_zero_required_rows_blocks(self) -> None:
        rows = [{"claim": "Optional claim", "evidence": "Synthetic evidence", "required": False, "status": "NOT_IN_SCOPE"}]
        result = evaluate_matrix(rows)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["reason"], "matrix has no required rows")

    def test_required_not_in_scope_blocks_instead_of_partial(self) -> None:
        rows = [{"claim": "Required claim", "evidence": "Synthetic evidence", "required": True, "status": "NOT_IN_SCOPE"}]
        result = evaluate_matrix(rows)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["reason"], "required row cannot be NOT_IN_SCOPE")

    def test_blank_or_malformed_claim_and_evidence_block(self) -> None:
        valid = {"claim": "Required claim", "evidence": "Synthetic evidence", "required": True, "status": "PASS"}
        for field, value, reason in (
            ("claim", "", "claim must be a nonempty canonical string"),
            ("claim", " padded ", "claim must be a nonempty canonical string"),
            ("claim", True, "claim must be a nonempty canonical string"),
            ("evidence", "   ", "evidence must be a nonempty canonical string"),
            ("evidence", 7, "evidence must be a nonempty canonical string"),
        ):
            with self.subTest(field=field, value=value):
                row = dict(valid)
                row[field] = value
                result = evaluate_matrix([row])
                self.assertEqual(result.status, "BLOCKED")
                self.assertEqual(result.details["reason"], reason)

    def test_boolean_required_and_unknown_status_block(self) -> None:
        row = {"claim": "Required claim", "evidence": "Synthetic evidence", "required": 1, "status": "PASS"}
        self.assertEqual(evaluate_matrix([row]).details["reason"], "required must be a boolean")
        row["required"] = True
        row["status"] = "READY"
        self.assertEqual(evaluate_matrix([row]).details["reason"], "status is invalid")

    def test_unknown_fields_and_non_object_rows_block(self) -> None:
        valid = {"claim": "Required claim", "evidence": "Synthetic evidence", "required": True, "status": "PASS"}
        self.assertEqual(evaluate_matrix([{**valid, "extra": "x"}]).details["reason"], "row schema mismatch")
        self.assertEqual(evaluate_matrix(["row"]).details["reason"], "row schema mismatch")

    def test_duplicate_claims_block_case_insensitively(self) -> None:
        rows = [
            {"claim": "Required claim", "evidence": "Evidence one", "required": True, "status": "PASS"},
            {"claim": "required claim", "evidence": "Evidence two", "required": True, "status": "PASS"},
        ]
        result = evaluate_matrix(rows)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.details["reason"], "duplicate claim")


if __name__ == "__main__":
    unittest.main()
