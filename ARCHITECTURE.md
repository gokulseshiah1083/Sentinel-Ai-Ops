# Sentinel Architecture

Sentinel is a reliability "command center" for a bank's AI and DevOps platforms. It turns raw telemetry into
SLO status, delivery metrics and AI operational signals. It then hands every incident it detects to a governed
triage agent, which either fixes it or holds it for a human, and records each decision in an audit trail.

This document covers the demo as built (`python -m sentinel`) and how each part maps to a production deployment.

---

## 1. System context

Who and what Sentinel talks to.

```mermaid
flowchart LR
    subgraph Platforms["Platforms under management"]
        AI["Generative & Agentic AI<br/>LLM gateway · RAG · agent orchestrator · vector DB"]
        DEV["Developer platform<br/>CI builds · artifact repo · deploy pipeline"]
    end

    AI -- "metrics, traces, token usage, eval results" --> S(("Sentinel"))
    DEV -- "build/deploy events, metrics" --> S

    S -- "pages & tickets" --> ONCALL["On-call engineers"]
    S -- "approval requests (maker-checker)" --> APPROVER["Service owner / change approver"]
    S -- "scorecards, DORA, AI cost" --> EXEC["Technology & business leadership"]
    S -- "hash-chained audit log" --> AUDIT["Risk, Compliance, Model Risk, Audit"]
    S -- "low-risk, reversible actions" --> AI
    S -- "low-risk, reversible actions" --> DEV
```

---

## 2. Component view

How the modules in the repository fit together.

```mermaid
flowchart TB
    CFG["config.py<br/>Service catalog · owners · tiers · SLOs<br/>Wargame scenarios · app teams"]

    subgraph Ingest["1 · Telemetry"]
        TEL["telemetry.py<br/>generate_metrics() → hourly rows<br/>generate_deployments() → deploy records"]
    end

    subgraph Analyze["2 · Analytics"]
        SLO["slo.py<br/>Error budgets · burn-rate paging<br/>Latency SLO alerts"]
        DORA["dora.py<br/>Deploy frequency · lead time<br/>Change failure rate · MTTR"]
        AIOPS["aiops.py<br/>Token cost · groundedness budget<br/>Cost anomaly detection"]
    end

    subgraph Act["3 · Response"]
        TRI["triage.py · TriageAgent<br/>Runbook match → severity → risk gate"]
        RSN["Reasoner interface<br/>RuleBasedReasoner (demo)<br/>LLM reasoner (production)"]
        RB[("Runbook catalog<br/>RB-AI-01…04 · RB-DEV-01 · RB-SEC-01")]
    end

    subgraph Out["4 · Outputs (out/)"]
        REP["report.json"]
        PM["postmortems/INC-*.md"]
        AUD["audit_log.jsonl<br/>(hash chain)"]
        DSH["dashboard/*.json → executive dashboard"]
    end

    CFG --> TEL
    CFG --> SLO
    TEL -- "metric rows" --> SLO
    TEL -- "metric rows" --> AIOPS
    TEL -- "deployments" --> DORA
    SLO -- "availability & latency alerts" --> TRI
    AIOPS -- "groundedness & cost anomalies" --> TRI
    TRI <--> RSN
    RSN --> RB
    TRI --> PM
    TRI --> AUD
    SLO --> REP
    DORA --> REP
    AIOPS --> REP
    TRI --> REP
    REP -- "export_dashboard.py" --> DSH
```

| Module | Responsibility | Key outputs |
|---|---|---|
| `config.py` | Single source of truth for services, SLO targets, owners, incident scenarios | `SERVICES`, `INCIDENTS`, `APP_TEAMS` |
| `telemetry.py` | Deterministic synthetic telemetry (seed 42) | Hourly rows per service; deployment records |
| `slo.py` | SLO evaluation and alerting | Per-service scorecard; alert list |
| `dora.py` | Delivery performance | Org and per-team DORA metrics with performance bands |
| `aiops.py` | AI-specific operational signals | Cost, tokens, groundedness rate, anomalies |
| `triage.py` | Incident decisioning and governance | Triage decisions, postmortems, audit events |
| `__main__.py` | Orchestrates the pipeline | `out/report.json` and everything under `out/` |
| `export_dashboard.py` | Shapes results for the dashboard | `out/dashboard/*.json` |

---

## 3. End-to-end workflow

What happens on one run, from telemetry to a decision.

