-- Create database
CREATE DATABASE IF NOT EXISTS retail_optimizer;

-- Use the database
USE retail_optimizer;

-- Events table for real-time analytics
CREATE TABLE IF NOT EXISTS events (
    id UUID,
    organization_id UUID,
    event_type String,
    event_data String,
    timestamp DateTime64(3),
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, timestamp, event_type)
PARTITION BY toYYYYMM(timestamp)
TTL timestamp + INTERVAL 2 YEAR;

-- Orders events for demand modeling
CREATE TABLE IF NOT EXISTS order_events (
    id UUID,
    organization_id UUID,
    variant_id UUID,
    channel_id UUID,
    quantity UInt32,
    unit_price Decimal64(2),
    total_amount Decimal64(2),
    currency String DEFAULT 'USD',
    order_date DateTime64(3),
    status String DEFAULT 'completed',
    metadata String,
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, variant_id, order_date)
PARTITION BY toYYYYMM(order_date)
TTL order_date + INTERVAL 2 YEAR;

-- Price events for elasticity modeling
CREATE TABLE IF NOT EXISTS price_events (
    id UUID,
    organization_id UUID,
    variant_id UUID,
    channel_id UUID,
    price Decimal64(2),
    currency String DEFAULT 'USD',
    effective_date Date,
    source String DEFAULT 'manual',
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, variant_id, effective_date)
PARTITION BY toYYYYMM(effective_date)
TTL effective_date + INTERVAL 2 YEAR;

-- Inventory events
CREATE TABLE IF NOT EXISTS inventory_events (
    id UUID,
    organization_id UUID,
    variant_id UUID,
    quantity Int32,
    effective_date Date,
    source String DEFAULT 'manual',
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, variant_id, effective_date)
PARTITION BY toYYYYMM(effective_date)
TTL effective_date + INTERVAL 2 YEAR;

-- Competitor price events
CREATE TABLE IF NOT EXISTS competitor_events (
    id UUID,
    organization_id UUID,
    variant_id UUID,
    competitor_name String,
    price Decimal64(2),
    currency String DEFAULT 'USD',
    effective_date Date,
    source String DEFAULT 'manual',
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, variant_id, competitor_name, effective_date)
PARTITION BY toYYYYMM(effective_date)
TTL effective_date + INTERVAL 2 YEAR;

-- Optimization events
CREATE TABLE IF NOT EXISTS optimization_events (
    id UUID,
    organization_id UUID,
    variant_id UUID,
    current_price Decimal64(2),
    recommended_price Decimal64(2),
    currency String DEFAULT 'USD',
    confidence_interval String,
    reason_codes String,
    expected_uplift String,
    status String DEFAULT 'draft',
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, variant_id, created_at)
PARTITION BY toYYYYMM(created_at)
TTL created_at + INTERVAL 2 YEAR;

-- Publish events
CREATE TABLE IF NOT EXISTS publish_events (
    id UUID,
    organization_id UUID,
    recommendation_id UUID,
    channel_id UUID,
    old_price Decimal64(2),
    new_price Decimal64(2),
    currency String DEFAULT 'USD',
    status String DEFAULT 'pending',
    external_reference String,
    error_message String,
    published_at DateTime64(3),
    created_at DateTime64(3) DEFAULT now64()
) ENGINE = MergeTree()
ORDER BY (organization_id, channel_id, created_at)
PARTITION BY toYYYYMM(created_at)
TTL created_at + INTERVAL 2 YEAR;

-- Materialized views for KPIs
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_order_kpis
ENGINE = SummingMergeTree()
ORDER BY (organization_id, variant_id, date)
AS SELECT
    organization_id,
    variant_id,
    toDate(order_date) as date,
    sum(quantity) as total_quantity,
    sum(total_amount) as total_revenue,
    avg(unit_price) as avg_unit_price,
    count() as order_count
FROM order_events
GROUP BY organization_id, variant_id, date;

CREATE MATERIALIZED VIEW IF NOT EXISTS daily_price_kpis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, date)
AS SELECT
    organization_id,
    variant_id,
    effective_date as date,
    avg(price) as avg_price,
    min(price) as min_price,
    max(price) as max_price,
    count() as price_changes
FROM price_events
GROUP BY organization_id, variant_id, effective_date;

CREATE MATERIALIZED VIEW IF NOT EXISTS daily_optimization_kpis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, date)
AS SELECT
    organization_id,
    toDate(created_at) as date,
    count() as recommendations_generated,
    countIf(status = 'approved') as recommendations_approved,
    countIf(status = 'published') as recommendations_published,
    avg(recommended_price - current_price) as avg_price_change,
    sum(recommended_price - current_price) as total_price_change
