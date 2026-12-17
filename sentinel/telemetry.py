"""Synthetic hourly telemetry for AI and DevOps platform services.

Stands in for what you would pull from Prometheus / Splunk / OpenTelemetry and
an LLM gateway's usage logs. Deterministic so the demo is reproducible.
"""
import math
import random

from .config import APP_TEAMS, DAYS, INCIDENTS, SEED, SERVICES


def _active_incident(svc, day, hour):
    for inc in INCIDENTS:
        if inc["service"] != svc or inc["day"] != day:
            continue
        if inc["hour"] <= hour < inc["hour"] + inc["hours"]:
            return inc
    return None


def generate_metrics(seed=SEED):
    rng = random.Random(seed)
    rows = []
    for day in range(DAYS):
        weekend = day % 7 in (5, 6)
        for hour in range(24):
            diurnal = 0.45 + 0.55 * max(0.0, math.sin(math.pi * (hour - 6) / 14)) if 6 <= hour <= 20 else 0.3
            for s in SERVICES:
                load = s["base_rph"] * diurnal * (0.45 if weekend else 1.0) * rng.uniform(0.9, 1.1)
                req = max(1, int(load))
                inc = _active_incident(s["name"], day, hour)
                err_rate = s["base_err"] * rng.uniform(0.6, 1.4) * (inc["err_x"] if inc else 1)
                p95 = s["p95_ms"] * rng.uniform(0.85, 1.15) * (inc["lat_x"] if inc else 1)
                row = {"day": day, "hour": hour, "service": s["name"], "domain": s["domain"],
                       "requests": req, "errors": int(req * min(err_rate, 0.9) + rng.random()), "p95_ms": round(p95, 1)}
                if "tokens_in" in s:
                    tx = inc.get("tokens_x", 1) if inc else 1
                    tin = int(req * s["tokens_in"] * rng.uniform(0.9, 1.1) * tx)
                    tout = int(req * s["tokens_out"] * rng.uniform(0.9, 1.1) * tx)
                    samples = max(1, req // 100)  # 1% of traffic goes to online groundedness eval
                    h = s["halluc_rate"] * rng.uniform(0.8, 1.2) * (inc["halluc_x"] if inc else 1)
                    row.update(tokens_in=tin, tokens_out=tout,
                               cost_usd=round(tin / 1000 * s["usd_per_1k_in"] + tout / 1000 * s["usd_per_1k_out"], 2),
                               eval_samples=samples, eval_failures=int(samples * h),
                               guardrail_blocks=int(req * 0.0008 * rng.uniform(0.5, 1.5)))
                rows.append(row)
    return rows


def generate_deployments(seed=SEED):
    """One record per production deployment, for DORA metrics."""
    rng = random.Random(seed + 1)
    deps = []
    n = 0
    for day in range(DAYS):
        if day % 7 in (5, 6):
            continue
        for team in APP_TEAMS:
            for _ in range(rng.choice([0, 1, 1, 2, 3])):
                n += 1
                lead_h = rng.lognormvariate(3.0, 0.7)  # commit -> prod, median ~20h
                # build-platform outage pushes failures up that day
                fail_p = 0.30 if day == 19 else 0.09
                failed = rng.random() < fail_p
                deps.append({"id": f"DEP-{n:04d}", "team": team, "day": day,
                             "lead_time_h": round(lead_h, 1), "failed": failed,
                             "restore_min": round(rng.lognormvariate(3.6, 0.6), 0) if failed else None,
                             "automated_rollback": failed and rng.random() < 0.6})
    return deps
