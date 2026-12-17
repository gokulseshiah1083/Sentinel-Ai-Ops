"""Run the full pipeline:  python -m sentinel  -> writes ./out/"""
import json
import os

from . import aiops, dora, slo
from .config import INCIDENTS
from .telemetry import generate_deployments, generate_metrics
from .triage import TriageAgent, match_incident


def main(out="out"):
    os.makedirs(f"{out}/postmortems", exist_ok=True)
    audit = f"{out}/audit_log.jsonl"
    if os.path.exists(audit):
        os.remove(audit)

    rows, deps = generate_metrics(), generate_deployments()
    slos, alerts = slo.evaluate(rows)
    delivery = dora.compute(deps)
    ai = aiops.compute(rows)

    agent = TriageAgent(audit_path=audit)
    triaged = []
    seen = set()
    for a in sorted(alerts, key=lambda a: (a["day"], a["hour"])):
        inc = match_incident(a)
        if inc and inc["id"] not in seen:
            seen.add(inc["id"])
            t = agent.triage(a, inc)
            t["detected_by"] = f'{a["kind"]} SLO'
            t["ttd_h"] = a["hour"] - inc["hour"] + 1
            triaged.append(t)
            with open(f"{out}/postmortems/{inc['id']}.md", "w") as f:
                f.write(agent.postmortem(t, inc))
    # Quality and cost incidents never trip availability SLOs; the AI-ops layer raises them instead.
    for an in ai["anomalies"]:
        inc = next((i for i in INCIDENTS if i["service"] == an["service"] and i["day"] == an["day"]), None)
        if inc and inc["id"] not in seen:
            seen.add(inc["id"])
            alert = {"service": an["service"], "severity": "PAGE", "day": an["day"], "hour": inc["hour"],
                     "peak_burn": round(an["value"] / an.get("budget", an.get("baseline")), 1),
                     "kind": an["type"]}
            t = agent.triage(alert, inc)
            t["detected_by"] = "AI-ops " + an["type"].replace("_", " ")
            t["ttd_h"] = None  # daily aggregate; next step is hourly eval streaming
            triaged.append(t)
            with open(f"{out}/postmortems/{inc['id']}.md", "w") as f:
                f.write(agent.postmortem(t, inc))

    triaged.sort(key=lambda t: t["incident"])
    missed = [i["id"] for i in INCIDENTS if i["id"] not in seen]
    report = {"slos": slos, "alerts": alerts, "dora": delivery, "ai_ops": ai, "triage": triaged,
              "detection": {"injected": len(INCIDENTS), "detected": len(seen), "missed": missed}}
    with open(f"{out}/report.json", "w") as f:
        json.dump(report, f, indent=2)

    o = delivery["org"]
    print(f"SLOs: {sum(s['status']=='HEALTHY' for s in slos)}/{len(slos)} healthy | "
          f"alerts: {len(alerts)} | incidents detected {len(seen)}/{len(INCIDENTS)}")
    print(f"DORA: {o['deploys_per_day']}/day, lead {o['lead_time_h']}h, CFR {o['change_failure_rate']:.1%}, "
          f"MTTR {o['mttr_min']:.0f}m -> {o['bands']}")
    print(f"AI: ${ai['total_cost_usd']:,.0f} spend, anomalies {len(ai['anomalies'])}")
    for t in triaged:
        print(f"  {t['incident']} {t['severity']} {t['service']:<20} {t['detected_by']:<32} TTD {t['ttd_h']}h "
              f"{t['runbook']} -> {t['decision']}")
    return report


if __name__ == "__main__":
    main()