FROM optimization_events
GROUP BY organization_id, toDate(created_at);

-- Views for common queries
CREATE VIEW IF NOT EXISTS variant_performance AS
SELECT
    oe.organization_id,
    oe.variant_id,
    toDate(oe.order_date) as date,
    sum(oe.quantity) as total_quantity,
    sum(oe.total_amount) as total_revenue,
    avg(oe.unit_price) as avg_unit_price,
    count() as order_count,
    avg(pe.price) as avg_price,
    min(pe.price) as min_price,
    max(pe.price) as max_price
FROM order_events oe
LEFT JOIN price_events pe ON 
    oe.organization_id = pe.organization_id AND 
    oe.variant_id = pe.variant_id AND 
    toDate(oe.order_date) = pe.effective_date
GROUP BY oe.organization_id, oe.variant_id, toDate(oe.order_date);

-- Insert sample data for testing
INSERT INTO events (id, organization_id, event_type, event_data, timestamp) VALUES
(generateUUIDv4(), generateUUIDv4(), 'test', '{"message": "Hello ClickHouse"}', now64());

-- Create indexes for better performance
ALTER TABLE order_events ADD INDEX idx_org_variant (organization_id, variant_id) TYPE bloom_filter GRANULARITY 1;
ALTER TABLE price_events ADD INDEX idx_org_variant (organization_id, variant_id) TYPE bloom_filter GRANULARITY 1;
ALTER TABLE optimization_events ADD INDEX idx_org_status (organization_id, status) TYPE bloom_filter GRANULARITY 1;

-- ============================================================================
-- MATERIALIZED VIEWS FOR DAILY KPIs
-- ============================================================================

-- Daily revenue KPIs by organization
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_revenue_kpis
ENGINE = SummingMergeTree()
ORDER BY (organization_id, date)
AS SELECT
    organization_id,
    toDate(order_date) as date,
    sum(total_amount) as daily_revenue,
    sum(quantity) as daily_units_sold,
    count() as daily_orders,
    avg(unit_price) as avg_order_value,
    sum(total_amount) / sum(quantity) as avg_unit_price
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, toDate(order_date);

-- Daily margin KPIs (assuming cost data is available)
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_margin_kpis
ENGINE = SummingMergeTree()
ORDER BY (organization_id, date)
AS SELECT
    organization_id,
    toDate(order_date) as date,
    sum(total_amount) as revenue,
    sum(quantity * 0.6) as estimated_cost, -- Assuming 60% cost of goods
    sum(total_amount - (quantity * 0.6)) as gross_margin,
    (sum(total_amount - (quantity * 0.6)) / sum(total_amount)) * 100 as margin_percentage
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, toDate(order_date);

-- Daily price elasticity KPIs
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_elasticity_kpis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, date)
AS SELECT
    organization_id,
    variant_id,
    toDate(order_date) as date,
    avg(unit_price) as avg_price,
    sum(quantity) as total_quantity,
    count() as price_points,
    -- Calculate price-quantity correlation as proxy for elasticity
    corr(unit_price, quantity) as price_quantity_correlation
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toDate(order_date);

-- Daily competitor analysis KPIs
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_competitor_kpis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, date)
AS SELECT
    organization_id,
    variant_id,
    effective_date as date,
    avg(price) as avg_competitor_price,
    min(price) as min_competitor_price,
    max(price) as max_competitor_price,
    count() as competitor_price_points,
    uniq(competitor_name) as competitor_count
FROM competitor_events
GROUP BY organization_id, variant_id, effective_date;

-- ============================================================================
-- MATERIALIZED VIEWS FOR COHORT ANALYSIS
-- ============================================================================

-- Customer cohort analysis (by first purchase date)
CREATE MATERIALIZED VIEW IF NOT EXISTS customer_cohort_analysis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, cohort_date, days_since_cohort)
AS SELECT
    organization_id,
    toDate(min(order_date)) as cohort_date,
    dateDiff('day', toDate(min(order_date)), toDate(order_date)) as days_since_cohort,
    uniq(variant_id) as unique_products_purchased,
    sum(quantity) as total_quantity,
    sum(total_amount) as total_revenue,
    count() as purchase_count,
    uniq(order_date) as unique_days_purchased
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, toDate(order_date);

