"""Incident triage agent with runbook retrieval, guarded auto-remediation and an audit trail.

Design choices a regulated bank cares about:
  * The reasoner is pluggable. The default is deterministic (no LLM) so the demo runs
    offline; swap in an LLM client behind the same interface (e.g. via an MCP tool).
  * Every action is classified by risk. Only pre-approved, reversible actions run
    automatically; anything else needs a named human approver (maker-checker).
  * Every decision is written to an append-only audit log with its evidence.
"""
import datetime as dt
import hashlib
import json

from .config import INCIDENTS

RUNBOOKS = [
    {"id": "RB-AI-01", "title": "LLM provider throttling / 429",
     "match": ["429", "rate limit", "throttl"],
     "steps": ["Confirm provider status page and gateway 429 ratio by model",
               "Enable exponential backoff with jitter at the gateway",
               "Fail over tier-2 traffic to secondary model endpoint",
               "Shed non-critical batch workloads via gateway quota policy"],
     "auto_action": {"name": "failover_secondary_model", "risk": "low", "reversible": True}},
    {"id": "RB-AI-02", "title": "Vector DB latency / index health",
     "match": ["similarity", "vector", "index"],
     "steps": ["Check index build jobs and replica lag", "Route reads to healthy replicas",
               "Pause in-place rebuild; reschedule to blue/green index swap"],
     "auto_action": {"name": "route_reads_to_replica", "risk": "low", "reversible": True}},
    {"id": "RB-DEV-01", "title": "CI runner pool exhaustion",
     "match": ["runner", "pending", "build queue"],
     "steps": ["Check OpenShift node pressure and pending pods",
               "Raise runner autoscaler max replicas within approved quota",
               "Prioritize release-branch builds; defer nightly jobs"],
     "auto_action": {"name": "scale_runner_pool", "risk": "medium", "reversible": True}},
    {"id": "RB-SEC-01", "title": "TLS / certificate failures",
     "match": ["tls", "certificate", "handshake"],
     "steps": ["Identify expired cert via cert inventory", "Rotate cert through PKI pipeline (change ticket)",
               "Add cert-expiry alert at 30/14/7 days"],
     "auto_action": {"name": "rotate_certificate", "risk": "high", "reversible": False}},
    {"id": "RB-AI-03", "title": "Model quality regression (groundedness)",
     "match": ["groundedness", "hallucination", "model version"],
     "steps": ["Compare eval scores old vs new model on golden RAG set",
               "Roll back model alias to previous version", "Open model-risk review; block promotion until eval passes"],
     "auto_action": {"name": "rollback_model_alias", "risk": "medium", "reversible": True}},
    {"id": "RB-AI-04", "title": "Agent runaway token consumption",
     "match": ["token", "spend", "recursion", "loop"],
     "steps": ["Identify sessions with highest token burn via prompt traces",
               "Apply per-session token budget and max tool-call depth at orchestrator",
               "Kill runaway sessions; notify owning app team; review FinOps chargeback"],
     "auto_action": {"name": "enforce_session_token_cap", "risk": "low", "reversible": True}},
]

AUTO_APPROVED_RISK = {"low"}


class RuleBasedReasoner:
    """Deterministic stand-in for an LLM. Same interface an LLM-backed reasoner would expose."""

    def rank_runbooks(self, text):
        t = text.lower()
        scored = [(sum(k in t for k in rb["match"]), rb) for rb in RUNBOOKS]
        scored = [s for s in scored if s[0] > 0]
        return [rb for _, rb in sorted(scored, key=lambda x: -x[0])]


class TriageAgent:
    def __init__(self, reasoner=None, audit_path=None):
        self.reasoner = reasoner or RuleBasedReasoner()
        self.audit_path = audit_path
        self._prev_hash = "0" * 64

    def _audit(self, event):
        event["ts"] = dt.datetime.now(dt.timezone.utc).isoformat()
        event["prev_hash"] = self._prev_hash
        self._prev_hash = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
        event["hash"] = self._prev_hash  # hash chain makes tampering evident
        if self.audit_path:
            with open(self.audit_path, "a") as f:
                f.write(json.dumps(event) + "\n")

    def triage(self, alert, incident):
        text = f'{incident["symptom"]} {alert["service"]}'
        candidates = self.reasoner.rank_runbooks(text)
        rb = candidates[0] if candidates else None
        sev = "SEV1" if alert["severity"] == "PAGE" and alert["peak_burn"] >= 50 else \
              "SEV2" if alert["severity"] == "PAGE" else "SEV3"
        action = rb["auto_action"] if rb else None
        decision = ("AUTO_EXECUTED" if action and action["risk"] in AUTO_APPROVED_RISK and action["reversible"]
                    else "PENDING_HUMAN_APPROVAL" if action else "ESCALATE")
        result = {"incident": incident["id"], "service": alert["service"], "severity": sev,
                  "detected": f'Day {alert["day"]} {alert["hour"]:02d}:00', "peak_burn_rate": alert["peak_burn"],
                  "symptom": incident["symptom"], "runbook": rb["id"] if rb else None,
                  "runbook_title": rb["title"] if rb else None, "steps": rb["steps"] if rb else [],
                  "proposed_action": action, "decision": decision}
        self._audit({"type": "triage_decision", **{k: result[k] for k in
                     ("incident", "service", "severity", "runbook", "decision")}})
        return result

    def postmortem(self, t, incident):
        return f"""# Postmortem {t['incident']}: {t['runbook_title'] or 'Unclassified'} ({t['severity']})

**Service:** {t['service']}  |  **Detected:** {t['detected']}  |  **Duration:** {incident['hours']}h  |  **Peak burn rate:** {t['peak_burn_rate']}x

## What happened
{incident['symptom']}.

## Contributing cause
{incident['cause']}.

## Response
Runbook {t['runbook']} matched. Agent decision: **{t['decision']}** for action `{(t['proposed_action'] or {}).get('name')}`.
""" + "\n".join(f"{i+1}. {s}" for i, s in enumerate(t["steps"])) + """

## Follow-ups (blameless)
- Add the failure mode to the quarterly wargame calendar
- Convert manual steps above into a tested, reversible automation
- Review SLO alert thresholds against time-to-detect for this incident
"""


def match_incident(alert):
    for inc in INCIDENTS:
        if inc["service"] == alert["service"] and inc["day"] == alert["day"]:
            return inc
    return None
