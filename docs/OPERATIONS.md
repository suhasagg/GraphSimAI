# Operations, threat model and readiness

## Safety model

- API keys map to a tenant, actor and role. All reads and mutations include the authenticated tenant in SQL predicates. A caller cannot specify a different tenant. Use separate credentials for analysts, reviewers and administrators. Authentication is intentionally minimal API-key RBAC; replace with enterprise OIDC/SAML and lifecycle-managed identities before exposing publicly.
- Approval and queue transitions serialize with graph ingestion in the same tenant (SQLite writer transaction or PostgreSQL transaction advisory lock). Historical simulations are useful for investigation but cannot be approved if stale. Queueing is idempotent; approved intent and outbox insertion share a transaction. A later snapshot can make queued intents obsolete; any future worker MUST revalidate revision, policy and authorization before execution.
- The policy does not trust LLM prose. The LLM may propose scenario fields and select advisory actions but cannot approve or queue them. The numeric engine is deterministic. Graph input and model output are untrusted; never execute generated Cypher, commands or tools. Evidence is an asserted source identifier, not a guarantee of truth. The evaluator checks paths and deterministic replay, not truthfulness of underlying inputs.
- TLS termination, request size/rate limits, key rotation, secret manager, database isolation at infrastructure layer, audit retention and backups are deployment responsibilities. Audit entries are append-only in the application, not cryptographically tamper-proof. Configure trusted provider endpoints and permissions; do not send regulated data without authorization.

## Before a real production rollout

1. Lock dependency versions, run SCA/SAST, build an SBOM and scan images; use signed pinned images and upgrade process.
2. Run PostgreSQL concurrency/transaction integration tests and native LangGraph parity; validate Neo4j and MCP against installed SDK versions. Verify browser UI and load limits with realistic data. Establish provider budget and timeouts.
3. Implement OIDC, tenant-scoped database RLS, rate limiting, circuit breakers, connection pools, migration/version tooling and alerting. The present SQL adapter opens connections per operation. Use reverse proxy TLS and an API gateway.
4. Implement telemetry/metrics and tracing, backup/restore tests, retention policies, and service-level objectives. No Kafka ingestion, Kubernetes deployment, OpenTelemetry instrumentation or cloud discovery connectors are currently included. Ingest validated snapshots through REST or build source connectors.
5. If real cloud execution is necessary, implement an isolated worker using provider-specific least-privilege credentials, revalidation, dry runs, per-action idempotency, change approval, rollback and reconciliation. Outbox table is durable but no consumer is included. Do not interpret a queued plan as a successfully executed change.
6. Calibrate graph weights from observed incidents; validate against held-out outcomes, quantify uncertainty and model recovery/temporal dynamics. This implementation is an interpretable what-if model, not a validated forecasting system or probabilistic causal engine. Temporal snapshots track ingestion time, not bitemporal business-effective history.
7. Replace hash embeddings with approved semantic embeddings and indexed retrieval if needed. Neo4j is a graph projection, not the active retrieval backend. A real multi-cloud enterprise rollout requires scale tests and source reconciliation.

## Data recovery

Back up the SQL database as the authoritative source; Neo4j projections can be reconstructed from snapshots. Restore in an isolated environment and confirm tenant separation and audit continuity. Do not delete snapshots referenced by runs. For local mode stop API before copying SQLite or use the SQLite backup API.
