# Sentinel: AI & DevOps Platform Reliability Command Center

A working mini-platform that shows how I would run AI and DevOps application support at enterprise scale:
**SLO-as-code, burn-rate alerting, DORA metrics, AI operational intelligence, and a governed triage agent**,
in one pipeline that runs in under a second with no dependencies.

```bash
python -m sentinel                                  # simulate 30 days, write ./out/
python -m unittest discover -s tests -t .           # governance + detection tests
```

## The problem it addresses
A bank running Generative and Agentic AI next to its CI/CD estate has three blind spots that classic
application support misses:

1. **AI incidents that are not outages.** A model version bump that raises hallucination rates keeps every
   availability SLO green. A runaway agent loop burns budget while returning HTTP 200.
2. **Alert noise vs. detection speed.** Static thresholds page too often or too late.
3. **Automation without control.** Self-healing is only acceptable in a regulated firm if every action is
   risk-tiered, approved where needed, and auditable.

## What is in the box

| Module | What it does | Role requirement it maps to |
|---|---|---|
| `config.py` | Service catalog: 7 platform services (LLM gateway, RAG, agent orchestrator, vector DB, CI, artifact repo, deploy pipeline) with owners, tiers and SLOs; 6 wargame scenarios | Onboarding standards, SLO definition, wargaming |
| `telemetry.py` | Deterministic hourly telemetry (requests, errors, p95, tokens, cost, groundedness evals, guardrail blocks) plus deployment records | Observability strategy (stand-in for Prometheus / Splunk / OpenTelemetry) |
| `slo.py` | Error budgets; multi-window burn-rate paging (14.4x/1h, 6x/6h, 3x/24h ticket); latency SLO alerts | SLOs, incident detection, alert quality |
| `dora.py` | Deployment frequency, lead time, change failure rate, MTTR, with DORA bands, per team | CI/CD reliability, developer productivity metrics |
| `aiops.py` | Token and cost analytics, cost per 1k requests, groundedness-failure budget, cost anomaly detection | AI observability, hallucination detection, token/cost optimization |
| `triage.py` | Triage agent: runbook retrieval, severity, risk-tiered auto-remediation (maker-checker for anything not low-risk and reversible), hash-chained audit log, blameless postmortem generation | Incident mgmt, self-healing, Responsible AI, auditability |

## Results from the 30-day run

- **6 of 6 injected incidents detected**, including two (model regression, agent token runaway) that no
  availability SLO would ever catch.
- **3 auto-remediated** (low-risk, reversible): provider failover, replica read routing, session token cap.
  **3 held for human approval**: runner scale-up (medium), model rollback (medium, model-risk review), cert rotation (irreversible, change ticket).
- Latency SLO caught the CI runner exhaustion before the availability burn rate did.
- DORA: Elite on deploy frequency, lead time and MTTR; **change failure rate (~11%) is the one gap**, which is
  where I would spend the next quarter (progressive delivery, automated rollback coverage).

## How it would run in production

| Demo component | Production equivalent |
|---|---|
| Synthetic telemetry | OpenTelemetry collectors, Prometheus, Splunk; LLM gateway usage logs; online eval service |
| SLO config | SLO-as-code in Git (OpenSLO / Sloth), reviewed quarterly with service owners |
| Rule-based reasoner | LLM reasoner behind the same interface, with runbooks served via RAG and actions exposed as MCP tools |
| Risk tiers | Policy engine (OPA) tied to change management (ServiceNow) and model risk management (SR 11-7) |
| Audit log | Immutable store (WORM / Splunk index) feeding audit and Responsible AI reviews |
| Runs on | OpenShift, one namespace per platform; alerts routed to PagerDuty / xMatters |

## 30-60-90 day operating plan (talking points)

- **30 days: Baseline.** Inventory services and owners, agree SLOs for every tier-1 platform, publish one
  reliability scorecard. Stand up AI cost and groundedness telemetry on the LLM gateway.
- **60 days: Control.** Burn-rate alerting replaces threshold alerts; runbooks for the top 10 incident
  classes; risk-tiered automation policy signed off with Risk and InfoSec; first wargame (provider outage).
- **90 days: Scale.** Triage agent in shadow mode, then assisted mode; DORA reviewed per team in business
  reviews; per-session token budgets and model-promotion eval gates as release controls.
