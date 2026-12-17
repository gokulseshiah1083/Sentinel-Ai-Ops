"""DORA delivery metrics from deployment records."""
import statistics

from .config import DAYS


def _band(metric, v):
    # Thresholds follow the DORA performance bands (simplified).
    bands = {
        "deploys_per_day": [(1, "Elite"), (1 / 7, "High"), (1 / 30, "Medium")],
        "lead_time_h": [(24, "Elite"), (168, "High"), (720, "Medium")],
        "change_failure_rate": [(0.05, "Elite"), (0.10, "High"), (0.15, "Medium")],
        "mttr_min": [(60, "Elite"), (1440, "High"), (10080, "Medium")],
    }[metric]
    for limit, name in bands:
        if (v >= limit if metric == "deploys_per_day" else v <= limit):
            return name
    return "Low"


def compute(deps):
    failed = [d for d in deps if d["failed"]]
    org = {
        "deployments": len(deps),
        "deploys_per_day": round(len(deps) / DAYS, 2),
        "lead_time_h": round(statistics.median(d["lead_time_h"] for d in deps), 1),
        "change_failure_rate": round(len(failed) / len(deps), 3),
        "mttr_min": round(statistics.median(d["restore_min"] for d in failed), 0) if failed else 0,
        "automated_rollback_share": round(sum(d["automated_rollback"] for d in failed) / max(1, len(failed)), 2),
    }
    org["bands"] = {k: _band(k, org[k]) for k in ("deploys_per_day", "lead_time_h", "change_failure_rate", "mttr_min")}

    teams = {}
    for d in deps:
        teams.setdefault(d["team"], []).append(d)
    per_team = []
    for t, ds in sorted(teams.items()):
        f = [d for d in ds if d["failed"]]
        per_team.append({"team": t, "deployments": len(ds),
                         "lead_time_h": round(statistics.median(d["lead_time_h"] for d in ds), 1),
                         "change_failure_rate": round(len(f) / len(ds), 3)})
    daily = [{"day": d, "deployments": sum(1 for x in deps if x["day"] == d),
              "failed": sum(1 for x in deps if x["day"] == d and x["failed"])} for d in range(DAYS)]
    return {"org": org, "teams": per_team, "daily": daily}
