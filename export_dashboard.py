"""Turn out/report.json into the dataset files the dashboard reads ({rows, meta} JSON)."""
import json
import os
import sys

SRC = os.path.abspath(__file__)
out = sys.argv[1] if len(sys.argv) > 1 else "out/dashboard"
os.makedirs(out, exist_ok=True)
r = json.load(open("out/report.json"))
code = open(SRC).read()
meta = [{"label": "export_dashboard.py", "value": code, "type": "code", "lang": "python"},
        {"label": "Input", "value": "out/report.json from `python -m sentinel` (synthetic telemetry, seed 42)"}]


def save(name, rows):
    json.dump({"rows": rows, "meta": meta}, open(f"{out}/{name}.json", "w"), indent=1)


save("slos", [{"service": s["service"], "domain": s["domain"], "owner": s["owner"],
               "slo_target": s["slo_availability"], "availability": s["availability"],
               "budget_consumed": s["error_budget_consumed"],
               "latency_attainment": s["latency_slo_attainment"], "status": s["status"]} for s in r["slos"]])

save("incidents", [{"incident": t["incident"], "service": t["service"], "severity": t["severity"],
                    "symptom": t["symptom"], "detected_by": t["detected_by"],
                    "ttd": f'{t["ttd_h"]}h' if t["ttd_h"] is not None else "daily batch",
                    "runbook": t["runbook"], "action": t["proposed_action"]["name"],
                    "risk": t["proposed_action"]["risk"], "decision": t["decision"].replace("_", " ").title()}
                   for t in r["triage"]])

d = r["detection"]
auto = sum(t["decision"] == "AUTO_EXECUTED" for t in r["triage"])
o = r["dora"]["org"]
save("summary", [{"injected": d["injected"], "detected": d["detected"], "auto_remediated": auto,
                  "held_for_approval": len(r["triage"]) - auto,
                  "ai_spend_usd": r["ai_ops"]["total_cost_usd"],
                  "deploys_per_day": o["deploys_per_day"], "lead_time_h": o["lead_time_h"],
                  "change_failure_rate": o["change_failure_rate"], "mttr_min": o["mttr_min"],
                  "slos_healthy": sum(s["status"] == "HEALTHY" for s in r["slos"]),
                  "slos_total": len(r["slos"])}])

save("dora_daily", [{"day": x["day"] + 1, "succeeded": x["deployments"] - x["failed"], "failed": x["failed"]}
                    for x in r["dora"]["daily"]])

save("ai_daily", [{"day": x["day"] + 1, "cost_usd": x["cost_usd"], "tokens_m": x["tokens_m"],
                   "halluc_llm_gateway": x["halluc_llm-gateway"],
                   "halluc_agent_orchestrator": x["halluc_agent-orchestrator"]} for x in r["ai_ops"]["daily"]])
print("wrote", sorted(os.listdir(out)))
