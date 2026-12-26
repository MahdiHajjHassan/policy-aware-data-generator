import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scopefixtures import Policy, PolicyError, load_json
from scopefixtures.__main__ import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CONFIG = EXAMPLES / "tickets.json"
SNAPSHOT = EXAMPLES / "columns.json"


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.raw = load_json(CONFIG)
        self.policy = Policy(self.raw)

    def test_all_scopes_match_reviewed_columns(self):
        expected = load_json(SNAPSHOT)
        self.assertEqual(self.policy.snapshot(), expected)
        for scope, columns in expected.items():
            for row in self.policy.rows(*scope.split("/")):
                self.assertEqual(list(row), columns)

    def test_no_email_in_south(self):
        self.assertIn("customer_email", self.policy.columns("agent", "north"))
        self.assertNotIn("customer_email", self.policy.columns("agent", "south"))

    def test_denied_before_iteration(self):
        for role, region in [
            ("vendor", "south"),
            ("nobody", "north"),
            ("agent", "east"),
        ]:
            with self.assertRaisesRegex(PolicyError, "scope denied"):
                self.policy.rows(role, region)

    def test_explicit_denials_override_both_grants(self):
        self.raw["roles"]["agent"]["deny"] = ["priority"]
        self.raw["regions"]["north"]["deny"] = ["resolved"]
        self.assertEqual(
            Policy(self.raw).columns("agent", "north"),
            ("ticket_id", "region", "customer_email"),
        )

    def test_unlisted_new_field_is_hidden(self):
        self.raw["fields"]["notes"] = {"type": "id"}
        self.assertEqual(Policy(self.raw).snapshot(), self.policy.snapshot())

    def test_empty_intersection_rejected(self):
        self.raw["regions"]["south"]["allow"] = []
        with self.assertRaises(PolicyError):
            Policy(self.raw)

    def test_unknown_and_duplicate_references(self):
        for names in [["ticket_id", "ticket_id"], ["missing"], "ticket_id", [None]]:
            self.raw["roles"]["agent"]["allow"] = names
            with self.assertRaises(PolicyError):
                Policy(self.raw)

    def test_invalid_unused_field_blocks_policy(self):
        for spec in [
            {"type": "choice", "values": []},
            {"type": "other"},
            {"type": "integer", "min": True, "max": 2},
            {"type": "integer", "min": 9, "max": 2},
            {"type": "id", "min": 2},
        ]:
            self.raw["fields"]["extra"] = spec
            with self.assertRaises(PolicyError):
                Policy(self.raw)

    def test_misspelled_deny_is_error(self):
        self.raw["roles"]["agent"]["denny"] = ["ticket_id"]
        with self.assertRaises(PolicyError):
            Policy(self.raw)

    def test_version_strict(self):
        for v in [True, 2, "1"]:
            self.raw["version"] = v
            with self.assertRaises(PolicyError):
                Policy(self.raw)

    def test_reproducible_across_reordering(self):
        def sample(policy, seed):
            return list(policy.rows("agent", "north", 8, seed))

        self.raw["fields"] = dict(reversed(self.raw["fields"].items()))
        self.assertEqual(sample(self.policy, 7), sample(Policy(self.raw), 7))
        self.assertNotEqual(sample(self.policy, 7), sample(self.policy, 8))

    def test_types_ranges_and_unique_ids(self):
        rows = list(self.policy.rows("billing", "north", 100))
        self.assertEqual(len({row["ticket_id"] for row in rows}), 100)
        for row in rows:
            self.assertIsInstance(row["resolved"], bool)
            self.assertEqual(row["region"], "north")
            self.assertTrue(row["customer_email"].endswith("@example.invalid"))
            self.assertTrue(0 <= row["refund_cents"] <= 5000)

    def test_bounds(self):
        for count in (0, -1, True, 100001):
            with self.assertRaises(PolicyError):
                self.policy.rows("agent", "north", count)


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(map(str, args)))
    return code, out.getvalue(), err.getvalue()


class CommandTests(unittest.TestCase):
    def test_example_reproduces_reviewed_columns(self):
        code, out, err = run_cli("example")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(Policy(json.loads(out)).snapshot(), load_json(SNAPSHOT))

    def test_check_success(self):
        self.assertEqual(run_cli("check", CONFIG, SNAPSHOT), (0, "", ""))

    def test_check_reports_added_column(self):
        with tempfile.TemporaryDirectory() as folder:
            changed = Path(folder) / "changed.json"
            raw = load_json(CONFIG)
            raw["regions"]["south"]["allow"].append("customer_email")
            changed.write_text(json.dumps(raw))
            code, out, err = run_cli("check", changed, SNAPSHOT)
            self.assertEqual((code, out), (1, ""))
            self.assertIn('+    "customer_email"', err)

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text('{"version":1,"version":1}')
            code, out, err = run_cli("snapshot", path)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("duplicate JSON key", err)

    def test_output_formats(self):
        args = (
            "generate",
            CONFIG,
            "--role",
            "agent",
            "--region",
            "south",
            "--count",
            3,
        )
        rows = json.loads(run_cli(*args)[1])
        self.assertEqual(len(rows), 3)
        self.assertEqual(
            rows,
            [
                json.loads(line)
                for line in run_cli(*args, "--format", "jsonl")[1].splitlines()
            ],
        )
        csv_rows = list(
            csv.DictReader(io.StringIO(run_cli(*args, "--format", "csv")[1]))
        )
        self.assertEqual(
            csv_rows, [{k: str(v) for k, v in row.items()} for row in rows]
        )

    def test_denied_csv_has_no_header(self):
        code, out, err = run_cli(
            "generate",
            CONFIG,
            "--role",
            "vendor",
            "--region",
            "south",
            "--format",
            "csv",
        )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("scope denied", err)
