# Project Plan — AI-Powered Retail Price Optimizer

## Current Goal
Ship an MVP that ingests commerce data, **learns price elasticities & demand**, computes **guardrailed price recommendations**, and lets planners **approve & publish** to one channel with **impact monitoring**.

## MVP Scope (Vertical Slice)
1. **Data Ingest**
   - Shopify connector + CSV imports (prices, orders, inventory, competitors).
   - Currency normalization; product/variant catalog sync.
2. **Features**
   - Panel dataset with lags, promos, seasonality (dow/woY), competitor price index.
3. **Modeling**
   - Own-price elasticity via **Double ML (EconML)** per SKU (cluster fallback).
   - Demand model baseline: LightGBM/XGBoost; diagnostics (PDP/ICE).
4. **Optimization**
   - Profit objective per SKU: `(price − cost) × demand(price)`.
   - **Guardrails**: floors/ceilings, MAP, min margin%, tick size; daily change cap.
   - **OR-Tools** per-SKU solver first; CI bands + reason codes.
5. **Workflow**
   - Draft → review → approve → **publish to Shopify** → verify → rollback.
6. **Scenarios**
   - ✅ Grid what-if & tornado sensitivity for selected SKUs.
7. **Analytics**
   - Uplift vs baseline (revenue/margin), recommendation coverage, MAP compliance.
8. **Reports/Exports**
   - CSV/XLSX price lists; PDF business review; JSON bundle.
9. **Security & Compliance**
   - ✅ RLS tests, secrets access controls, CORS/CSRF/CSP protection.

## Build Strategy
- **FE**: Next.js 14 (React 18, TS), **MUI** + Tailwind, Recharts; TanStack Query; WS for job progress.
- **API**: NestJS `/v1` + WebSocket; OpenAPI 3.1; Zod/AJV; RBAC (Casbin); RLS; Problem+JSON; Idempotency-Key; Request-ID.
- **Workers (Py 3.11)**: `ingest`, `feature`, `elasticity` (EconML), `demand` (GBDT), `optimizer` (OR-Tools), `publish` (Shopify), `report`, `analytics`.
- **Data**: Postgres 16 (catalog/constraints/recs/approvals), **ClickHouse** (events/metrics), Redis (cache), S3/R2 (datasets/exports).
- **Bus**: NATS subjects `ingest.*`, `features.make`, `model.elasticity`, `model.demand`, `optimize.run`, `publish.*`, `report.make`.
- **Obs/Sec**: OTel→Prom/Grafana; Sentry; KMS secrets; RLS; audit trail; MAP enforcement.

## Milestones
- **M0 (wk1)**: ✅ Monorepo, CI/CD, envs, base schema.
- **M1 (wk2)**: Connectors + CSV imports; catalog & history views.
- **M2 (wk3-4)**: Feature pipeline + elasticity (own) + demand baseline.
- **M3 (wk5)**: Optimizer v1 (per-SKU), guardrails, CI bands.
- **M4 (wk6)**: Approvals + Shopify publish + rollback.
- **M5 (wk7)**: Scenarios + dashboards + PDF/CSV exports.
- **M6 (wk8)**: Hardening, auth/RBAC/i18n, MAP tests, SLO gates.

## Non-Goals (MVP)
- Cross-elasticities global optimizer, Bayesian fine-tuning (BoTorch), multi-marketplace publish, bandits, ORG-wide CVaR.

## Success Criteria
- **10k SKUs** incremental optimize **< 90s p95**; full retrain **< 12 min p95**.
- Publish success **≥ 99%**; rollback **< 30s p95**.
- Measured **gross profit uplift +5–12%** on pilot cohorts within 8 weeks (with matched controls).