```mermaid
sequenceDiagram
    autonumber
    participant M as __main__
    participant T as telemetry
    participant S as slo
    participant D as dora
    participant A as aiops
    participant G as TriageAgent
    participant R as Reasoner + Runbooks
    participant L as audit_log.jsonl

    M->>T: generate_metrics(), generate_deployments()
    T-->>M: hourly rows, deployment records
    par Analytics
        M->>S: evaluate(rows)
        S-->>M: SLO scorecard + alerts
    and
        M->>D: compute(deployments)
        D-->>M: DORA metrics
    and
        M->>A: compute(rows)
        A-->>M: AI metrics + anomalies
    end

    loop each alert, earliest first (one triage per incident)
        M->>G: triage(alert, incident)
        G->>R: rank_runbooks(symptom + service)
        R-->>G: best-matching runbook + proposed action
        G->>G: set severity, apply risk gate
        G->>L: append decision (hash-chained)
        G-->>M: decision + postmortem
    end

    loop each AI anomaly not already triaged
        Note over M,A: Quality and cost incidents never trip availability SLOs
        M->>G: triage(anomaly-as-alert, incident)
        G->>L: append decision
    end

    M->>M: write report.json, postmortems, detection summary
```

---

## 4. Detection logic

Three independent detectors, so an incident is caught by whichever signal moves first.

```mermaid
flowchart TD
    START(["Hourly metrics for a service"]) --> BR{"Error-budget burn rate"}
    BR -- "≥ 14.4× over 1h" --> PAGE1["PAGE: fast burn"]
    BR -- "≥ 6× over 6h" --> PAGE2["PAGE: sustained burn"]
    BR -- "≥ 3× over 24h" --> TICKET["TICKET: slow burn"]
    BR -- "below thresholds" --> LAT

    LAT{"p95 latency over target<br/>2 hours in a row?"}
    LAT -- yes --> PAGE3["PAGE: latency SLO"]
    LAT -- no --> AIQ

    AIQ{"AI service?"}
    AIQ -- no --> OK(["Healthy"])
    AIQ -- yes --> GR{"Daily groundedness failures<br/>> 3.5% budget?"}
    GR -- yes --> PAGE4["PAGE: model quality regression"]
    GR -- no --> COST{"Daily spend > 3σ above weekday<br/>baseline AND > 15% higher?"}
    COST -- yes --> PAGE5["PAGE: cost / token runaway"]
    COST -- no --> OK

    PAGE1 & PAGE2 & TICKET & PAGE3 & PAGE4 & PAGE5 --> TRIAGE[["Triage agent"]]
```

**Why burn rate instead of static thresholds:** a burn rate of 14.4× spends 2% of a 30-day error budget in one
hour, which justifies waking someone. Slower burns become tickets, which cuts alert noise without slowing
detection of real outages.

---

## 5. Triage and governance gate

The control that makes self-healing acceptable in a regulated bank.

```mermaid
flowchart TD
    IN(["Alert + incident context"]) --> MATCH["Reasoner ranks runbooks<br/>by symptom and service"]
    MATCH --> FOUND{"Runbook found?"}
    FOUND -- no --> ESC["ESCALATE to on-call<br/>(no automated action)"]
    FOUND -- yes --> SEV["Set severity<br/>SEV1 if burn ≥ 50× · SEV2 if paged · SEV3 otherwise"]
    SEV --> RISK{"Action risk = low<br/>AND reversible?"}
    RISK -- yes --> AUTO["AUTO_EXECUTED<br/>e.g. model failover, replica routing,<br/>session token cap"]
    RISK -- no --> HUMAN["PENDING_HUMAN_APPROVAL<br/>e.g. runner scale-up, model rollback,<br/>certificate rotation"]
    AUTO --> LOG
    HUMAN --> LOG
    ESC --> LOG
    LOG[["Audit log entry<br/>hash = SHA-256(event + previous hash)"]] --> PMORT["Blameless postmortem draft"]
```

| Risk tier | Example actions | Handling |
|---|---|---|
| Low, reversible | Fail over to secondary model, route reads to replica, cap session tokens | Runs automatically, logged |
| Medium | Scale runner pool, roll back model alias | Needs approval from the service owner; model rollback also opens a model-risk review |
| High or irreversible | Rotate certificate | Needs approval and a change ticket |
| No runbook match | — | Escalated to on-call; no automated action |

The audit log is append-only and hash-chained: each entry stores the previous entry's hash, so any edit or
deletion breaks the chain. `tests/test_sentinel.py` verifies the chain and checks that high-risk actions never
run automatically.

---

## 6. Incident lifecycle

```mermaid
stateDiagram-v2
    [*] --> Detected: SLO burn, latency or AI anomaly
    Detected --> Triaged: runbook matched, severity set
    Detected --> Escalated: no runbook
    Triaged --> AutoRemediated: low risk and reversible
    Triaged --> AwaitingApproval: medium or high risk
    AwaitingApproval --> Remediated: approver signs off
    AwaitingApproval --> Escalated: rejected or timed out
    AutoRemediated --> Postmortem
    Remediated --> Postmortem
    Escalated --> Remediated: manual fix
    Postmortem --> Wargame: failure mode added to drill calendar
    Wargame --> [*]
```

