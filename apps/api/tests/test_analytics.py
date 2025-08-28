"""
Analytics API Tests

Tests cover:
- Daily KPIs endpoints (revenue, margin, elasticity)
- Cohort analysis endpoints (customer, product)
- Seasonality analysis endpoints (weekly, monthly, day of week)
- Advanced analytics endpoints (price elasticity trends, demand forecasting)
- Dashboard endpoints
"""

import asyncio
from datetime import date, datetime
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.main import app
from packages.shared.database import get_database_session


class TestDailyKPIs:
    """Test daily KPIs endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    async def db_session(self):
        """Create database session."""
        async with get_database_session() as session:
            yield session

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_daily_revenue_kpis(self, mock_db_session, client: TestClient):
        """Test daily revenue KPIs endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 1000.0, 50, 10, 100.0, 20.0),
            ("org-1", date(2024, 1, 2), 1200.0, 60, 12, 100.0, 20.0)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/daily-revenue-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["daily_revenue"] == 1000.0
        assert data[0]["daily_units_sold"] == 50

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_daily_margin_kpis(self, mock_db_session, client: TestClient):
        """Test daily margin KPIs endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 1000.0, 600.0, 400.0, 40.0),
            ("org-1", date(2024, 1, 2), 1200.0, 720.0, 480.0, 40.0)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/daily-margin-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["revenue"] == 1000.0
        assert data[0]["gross_margin"] == 400.0
        assert data[0]["margin_percentage"] == 40.0

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_daily_elasticity_kpis(self, mock_db_session, client: TestClient):
        """Test daily elasticity KPIs endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", date(2024, 1, 1), 20.0, 50, 5, -0.8),
            ("org-1", "variant-2", date(2024, 1, 1), 25.0, 40, 4, -0.6)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/daily-elasticity-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-01"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["avg_price"] == 20.0
        assert data[0]["price_quantity_correlation"] == -0.8

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_daily_elasticity_kpis_with_variant_filter(self, mock_db_session, client: TestClient):
        """Test daily elasticity KPIs endpoint with variant filter."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", date(2024, 1, 1), 20.0, 50, 5, -0.8)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/daily-elasticity-kpis",
            params={
                "organization_id": "org-1",
                "variant_id": "variant-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-01"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["variant_id"] == "variant-1"


class TestCohortAnalysis:
    """Test cohort analysis endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_customer_cohort_analysis(self, mock_db_session, client: TestClient):
        """Test customer cohort analysis endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 0, 5, 50, 1000.0, 10, 5),
            ("org-1", date(2024, 1, 1), 7, 8, 80, 1600.0, 15, 8)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/customer-cohort-analysis",
            params={
                "organization_id": "org-1",
                "cohort_start_date": "2024-01-01",
                "cohort_end_date": "2024-01-01",
                "max_days_since_cohort": 30
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["cohort_date"] == "2024-01-01"
        assert data[0]["days_since_cohort"] == 0
        assert data[0]["unique_products_purchased"] == 5

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_product_cohort_analysis(self, mock_db_session, client: TestClient):
        """Test product cohort analysis endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", date(2024, 1, 1), 0, 50, 1000.0, 10, 20.0, 5),
            ("org-1", "variant-1", date(2024, 1, 1), 7, 60, 1200.0, 12, 20.0, 7)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/product-cohort-analysis",
            params={
                "organization_id": "org-1",
                "cohort_start_date": "2024-01-01",
                "cohort_end_date": "2024-01-01",
                "max_days_since_cohort": 30
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["cohort_date"] == "2024-01-01"
        assert data[0]["total_quantity"] == 50

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_product_cohort_analysis_with_variant_filter(self, mock_db_session, client: TestClient):
        """Test product cohort analysis endpoint with variant filter."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", date(2024, 1, 1), 0, 50, 1000.0, 10, 20.0, 5)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/product-cohort-analysis",
            params={
                "organization_id": "org-1",
                "variant_id": "variant-1",
                "cohort_start_date": "2024-01-01",
                "cohort_end_date": "2024-01-01",
                "max_days_since_cohort": 30
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["variant_id"] == "variant-1"


class TestSeasonalityAnalysis:
    """Test seasonality analysis endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_weekly_seasonality(self, mock_db_session, client: TestClient):
        """Test weekly seasonality endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", 2024, 1, 350, 7000.0, 70, 20.0, 7),
            ("org-1", "variant-1", 2024, 2, 400, 8000.0, 80, 20.0, 7)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/weekly-seasonality",
            params={"organization_id": "org-1"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["year"] == 2024
        assert data[0]["week_of_year"] == 1
        assert data[0]["weekly_quantity"] == 350

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_weekly_seasonality_with_filters(self, mock_db_session, client: TestClient):
        """Test weekly seasonality endpoint with filters."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", 2024, 1, 350, 7000.0, 70, 20.0, 7)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/weekly-seasonality",
            params={
                "organization_id": "org-1",
                "variant_id": "variant-1",
                "year": 2024
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["year"] == 2024

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_monthly_seasonality(self, mock_db_session, client: TestClient):
        """Test monthly seasonality endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", 2024, 1, 1500, 30000.0, 300, 20.0, 31),
            ("org-1", "variant-1", 2024, 2, 1400, 28000.0, 280, 20.0, 29)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/monthly-seasonality",
            params={"organization_id": "org-1"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["year"] == 2024
        assert data[0]["month"] == 1
        assert data[0]["monthly_quantity"] == 1500

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_day_of_week_seasonality(self, mock_db_session, client: TestClient):
        """Test day of week seasonality endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", 1, 200, 4000.0, 40, 20.0, 52),  # Monday
            ("org-1", "variant-1", 2, 220, 4400.0, 44, 20.0, 52),  # Tuesday
            ("org-1", "variant-1", 3, 240, 4800.0, 48, 20.0, 52),  # Wednesday
            ("org-1", "variant-1", 4, 260, 5200.0, 52, 20.0, 52),  # Thursday
            ("org-1", "variant-1", 5, 280, 5600.0, 56, 20.0, 52),  # Friday
            ("org-1", "variant-1", 6, 300, 6000.0, 60, 20.0, 52),  # Saturday
            ("org-1", "variant-1", 7, 320, 6400.0, 64, 20.0, 52)   # Sunday
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/day-of-week-seasonality",
            params={"organization_id": "org-1"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 7
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["day_of_week"] == 1
        assert data[0]["total_quantity"] == 200


class TestAdvancedAnalytics:
    """Test advanced analytics endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_price_elasticity_trends(self, mock_db_session, client: TestClient):
        """Test price elasticity trends endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", "202401", 20.0, 1500, -1.2, -0.8, 31),
            ("org-1", "variant-1", "202402", 21.0, 1400, -1.1, -0.7, 29)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/price-elasticity-trends",
            params={"organization_id": "org-1"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["month"] == "202401"
        assert data[0]["avg_price"] == 20.0
        assert data[0]["price_elasticity_estimate"] == -1.2
        assert data[0]["price_quantity_correlation"] == -0.8

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_price_elasticity_trends_with_filters(self, mock_db_session, client: TestClient):
        """Test price elasticity trends endpoint with filters."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", "202401", 20.0, 1500, -1.2, -0.8, 31)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/price-elasticity-trends",
            params={
                "organization_id": "org-1",
                "variant_id": "variant-1",
                "start_month": "202401",
                "end_month": "202401"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["month"] == "202401"

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_demand_forecasting_features(self, mock_db_session, client: TestClient):
        """Test demand forecasting features endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", "variant-1", date(2024, 1, 1), 50, 20.0, 45, 40, 35, 47.5, 42.5, 1, 1, 1),
            ("org-1", "variant-1", date(2024, 1, 2), 55, 20.0, 50, 45, 40, 50.0, 45.0, 2, 1, 1)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/demand-forecasting-features",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["variant_id"] == "variant-1"
        assert data[0]["date"] == "2024-01-01"
        assert data[0]["daily_demand"] == 50
        assert data[0]["demand_lag_1"] == 45
        assert data[0]["demand_7d_avg"] == 47.5

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_optimization_performance(self, mock_db_session, client: TestClient):
        """Test optimization performance endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 100, 80, 60, 2.5, 12.5, 5000.0, 2500.0),
            ("org-1", date(2024, 1, 2), 120, 90, 70, 3.0, 15.0, 6000.0, 3000.0)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/optimization-performance",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["date"] == "2024-01-01"
        assert data[0]["total_recommendations"] == 100
        assert data[0]["approved_recommendations"] == 80
        assert data[0]["published_recommendations"] == 60
        assert data[0]["avg_price_change"] == 2.5
        assert data[0]["avg_price_change_percent"] == 12.5
        assert data[0]["expected_revenue_uplift"] == 5000.0
        assert data[0]["expected_margin_uplift"] == 2500.0


class TestDashboard:
    """Test dashboard endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_database_session")
    def test_get_daily_dashboard(self, mock_db_session, client: TestClient):
        """Test daily dashboard endpoint."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 1000.0, 50, 10, 100.0, 400.0, 40.0, 100, 80, 60, 12.5, 5000.0, 2500.0),
            ("org-1", date(2024, 1, 2), 1200.0, 60, 12, 100.0, 480.0, 40.0, 120, 90, 70, 15.0, 6000.0, 3000.0)
        ]
        mock_session.execute.return_value = mock_result
        
        response = client.get(
            "/api/v1/daily-dashboard",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["organization_id"] == "org-1"
        assert data[0]["date"] == "2024-01-01"
        assert data[0]["daily_revenue"] == 1000.0
        assert data[0]["daily_units_sold"] == 50
        assert data[0]["daily_orders"] == 10
        assert data[0]["avg_order_value"] == 100.0
        assert data[0]["gross_margin"] == 400.0
        assert data[0]["margin_percentage"] == 40.0
        assert data[0]["total_recommendations"] == 100
        assert data[0]["approved_recommendations"] == 80
        assert data[0]["published_recommendations"] == 60
        assert data[0]["avg_price_change_percent"] == 12.5
        assert data[0]["expected_revenue_uplift"] == 5000.0
        assert data[0]["expected_margin_uplift"] == 2500.0


class TestAnalyticsErrorHandling:
    """Test analytics error handling."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_database_session")
    def test_database_error_handling(self, mock_db_session, client: TestClient):
        """Test database error handling."""
        # Mock database session that raises an exception
        mock_session = AsyncMock()
        mock_session.execute.side_effect = Exception("Database connection failed")
        mock_db_session.return_value = mock_session
        
        response = client.get(
            "/api/v1/daily-revenue-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 500
        data = response.json()
        assert "Failed to retrieve daily revenue KPIs" in data["detail"]

    def test_missing_required_parameters(self, client: TestClient):
        """Test missing required parameters."""
        response = client.get("/api/v1/daily-revenue-kpis")
        
        assert response.status_code == 422  # Validation error

    def test_invalid_date_format(self, client: TestClient):
        """Test invalid date format."""
        response = client.get(
            "/api/v1/daily-revenue-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "invalid-date",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 422  # Validation error

    def test_invalid_organization_id(self, client: TestClient):
        """Test invalid organization ID."""
        response = client.get(
            "/api/v1/daily-revenue-kpis",
            params={
                "organization_id": "",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02"
            }
        )
        
        assert response.status_code == 422  # Validation error


class TestAnalyticsTelemetry:
    """Test analytics telemetry integration."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @patch("apps.api.routes.analytics.get_telemetry_service")
    @patch("apps.api.routes.analytics.get_database_session")
    def test_telemetry_integration(self, mock_db_session, mock_telemetry, client: TestClient):
        """Test telemetry integration."""
        # Mock database session
        mock_session = AsyncMock()
        mock_db_session.return_value = mock_session
        
        # Mock query result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [
            ("org-1", date(2024, 1, 1), 1000.0, 50, 10, 100.0, 20.0)
        ]
        mock_session.execute.return_value = mock_result
        
        # Mock telemetry service
        mock_telemetry_service = MagicMock()
        mock_telemetry.return_value = mock_telemetry_service
        
        response = client.get(
            "/api/v1/daily-revenue-kpis",
            params={
                "organization_id": "org-1",
                "start_date": "2024-01-01",
                "end_date": "2024-01-01"
            }
        )
        
        assert response.status_code == 200
        
        # Verify telemetry was called
        mock_telemetry_service.metrics.increment_counter.assert_called_with("analytics.daily_revenue_kpis.requested")
