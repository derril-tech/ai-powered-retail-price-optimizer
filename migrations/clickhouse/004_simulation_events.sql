-- Simulation Events Table
CREATE TABLE IF NOT EXISTS simulation_events (
    organization_id String,
    simulation_id String,
    scenario_name String,
    scenario_index UInt32,
    product_id String,
    variant_id String,
    current_price Float64,
    new_price Float64,
    price_change_pct Float64,
    current_demand Float64,
    new_demand Float64,
    demand_change_pct Float64,
    current_revenue Float64,
    new_revenue Float64,
    revenue_change_pct Float64,
    current_profit Float64,
    new_profit Float64,
    profit_change_pct Float64,
    event_date Date,
    created_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (organization_id, simulation_id, event_date, created_at)
TTL event_date + INTERVAL 2 YEAR;

-- Tornado Analysis Events Table
CREATE TABLE IF NOT EXISTS tornado_events (
    organization_id String,
    simulation_id String,
    parameter String,
    variation String,
    value Float64,
    total_profit Float64,
    low_impact Float64,
    high_impact Float64,
    impact_range Float64,
    event_date Date,
    created_at DateTime
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (organization_id, simulation_id, event_date, created_at)
TTL event_date + INTERVAL 2 YEAR;

-- Materialized view for simulation summaries
CREATE MATERIALIZED VIEW IF NOT EXISTS simulation_summaries
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (organization_id, simulation_id, scenario_name, event_date)
AS SELECT
    organization_id,
    simulation_id,
    scenario_name,
    event_date,
    count() as products_count,
    avg(price_change_pct) as avg_price_change_pct,
    avg(demand_change_pct) as avg_demand_change_pct,
    avg(revenue_change_pct) as avg_revenue_change_pct,
    avg(profit_change_pct) as avg_profit_change_pct,
    sum(new_revenue) as total_revenue,
    sum(new_profit) as total_profit,
    sum(new_demand) as total_units
FROM simulation_events
GROUP BY organization_id, simulation_id, scenario_name, event_date;

-- Materialized view for tornado parameter rankings
CREATE MATERIALIZED VIEW IF NOT EXISTS tornado_rankings
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (organization_id, simulation_id, event_date, impact_range)
AS SELECT
    organization_id,
    simulation_id,
    parameter,
    event_date,
    max(impact_range) as max_impact_range,
    max(abs(low_impact)) as max_low_impact,
    max(abs(high_impact)) as max_high_impact,
    avg(value) as avg_parameter_value
FROM tornado_events
GROUP BY organization_id, simulation_id, parameter, event_date;

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_sim_org_date ON simulation_events (organization_id, event_date) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_sim_sim_id ON simulation_events (simulation_id) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_tornado_org_date ON tornado_events (organization_id, event_date) TYPE minmax GRANULARITY 4;
CREATE INDEX IF NOT EXISTS idx_tornado_sim_id ON tornado_events (simulation_id) TYPE minmax GRANULARITY 4;