---

## 7. Data model

```mermaid
erDiagram
    SERVICE ||--o{ METRIC_HOUR : emits
    SERVICE ||--o{ ALERT : raises
    SERVICE ||--o{ INCIDENT : affected_by
    INCIDENT ||--|| TRIAGE_DECISION : produces
    RUNBOOK ||--o{ TRIAGE_DECISION : applied_in
    TRIAGE_DECISION ||--|| AUDIT_EVENT : recorded_as
    TRIAGE_DECISION ||--|| POSTMORTEM : documented_in
    APP_TEAM ||--o{ DEPLOYMENT : ships

    SERVICE {
        string name
        string domain
        int tier
        string owner
        float slo_availability
        int slo_p95_ms
    }
    METRIC_HOUR {
        int day
        int hour
        int requests
        int errors
        float p95_ms
        int tokens_in
        int tokens_out
        float cost_usd
        int eval_failures
    }
    ALERT {
        string kind
        string severity
        float peak_burn
    }
    TRIAGE_DECISION {
        string severity
        string runbook
        string action
        string risk
        string decision
    }
    AUDIT_EVENT {
        string ts
        string prev_hash
        string hash
    }
    DEPLOYMENT {
        float lead_time_h
        bool failed
        float restore_min
        bool automated_rollback
    }
```

---

## 8. Production target architecture

How the demo components would be replaced in a real deployment on OpenShift.

```mermaid
flowchart LR
    subgraph Sources["Telemetry sources"]
        OTEL["OpenTelemetry collectors"]
        PROM["Prometheus"]
        SPL["Splunk / ELK"]
        GW["LLM gateway usage logs"]
        EVAL["Online eval service<br/>(groundedness, prompt traces)"]
        CICD["CI/CD events<br/>(build, deploy, rollback)"]
    end

    subgraph Core["Sentinel on OpenShift"]
        SLOC["SLO-as-code in Git<br/>(OpenSLO / Sloth)"]
        ENG["Detection engine<br/>burn rate · latency · AI anomalies"]
        AGENT["Triage agent<br/>LLM reasoner + RAG over runbooks"]
        POL["Policy engine (OPA)<br/>risk tiers · approval rules"]
        MCP["Remediation actions<br/>exposed as MCP tools"]
    end

    subgraph Gov["Governance & operations"]
        SNOW["ServiceNow<br/>incidents · change tickets"]
        PD["PagerDuty / xMatters"]
        WORM[("Immutable audit store")]
        MRM["Model risk management<br/>(SR 11-7 review)"]
        DASH["Executive dashboard<br/>Grafana / Splunk"]
    end

    OTEL & PROM & SPL & GW & EVAL & CICD --> ENG
    SLOC --> ENG
    ENG --> AGENT
    AGENT --> POL
    POL -- "allowed" --> MCP
    POL -- "needs approval" --> SNOW
    SNOW -- "approved" --> MCP
    ENG --> PD
    AGENT --> WORM
    POL --> WORM
    AGENT -- "model rollbacks" --> MRM
    ENG --> DASH
```

| Demo | Production |
|---|---|
| `telemetry.py` synthetic data | OpenTelemetry, Prometheus, Splunk, LLM gateway logs, online eval service |
| `config.py` | SLO-as-code in Git, with service catalog (Backstage or ServiceNow CMDB) as the owner registry |
| `RuleBasedReasoner` | LLM reasoner behind the same `rank_runbooks` interface, with runbooks retrieved by RAG |
| `AUTO_APPROVED_RISK` constant | OPA policy, version-controlled and signed off by Risk and InfoSec |
| Proposed action names | MCP tools with scoped credentials, dry-run mode and automatic rollback |
| `audit_log.jsonl` | WORM storage or a locked Splunk index |
| Postmortem markdown | ServiceNow problem record plus a Confluence page |
| Executive dashboard | Grafana or Splunk dashboards, reviewed in monthly business reviews |

---

## 9. Design principles

1. **Detect on the signal that moves first.** Availability, latency, quality and cost are separate detectors.
   AI incidents often keep every request returning HTTP 200.
2. **Automate only what can be undone.** The risk gate is a hard rule in code and is covered by tests.
3. **Everything is auditable.** Every decision is logged with its evidence before any action runs.
4. **The reasoner is swappable.** The deterministic reasoner keeps the demo reproducible; an LLM can replace it
   without changing the governance gate.
5. **Every incident feeds the next drill.** Postmortem follow-ups go onto the wargame calendar, so the
   scenarios in `config.py` grow with real experience.

---

## 10. Running it

```bash
python -m sentinel                          # run the pipeline, write out/
python -m unittest discover -s tests -t .   # detection, governance and audit-chain tests
python export_dashboard.py                  # refresh dashboard data files
```

Python 3.10 or later, standard library only.
