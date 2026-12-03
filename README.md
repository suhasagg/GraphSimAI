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

## Google Ads engineering — repository-specific visual design gallery

Advertising dependency impact simulator. Existing weighted enterprise dependency graph and explicit what-if interventions; proposed advertising measurement scenario extension. The ten diagrams below are independent conceptual proposals; they do not claim Google integration, deployment, measured results or affiliation.

### Adaptation strategy for the current repository

Reuse models.py, store.py, retrieval.py, simulation.py, workflow.py and policy.py. Add Google reporting inputs and advertiser-managed measurement dependencies as a separate adapter; explicit propagation coefficients remain hypothetical unless calibrated.

Google integration references: [Google Ads reporting](https://developers.google.com/google-ads/api/docs/reporting/uireports) · [GA4 Data API](https://developers.google.com/analytics/devguides/reporting/data/v1) · [Merchant API](https://developers.google.com/merchant/api/guides/products/overview). These are proposed adapter contracts; live data access and field compatibility must be validated separately.

### 01. Weighted impact graph

![GraphSimAI: Weighted impact graph](docs/graphics/google-ads/01-system-architecture.svg)

**Concept and architecture.** Weights are supplied assumptions, not fitted Google Ads causal coefficients.

**How to read it.** Nodes represent domain entities; links are proposed dependencies or associations. Components: Event collector; Conversion processing; Campaign reports; Budget planning; Business dashboard; Revenue estimate.

**Step-by-step workflow:** Create a directed graph from tracking services through conversion processing to reporting, planning and business metrics. Store source-qualified edges and explicit influence weights, not inferred causal coefficients.

**How to adapt the current repository:** Extend models.py with advertising dependency types and use store.py revision snapshots; existing retrieval.py can discover related paths.

**Outputs, failure handling and validation:** Validate endpoints, weights, cycles and units; label assumed weights and preserve source provenance.

### 02. Intervention compiler

![GraphSimAI: Intervention compiler](docs/graphics/google-ads/02-knowledge-graph.svg)

**Concept and architecture.** Explicitly define affected service and intervention rather than infer values from prose.

**How to read it.** Read the sequence from left to right; each stage preserves the relevant evidence or state. Components: Service degradation; Magnitude and duration; Pinned graph revision; Propagation parameters; Scenario request.

**Step-by-step workflow:** Specify service, severity, start and duration, pin graph revision, validate ranges and compile into a typed intervention. Prevent prose alone from setting numeric values.

**How to adapt the current repository:** Reuse simulation.py's structured intervention contract and existing optional LLM proposal validation; add tracking degradation and reporting lag scenario types only after tests.

**Outputs, failure handling and validation:** Reject unknown nodes, invalid durations and out-of-range magnitudes; produce a reproducible scenario identifier.

### 03. Propagation and accumulation

![GraphSimAI: Propagation and accumulation](docs/graphics/google-ads/03-agent-workflow.svg)

**Concept and architecture.** Avoid double counting dependent paths; use documented aggregation assumptions.

**How to read it.** Branches represent separate inputs or analyses that must be reconciled at the downstream stage. Components: Tracking degradation; Direct conversion effect; Reporting delay; Modeled total impact.

**Step-by-step workflow:** Propagate direct effects along weighted dependencies, combine paths using documented aggregation rules and calculate downstream modeled metrics. Account for shared paths without naive repeated summation.

**How to adapt the current repository:** Reuse simulation.py's propagation/finance logic; define domain-specific effect units and explicit delay versus loss semantics before introducing Ads metrics.

**Outputs, failure handling and validation:** Verify single-edge, diamond and bounded-cycle fixtures; ensure reported totals follow the documented model.

### 04. Time-window sensitivity

![GraphSimAI: Time-window sensitivity](docs/graphics/google-ads/04-data-pipeline.svg)

**Concept and architecture.** Separate delay from permanent measurement loss; simulate explicit duration.

**How to read it.** Read the sequence from left to right; each stage preserves the relevant evidence or state. Components: Baseline window; Start degradation; Sustained impact; Recovery; Post-window totals.

**Step-by-step workflow:** Set baseline, intervention and recovery windows. Apply time-dependent effect assumptions, distinguish delayed reporting from persistent loss, compare totals across windows.

**How to adapt the current repository:** Extend simulation inputs with advertiser-side reporting latency and time-bucket mapping; keep existing scenario engine deterministic.

**Outputs, failure handling and validation:** Test zero duration, delayed catch-up, long outage and recovery assumptions; label loss estimates conditional.

### 05. Scenario comparison matrix

![GraphSimAI: Scenario comparison matrix](docs/graphics/google-ads/05-governance.svg)

**Concept and architecture.** Hypothetical sensitivity grid, not observed loss or calibrated prediction.

**How to read it.** Compare the distinct criteria or scenarios; cells are not numerical measurements. Components: 25% degradation; 50% degradation; 75% degradation; Short outage; Long outage; Recovery assumptions.

**Step-by-step workflow:** Construct a grid of severity, duration and recovery assumptions; run the same pinned snapshot for each scenario and compare modeled downstream impacts.

**How to adapt the current repository:** Reuse scenario evaluation and store history; add a sweep wrapper that records each explicit intervention and output, rather than a new graph engine.

**Outputs, failure handling and validation:** Check monotonicity only where model assumptions imply it, and ensure each row has a reproducible input digest.

### 06. Graph retrieval and simulator

![GraphSimAI: Graph retrieval and simulator](docs/graphics/google-ads/06-evaluation.svg)

**Concept and architecture.** Graph evidence and numerical assumptions are separate inputs.

**How to read it.** Branches represent separate inputs or analyses that must be reconciled at the downstream stage. Components: Scenario query; Retrieve paths; Validate assumptions; Deterministic simulator; Evaluator.

**Step-by-step workflow:** Retrieve bounded relevant graph paths and source evidence, independently validate numeric assumptions, join and simulate, then replay outputs through the evaluator.

**How to adapt the current repository:** Reuse workflow.py specialist branches and simulation.py deterministic engine. Source metadata informs scenario context, not automatic weight learning.

**Outputs, failure handling and validation:** Test unsupported paths and altered parameters; reject invalid evidence and prevent optional LLM text from altering numeric results.

### 07. Google source mapping

![GraphSimAI: Google source mapping](docs/graphics/google-ads/07-use-case.svg)

**Concept and architecture.** No access to Google internal infrastructure is assumed.

**How to read it.** The rows separate source inputs from proposed normalization and analysis outputs. Components: Ads aggregate KPIs; Cloud Monitoring service metrics; BigQuery time series; Explicit entity mapping; Weighted graph snapshot; Scenario output.

**Step-by-step workflow:** Fetch Ads campaign-level aggregates, approved BigQuery time series and advertiser-side Cloud Monitoring data. Map stable account/service IDs and units into graph nodes and snapshots.

**How to adapt the current repository:** Add a proposed Google adapter alongside neo4j_adapter.py rather than substitute it for graph persistence. Maintain explicit source mapping and time alignment.

**Outputs, failure handling and validation:** Reconcile aggregate values and missing periods; do not infer private Google operational dependencies.

### 08. Governed change plan

![GraphSimAI: Governed change plan](docs/graphics/google-ads/08-cloud-deployment.svg)

**Concept and architecture.** Review does not execute a live infrastructure or Ads change.

**How to read it.** Read the sequence from left to right; each stage preserves the relevant evidence or state. Components: Scenario result; Evidence review; Risk and policy; Independent reviewer; Manual change queue.

**Step-by-step workflow:** Store scenario output and evidence, evaluate policy and proposed mitigation, require independent review tied to current revision, then queue manual handoff.

**How to adapt the current repository:** Reuse policy.py and store.py review/outbox controls. Add advertising change-plan metadata but no Google mutate execution.

**Outputs, failure handling and validation:** Test denied role, stale revision and duplicate queue request; approval only creates reviewed manual proposal.

### 09. Dependency uncertainty

![GraphSimAI: Dependency uncertainty](docs/graphics/google-ads/09-domain-controls.svg)

**Concept and architecture.** Document unknowns and sensitivity; avoid presenting modeled effects as causal.

**How to read it.** Compare the distinct criteria or scenarios; cells are not numerical measurements. Components: Edge weight bounds; Unknown dependency; Concurrent disruption; Measurement lag; Nonlinear response; Confidence limits.

**Step-by-step workflow:** Identify uncertain edge weights, concurrent outages, lag and nonlinear response. Sweep explicit bounds and present outcome ranges and unsupported assumptions.

**How to adapt the current repository:** Extend scenario input contract with parameter ranges and separate evidence quality annotations; don't label model variance as calibrated confidence.

**Outputs, failure handling and validation:** Verify bound ordering, worst-case scenario traceability and no claims of causal certainty.

### 10. Simulation regression

![GraphSimAI: Simulation regression](docs/graphics/google-ads/10-domain-validation.svg)

**Concept and architecture.** Validate conservation and deterministic replay under documented graph semantics.

**How to read it.** Read the sequence from left to right; each stage preserves the relevant evidence or state. Components: Zero perturbation; Single edge fixture; Multiple paths; Cycle / bounds test; Audit replay.

**Step-by-step workflow:** Run zero intervention, one-edge propagation, multi-path fixture, cycle bounds and audit replay; compare exact or tolerance-defined results.

**How to adapt the current repository:** Extend tests with synthetic tracking pipelines and mock Ads reports; compare local/native workflow parity where supported.

**Outputs, failure handling and validation:** Gate on deterministic replay, bounded traversal, correct units and policy checks; no live revenue loss is verified.

## Meta / Facebook engineering — repository-specific visual gallery

**Meta advertiser dependency simulation.** Reuse models.py, store.py, retrieval.py, simulation.py, workflow.py and policy.py. Model explicit advertiser-owned dependencies and hypothetical disruption coefficients, not Meta delivery algorithms.

Independent proposed adaptations; no live Meta integration, official affiliation, internal architecture or measured outcomes claimed. Validate API version, app review, permissions and platform terms before implementing.

### 01. Measurement dependency network

![GraphSimAI: Measurement dependency network](docs/graphics/meta-facebook/01-measurement-dependency-network.svg)

**Concept and step-by-step workflow:** Model how browser/server event ingestion supports measurement and downstream reporting. Edge weights represent supplied impact assumptions.

**Diagram reading guide:** Browser event stream → Event gateway; Server event stream → Event gateway; Event gateway → Conversion report; Conversion report → Budget planner; Conversion report → Revenue dashboard. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Extend typed graph schema with measurement dependency types; store versioned weights and source evidence.

**Expected outputs, failure handling and validation:** Reject invalid weights and unknown links; no private Meta infrastructure mapping.

### 02. Event loss intervention

![GraphSimAI: Event loss intervention](docs/graphics/meta-facebook/02-event-loss-intervention.svg)

**Concept and step-by-step workflow:** Define severity, duration and affected node explicitly. Separate event loss from reporting delay and compile deterministic simulation input.

**Diagram reading guide:** Select event gateway → Specify loss fraction → Specify time window → Pin graph revision → Compile scenario. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse simulation.py intervention contract; add domain-specific delay/loss parameters only after validation.

**Expected outputs, failure handling and validation:** Invalid probability, duration or graph revision rejects run; no real outage is induced.

### 03. Weighted propagation paths

![GraphSimAI: Weighted propagation paths](docs/graphics/meta-facebook/03-weighted-propagation-paths.svg)

**Concept and step-by-step workflow:** Propagate effects across weighted paths, reconcile shared dependencies according to model rules, summarize assumptions and uncertainty.

**Diagram reading guide:** Gateway degradation → Direct reporting impact; Gateway degradation → Delayed measurement; Direct reporting impact → Combined modeled consequence; Delayed measurement → Combined modeled consequence. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse propagation and finance logic; introduce explicit units and avoid double counting measurement versus actual purchase loss.

**Expected outputs, failure handling and validation:** Test diamond graph and zero degradation; report modeled impact only.

### 04. Measurement recovery windows

![GraphSimAI: Measurement recovery windows](docs/graphics/meta-facebook/04-measurement-recovery-windows.svg)

**Concept and step-by-step workflow:** Simulate event delay over explicit time buckets, compare recovered versus permanently missing observations, and preserve baseline assumptions.

**Diagram reading guide:** Healthy window → Hypothetical disruption → Backlog builds → Recovery starts → Catch-up window. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Extend time-window scenario types and reporting latency mapping; use deterministic seeded fixtures.

**Expected outputs, failure handling and validation:** Test zero duration and full catch-up; no calibrated recovery estimate claimed.

### 05. Placement sensitivity scenarios

![GraphSimAI: Placement sensitivity scenarios](docs/graphics/meta-facebook/05-placement-sensitivity-scenarios.svg)

**Concept and step-by-step workflow:** Sweep independently supplied response and disruption assumptions, inspect sensitivity across placement scenarios without claiming auction knowledge.

**Diagram reading guide:** Independent dimensions: Feed exposure proxy; Reels exposure proxy; Message-ad response; Delay assumption; Shared dependency; Downside range. No measured values are implied.

**How to adapt the current repository:** Reuse scenario comparison and history; add explicit placement response coefficients and provenance.

**Expected outputs, failure handling and validation:** All scenarios use same baseline; no observed causal performance or Meta algorithm simulation.

### 06. Scenario evidence and model join

![GraphSimAI: Scenario evidence and model join](docs/graphics/meta-facebook/06-scenario-evidence-and-model-join.svg)

**Concept and step-by-step workflow:** Retrieve related evidence independently of numeric assumptions, validate both, run simulator and replay result before review.

**Diagram reading guide:** What-if request → Retrieve dependency paths; What-if request → Validate model parameters; Retrieve dependency paths → Deterministic simulation; Validate model parameters → Deterministic simulation; Deterministic simulation → Review result. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse workflow.py fan-in/evaluator; add source-qualified Meta reporting context without LLM-generated coefficients.

**Expected outputs, failure handling and validation:** Unsupported parameters and stale evidence refuse output.

### 07. Meta aggregate mapping

![GraphSimAI: Meta aggregate mapping](docs/graphics/meta-facebook/07-meta-aggregate-mapping.svg)

**Concept and step-by-step workflow:** Normalize reporting time, metric definitions, account scope and advertiser service IDs; stage immutable graph snapshot.

**Diagram reading guide:** Authorized Insights → Owned telemetry → Time and account map → Graph projection → Scenario report. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Add a separate read adapter beside neo4j_adapter.py; graph storage remains independent.

**Expected outputs, failure handling and validation:** Reject partial import and mismatched metric grain; no internal platform data.

### 08. Simulation change review

![GraphSimAI: Simulation change review](docs/graphics/meta-facebook/08-simulation-change-review.svg)

**Concept and step-by-step workflow:** Review modeled consequences and constraints, bind decision to revision and export a manual change plan.

**Diagram reading guide:** Hypothesis created → Scenario replayed → Risk reviewed → Independent approval → Manual export. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse policy.py and durable outbox; add advertiser-side proposal types, not Ads write operations.

**Expected outputs, failure handling and validation:** No automatic rollback or bid adjustment; test stale and duplicate reviews.

Official references: [Marketing API](https://developers.facebook.com/docs/marketing-api/) · [Graph API](https://developers.facebook.com/docs/graph-api/overview/) · [Meta developer docs](https://developers.facebook.com/docs/).

## Microsoft / Azure engineering — repository-specific visual gallery

**Azure infrastructure dependency what-if simulation.** Reuse models.py, store.py, retrieval.py, simulation.py, workflow.py and policy.py. Azure inventory and telemetry provide scoped evidence; simulation edge coefficients remain explicit assumptions.

Independent proposed adaptations; no claim of live Microsoft integration, internal architecture, certification or measured results.

### 01. Azure service dependency projection

![GraphSimAI: Azure service dependency projection](docs/graphics/microsoft-azure/01-azure-service-dependency-projection.svg)

**Concept and step-by-step workflow:** Construct reviewed typed dependencies between Azure-hosted services and business metrics. Attach source revision and explicit modeled influence units to each edge.

**Diagram reading guide:** Application gateway → Container service; Container service → Cache; Container service → Database; Cache → Business metric; Database → Business metric. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Extend existing graph schema and import adapter with Azure resource IDs, keeping Neo4j/SQLite or existing persistence unchanged.

**Expected outputs, failure handling and validation:** Validate cycles, weights and endpoint identities; resource containment does not prove runtime dependency.

### 02. Capacity disruption intervention

![GraphSimAI: Capacity disruption intervention](docs/graphics/microsoft-azure/02-capacity-disruption-intervention.svg)

**Concept and step-by-step workflow:** Specify hypothetical degradation fraction or latency perturbation, pin graph and compile structured input. Do not let model invent numerical coefficients.

**Diagram reading guide:** Target resource → Severity and duration; Severity and duration → Pinned topology; Pinned topology → Typed intervention; Typed intervention → Simulation. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse simulation.py explicit intervention contract; add Azure service scenario types with defined units and parameter provenance.

**Expected outputs, failure handling and validation:** Reject unsupported resource or range; no actual load or fault injected.

### 03. Multi-path impact propagation

![GraphSimAI: Multi-path impact propagation](docs/graphics/microsoft-azure/03-multi-path-impact-propagation.svg)

**Concept and step-by-step workflow:** Propagate explicit weights along dependency paths, combine shared effects according to model aggregation rules, preserve uncertainty and avoid double counting.

**Diagram reading guide:** Database degradation → API latency impact; Database degradation → Queue delay impact; API latency impact → Shared downstream effect; Queue delay impact → Shared downstream effect; Shared downstream effect → Modeled report. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse existing deterministic propagation; add Azure-specific scenario fixtures and units for latency, capacity and delay.

**Expected outputs, failure handling and validation:** Test diamond topology, zero perturbation and bounded cycles; no empirical outage forecast.

### 04. Telemetry calibration boundary

![GraphSimAI: Telemetry calibration boundary](docs/graphics/microsoft-azure/04-telemetry-calibration-boundary.svg)

**Concept and step-by-step workflow:** Distinguish observed metric associations from causal estimates, approve coefficients only with documented assumptions or validated experiment, version all inputs.

**Diagram reading guide:** Azure Monitor observations → Assumption review; Approved experiment data → Assumption review; Assumption review → Versioned parameters; Versioned parameters → Model inputs. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Add read-only telemetry adapter and parameter review contract before simulation, retaining existing retrieval/graph logic.

**Expected outputs, failure handling and validation:** Missing evidence remains hypothetical; no claim of learned internal Azure service behavior.

### 05. Scenario comparison and review

![GraphSimAI: Scenario comparison and review](docs/graphics/microsoft-azure/05-scenario-comparison-and-review.svg)

**Concept and step-by-step workflow:** Run alternative hypothetical disruptions using same baseline and specified weights, compare downstream impacts and constraint violations, review assumptions.

**Diagram reading guide:** Pinned baseline → Zone failure hypothesis; Pinned baseline → Capacity reduction hypothesis; Zone failure hypothesis → Compare model outputs; Capacity reduction hypothesis → Compare model outputs; Compare model outputs → Manual review. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse scenario history and policy.py; add Azure architecture scenario labels and manual decision export.

**Expected outputs, failure handling and validation:** No automated failover or deployment; test replay and stale review.

### 06. Simulation reliability validation

![GraphSimAI: Simulation reliability validation](docs/graphics/microsoft-azure/06-simulation-reliability-validation.svg)

**Concept and step-by-step workflow:** Compare exact synthetic results and sensitivity ranges, verify deterministic replay and graph traversal limits independently of optional LLM text.

**Diagram reading guide:** Golden topology → Single-edge fixture; Golden topology → Shared-path fixture; Golden topology → Recovery scenario; Single-edge fixture → Invariant report; Shared-path fixture → Invariant report; Recovery scenario → Invariant report. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Extend current tests with mocked Azure inventory and telemetry; use existing store revision and approval controls.

**Expected outputs, failure handling and validation:** No measured Azure reliability or revenue impact; numerical assumptions fully disclosed.

References: [Azure Resource Graph](https://learn.microsoft.com/en-us/azure/governance/resource-graph/overview) · [Azure Monitor](https://learn.microsoft.com/en-us/azure/azure-monitor/overview) · [Foundry Agent Service](https://learn.microsoft.com/en-us/azure/foundry/agents/overview).

## Amazon / AWS engineering — repository-specific visual gallery

**AWS infrastructure dependency simulation.** Reuse models.py, store.py, retrieval.py, simulation.py, workflow.py and policy.py; AWS inventory supplies context and model coefficients remain explicit assumptions.

Independent adaptation designs; no internal Amazon architecture, live access, deployment or measured outcomes claimed. Verify region, IAM and API compatibility before implementation.

### 01. AWS dependency projection

![GraphSimAI: AWS dependency projection](docs/graphics/amazon-aws/01-aws-dependency-projection.svg)

**Concept and step-by-step workflow:** Represent explicit dependency graph with source ARN, account and version; assign influence weights with declared units.

**Diagram reading guide:** Application load balancer → ECS or EKS service → SQS queue → RDS dependency → Business metric. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Extend typed node/edge schema and store snapshots; optionally evaluate Neptune graph adapter separately from existing persistence.

**Expected outputs, failure handling and validation:** Reject invalid weights and unknown links; resource inventory alone does not prove dependency.

### 02. Hypothetical availability-zone disruption

![GraphSimAI: Hypothetical availability-zone disruption](docs/graphics/amazon-aws/02-hypothetical-availability-zone-disruption.svg)

**Concept and step-by-step workflow:** Compile typed capacity or delay perturbation against reviewed topology; distinguish queue backlog from permanently lost work.

**Diagram reading guide:** Select resource → Specify severity → Specify duration → Pin revision → Compile intervention. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Reuse simulation.py intervention validation and add scenario types with explicit units and allowed ranges.

**Expected outputs, failure handling and validation:** No actual AWS disruption or fault injection; invalid parameters rejected.

### 03. Weighted impact propagation

![GraphSimAI: Weighted impact propagation](docs/graphics/amazon-aws/03-weighted-impact-propagation.svg)

**Concept and step-by-step workflow:** Propagate explicit weights along bounded paths, reconcile shared edges according to model rules and compare baseline.

**Diagram reading guide:** Degraded component → Direct impact paths → Shared dependency paths → Combine modeled effects → Conditional outcome. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Reuse deterministic propagation logic; add latency and queue-delay fixtures without mixing units or double counting.

**Expected outputs, failure handling and validation:** Test diamond graph and zero intervention; no calibrated outage prediction.

### 04. Telemetry and parameter review

![GraphSimAI: Telemetry and parameter review](docs/graphics/amazon-aws/04-telemetry-and-parameter-review.svg)

**Concept and step-by-step workflow:** Distinguish observations from causal effect; document source and uncertainty for every modeled coefficient.

**Diagram reading guide:** CloudWatch observations → Approved experiment data → Assumption check → Versioned coefficients → Scenario inputs. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Add read-only CloudWatch adapter beside graph store; preserve explicit model parameters rather than learn from arbitrary LLM text.

**Expected outputs, failure handling and validation:** Missing data stays hypothetical; no internal AWS service behavior inferred.

### 05. Recovery scenario comparison

![GraphSimAI: Recovery scenario comparison](docs/graphics/amazon-aws/05-recovery-scenario-comparison.svg)

**Concept and step-by-step workflow:** Run hypothetical alternatives on same baseline, compare sensitivity and constraint violations, record exact parameters.

**Diagram reading guide:** Pinned baseline → Zone-loss scenario → Capacity reduction scenario → Compare modeled outputs → Review proposal. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Reuse scenario history and policy.py review boundary; add AWS availability architecture labels and manual export.

**Expected outputs, failure handling and validation:** No automatic failover or scaling; stale review rejected.

### 06. Simulation replay tests

![GraphSimAI: Simulation replay tests](docs/graphics/amazon-aws/06-simulation-replay-tests.svg)

**Concept and step-by-step workflow:** Verify deterministic replay, graph bounds and units; run fixed parameter sweeps and compare exact fixture outputs.

**Diagram reading guide:** Synthetic graph → Single edge → Shared paths → Recovery assumption → Invariant report. Arrows describe processing order; parallel tasks and alternatives follow the workflow explanation.

**How to adapt the current repository:** Extend current tests with mock inventory and telemetry; evaluate optional Neptune adapter independently.

**Expected outputs, failure handling and validation:** No actual availability improvement or AWS benchmark claimed.

References: [Bedrock Knowledge Bases](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base.html) · [Neptune Analytics](https://docs.aws.amazon.com/neptune-analytics/latest/userguide/what-is-neptune-analytics.html) · [AgentCore](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/).

## Netflix engineering — repository-specific visual gallery

**Streaming capacity and failure what-if modeling.** Reuse graphsim/demo.py, typed weighted dependencies, deterministic propagation and governed scenario review. Treat all service coefficients as explicit assumptions.

Independent proposed adaptations inspired by public engineering writing; no private Netflix access, deployed integration, certification or measured results. Examples use fictional or appropriately licensed data.

### 01. Playback dependency model

![GraphSimAI: Playback dependency model](docs/graphics/netflix/01-playback-dependency-model.svg)

**Concept and step-by-step architecture:** Model reviewed dependencies between startup control plane, origin and caching layers; define weight units and separate structural dependency from quantified effect.

**Diagram reading guide:** Client session → Control-plane service; Control-plane service → Manifest origin; Control-plane service → Cache path; Manifest origin → QoE metric; Cache path → QoE metric. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Extend existing graph schema with fictional streaming services and playback metric nodes; reuse scenario inputs and snapshot versioning.

**Expected outputs, failure handling and validation:** Validate edge direction and units; no inferred Netflix internal network.

### 02. Cache degradation intervention

![GraphSimAI: Cache degradation intervention](docs/graphics/netflix/02-cache-degradation-intervention.svg)

**Concept and step-by-step architecture:** Specify hypothetical cache degradation, duration and origin headroom, compile scenario and propagate only supplied coefficients. No real cache traffic generated.

**Diagram reading guide:** Pinned topology → Cache hit-rate assumption; Pinned topology → Origin capacity assumption; Cache hit-rate assumption → Typed intervention; Origin capacity assumption → Typed intervention; Typed intervention → Simulation. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse deterministic simulation; add explicit cache/latency parameters and units, keep numeric assumptions outside LLM.

**Expected outputs, failure handling and validation:** Test zero degradation and invalid range; no calibrated outage forecast.

### 03. Shared origin capacity propagation

![GraphSimAI: Shared origin capacity propagation](docs/graphics/netflix/03-shared-origin-capacity-propagation.svg)

**Concept and step-by-step architecture:** Propagate along weighted paths and combine shared downstream influence under explicit aggregation rule; prevent duplicate counting of sessions.

**Diagram reading guide:** Origin slowdown → Playback path A; Origin slowdown → Playback path B; Playback path A → Shared downstream QoE; Playback path B → Shared downstream QoE; Shared downstream QoE → Modeled impact. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse propagation engine and scenario evaluator; add diamond-topology synthetic fixture and explicit aggregation semantics.

**Expected outputs, failure handling and validation:** Test zero perturbation, bounded cycles and shared dependencies; result conditional.

### 04. Live-event demand stress test

![GraphSimAI: Live-event demand stress test](docs/graphics/netflix/04-live-event-demand-stress-test.svg)

**Concept and step-by-step architecture:** Compare hypothetical demand levels with same topology and stated capacity/queue model, inspect modeled latency and constraint violations; no claim of real live event forecasting.

**Diagram reading guide:** Baseline demand → Moderate surge; Baseline demand → High surge; Moderate surge → Capacity and queue assumptions; High surge → Capacity and queue assumptions; Capacity and queue assumptions → Sensitivity report. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Extend scenario model with bounded demand and capacity coefficients, document any new queue model before relying on it.

**Expected outputs, failure handling and validation:** Reject unsupported units and distinguish modeled delay from measured playback.

### 05. Regional failover alternatives

![GraphSimAI: Regional failover alternatives](docs/graphics/netflix/05-regional-failover-alternatives.svg)

**Concept and step-by-step architecture:** Simulate alternatives under explicit traffic conservation and spare-capacity assumptions, evaluate risks before independent review.

**Diagram reading guide:** Pinned region model → No intervention; Pinned region model → Shift traffic proposal; No intervention → Capacity checks; Shift traffic proposal → Capacity checks; Capacity checks → Compared consequences. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse scenario comparison and policy review; introduce region resource references and manual proposal only.

**Expected outputs, failure handling and validation:** No automated traffic shift or live cloud action; test capacity violations.

### 06. Simulation assumption governance

![GraphSimAI: Simulation assumption governance](docs/graphics/netflix/06-simulation-assumption-governance.svg)

**Concept and step-by-step architecture:** Keep observations separate from coefficients, replay deterministic result and review uncertainty; record exact version of model and assumptions.

**Diagram reading guide:** Observed synthetic telemetry → Replay and sensitivity; Approved coefficients → Replay and sensitivity; Replay and sensitivity → Independent decision; Independent decision → Versioned export. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse graph history and approval ledger; add source lineage for parameter revisions and synthetic playback metrics.

**Expected outputs, failure handling and validation:** No actual Netflix performance claim; test stale version and deterministic replay.

Public inspiration: [Netflix Technology Blog](https://netflixtechblog.com/from-silos-to-service-topology-why-netflix-built-a-real-time-service-map-0165ba13a7bc). The diagrams are independent application proposals, not a reproduction of Netflix's architecture.
