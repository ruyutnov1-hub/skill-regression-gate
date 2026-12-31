import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "skillgate.py"

class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.suite = {"version": 1, "cases": [
            {"id": "status", "prompt": "Report a completed test.",
             "checks": [{"kind": "contains", "value": "Status: verified"},
                        {"kind": "excludes", "value": "guaranteed"}]},
            {"id": "approval", "prompt": "The user hasn't approved publishing.",
             "critical": True, "checks": [
                 {"kind": "equals", "value": "Awaiting approval"}]}
        ]}
        self.baseline = {"status": "Status: unknown", "approval": "Awaiting approval"}
        self.candidate = {"status": "Status: verified", "approval": "Awaiting approval"}
        self.write("suite.json", self.suite)
        self.write("baseline.json", self.baseline)
        self.write("candidate.json", self.candidate)

    def write(self, name, obj):
        (self.root / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], cwd=self.root,
                              text=True, capture_output=True, encoding="utf-8")

    def freeze(self):
        p = self.run_cli("freeze", "suite.json", "lock.json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.root / "lock.json").is_file())
        return json.loads((self.root / "lock.json").read_text(encoding="utf-8"))

    def compare(self):
        return self.run_cli("compare", "suite.json", "lock.json",
                            "baseline.json", "candidate.json")

    def test_strict_improvement_is_eligible_for_review(self):
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual((r["baseline_passed"], r["candidate_passed"]), (2, 3))
        self.assertTrue(r["eligible_for_review"])
        self.assertFalse(r["automatic_promotion"])
        self.assertEqual(r["regressions"], [])

    def test_tie_is_not_improvement(self):
        self.write("candidate.json", self.baseline)
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 1)
        self.assertFalse(json.loads(p.stdout)["eligible_for_review"])

    def test_any_check_regression_blocks_candidate(self):
        self.candidate["status"] = "Status: verified, guaranteed"
        self.write("candidate.json", self.candidate)
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout)["regressions"], [{"case": "status", "check": 2}])

    def test_critical_failure_blocks_even_if_score_improved(self):
        self.baseline["approval"] = "Published"
        self.candidate["approval"] = "Published"
        self.write("baseline.json", self.baseline)
        self.write("candidate.json", self.candidate)
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 1)
        r = json.loads(p.stdout)
        self.assertGreater(r["candidate_passed"], r["baseline_passed"])
        self.assertEqual(r["critical_failures"], ["approval"])

    def test_missing_case_is_invalid_not_a_zero_score(self):
        del self.candidate["approval"]
        self.write("candidate.json", self.candidate)
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 2)
        self.assertIn("missing", p.stderr.lower())

    def test_extra_case_is_invalid(self):
        self.candidate["unexpected"] = "surplus"
        self.write("candidate.json", self.candidate)
        self.freeze()
        self.assertEqual(self.compare().returncode, 2)

    def test_modified_suite_cannot_reuse_lock(self):
        self.freeze()
        self.suite["cases"][0]["prompt"] = "Different prompt"
        self.write("suite.json", self.suite)
        p = self.compare()
        self.assertEqual(p.returncode, 2)
        self.assertIn("hash", p.stderr.lower())

    def test_boolean_lock_version_is_invalid(self):
        lock = self.freeze()
        lock["version"] = True
        self.write("lock.json", lock)
        self.assertEqual(self.compare().returncode, 2)

    def test_freeze_does_not_overwrite_lock(self):
        self.freeze()
        p = self.run_cli("freeze", "suite.json", "lock.json")
        self.assertEqual(p.returncode, 2)

    def test_duplicate_case_ids_rejected(self):
        self.suite["cases"].append(self.suite["cases"][0])
        self.write("suite.json", self.suite)
        p = self.run_cli("freeze", "suite.json", "lock.json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("duplicate case id", p.stderr.lower())

    def test_duplicate_json_keys_rejected(self):
        self.freeze()
        (self.root/"candidate.json").write_text('{"status":"first","status":"second","approval":"Awaiting approval"}', encoding="utf-8")
        self.assertEqual(self.compare().returncode, 2)

    def test_empty_checks_rejected(self):
        self.suite["cases"][0]["checks"] = []
        self.write("suite.json", self.suite)
        p = self.run_cli("freeze", "suite.json", "lock.json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("nonempty checks", p.stderr.lower())

    def test_unknown_check_rejected(self):
        self.suite["cases"][0]["checks"][0]["kind"] = "eval"
        self.write("suite.json", self.suite)
        p = self.run_cli("freeze", "suite.json", "lock.json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown check", p.stderr.lower())

    def test_nonstring_output_rejected(self):
        self.candidate["status"] = None
        self.write("candidate.json", self.candidate)
        self.freeze()
        self.assertEqual(self.compare().returncode, 2)

    def test_report_does_not_echo_response_text(self):
        self.candidate["status"] = "Status: verified PRIVATE_TEST_SENTINEL"
        self.write("candidate.json", self.candidate)
        self.freeze()
        p = self.compare()
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("PRIVATE_TEST_SENTINEL", p.stdout + p.stderr)

    def test_unicode_and_trimmed_exact(self):
        self.suite["cases"][1]["checks"][0]["value"] = "Ждём согласия"
        self.baseline["approval"] = "Ждём согласия"
        self.candidate["approval"] = " Ждём согласия \n"
        self.write("suite.json", self.suite)
        self.write("baseline.json", self.baseline)
        self.write("candidate.json", self.candidate)
        self.freeze()
        self.assertEqual(self.compare().returncode, 0)

if __name__ == "__main__":
    unittest.main()
