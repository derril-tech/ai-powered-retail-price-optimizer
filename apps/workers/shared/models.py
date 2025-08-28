"""
Shared Pydantic models for data validation
"""

from datetime import datetime, date
from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, validator
from enum import Enum

class DataValidationError(Exception):
    """Custom exception for data validation errors"""
    pass

class ProductStatus(str, Enum):
    ACTIVE = "active"
    DRAFT = "draft"
    ARCHIVED = "archived"

class FinancialStatus(str, Enum):
    PENDING = "pending"
    AUTHORIZED = "authorized"
    PAID = "paid"
    PARTIALLY_PAID = "partially_paid"
    REFUNDED = "refunded"
    VOIDED = "voided"
    PARTIALLY_REFUNDED = "partially_refunded"

class FulfillmentStatus(str, Enum):
    UNFULFILLED = "unfulfilled"
    PARTIALLY_FULFILLED = "partially_fulfilled"
    FULFILLED = "fulfilled"
    RESTOCKED = "restocked"

class ProductData(BaseModel):
    """Product data model"""
    organization_id: str
    product_id: str
    name: str
    description: str = ""
    vendor: str = ""
    product_type: str = ""
    tags: List[str] = []
    status: ProductStatus = ProductStatus.ACTIVE
    created_at: datetime
    updated_at: datetime

    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Product name cannot be empty")
        return v.strip()

class VariantData(BaseModel):
    """Product variant data model"""
    organization_id: str
    product_id: str
    variant_id: str
    sku: str = ""
    title: str
    price: Decimal = Field(ge=0)
    compare_at_price: Optional[Decimal] = Field(None, ge=0)
    weight: float = Field(ge=0)
    weight_unit: str = "kg"
    inventory_quantity: int = Field(ge=0)
    inventory_policy: str = "deny"
    fulfillment_service: str = "manual"
    inventory_management: str = "shopify"
    option1: Optional[str] = None
    option2: Optional[str] = None
    option3: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @validator('price')
    def validate_price(cls, v):
        if v < 0:
            raise ValueError("Price cannot be negative")
        return v

    @validator('compare_at_price')
    def validate_compare_at_price(cls, v, values):
        if v is not None and 'price' in values and v < values['price']:
            raise ValueError("Compare at price cannot be less than regular price")
        return v

class OrderData(BaseModel):
    """Order data model"""
    organization_id: str
    order_id: str
    order_number: str
    customer_id: Optional[str] = None
    email: str
    total_price: Decimal = Field(ge=0)
    subtotal_price: Decimal = Field(ge=0)
    total_tax: Decimal = Field(ge=0)
    currency: str = "USD"
    financial_status: FinancialStatus = FinancialStatus.PAID
    fulfillment_status: FulfillmentStatus = FulfillmentStatus.FULFILLED
    created_at: datetime
    updated_at: datetime

    @validator('email')
    def validate_email(cls, v):
        if not v or '@' not in v:
            raise ValueError("Invalid email address")
        return v.lower()

    @validator('total_price')
    def validate_total_price(cls, v):
        if v < 0:
            raise ValueError("Total price cannot be negative")
        return v

class InventoryData(BaseModel):
    """Inventory data model"""
    organization_id: str
    variant_id: str
    location_id: str
    available: int = Field(ge=0)
    updated_at: datetime

    @validator('available')
    def validate_available(cls, v):
        if v < 0:
            raise ValueError("Available quantity cannot be negative")
        return v

class CompetitorData(BaseModel):
    """Competitor price data model"""
    organization_id: str
    product_id: str
    competitor_name: str
    competitor_price: Decimal = Field(ge=0)
    currency: str = "USD"
    source: str = "manual"
    collected_at: datetime
    created_at: datetime

    @validator('competitor_name')
    def validate_competitor_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Competitor name cannot be empty")
        return v.strip()

    @validator('competitor_price')
    def validate_competitor_price(cls, v):
        if v < 0:
            raise ValueError("Competitor price cannot be negative")
        return v

class PriceData(BaseModel):
    """Price data model"""
    organization_id: str
    product_id: str
    variant_id: str
    price: Decimal = Field(ge=0)
    currency: str = "USD"
    effective_date: date
    created_at: datetime

    @validator('price')
    def validate_price(cls, v):
        if v < 0:
            raise ValueError("Price cannot be negative")
        return v

