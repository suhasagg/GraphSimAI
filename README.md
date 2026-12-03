# GraphSim AI

**Enterprise decision intelligence with graph retrieval, counterfactual simulation and governed change plans.**

GraphSim models an organization as a directed dependency graph, retrieves relevant evidence, evaluates explicit what-if interventions, and produces auditable recommendations. It is a production-oriented reference implementation, not a certified or deployed enterprise platform.

## Visual overview

![GraphSim AI multi-agent architecture](docs/graphics/architecture.svg)

### Example scenario: Kafka degradation

The following visuals use the recorded [sample simulation result](examples/sample_result.json) and [demo dependency graph](graphsim/demo.py): 50% Kafka degradation for two hours.

![Scenario metrics and service disruption chart](docs/graphics/scenario-metrics.svg)

![Weighted dependency impact graph](docs/graphics/dependency-impact.svg)

### Counterfactual sensitivity

![Counterfactual revenue loss sensitivity](docs/graphics/simulation-sensitivity.svg)

The static sensitivity plot illustrates the same sample model. Run the included dashboard for interactive scenario editing. These are assumption-based estimates, not calibrated forecasts.

## Run in five minutes

### Local mode (SQLite, no LLM or Neo4j required)

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-local.txt
cp .env.example .env
set -a; source .env; set +a
export WORKFLOW_ENGINE=local
export DATABASE_URL=sqlite:///./graphsim.db
uvicorn graphsim.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Enter `replace-admin-key-123456`, click **Seed demo (admin)**, select Kafka and simulate a 50% degradation for two hours. These credentials are sample development values only. Switch to `replace-reviewer-key-123456` for independent review, then switch back to the admin key to queue the approved manual change plan.

### Native LangGraph / PostgreSQL / Neo4j deployment

```bash
cp .env.example .env
# Replace every sample secret. PostgreSQL password must be URL-safe.
docker compose up --build
```

Same URL. The Docker deployment uses the native LangGraph workflow and PostgreSQL. Neo4j is an optional explicitly requested projection: call `POST /v1/graphs/{revision}/project` as admin after ingestion. SQL snapshots are the source of truth; the simulation and hybrid retrieval work from a pinned snapshot, not live Neo4j queries. All services except the loopback API remain unexposed. Compose is a single-host reference deployment, not an HA cluster.

Set `LLM_API_KEY` and `LLM_MODEL` in `.env` to enable the OpenAI-compatible proposal and constrained GraphRAG advisory features. No model is required in deterministic mode. Set `LLM_BASE_URL` in the process environment (or add it to Compose) to use a trusted compatible provider. Provider requests transmit limited enterprise inventory or graph-derived information; review your data handling requirements before enabling.

## Architecture

```mermaid
flowchart TD
  A[API / Dashboard] --> S[Immutable SQL graph snapshot]
  S --> P[LangGraph Supervisor]
  S -. Explicit projection .-> N[Neo4j]
  P --> G[Graph retrieval subgraph]
  G --> C[Counterfactual simulation subgraph]
  C --> F[Financial subgraph]
  C --> R[Risk subgraph]
  F --> E[Evaluation join]
  R --> E
  E -->|One bounded retry| P
  E -->|Complete| V[Policy subgraph]
  V --> Y[Deterministic synthesis + optional grounded LLM]
  Y --> D[Durable scenario result]
  D --> H[Independent reviewer]
  H --> Q[Manual change outbox]
```

The native graph joins financial and risk subgraphs using a list of predecessors (`add_edge(['financial_agent','risk_agent'], 'evaluation_agent')`), not two independent edges. Specialist subgraphs have narrow output schemas to avoid concurrent writes to shared channels. The evaluator retries at most once and fails closed. Local mode explicitly runs the same functions sequentially. The supervisor uses a fixed bounded plan rather than unrestricted autonomous planning. Human review is a persistent API state machine, not a LangGraph interrupt or checkpoint.

