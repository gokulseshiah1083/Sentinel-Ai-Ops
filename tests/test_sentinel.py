import json
import os
import tempfile
import unittest

from sentinel import __main__ as app
from sentinel.config import INCIDENTS
from sentinel.triage import TriageAgent


class SentinelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp()
        cls.report = app.main(cls.out)

    def test_every_injected_incident_is_detected(self):
        self.assertEqual(self.report["detection"]["missed"], [])

    def test_high_risk_actions_never_auto_execute(self):
        for t in self.report["triage"]:
            if t["proposed_action"]["risk"] != "low" or not t["proposed_action"]["reversible"]:
                self.assertEqual(t["decision"], "PENDING_HUMAN_APPROVAL")

    def test_audit_log_hash_chain_is_intact(self):
        prev = "0" * 64
        with open(os.path.join(self.out, "audit_log.jsonl")) as f:
            for line in f:
                e = json.loads(line)
                self.assertEqual(e["prev_hash"], prev)
                prev = e["hash"]

    def test_no_runbook_means_escalation(self):
        alert = {"service": "x", "severity": "PAGE", "peak_burn": 20, "day": 0, "hour": 0}
        inc = dict(INCIDENTS[0], symptom="unknown blinking light")
        self.assertEqual(TriageAgent().triage(alert, inc)["decision"], "ESCALATE")


if __name__ == "__main__":
    unittest.main()