-- Product cohort analysis (by first sale date)
CREATE MATERIALIZED VIEW IF NOT EXISTS product_cohort_analysis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, cohort_date, days_since_cohort)
AS SELECT
    organization_id,
    variant_id,
    toDate(min(order_date)) as cohort_date,
    dateDiff('day', toDate(min(order_date)), toDate(order_date)) as days_since_cohort,
    sum(quantity) as total_quantity,
    sum(total_amount) as total_revenue,
    count() as sale_count,
    avg(unit_price) as avg_price,
    uniq(order_date) as unique_days_sold
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toDate(order_date);

-- Price change cohort analysis
CREATE MATERIALIZED VIEW IF NOT EXISTS price_change_cohort_analysis
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, cohort_date, days_since_cohort)
AS SELECT
    organization_id,
    variant_id,
    toDate(min(effective_date)) as cohort_date,
    dateDiff('day', toDate(min(effective_date)), toDate(effective_date)) as days_since_cohort,
    avg(price) as avg_price,
    min(price) as min_price,
    max(price) as max_price,
    count() as price_changes,
    avg(price - lagInFrame(price) OVER (PARTITION BY organization_id, variant_id ORDER BY effective_date)) as avg_price_change
FROM price_events
GROUP BY organization_id, variant_id, toDate(effective_date);

-- ============================================================================
-- MATERIALIZED VIEWS FOR SEASONALITY ANALYSIS
-- ============================================================================

-- Weekly seasonality analysis
CREATE MATERIALIZED VIEW IF NOT EXISTS weekly_seasonality
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, year, week_of_year)
AS SELECT
    organization_id,
    variant_id,
    toYear(order_date) as year,
    toWeek(order_date) as week_of_year,
    sum(quantity) as weekly_quantity,
    sum(total_amount) as weekly_revenue,
    count() as weekly_orders,
    avg(unit_price) as weekly_avg_price,
    uniq(order_date) as unique_days
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toYear(order_date), toWeek(order_date);

-- Monthly seasonality analysis
CREATE MATERIALIZED VIEW IF NOT EXISTS monthly_seasonality
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, year, month)
AS SELECT
    organization_id,
    variant_id,
    toYear(order_date) as year,
    toMonth(order_date) as month,
    sum(quantity) as monthly_quantity,
    sum(total_amount) as monthly_revenue,
    count() as monthly_orders,
    avg(unit_price) as monthly_avg_price,
    uniq(order_date) as unique_days
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toYear(order_date), toMonth(order_date);

-- Day of week seasonality
CREATE MATERIALIZED VIEW IF NOT EXISTS day_of_week_seasonality
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, day_of_week)
AS SELECT
    organization_id,
    variant_id,
    toDayOfWeek(order_date) as day_of_week,
    sum(quantity) as total_quantity,
    sum(total_amount) as total_revenue,
    count() as total_orders,
    avg(unit_price) as avg_price,
    uniq(order_date) as unique_days
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toDayOfWeek(order_date);

-- Hour of day seasonality (if timestamp precision allows)
CREATE MATERIALIZED VIEW IF NOT EXISTS hour_of_day_seasonality
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, hour_of_day)
AS SELECT
    organization_id,
    variant_id,
    toHour(order_date) as hour_of_day,
    sum(quantity) as total_quantity,
    sum(total_amount) as total_revenue,
    count() as total_orders,
    avg(unit_price) as avg_price,
    uniq(order_date) as unique_days
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toHour(order_date);

-- ============================================================================
-- MATERIALIZED VIEWS FOR ADVANCED ANALYTICS
-- ============================================================================

-- Price elasticity trends over time
CREATE MATERIALIZED VIEW IF NOT EXISTS price_elasticity_trends
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, month)
AS SELECT
    organization_id,
    variant_id,
    toYYYYMM(order_date) as month,
    avg(unit_price) as avg_price,
    sum(quantity) as total_quantity,
    -- Calculate price elasticity using log-log regression approximation
    log(sum(quantity)) / log(avg(unit_price)) as price_elasticity_estimate,
    corr(unit_price, quantity) as price_quantity_correlation,
    count() as data_points
FROM order_events
WHERE status = 'completed' AND unit_price > 0 AND quantity > 0
GROUP BY organization_id, variant_id, toYYYYMM(order_date);

