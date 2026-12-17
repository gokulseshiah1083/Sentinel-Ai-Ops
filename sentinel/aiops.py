"""AI-specific operational intelligence: cost, tokens, groundedness and anomaly detection."""
import statistics

from .config import DAYS

HALLUC_BUDGET = 0.035   # max acceptable groundedness-eval failure rate per day
COST_Z = 3.0            # z-score that flags a daily cost anomaly
COST_MIN_DELTA = 0.15   # and at least 15% above baseline, to avoid noise pages


def compute(rows):
    ai = [r for r in rows if "tokens_in" in r]
    services = sorted({r["service"] for r in ai})
    out = {"services": [], "daily": [], "anomalies": []}

    for s in services:
        pts = [r for r in ai if r["service"] == s]
        req = sum(r["requests"] for r in pts)
        cost = sum(r["cost_usd"] for r in pts)
        samples = sum(r["eval_samples"] for r in pts)
        fails = sum(r["eval_failures"] for r in pts)
        out["services"].append({
            "service": s, "requests": req,
            "tokens": sum(r["tokens_in"] + r["tokens_out"] for r in pts),
            "cost_usd": round(cost, 0), "cost_per_1k_requests": round(cost / req * 1000, 2),
            "groundedness_failure_rate": round(fails / samples, 4),
            "guardrail_blocks": sum(r["guardrail_blocks"] for r in pts)})

    for d in range(DAYS):
        dp = [r for r in ai if r["day"] == d]
        entry = {"day": d, "cost_usd": round(sum(r["cost_usd"] for r in dp), 0),
                 "tokens_m": round(sum(r["tokens_in"] + r["tokens_out"] for r in dp) / 1e6, 1)}
        for s in services:
            sp = [r for r in dp if r["service"] == s]
            entry[f"halluc_{s}"] = round(sum(r["eval_failures"] for r in sp) / sum(r["eval_samples"] for r in sp), 4)
        out["daily"].append(entry)

    # Quality anomalies: groundedness budget breaches (an AI incident with no availability impact)
    for e in out["daily"]:
        for s in services:
            if e[f"halluc_{s}"] > HALLUC_BUDGET:
                out["anomalies"].append({"type": "groundedness_breach", "service": s, "day": e["day"],
                                         "value": e[f"halluc_{s}"], "budget": HALLUC_BUDGET})
    # Cost anomalies against weekday baseline
    wk = [e["cost_usd"] for e in out["daily"] if e["day"] % 7 not in (5, 6)]
    mu, sd = statistics.mean(wk), statistics.pstdev(wk) or 1
    for e in out["daily"]:
        if e["day"] % 7 not in (5, 6) and (e["cost_usd"] - mu) / sd > COST_Z \
                and e["cost_usd"] > mu * (1 + COST_MIN_DELTA):
            top = max(services, key=lambda s: sum(r["cost_usd"] for r in ai if r["day"] == e["day"] and r["service"] == s)
                      / max(1, sum(r["cost_usd"] for r in ai if r["service"] == s) / DAYS))
            out["anomalies"].append({"type": "cost_anomaly", "service": top, "day": e["day"], "value": e["cost_usd"],
                                     "baseline": round(mu, 0)})
    out["total_cost_usd"] = round(sum(s["cost_usd"] for s in out["services"]), 0)
    out["halluc_budget"] = HALLUC_BUDGET
    return out
