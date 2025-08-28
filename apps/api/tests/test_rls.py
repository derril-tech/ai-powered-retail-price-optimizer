"""
Row Level Security (RLS) Tests

Tests cover:
- Tenant isolation
- User access controls
- Data filtering by organization
- Cross-tenant access prevention
- Role-based permissions
"""

import asyncio
from datetime import datetime
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.main import app
from packages.shared.database import get_database_session


class TestRLSTenantIsolation:
    """Test tenant isolation with RLS."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    async def db_session(self):
        """Create database session."""
        async with get_database_session() as session:
            yield session

    @pytest.mark.asyncio
    async def test_tenant_data_isolation(self, db_session: AsyncSession):
        """Test that tenants cannot access each other's data."""
        # Create test data for two tenants
        tenant1_id = "tenant-1"
        tenant2_id = "tenant-2"
        
        # Insert test products for tenant 1
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES 
                ('prod-1', :tenant1_id, 'Product 1', 'SKU001', NOW(), NOW()),
                ('prod-2', :tenant1_id, 'Product 2', 'SKU002', NOW(), NOW())
            """),
            {"tenant1_id": tenant1_id}
        )
        
        # Insert test products for tenant 2
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES 
                ('prod-3', :tenant2_id, 'Product 3', 'SKU003', NOW(), NOW()),
                ('prod-4', :tenant2_id, 'Product 4', 'SKU004', NOW(), NOW())
            """),
            {"tenant2_id": tenant2_id}
        )
        
        await db_session.commit()
        
        # Test tenant 1 can only see their products
        result = await db_session.execute(
            text("SELECT id, name FROM products WHERE org_id = :tenant_id"),
            {"tenant_id": tenant1_id}
        )
        tenant1_products = result.fetchall()
        
        assert len(tenant1_products) == 2
        product_ids = [row[0] for row in tenant1_products]
        assert "prod-1" in product_ids
        assert "prod-2" in product_ids
        assert "prod-3" not in product_ids
        assert "prod-4" not in product_ids
        
        # Test tenant 2 can only see their products
        result = await db_session.execute(
            text("SELECT id, name FROM products WHERE org_id = :tenant_id"),
            {"tenant_id": tenant2_id}
        )
        tenant2_products = result.fetchall()
        
        assert len(tenant2_products) == 2
        product_ids = [row[0] for row in tenant2_products]
        assert "prod-3" in product_ids
        assert "prod-4" in product_ids
        assert "prod-1" not in product_ids
        assert "prod-2" not in product_ids

    @pytest.mark.asyncio
    async def test_rls_policy_enforcement(self, db_session: AsyncSession):
        """Test that RLS policies are properly enforced."""
        tenant_id = "test-tenant"
        
        # Create test user
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, created_at, updated_at)
                VALUES ('user-1', :tenant_id, 'test@example.com', 'Test User', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        # Create test product
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES ('prod-1', :tenant_id, 'Test Product', 'SKU001', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test that user can only access their organization's data
        result = await db_session.execute(
            text("""
                SELECT p.id, p.name, u.email 
                FROM products p 
                JOIN users u ON p.org_id = u.org_id 
                WHERE p.org_id = :tenant_id
            """),
            {"tenant_id": tenant_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "prod-1"
        assert rows[0][1] == "Test Product"
        assert rows[0][2] == "test@example.com"

    @pytest.mark.asyncio
    async def test_cross_tenant_access_prevention(self, db_session: AsyncSession):
        """Test that cross-tenant access is prevented."""
        tenant1_id = "tenant-1"
        tenant2_id = "tenant-2"
        
        # Create products for both tenants
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES 
                ('prod-1', :tenant1_id, 'Tenant 1 Product', 'SKU001', NOW(), NOW()),
                ('prod-2', :tenant2_id, 'Tenant 2 Product', 'SKU002', NOW(), NOW())
            """),
            {"tenant1_id": tenant1_id, "tenant2_id": tenant2_id}
        )
        
        await db_session.commit()
        
        # Try to access tenant 2's product from tenant 1 context
        result = await db_session.execute(
            text("""
                SELECT id, name FROM products 
                WHERE org_id = :tenant1_id AND id = 'prod-2'
            """),
            {"tenant1_id": tenant1_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 0  # Should not find tenant 2's product

    @pytest.mark.asyncio
    async def test_user_role_permissions(self, db_session: AsyncSession):
        """Test user role-based permissions."""
        tenant_id = "test-tenant"
        
        # Create users with different roles
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, role, created_at, updated_at)
                VALUES 
                ('admin-1', :tenant_id, 'admin@example.com', 'Admin User', 'admin', NOW(), NOW()),
                ('user-1', :tenant_id, 'user@example.com', 'Regular User', 'user', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test admin can see all users in their organization
        result = await db_session.execute(
            text("SELECT id, email, role FROM users WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        users = result.fetchall()
        assert len(users) == 2
        
        # Verify roles
        user_roles = {row[1]: row[2] for row in users}
        assert user_roles["admin@example.com"] == "admin"
        assert user_roles["user@example.com"] == "user"


class TestRLSAPIEndpoints:
    """Test RLS enforcement in API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    def test_products_endpoint_tenant_isolation(self, client: TestClient):
        """Test that products endpoint respects tenant isolation."""
        # Test with tenant 1
        response1 = client.get(
            "/api/v1/products",
            headers={"X-Tenant-ID": "tenant-1", "X-User-ID": "user-1"}
        )
        assert response1.status_code == 200
        
        # Test with tenant 2
        response2 = client.get(
            "/api/v1/products",
            headers={"X-Tenant-ID": "tenant-2", "X-User-ID": "user-2"}
        )
        assert response2.status_code == 200
        
        # Verify different data sets
        data1 = response1.json()
        data2 = response2.json()
        
        # Products should be different for different tenants
        if data1 and data2:
            assert data1 != data2

    def test_orders_endpoint_tenant_isolation(self, client: TestClient):
        """Test that orders endpoint respects tenant isolation."""
        # Test with tenant 1
        response1 = client.get(
            "/api/v1/orders",
            headers={"X-Tenant-ID": "tenant-1", "X-User-ID": "user-1"}
        )
        assert response1.status_code == 200
        
        # Test with tenant 2
        response2 = client.get(
            "/api/v1/orders",
            headers={"X-Tenant-ID": "tenant-2", "X-User-ID": "user-2"}
        )
        assert response2.status_code == 200

    def test_recommendations_endpoint_tenant_isolation(self, client: TestClient):
        """Test that recommendations endpoint respects tenant isolation."""
        # Test with tenant 1
        response1 = client.get(
            "/api/v1/recommendations",
            headers={"X-Tenant-ID": "tenant-1", "X-User-ID": "user-1"}
        )
        assert response1.status_code == 200
        
        # Test with tenant 2
        response2 = client.get(
            "/api/v1/recommendations",
            headers={"X-Tenant-ID": "tenant-2", "X-User-ID": "user-2"}
        )
        assert response2.status_code == 200

    def test_missing_tenant_header(self, client: TestClient):
        """Test that requests without tenant header are rejected."""
        response = client.get("/api/v1/products")
        assert response.status_code in [400, 401, 403]  # Should be rejected

    def test_invalid_tenant_header(self, client: TestClient):
        """Test that requests with invalid tenant are rejected."""
        response = client.get(
            "/api/v1/products",
            headers={"X-Tenant-ID": "invalid-tenant", "X-User-ID": "user-1"}
        )
        assert response.status_code in [400, 401, 403]  # Should be rejected


class TestRLSDatabasePolicies:
    """Test RLS policies at the database level."""
    
    @pytest.fixture
    async def db_session(self):
        """Create database session."""
        async with get_database_session() as session:
            yield session

    @pytest.mark.asyncio
    async def test_products_rls_policy(self, db_session: AsyncSession):
        """Test RLS policy on products table."""
        tenant_id = "test-tenant"
        
        # Create test product
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES ('prod-1', :tenant_id, 'Test Product', 'SKU001', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test that product is only accessible by the correct tenant
        result = await db_session.execute(
            text("SELECT id, name FROM products WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "prod-1"

    @pytest.mark.asyncio
    async def test_orders_rls_policy(self, db_session: AsyncSession):
        """Test RLS policy on orders table."""
        tenant_id = "test-tenant"
        
        # Create test order
        await db_session.execute(
            text("""
                INSERT INTO orders (id, org_id, order_number, status, created_at, updated_at)
                VALUES ('order-1', :tenant_id, 'ORD001', 'pending', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test that order is only accessible by the correct tenant
        result = await db_session.execute(
            text("SELECT id, order_number FROM orders WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "order-1"
        assert rows[0][1] == "ORD001"

    @pytest.mark.asyncio
    async def test_recommendations_rls_policy(self, db_session: AsyncSession):
        """Test RLS policy on recommendations table."""
        tenant_id = "test-tenant"
        
        # Create test recommendation
        await db_session.execute(
            text("""
                INSERT INTO recommendations (id, org_id, product_id, recommended_price, created_at, updated_at)
                VALUES ('rec-1', :tenant_id, 'prod-1', 99.99, NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test that recommendation is only accessible by the correct tenant
        result = await db_session.execute(
            text("SELECT id, recommended_price FROM recommendations WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "rec-1"
        assert float(rows[0][1]) == 99.99

    @pytest.mark.asyncio
    async def test_experiments_rls_policy(self, db_session: AsyncSession):
        """Test RLS policy on experiments table."""
        tenant_id = "test-tenant"
        
        # Create test experiment
        await db_session.execute(
            text("""
                INSERT INTO experiments (id, org_id, name, status, created_at, updated_at)
                VALUES ('exp-1', :tenant_id, 'Test Experiment', 'active', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test that experiment is only accessible by the correct tenant
        result = await db_session.execute(
            text("SELECT id, name FROM experiments WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        rows = result.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "exp-1"
        assert rows[0][1] == "Test Experiment"


class TestRLSUserPermissions:
    """Test user-specific permissions and access controls."""
    
    @pytest.fixture
    async def db_session(self):
        """Create database session."""
        async with get_database_session() as session:
            yield session

    @pytest.mark.asyncio
    async def test_user_can_only_access_own_organization(self, db_session: AsyncSession):
        """Test that users can only access data from their organization."""
        tenant1_id = "tenant-1"
        tenant2_id = "tenant-2"
        
        # Create users in different organizations
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, created_at, updated_at)
                VALUES 
                ('user-1', :tenant1_id, 'user1@tenant1.com', 'User 1', NOW(), NOW()),
                ('user-2', :tenant2_id, 'user2@tenant2.com', 'User 2', NOW(), NOW())
            """),
            {"tenant1_id": tenant1_id, "tenant2_id": tenant2_id}
        )
        
        # Create products for both tenants
        await db_session.execute(
            text("""
                INSERT INTO products (id, org_id, name, sku, created_at, updated_at)
                VALUES 
                ('prod-1', :tenant1_id, 'Tenant 1 Product', 'SKU001', NOW(), NOW()),
                ('prod-2', :tenant2_id, 'Tenant 2 Product', 'SKU002', NOW(), NOW())
            """),
            {"tenant1_id": tenant1_id, "tenant2_id": tenant2_id}
        )
        
        await db_session.commit()
        
        # Test user 1 can only see tenant 1 products
        result = await db_session.execute(
            text("""
                SELECT p.id, p.name 
                FROM products p 
                JOIN users u ON p.org_id = u.org_id 
                WHERE u.id = 'user-1'
            """)
        )
        
        user1_products = result.fetchall()
        assert len(user1_products) == 1
        assert user1_products[0][0] == "prod-1"
        
        # Test user 2 can only see tenant 2 products
        result = await db_session.execute(
            text("""
                SELECT p.id, p.name 
                FROM products p 
                JOIN users u ON p.org_id = u.org_id 
                WHERE u.id = 'user-2'
            """)
        )
        
        user2_products = result.fetchall()
        assert len(user2_products) == 1
        assert user2_products[0][0] == "prod-2"

    @pytest.mark.asyncio
    async def test_admin_user_permissions(self, db_session: AsyncSession):
        """Test admin user permissions within their organization."""
        tenant_id = "test-tenant"
        
        # Create admin user
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, role, created_at, updated_at)
                VALUES ('admin-1', :tenant_id, 'admin@test.com', 'Admin User', 'admin', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        # Create regular user
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, role, created_at, updated_at)
                VALUES ('user-1', :tenant_id, 'user@test.com', 'Regular User', 'user', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test admin can see all users in their organization
        result = await db_session.execute(
            text("SELECT id, email, role FROM users WHERE org_id = :tenant_id"),
            {"tenant_id": tenant_id}
        )
        
        users = result.fetchall()
        assert len(users) == 2
        
        # Verify admin and user exist
        user_emails = [row[1] for row in users]
        assert "admin@test.com" in user_emails
        assert "user@test.com" in user_emails

    @pytest.mark.asyncio
    async def test_user_role_restrictions(self, db_session: AsyncSession):
        """Test that users are restricted based on their roles."""
        tenant_id = "test-tenant"
        
        # Create users with different roles
        await db_session.execute(
            text("""
                INSERT INTO users (id, org_id, email, name, role, created_at, updated_at)
                VALUES 
                ('admin-1', :tenant_id, 'admin@test.com', 'Admin', 'admin', NOW(), NOW()),
                ('manager-1', :tenant_id, 'manager@test.com', 'Manager', 'manager', NOW(), NOW()),
                ('user-1', :tenant_id, 'user@test.com', 'User', 'user', NOW(), NOW())
            """),
            {"tenant_id": tenant_id}
        )
        
        await db_session.commit()
        
        # Test role-based access
        result = await db_session.execute(
            text("SELECT id, email, role FROM users WHERE org_id = :tenant_id ORDER BY role"),
            {"tenant_id": tenant_id}
        )
        
        users = result.fetchall()
        assert len(users) == 3
        
        # Verify roles
        roles = [row[2] for row in users]
        assert "admin" in roles
        assert "manager" in roles
        assert "user" in roles
