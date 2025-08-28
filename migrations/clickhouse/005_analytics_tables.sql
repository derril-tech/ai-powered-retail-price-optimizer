-- Daily Metrics Table
CREATE TABLE IF NOT EXISTS daily_metrics (
    organization_id String,
    date Date,
    metric_type String,
    order_count UInt32,
    total_revenue Float64,
    avg_order_value Float64,
    unique_customers UInt32,
    total_recommendations UInt32,
    approved_recommendations UInt32,
    rejected_recommendations UInt32,
    avg_profit_improvement Float64,
    avg_confidence Float64,
    total_publishes UInt32,
    successful_publishes UInt32,
    failed_publishes UInt32,
    avg_price_change Float64,
    total_price_impact Float64,
    total_experiments UInt32,
    active_experiments UInt32,
    completed_experiments UInt32,
    avg_products_per_experiment Float64,
    created_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(date)
ORDER BY (organization_id, date, metric_type)
TTL date + INTERVAL 2 YEAR;

-- KPI Snapshots Table
CREATE TABLE IF NOT EXISTS kpi_snapshots (
    organization_id String,
    job_id String,
    period String,
    start_date DateTime,
    end_date DateTime,
    kpis String, -- JSON string containing KPI data
    calculated_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(calculated_at)
ORDER BY (organization_id, calculated_at, job_id)
TTL calculated_at + INTERVAL 1 YEAR;

-- Cohort Analysis Table
CREATE TABLE IF NOT EXISTS cohort_analysis (
    organization_id String,
    job_id String,
    cohort_data String, -- JSON string containing cohort data
    calculated_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(calculated_at)
ORDER BY (organization_id, calculated_at, job_id)
TTL calculated_at + INTERVAL 1 YEAR;

-- Seasonality Analysis Table
CREATE TABLE IF NOT EXISTS seasonality_analysis (
    organization_id String,
    job_id String,
    seasonality_data String, -- JSON string containing seasonality data
    calculated_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(calculated_at)
ORDER BY (organization_id, calculated_at, job_id)
TTL calculated_at + INTERVAL 1 YEAR;

-- Materialized view for daily KPI summaries
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_kpi_summaries
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(date)
ORDER BY (organization_id, date)
AS SELECT
    organization_id,
    date,
    sum(order_count) as total_orders,
    sum(total_revenue) as total_revenue,
    avg(avg_order_value) as avg_order_value,
    sum(unique_customers) as total_unique_customers,
    sum(total_recommendations) as total_recommendations,
    sum(approved_recommendations) as total_approved_recommendations,
    sum(total_publishes) as total_publishes,
    sum(successful_publishes) as total_successful_publishes,
    sum(total_experiments) as total_experiments
FROM daily_metrics
GROUP BY organization_id, date;

-- Materialized view for weekly KPI summaries
CREATE MATERIALIZED VIEW IF NOT EXISTS weekly_kpi_summaries
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(toStartOfWeek(date))
ORDER BY (organization_id, toStartOfWeek(date))
AS SELECT
    organization_id,
    toStartOfWeek(date) as week_start,
    sum(order_count) as total_orders,
    sum(total_revenue) as total_revenue,
    avg(avg_order_value) as avg_order_value,
    sum(unique_customers) as total_unique_customers,
    sum(total_recommendations) as total_recommendations,
    sum(approved_recommendations) as total_approved_recommendations,
    sum(total_publishes) as total_publishes,
    sum(successful_publishes) as total_successful_publishes,
    sum(total_experiments) as total_experiments
FROM daily_metrics
GROUP BY organization_id, toStartOfWeek(date);

-- Materialized view for monthly KPI summaries
CREATE MATERIALIZED VIEW IF NOT EXISTS monthly_kpi_summaries
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(toStartOfMonth(date))
ORDER BY (organization_id, toStartOfMonth(date))
AS SELECT
    organization_id,
    toStartOfMonth(date) as month_start,
    sum(order_count) as total_orders,
    sum(total_revenue) as total_revenue,
    avg(avg_order_value) as avg_order_value,
    sum(unique_customers) as total_unique_customers,
    sum(total_recommendations) as total_recommendations,
    sum(approved_recommendations) as total_approved_recommendations,
    sum(total_publishes) as total_publishes,
    sum(successful_publishes) as total_successful_publishes,
    sum(total_experiments) as total_experiments
FROM daily_metrics
GROUP BY organization_id, toStartOfMonth(date);

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_daily_metrics_org_date ON daily_metrics (organization_id, date) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_daily_metrics_type ON daily_metrics (metric_type) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_kpi_snapshots_org_date ON kpi_snapshots (organization_id, calculated_at) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_cohort_analysis_org_date ON cohort_analysis (organization_id, calculated_at) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_seasonality_analysis_org_date ON seasonality_analysis (organization_id, calculated_at) TYPE minmax GRANULARITY 4;