class ElasticityData(BaseModel):
    """Price elasticity data model"""
    organization_id: str
    product_id: str
    variant_id: str
    elasticity: float
    confidence_lower: float
    confidence_upper: float
    significance: float = Field(ge=0, le=1)
    sample_size: int = Field(ge=1)
    model_version: str
    created_at: datetime
    updated_at: datetime

    @validator('elasticity')
    def validate_elasticity(cls, v):
        if not -10 <= v <= 10:
            raise ValueError("Elasticity must be between -10 and 10")
        return v

    @validator('confidence_lower', 'confidence_upper')
    def validate_confidence_interval(cls, v):
        if not -10 <= v <= 10:
            raise ValueError("Confidence interval must be between -10 and 10")
        return v

    @validator('significance')
    def validate_significance(cls, v):
        if not 0 <= v <= 1:
            raise ValueError("Significance must be between 0 and 1")
        return v

class DemandModelData(BaseModel):
    """Demand model data"""
    organization_id: str
    product_id: str
    variant_id: str
    model_type: str  # "lightgbm", "xgboost", etc.
    model_version: str
    features: List[str]
    hyperparameters: Dict[str, Any]
    metrics: Dict[str, float]
    forecast: float = Field(ge=0)
    confidence_interval: List[float]
    created_at: datetime
    updated_at: datetime

    @validator('forecast')
    def validate_forecast(cls, v):
        if v < 0:
            raise ValueError("Forecast cannot be negative")
        return v

    @validator('confidence_interval')
    def validate_confidence_interval(cls, v):
        if len(v) != 2:
            raise ValueError("Confidence interval must have exactly 2 values")
        if v[0] > v[1]:
            raise ValueError("Lower bound must be less than upper bound")
        return v

class OptimizationConstraint(BaseModel):
    """Optimization constraint model"""
    organization_id: str
    constraint_id: str
    name: str
    constraint_type: str  # "min_price", "max_price", "min_margin", "max_change", etc.
    product_id: Optional[str] = None
    variant_id: Optional[str] = None
    value: float
    unit: str = "USD"  # "USD", "percent", "absolute"
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Constraint name cannot be empty")
        return v.strip()

    @validator('value')
    def validate_value(cls, v):
        if v < 0:
            raise ValueError("Constraint value cannot be negative")
        return v

class RecommendationData(BaseModel):
    """Price recommendation model"""
    organization_id: str
    recommendation_id: str
    product_id: str
    variant_id: str
    current_price: Decimal = Field(ge=0)
    recommended_price: Decimal = Field(ge=0)
    current_revenue: Decimal = Field(ge=0)
    current_profit: Decimal
    projected_revenue: Decimal = Field(ge=0)
    projected_profit: Decimal
    confidence: float = Field(ge=0, le=1)
    reason_codes: List[str] = []
    constraints_violated: List[str] = []
    created_at: datetime
    updated_at: datetime

    @validator('current_price', 'recommended_price')
    def validate_prices(cls, v):
        if v < 0:
            raise ValueError("Price cannot be negative")
        return v

    @validator('confidence')
    def validate_confidence(cls, v):
        if not 0 <= v <= 1:
            raise ValueError("Confidence must be between 0 and 1")
        return v

class ApprovalData(BaseModel):
    """Approval workflow model"""
    organization_id: str
    approval_id: str
    recommendation_id: str
    status: str = "pending"  # "pending", "approved", "rejected"
    approver_id: Optional[str] = None
    comments: str = ""
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

class PublishData(BaseModel):
    """Publish data model"""
    organization_id: str
    publish_id: str
    recommendation_id: str
    platform: str  # "shopify", "bigcommerce", etc.
    status: str = "pending"  # "pending", "published", "failed", "rolled_back"
    old_price: Decimal = Field(ge=0)
    new_price: Decimal = Field(ge=0)
    published_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @validator('old_price', 'new_price')
    def validate_prices(cls, v):
        if v < 0:
            raise ValueError("Price cannot be negative")
        return v

class ExperimentData(BaseModel):
    """A/B test experiment model"""
    organization_id: str
    experiment_id: str
    name: str
    description: str = ""
    product_ids: List[str] = []
    variant_ids: List[str] = []
    control_prices: Dict[str, Decimal]
    treatment_prices: Dict[str, Decimal]
    traffic_split: float = Field(ge=0, le=1)  # Percentage of traffic for treatment
    start_date: date
    end_date: Optional[date] = None
    status: str = "draft"  # "draft", "running", "completed", "stopped"
    metrics: Dict[str, float] = {}
    created_at: datetime
    updated_at: datetime

    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Experiment name cannot be empty")
        return v.strip()

    @validator('traffic_split')
    def validate_traffic_split(cls, v):
        if not 0 <= v <= 1:
            raise ValueError("Traffic split must be between 0 and 1")
        return v