## Capabilities

- Versioned tenant-scoped graph ingestion, endpoint validation, historical transaction-time queries and evidence identifiers.
- Lexical/hash-vector hybrid retrieval plus bounded graph traversal. The hash embeddings are reproducible lexical features, not pretrained semantic embeddings. GraphRAG advisory is optional and selects bounded actions grounded in graph IDs; deterministic figures cannot be rewritten by the model.
- Multi-target what-if scenarios: migration, outage, degradation and cost change; directed weighted dependency propagation with cycle handling and evidence paths.
- Financial impact and risk specialists; deterministic replay evaluator; fail-closed policy; independent approval, revision freshness checks, idempotency and durable queue.
- Interactive dependency graph, scenario editor, impact metrics, evidence and audit history. Dashboard supports one change per scenario, API supports up to 30.
- PostgreSQL adapter, SQLite local mode, Neo4j projection, read-only MCP server, optional LLM planner, Docker Compose, CI and tests.

## API example

```bash
export URL=http://127.0.0.1:8000
export ADMIN=replace-admin-key-123456
export ANALYST=replace-analyst-key-123456
export REVIEWER=replace-reviewer-key-123456
curl -s -X POST "$URL/v1/graphs/demo" -H "X-API-Key: $ADMIN"
curl -s -X POST "$URL/v1/runs" -H "X-API-Key: $ANALYST" \
  -H 'Content-Type: application/json' -H 'Idempotency-Key: kafka-degrade-001' \
  -d '{"question":"What if Kafka degrades by 50% for two hours?","changes":[{"entity_id":"kafka","operation":"degrade","disruption":0.5}],"hours":2}'
# Copy id from response:
export RUN_ID="replace-with-run-id"
curl -s -X POST "$URL/v1/runs/$RUN_ID/review" -H "X-API-Key: $REVIEWER" \
  -H 'Content-Type: application/json' -d '{"approve":true,"reason":"Reviewed dependency paths and financial assumptions"}'
curl -s -X POST "$URL/v1/runs/$RUN_ID/queue" -H "X-API-Key: $ADMIN"
curl -s "$URL/v1/runs/$RUN_ID/audit" -H "X-API-Key: $ANALYST"
```

Queue status means **a manual execution intent was recorded**, not that infrastructure changed. No cloud write adapter is supplied.

| Method | Route | Role |
|---|---|---|
| GET | `/health` | public |
| POST | `/v1/graphs` | admin |
| POST | `/v1/graphs/demo` | admin |
| GET | `/v1/graphs/latest` | authorized |
| POST | `/v1/graphs/{revision}/project` | admin |
| POST | `/v1/proposals` | analyst/admin |
| POST | `/v1/runs` | analyst/admin |
| GET | `/v1/runs` and `/v1/runs/{id}` | authorized |
| POST | `/v1/runs/{id}/review` | reviewer/admin, different actor |
| POST | `/v1/runs/{id}/queue` | admin |
| GET | `/v1/runs/{id}/audit` | authorized |

OpenAPI schema at `/openapi.json`. External CDN-based interactive Swagger UI is disabled by design to retain a strict self-only content security policy.

## Graph semantics and example

`A DEPENDS_ON B` means disruption in B can propagate to A. For an intervention of magnitude `d`, each dependency path carries `d × product(edge weights)`. The highest path impact wins; alternative paths are not summed. A max-priority queue reaches a fixed point even in cycles because weights are bounded in [0,1]. `OWNED_BY` does not propagate outages. Simulations use the entire pinned snapshot so bounded context retrieval does not truncate blast radius. Edge weights and revenues are assumptions, not measured probabilities or causal estimates.