-- Demand forecasting features
CREATE MATERIALIZED VIEW IF NOT EXISTS demand_forecasting_features
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, variant_id, date)
AS SELECT
    organization_id,
    variant_id,
    toDate(order_date) as date,
    sum(quantity) as daily_demand,
    avg(unit_price) as daily_avg_price,
    -- Lag features for time series modeling
    lagInFrame(sum(quantity), 1) OVER (PARTITION BY organization_id, variant_id ORDER BY toDate(order_date)) as demand_lag_1,
    lagInFrame(sum(quantity), 7) OVER (PARTITION BY organization_id, variant_id ORDER BY toDate(order_date)) as demand_lag_7,
    lagInFrame(sum(quantity), 30) OVER (PARTITION BY organization_id, variant_id ORDER BY toDate(order_date)) as demand_lag_30,
    -- Rolling averages
    avg(sum(quantity)) OVER (PARTITION BY organization_id, variant_id ORDER BY toDate(order_date) ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) as demand_7d_avg,
    avg(sum(quantity)) OVER (PARTITION BY organization_id, variant_id ORDER BY toDate(order_date) ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) as demand_30d_avg,
    -- Seasonal features
    toDayOfWeek(order_date) as day_of_week,
    toMonth(order_date) as month,
    toQuarter(order_date) as quarter
FROM order_events
WHERE status = 'completed'
GROUP BY organization_id, variant_id, toDate(order_date);

-- Optimization performance tracking
CREATE MATERIALIZED VIEW IF NOT EXISTS optimization_performance
ENGINE = AggregatingMergeTree()
ORDER BY (organization_id, date)
AS SELECT
    organization_id,
    toDate(created_at) as date,
    count() as total_recommendations,
    countIf(status = 'approved') as approved_recommendations,
    countIf(status = 'published') as published_recommendations,
    avg(recommended_price - current_price) as avg_price_change,
    avg(recommended_price / current_price - 1) * 100 as avg_price_change_percent,
    -- Calculate expected vs actual performance
    sum(castJSONExtract(expected_uplift, '$.revenue') as Float64) as expected_revenue_uplift,
    sum(castJSONExtract(expected_uplift, '$.margin') as Float64) as expected_margin_uplift
FROM optimization_events
GROUP BY organization_id, toDate(created_at);

-- ============================================================================
-- COMPOSITE VIEWS FOR BUSINESS INTELLIGENCE
-- ============================================================================

-- Comprehensive daily dashboard view
CREATE VIEW IF NOT EXISTS daily_dashboard AS
SELECT
    drk.organization_id,
    drk.date,
    drk.daily_revenue,
    drk.daily_units_sold,
    drk.daily_orders,
    drk.avg_order_value,
    dmk.gross_margin,
    dmk.margin_percentage,
    op.total_recommendations,
    op.approved_recommendations,
    op.published_recommendations,
    op.avg_price_change_percent,
    op.expected_revenue_uplift,
    op.expected_margin_uplift
FROM daily_revenue_kpis drk
LEFT JOIN daily_margin_kpis dmk ON 
    drk.organization_id = dmk.organization_id AND 
    drk.date = dmk.date
LEFT JOIN optimization_performance op ON 
    drk.organization_id = op.organization_id AND 
    drk.date = op.date;

-- Product performance summary
CREATE VIEW IF NOT EXISTS product_performance_summary AS
SELECT
    organization_id,
    variant_id,
    sum(total_quantity) as lifetime_quantity,
    sum(total_revenue) as lifetime_revenue,
    avg(avg_unit_price) as lifetime_avg_price,
    count() as total_orders,
    uniq(date) as active_days,
    max(date) as last_sale_date,
    min(date) as first_sale_date
FROM daily_order_kpis
GROUP BY organization_id, variant_id;

-- Seasonality summary by product
CREATE VIEW IF NOT EXISTS product_seasonality_summary AS
SELECT
    organization_id,
    variant_id,
    avg(weekly_quantity) as avg_weekly_quantity,
    avg(monthly_quantity) as avg_monthly_quantity,
    -- Day of week preferences
    argMax(day_of_week, total_quantity) as peak_day_of_week,
    max(total_quantity) as peak_day_quantity,
    -- Monthly seasonality
    argMax(month, monthly_quantity) as peak_month,
    max(monthly_quantity) as peak_month_quantity
FROM weekly_seasonality ws
LEFT JOIN monthly_seasonality ms ON 
    ws.organization_id = ms.organization_id AND 
    ws.variant_id = ms.variant_id
LEFT JOIN day_of_week_seasonality dws ON 
    ws.organization_id = dws.organization_id AND 
    ws.variant_id = dws.variant_id
GROUP BY organization_id, variant_id;