# Simulation Models
class PriceScenario(BaseModel):
    """Price scenario for what-if analysis"""
    name: str
    price_changes: Dict[str, float]  # variant_id -> new_price

    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Scenario name cannot be empty")
        return v.strip()

    @validator('price_changes')
    def validate_price_changes(cls, v):
        if not v:
            raise ValueError("Price changes cannot be empty")
        for price in v.values():
            if price < 0:
                raise ValueError("Price cannot be negative")
        return v

class SimulationRequest(BaseModel):
    """Request for what-if analysis simulation"""
    organization_id: str
    product_ids: List[str]
    price_scenarios: List[PriceScenario]

    @validator('product_ids')
    def validate_product_ids(cls, v):
        if not v:
            raise ValueError("At least one product ID is required")
        return v

    @validator('price_scenarios')
    def validate_scenarios(cls, v):
        if not v:
            raise ValueError("At least one price scenario is required")
        return v

class SimulationResponse(BaseModel):
    """Response for simulation creation"""
    simulation_id: str
    organization_id: str
    product_ids: List[str]
    scenarios_count: int
    status: str  # "processing", "completed", "failed"
    created_at: datetime
    estimated_completion: Optional[datetime] = None

class SimulationScenario(BaseModel):
    """Simulation scenario results"""
    name: str
    products_count: int
    avg_price_change_pct: float
    avg_demand_change_pct: float
    avg_revenue_change_pct: float
    avg_profit_change_pct: float
    total_revenue: float
    total_profit: float
    total_units: float

class ProductSimulationResult(BaseModel):
    """Individual product simulation result"""
    product_id: str
    variant_id: str
    current_price: float
    new_price: float
    price_change_pct: float
    current_demand: float
    new_demand: float
    demand_change_pct: float
    current_revenue: float
    new_revenue: float
    revenue_change_pct: float
    current_profit: float
    new_profit: float
    profit_change_pct: float

class SimulationSummary(BaseModel):
    """Complete simulation summary"""
    simulation_id: str
    organization_id: str
    scenarios: List[SimulationScenario]
    product_results: Dict[str, List[ProductSimulationResult]]  # scenario_name -> results
    created_at: datetime

class TornadoParameter(BaseModel):
    """Tornado sensitivity parameter"""
    name: str
    impact_range: float
    low_impact: float
    high_impact: float
    avg_value: float

class TornadoAnalysisResponse(BaseModel):
    """Tornado sensitivity analysis response"""
    simulation_id: str
    organization_id: str
    parameters: List[Dict[str, Any]]  # List of parameter sensitivity data
    created_at: datetime

# Report Models
class ReportType(str, Enum):
    BUSINESS_REVIEW = "business_review"
    PRICE_LIST = "price_list"
    OPTIMIZATION_SUMMARY = "optimization_summary"
    SIMULATION_REPORT = "simulation_report"
    PDF_REVIEW_PACK = "pdf_review_pack"
    COMPREHENSIVE_EXPORT = "comprehensive_export"

class ReportStatus(str, Enum):
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class ReportRequest(BaseModel):
    """Request for report generation"""
    organization_id: str
    report_type: ReportType
    report_config: Dict[str, Any] = {}

    @validator('organization_id')
    def validate_organization_id(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Organization ID cannot be empty")
        return v.strip()

class ReportResponse(BaseModel):
    """Response for report generation"""
    report_id: str
    organization_id: str
    report_type: ReportType
    status: ReportStatus
    created_at: datetime
    estimated_completion: Optional[datetime] = None

class ReportFile(BaseModel):
    """Report file information"""
    type: str  # "pdf", "xlsx", "csv", "json"
    url: str
    filename: str

class ReportMetadata(BaseModel):
    """Report metadata"""
    report_id: str
    organization_id: str
    report_type: str
    generated_at: datetime
    kpis: Optional[Dict[str, Any]] = None
    recommendations_count: Optional[int] = None
    publishes_count: Optional[int] = None
    experiments_count: Optional[int] = None
    pdf_url: Optional[str] = None
