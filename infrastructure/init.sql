-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create schemas
CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS catalog;
CREATE SCHEMA IF NOT EXISTS history;
CREATE SCHEMA IF NOT EXISTS modeling;
CREATE SCHEMA IF NOT EXISTS optimization;
CREATE SCHEMA IF NOT EXISTS audit;

-- Organizations and Users
CREATE TABLE auth.organizations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    settings JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE auth.users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255),
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE auth.memberships (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL DEFAULT 'member',
    permissions JSONB DEFAULT '[]',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(user_id, organization_id)
);

-- Catalog
CREATE TABLE catalog.products (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    external_id VARCHAR(255),
    name VARCHAR(500) NOT NULL,
    description TEXT,
    category VARCHAR(255),
    brand VARCHAR(255),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE catalog.variants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    product_id UUID REFERENCES catalog.products(id) ON DELETE CASCADE,
    external_id VARCHAR(255),
    sku VARCHAR(255) NOT NULL,
    name VARCHAR(500),
    attributes JSONB DEFAULT '{}',
    cost DECIMAL(10,2),
    currency VARCHAR(3) DEFAULT 'USD',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE catalog.channels (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    type VARCHAR(50) NOT NULL, -- 'shopify', 'bigcommerce', 'custom'
    config JSONB NOT NULL,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- History
CREATE TABLE history.prices (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    channel_id UUID REFERENCES catalog.channels(id) ON DELETE CASCADE,
    price DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    effective_date DATE NOT NULL,
    source VARCHAR(50) DEFAULT 'manual', -- 'manual', 'shopify', 'import'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE history.inventory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL,
    effective_date DATE NOT NULL,
    source VARCHAR(50) DEFAULT 'manual',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE history.orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    external_id VARCHAR(255),
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    channel_id UUID REFERENCES catalog.channels(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    total_amount DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    order_date TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(50) DEFAULT 'completed',
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE history.competitors (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    competitor_name VARCHAR(255) NOT NULL,
    price DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    effective_date DATE NOT NULL,
    source VARCHAR(50) DEFAULT 'manual',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Modeling
CREATE TABLE modeling.elasticities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    own_elasticity DECIMAL(8,4),
    cross_elasticities JSONB DEFAULT '{}',
    confidence_interval JSONB DEFAULT '{}',
    model_version VARCHAR(50),
    training_data_range JSONB DEFAULT '{}',
    metrics JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE modeling.demand_models (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    model_type VARCHAR(50) NOT NULL, -- 'lightgbm', 'xgboost'
    model_path VARCHAR(500),
    features JSONB DEFAULT '[]',
    hyperparameters JSONB DEFAULT '{}',
    metrics JSONB DEFAULT '{}',
    training_data_range JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Optimization
CREATE TABLE optimization.constraints (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    constraint_type VARCHAR(50) NOT NULL, -- 'floor', 'ceiling', 'map', 'min_margin', 'tick_size'
    value DECIMAL(10,2),
    currency VARCHAR(3) DEFAULT 'USD',
    metadata JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE optimization.recommendations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    variant_id UUID REFERENCES catalog.variants(id) ON DELETE CASCADE,
    current_price DECIMAL(10,2) NOT NULL,
    recommended_price DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    confidence_interval JSONB DEFAULT '{}',
    reason_codes JSONB DEFAULT '[]',
    expected_uplift JSONB DEFAULT '{}',
    status VARCHAR(50) DEFAULT 'draft', -- 'draft', 'approved', 'published', 'rejected'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE optimization.approvals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    recommendation_id UUID REFERENCES optimization.recommendations(id) ON DELETE CASCADE,
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    action VARCHAR(50) NOT NULL, -- 'approve', 'reject'
    comments TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE optimization.publishes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    recommendation_id UUID REFERENCES optimization.recommendations(id) ON DELETE CASCADE,
    channel_id UUID REFERENCES catalog.channels(id) ON DELETE CASCADE,
    old_price DECIMAL(10,2),
    new_price DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    status VARCHAR(50) DEFAULT 'pending', -- 'pending', 'success', 'failed', 'rolled_back'
    external_reference VARCHAR(255),
    error_message TEXT,
    published_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE optimization.experiments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    variant_ids UUID[] NOT NULL,
    control_group UUID[],
    treatment_group UUID[],
    start_date DATE NOT NULL,
    end_date DATE,
    status VARCHAR(50) DEFAULT 'draft', -- 'draft', 'running', 'completed', 'stopped'
    results JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Audit
CREATE TABLE audit.logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES auth.organizations(id) ON DELETE CASCADE,
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id UUID,
    old_values JSONB,
    new_values JSONB,
    metadata JSONB DEFAULT '{}',
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for performance
CREATE INDEX idx_products_org_id ON catalog.products(organization_id);
CREATE INDEX idx_variants_product_id ON catalog.variants(product_id);
CREATE INDEX idx_variants_sku ON catalog.variants(sku);
CREATE INDEX idx_prices_org_variant_date ON history.prices(organization_id, variant_id, effective_date);
CREATE INDEX idx_orders_org_variant_date ON history.orders(organization_id, variant_id, order_date);
CREATE INDEX idx_elasticities_org_variant ON modeling.elasticities(organization_id, variant_id);
CREATE INDEX idx_recommendations_org_status ON optimization.recommendations(organization_id, status);
CREATE INDEX idx_publishes_org_status ON optimization.publishes(organization_id, status);
CREATE INDEX idx_audit_logs_org_date ON audit.logs(organization_id, created_at);

-- Row Level Security (RLS)
ALTER TABLE auth.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog.variants ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog.channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE history.prices ENABLE ROW LEVEL SECURITY;
ALTER TABLE history.inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE history.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE history.competitors ENABLE ROW LEVEL SECURITY;
ALTER TABLE modeling.elasticities ENABLE ROW LEVEL SECURITY;
ALTER TABLE modeling.demand_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization.constraints ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization.recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization.publishes ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization.experiments ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit.logs ENABLE ROW LEVEL SECURITY;

-- RLS Policies (simplified - will be enhanced with proper role-based access)
CREATE POLICY "Users can view their own data" ON auth.users
    FOR SELECT USING (auth.uid() = id);

CREATE POLICY "Members can view their organization data" ON catalog.products
    FOR ALL USING (
        organization_id IN (
            SELECT organization_id FROM auth.memberships 
            WHERE user_id = auth.uid()
        )
    );

-- Similar policies for other tables...

-- Functions for updated_at triggers
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers for updated_at
CREATE TRIGGER update_organizations_updated_at BEFORE UPDATE ON auth.organizations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON auth.users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_products_updated_at BEFORE UPDATE ON catalog.products
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_variants_updated_at BEFORE UPDATE ON catalog.variants
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_channels_updated_at BEFORE UPDATE ON catalog.channels
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_elasticities_updated_at BEFORE UPDATE ON modeling.elasticities
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_demand_models_updated_at BEFORE UPDATE ON modeling.demand_models
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_recommendations_updated_at BEFORE UPDATE ON optimization.recommendations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_publishes_updated_at BEFORE UPDATE ON optimization.publishes
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_experiments_updated_at BEFORE UPDATE ON optimization.experiments
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
