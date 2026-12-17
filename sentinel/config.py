"""Platform catalog, SLOs and wargame scenarios.

In a real deployment this lives in a service catalog (Backstage, ServiceNow CMDB)
and is version-controlled as SLO-as-code. Every value here is illustrative.
"""

DAYS = 30
SEED = 42

# Each platform service has an owner, a tier, and SLOs that are reviewed quarterly.
SERVICES = [
    # --- Generative / Agentic AI platform ---
    {"name": "llm-gateway", "domain": "AI", "tier": 1, "owner": "AI Platform Ops",
     "slo_availability": 0.999, "slo_p95_ms": 2500, "base_rph": 90_000, "base_err": 0.0004,
     "p95_ms": 1600, "tokens_in": 900, "tokens_out": 350, "usd_per_1k_in": 0.0030,
     "usd_per_1k_out": 0.0150, "halluc_rate": 0.020},
    {"name": "rag-retrieval", "domain": "AI", "tier": 1, "owner": "AI Platform Ops",
     "slo_availability": 0.999, "slo_p95_ms": 400, "base_rph": 70_000, "base_err": 0.0003,
     "p95_ms": 220},
    {"name": "agent-orchestrator", "domain": "AI", "tier": 2, "owner": "Agentic Platform",
     "slo_availability": 0.995, "slo_p95_ms": 6000, "base_rph": 12_000, "base_err": 0.0015,
     "p95_ms": 3800, "tokens_in": 2400, "tokens_out": 600, "usd_per_1k_in": 0.0030,
     "usd_per_1k_out": 0.0150, "halluc_rate": 0.030},
    {"name": "vector-db", "domain": "AI", "tier": 1, "owner": "Data Platform",
     "slo_availability": 0.9995, "slo_p95_ms": 120, "base_rph": 75_000, "base_err": 0.0001,
     "p95_ms": 45},
    # --- DevOps / developer platform ---
    {"name": "ci-build-platform", "domain": "DevOps", "tier": 1, "owner": "Developer Platform",
     "slo_availability": 0.995, "slo_p95_ms": 900_000, "base_rph": 2_400, "base_err": 0.0015,
     "p95_ms": 480_000},
    {"name": "artifact-repository", "domain": "DevOps", "tier": 1, "owner": "Developer Platform",
     "slo_availability": 0.999, "slo_p95_ms": 800, "base_rph": 40_000, "base_err": 0.0003,
     "p95_ms": 300},
    {"name": "deploy-pipeline", "domain": "DevOps", "tier": 1, "owner": "Release Engineering",
     "slo_availability": 0.995, "slo_p95_ms": 1_200_000, "base_rph": 300, "base_err": 0.0015,
     "p95_ms": 600_000},
]

# Injected incidents, modeled on wargame / chaos scenarios a platform team should rehearse.
INCIDENTS = [
    {"id": "INC-1001", "service": "llm-gateway", "day": 6, "hour": 14, "hours": 3,
     "err_x": 45, "lat_x": 1.4, "halluc_x": 1.0,
     "symptom": "HTTP 429 rate limit from upstream model provider",
     "cause": "Upstream model provider throttling; no client-side backoff or provider failover"},
    {"id": "INC-1002", "service": "vector-db", "day": 13, "hour": 2, "hours": 5,
     "err_x": 6, "lat_x": 4.0, "halluc_x": 1.0,
     "symptom": "p95 latency spike and timeouts on similarity search",
     "cause": "Index rebuild ran in place during business hours window in APAC"},
    {"id": "INC-1003", "service": "ci-build-platform", "day": 19, "hour": 9, "hours": 4,
     "err_x": 30, "lat_x": 2.2, "halluc_x": 1.0,
     "symptom": "Build queue backlog, pods Pending, runner pool exhausted",
     "cause": "OpenShift node pressure; runner autoscaler max replicas too low"},
    {"id": "INC-1004", "service": "agent-orchestrator", "day": 24, "hour": 11, "hours": 2,
     "err_x": 40, "lat_x": 1.1, "halluc_x": 1.0,
     "symptom": "MCP tool calls failing with TLS handshake error",
     "cause": "Expired certificate on internal MCP tool server"},
    {"id": "INC-1005", "service": "llm-gateway", "day": 27, "hour": 8, "hours": 10,
     "err_x": 1, "lat_x": 1.0, "halluc_x": 3.5,
     "symptom": "Groundedness eval failures up 3.5x after model version bump",
     "cause": "Model version promoted without full regression eval on RAG prompts"},
    {"id": "INC-1006", "service": "agent-orchestrator", "day": 16, "hour": 10, "hours": 6,
     "err_x": 1, "lat_x": 1.3, "halluc_x": 1.0, "tokens_x": 7,
     "symptom": "Token consumption and spend spike from agent recursion loop",
     "cause": "Agent planner re-invoked a failing tool in a loop; no per-session token budget"},
]

# Application teams that ship through the developer platform (for DORA metrics).
APP_TEAMS = ["payments-api", "cards-ledger", "fx-pricing", "kyc-service", "treasury-ui",
             "risk-engine", "ai-assistant", "fraud-scoring"]
