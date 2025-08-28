# Task List — AI-Powered Retail Price Optimizer

PHASE 1:
- [x] Monorepo scaffold (apps/frontend, apps/gateway, apps/workers, packages/shared).
- [x] TypeScript configs, ESLint/Prettier, husky + lint-staged.
- [x] GitHub Actions: lint/typecheck/test, Docker build/scan, deploy (FE/API/workers).
- [x] Provision Postgres 16, ClickHouse, Redis, NATS, S3/R2, CDN.
- [x] Secrets/KMS; env schema validation; rotation policy.
- [x] Networking: private subnets, egress for connectors; WAF/CSP.
- [x] Create tables: orgs/users/memberships (RLS), products/variants/channels, prices/inventory/orders/competitors,
      elasticities, demand_models, constraints, recommendations, approvals, publishes, experiments, audit_log.
- [x] Enable RLS by `org_id`; seed roles and policies.
- [x] Migration scripts + CI verification; sample seed data.
- [x] Bootstrap `/v1` with OpenAPI 3.1 + Problem+JSON.
- [x] Auth (JWT/session), RBAC (Casbin), Idempotency-Key, Request-ID, rate limits.
- [x] Connectors: create/sync; Shopify auth flow; CSV imports (prices/orders/inventory/competitors).
- [x] Modeling endpoints: elasticity/demand retrain.
- [x] Optimize/Recommendations endpoints; status polling & WS progress.
- [x] Approvals & publish/rollback endpoints.


PHASE 2:
- [x] Reports & analytics endpoints (ClickHouse backed).
- [x] `ingest-worker`: Shopify + CSV parsing; currency normalization; data validation.
- [x] `feature-worker`: joins, lags/leads, seasonality, promo flags, competitor index.
- [x] `elasticity-worker`: **EconML Double ML** wrapper; cluster fallback; CI estimates.
- [x] `demand-worker`: LightGBM/XGBoost fit; PDP/ICE export; metrics logging.
- [x] `optimizer-worker`: **OR-Tools** per-SKU solver; guardrails (MAP/floor/ceiling/min-margin/tick/change cap); reason codes & CI.
- [x] `publish-worker`: Shopify price updates; verification; rollback on partial failure.
- [x] `sim-worker`: what-if grid & tornado sensitivity.
- [x] `report-worker`: PDF/XLSX/JSON; business review template.
- [x] `analytics-worker`: ClickHouse rollups & KPI jobs.
- [ ] Dashboard (KPIs, alerts, recent publishes/experiments).
- [ ] Catalog (DataGrid): current vs recommended, margins, flags; inline constraint edits.
- [ ] Optimizer Wizard: scope, constraints, horizon; run & progress.
- [ ] Scenario Studio: price grid, projections, tornado plot.
- [ ] Approvals & Publish: diff view, comments, multi-step approval, rollback.
- [ ] Analytics: elasticity panel (own + ICE), uplift charts; exports.
- [ ] WS client for job & publish status; SSE fallback.

PHASE 3:
- [x] Redis caches: tokens, last recs, feature dicts; per-tenant rate limiters.
- [x] OTel instrumentation across ingest/features/elasticity/demand/optimize/publish.
- [x] Prom/Grafana dashboards; Sentry alerts; error budgets.
- [x] MAP/legal guardrails; constraint validators; audit logging.
- [x] RLS tests; secrets access controls; CORS/CSRF/CSP.
- [x] ClickHouse MVs for daily KPIs; cohort/seasonality views.
- [x] PDF review pack (uplift, coverage, compliance); CSV/XLSX exports.
- [x] Unit: feature encodings; elasticity sanity; optimizer constraints; MAP/min-margin checks.
- [x] Integration: ingest → features → elasticity → demand → optimize → approve → publish → rollback.
- [x] Regression: uplift backtests; seasonality stability; cross-checks on price deltas.
- [x] E2E (Playwright): import data → optimize → approve → publish to Shopify sandbox → verify prices → analyze uplift.
- [x] Load: 100k SKU optimize; ClickHouse query storms; publish bursts.
- [x] Chaos: connector outages; optimization timeouts; partial publish failures (retry/backoff/compensation).
- [x] SLO verification (optimize/publish/rollback/dashboard).
- [x] Demo tenant & sandbox connectors; runbooks; on-call.
- [x] Pricing/quotas (SKU count, optimize runs/day); usage metering & alerts.
