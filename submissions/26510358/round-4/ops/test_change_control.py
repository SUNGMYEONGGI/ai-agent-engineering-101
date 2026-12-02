"""A changed owner check establishes a new baseline on the next measured pass."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import change_control as control


def row(sid, kind, status, tool="a2a_handler"):
    return {"id": sid, "kind": kind, "status": status, "tool": tool}


class CriteriaVersionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "ops").mkdir()
        patched = patch.object(control, "R", self.root)
        patched.start()
        self.addCleanup(patched.stop)
        self.now = time.time()

    def snapshot(self, results):
        (self.root / "ops/scenario_check.json").write_text(json.dumps({"results": results}))
        return control.snapshot("a2a_handler", {"logic.py": "# fixture"}, self.now)

    def test_existing_snapshot_only_compares_unchanged_criteria(self):
        d = self.root / "ops/tool_snapshots/a2a_handler/legacy"
        d.mkdir(parents=True)
        (d / "scenarios_before.json").write_text(json.dumps({"B-8:conversation": "pass", "A-12:audit": "pass"}))
        results = [row("B-8", "conversation", "fail"), row("A-12", "audit", "fail")]
        control.stamp_criteria(results)
        self.assertEqual(control.regressions(results, self.now)[0]["broke"], ["A-12:audit"])

    def test_snapshot_of_stale_measurement_does_not_acquire_new_version(self):
        d = self.snapshot([row("B-8", "audit", "pass")])
        self.assertEqual(json.loads((d / "scenarios_before.json").read_text()), {"B-8:audit": "pass"})
        now_failed = [row("B-8", "audit", "fail")]
        control.stamp_criteria(now_failed)
        self.assertEqual(control.regressions(now_failed, self.now), [])

    def test_pass_to_fail_on_same_revision_still_blocks(self):
        passed = [row("B-8", "conversation", "pass")]
        control.stamp_criteria(passed)
        self.snapshot(passed)
        self.assertEqual(control.regressions([{**passed[0], "status": "skip"}], self.now), [])
        self.assertEqual(control.regressions([{**passed[0], "status": "fail", "tool": "harness"}], self.now), [])
        reg = control.regressions([{**passed[0], "status": "fail"}], self.now)
        self.assertEqual(reg[0]["broke"], ["B-8:conversation@2"])


if __name__ == "__main__":
    unittest.main()