In the sample commerce graph, Kafka degradation = 0.5. Orders impact = 0.5 × 0.9 = 0.45. Checkout impact via orders = 0.45 × 0.95 = 0.4275. Checkout via payments = 0.5 × 0.7 × 0.98 = 0.343. Max = 0.4275. At $18,000 per hour for two hours, estimated revenue loss = $15,390. Multiple business revenue streams must be disjoint to avoid double counting. `monthly_cost_delta` is a user-specified assumption. Costs use USD, not multi-currency accounting.

## File guide

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic contracts and integrity |
| `store.py` | Tenant/revision isolation, transaction-time snapshots, run/audit/outbox storage |
| `retrieval.py` | Hybrid retrieval and graph traversal |
| `simulation.py` | Propagation, finance, risk and replay evaluation |
| `workflow.py` | LangGraph supervisor, specialist graphs, fan-out/fan-in and retry |
| `policy.py` | Fail-closed review controls |
| `llm.py` | Structured proposals and evidence-constrained advice |
| `neo4j_adapter.py` | Parameterized graph projection |
| `auth.py` | API key authentication and roles |
| `api.py` | REST API and static dashboard |
| `mcp_server.py` | Read-only MCP tools |
| `web/` | Interactive dashboard (no frontend build needed) |
| `tests/` | Unit/API/authorization/regression tests |

## MCP integration

After installing `requirements.txt` and running the API, configure a trusted MCP host with:

```json
{"mcpServers":{"graphsim":{"command":"python","args":["-m","graphsim.mcp_server"],"env":{"GRAPHSIM_API_URL":"http://127.0.0.1:8000","GRAPHSIM_MCP_KEY":"<tenant-key>"}}}}
```

Run from the repository or install the module on the host's Python path. Tools expose inventory, recent scenario runs and prior results, not writes. Keep the key in host secret storage.

## Validation

![Local verification results](docs/graphics/verification.svg)

See the [historical verification report](docs/VERIFICATION.md) for scope and limitations.

```bash
python -m pytest -q
python -m compileall -q graphsim
node --check web/app.js
python -m examples.run_scenario
```

The supplied local verification report records actual execution in the authoring environment. Native LangGraph parity is skipped if unavailable. The GitHub Actions workflow installs native dependencies and runs it; CI has not been executed here. PostgreSQL, Neo4j, live LLM/MCP, Docker and browser E2E tests require external runtime verification. See `docs/OPERATIONS.md` for production readiness work. Dependency ranges are not a fully resolved lockfile.

## Google Ads applicability — proposed reference design

![Google Ads dependency simulation: proposed architecture and illustrative relationship path](docs/graphics/google-ads-reference.svg)

Model hypothetical tracking or delivery failures; results depend on explicit assumptions. This graphic describes a **proposed adaptation**, not an implemented or certified Google Ads integration. Google services shown are conceptual integration points. This independent project is not affiliated with or endorsed by Google. Existing implementation and operational limits remain unchanged.

## Google Ads engineering — detailed visual reference gallery

Eight conceptual diagrams show proposed adaptations, not deployed Google integrations or measured results.

### End-to-end reference architecture

![End-to-end reference architecture](docs/graphics/google-ads/01-system-architecture.svg)

### Typed advertising knowledge graph

![Typed advertising knowledge graph](docs/graphics/google-ads/02-knowledge-graph.svg)

### Bounded multi-agent reasoning

![Bounded multi-agent reasoning](docs/graphics/google-ads/03-agent-workflow.svg)

### Data ingestion and freshness

![Data ingestion and freshness](docs/graphics/google-ads/04-data-pipeline.svg)

### Security and human approval

![Security and human approval](docs/graphics/google-ads/05-governance.svg)

### GraphRAG evaluation and SLO plan

![GraphRAG evaluation and SLO plan](docs/graphics/google-ads/06-evaluation.svg)

### Advertising decision walkthrough

![Advertising decision walkthrough](docs/graphics/google-ads/07-use-case.svg)

### Google Cloud deployment blueprint

![Google Cloud deployment blueprint](docs/graphics/google-ads/08-cloud-deployment.svg)
