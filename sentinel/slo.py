"""SLOs, error budgets and multi-window burn-rate alerting (Google SRE workbook pattern)."""
from collections import defaultdict

from .config import DAYS, SERVICES

# Burn rate = how fast the error budget is being spent relative to plan.
# 14.4x over 1h spends 2% of a 30-day budget in one hour -> page.
# 6x over 6h spends 5% in six hours -> page.  3x over 24h -> ticket.
PAGE_RULES = [(1, 14.4), (6, 6.0)]
TICKET_RULE = (24, 3.0)


def _series(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["service"]].append(r)
    for v in by.values():
        v.sort(key=lambda r: (r["day"], r["hour"]))
    return by


def _burn(window, budget):
    req = sum(r["requests"] for r in window)
    err = sum(r["errors"] for r in window)
    return (err / req) / budget if req else 0.0


def evaluate(rows):
    series = _series(rows)
    results, alerts = [], []
    for s in SERVICES:
        pts = series[s["name"]]
        budget = 1 - s["slo_availability"]
        req = sum(r["requests"] for r in pts)
        err = sum(r["errors"] for r in pts)
        avail = 1 - err / req
        consumed = (err / req) / budget
        lat_ok = sum(1 for r in pts if r["p95_ms"] <= s["slo_p95_ms"]) / len(pts)

        open_alert = None
        for i in range(len(pts)):
            fired = None
            for hours, thr in PAGE_RULES:
                w = pts[max(0, i - hours + 1): i + 1]
                if _burn(w, budget) >= thr:
                    fired = ("PAGE", hours, thr, _burn(w, budget))
                    break
            if not fired:
                hours, thr = TICKET_RULE
                w = pts[max(0, i - hours + 1): i + 1]
                if i >= hours - 1 and _burn(w, budget) >= thr:
                    fired = ("TICKET", hours, thr, _burn(w, budget))
            if fired and not open_alert:
                open_alert = {"service": s["name"], "kind": "availability", "severity": fired[0], "day": pts[i]["day"],
                              "hour": pts[i]["hour"], "window_h": fired[1], "threshold": fired[2],
                              "peak_burn": round(fired[3], 1), "error_rate": pts[i]["errors"] / pts[i]["requests"],
                              "p95_ms": pts[i]["p95_ms"], "slo_p95_ms": s["slo_p95_ms"]}
                alerts.append(open_alert)
            elif fired and open_alert:
                open_alert["peak_burn"] = max(open_alert["peak_burn"], round(fired[3], 1))
                if fired[0] == "PAGE":
                    open_alert["severity"] = "PAGE"
            elif not fired:
                open_alert = None

        # Latency SLO: page when p95 exceeds target for 2 consecutive hours.
        streak = 0
        for r in pts:
            streak = streak + 1 if r["p95_ms"] > s["slo_p95_ms"] else 0
            if streak == 2:
                alerts.append({"service": s["name"], "kind": "latency", "severity": "PAGE", "day": r["day"],
                               "hour": r["hour"], "window_h": 2, "threshold": s["slo_p95_ms"],
                               "peak_burn": round(r["p95_ms"] / s["slo_p95_ms"], 1),
                               "p95_ms": r["p95_ms"], "slo_p95_ms": s["slo_p95_ms"]})

        daily = []
        for d in range(DAYS):
            dp = [r for r in pts if r["day"] == d]
            dr, de = sum(r["requests"] for r in dp), sum(r["errors"] for r in dp)
            daily.append(round(1 - de / dr, 6))
        results.append({"service": s["name"], "domain": s["domain"], "tier": s["tier"], "owner": s["owner"],
                        "slo_availability": s["slo_availability"], "availability": round(avail, 6),
                        "error_budget_consumed": round(consumed, 3),
                        "error_budget_remaining": round(1 - consumed, 3),
                        "latency_slo_attainment": round(lat_ok, 4),
                        "status": "BREACHED" if consumed > 1 else "AT RISK" if consumed > 0.75 else "HEALTHY",
                        "daily_availability": daily})
    return results, alerts
