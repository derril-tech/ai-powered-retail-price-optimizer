# Architecture — AI-Powered Retail Price Optimizer

## Topology
- **Frontend/BFF**: Next.js 14 (Vercel). Server Actions for presigned uploads; SSR/ISR for reports.
- **API Gateway**: NestJS (Node 20) — REST `/v1` + WebSocket; OpenAPI 3.1; Zod/AJV; RBAC (Casbin); RLS; rate limits; Idempotency-Key; Request-ID.
- **Workers (Python 3.11 + FastAPI)**
  - `ingest-worker` (commerce/CSV/competitor feeds)
  - `feature-worker` (joins, lags, seasonality, promo flags)
  - `elasticity-worker` (**EconML/DoWhy** Double ML)
  - `demand-worker` (LightGBM/XGBoost; PDP/ICE export)
  - `optimizer-worker` (**OR-Tools**; guardrails; CI/flags)
  - `publish-worker` (Shopify/BigCommerce APIs; rollback)
  - `sim-worker` (what-if grids; tornado)
  - `report-worker` (PDF/CSV/JSON)
  - `analytics-worker` (ClickHouse rollups)
- **Event Bus**: NATS — `ingest.*`, `features.make`, `model.elasticity`, `model.demand`, `optimize.run`, `publish.*`, `report.make`.
- **Datastores**
  - **Postgres 16**: tenancy, catalog, constraints, recs/approvals/publishes, experiments.
  - **ClickHouse**: orders/prices/inventory events & KPI rollups.
  - **Redis**: cache/session/tokens; job progress.
  - **S3/R2**: datasets, exports, model artifacts.

## Data Model (high level)
- Tenancy: `orgs`, `users`, `memberships` (RLS by `org_id`).
- Catalog: `products`, `variants`, `channels`.
- History: `prices`, `inventory`, `orders`, `competitors`.
- Modeling: `elasticities` (own + sigma, cross JSON), `demand_models`.
- Guardrails: `constraints` (floor/ceiling/MAP/min_margin/tick/region).
- Recs/Flow: `recommendations` (draft→published), `approvals`, `publishes`, `experiments`.
- **Invariants**: currency per channel; costs required before publish; MAP & min-margin enforced in optimizer; audit every change.

## Public API (REST/WebSocket)
- **Connectors**: `POST /connectors`, `POST /connectors/:id/sync`.
- **Imports**: `POST /imports/{prices|orders|inventory|competitors}` (CSV/Parquet).
- **Modeling**: `POST /model/elasticity/retrain`, `POST /model/demand/retrain`.
- **Optimize**: `POST /optimize`, `GET /recommendations?status=...`.
- **Approve/Publish**: `POST /recommendations/:id/approve`, `POST /publish`, `POST /rollback`.
- **Experiments** (post-MVP light): `POST /experiments`, `GET /experiments/:id/results`.
- **Analytics/Reports**: `GET /analytics/kpis`, `POST /reports/monthly`.
- **WS**: `org:{id}:jobs`, `publish:{id}:status`, `experiment:{id}:metrics`.

## Pipelines
1. **Ingest** → validate & persist (Postgres) + append events (ClickHouse).
2. **Feature Engineering** → panel with lags, seasonality, promos, competitor index.
3. **Elasticity** → Double ML per SKU; cluster fallback; write `elasticities`.
4. **Demand** → GBDT fit; store metrics + artifacts.
5. **Optimization** → per-SKU OR-Tools with guardrails; CI bands + reason codes → `recommendations`.
6. **Approval & Publish** → diff view → publish to Shopify → verify → `publishes` + audit.
7. **Reporting** → KPIs & PDFs; ClickHouse rollups.

## Realtime
- WS/SSE progress for optimize/publish jobs; notifications for MAP breaches and invalid constraints.

## Caching & Performance
- Redis: feature dictionaries & last recs; connector tokens; rate limiters.
- ClickHouse: materialized views for KPI dashboards; pre-aggregations by day/channel/category.
- Batch publish with retry/backoff; partial rollback support.

## Security & Compliance
- TLS/HSTS/CSP; KMS-wrapped secrets; Postgres RLS; S3 signed URLs.
- Audit trail on modeling/optimization/publish; MAP/legal guardrails; DSR endpoints; retention policies.
- SSO/SAML/OIDC; SCIM (post-MVP optional).

## SLOs
- End-to-recommendation: **< 12 min p95** (full) / **< 90 s p95** (incremental).
- Publish success **≥ 99%**; rollback **< 30 s p95**.
- Dashboard p95 **< 400 ms** (cached); 5xx **< 0.5%/1k**.
