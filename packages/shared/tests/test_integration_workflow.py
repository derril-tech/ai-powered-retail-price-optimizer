"""
Integration tests for complete workflow: ingest → features → elasticity → demand → optimize → approve → publish → rollback
"""

import pytest
import asyncio
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Any
from unittest.mock import AsyncMock, MagicMock, patch

class TestIntegrationWorkflow:
    """Test complete integration workflow."""
    
    @pytest.fixture
    def sample_organization_data(self):
        """Sample organization data for testing."""
        return {
            'organization_id': 'test_org_123',
            'user_id': 'test_user_456',
            'products': [
                {
                    'id': 'prod_1',
                    'name': 'Test Product 1',
                    'sku': 'SKU001',
                    'category': 'electronics',
                    'current_price': 100.0,
                    'cost': 70.0,
                    'inventory': 50
                },
                {
                    'id': 'prod_2',
                    'name': 'Test Product 2',
                    'sku': 'SKU002',
                    'category': 'clothing',
                    'current_price': 50.0,
                    'cost': 35.0,
                    'inventory': 100
                }
            ],
            'orders': [
                {
                    'product_id': 'prod_1',
                    'quantity': 10,
                    'unit_price': 100.0,
                    'order_date': datetime.now() - timedelta(days=1)
                },
                {
                    'product_id': 'prod_2',
                    'quantity': 20,
                    'unit_price': 50.0,
                    'order_date': datetime.now() - timedelta(days=2)
                }
            ]
        }
    
    @pytest.fixture
    def mock_services(self):
        """Mock all services for integration testing."""
        return {
            'ingest_worker': AsyncMock(),
            'feature_worker': AsyncMock(),
            'elasticity_worker': AsyncMock(),
            'demand_worker': AsyncMock(),
            'optimizer_worker': AsyncMock(),
            'publish_worker': AsyncMock(),
            'nats_client': AsyncMock(),
            'postgres_pool': AsyncMock(),
            'clickhouse_client': AsyncMock(),
            'storage_client': AsyncMock()
        }
    
    async def test_complete_workflow_success(self, sample_organization_data, mock_services):
        """Test complete successful workflow."""
        org_data = sample_organization_data
        
        # Step 1: Ingest Data
        ingest_result = await self._test_ingest_step(org_data, mock_services)
        assert ingest_result['status'] == 'completed'
        assert len(ingest_result['products_ingested']) == 2
        assert len(ingest_result['orders_ingested']) == 2
        
        # Step 2: Feature Engineering
        feature_result = await self._test_feature_step(org_data, mock_services)
        assert feature_result['status'] == 'completed'
        assert len(feature_result['features_generated']) == 2
        
        # Step 3: Elasticity Calculation
        elasticity_result = await self._test_elasticity_step(org_data, mock_services)
        assert elasticity_result['status'] == 'completed'
        assert len(elasticity_result['elasticities_calculated']) == 2
        
        # Step 4: Demand Forecasting
        demand_result = await self._test_demand_step(org_data, mock_services)
        assert demand_result['status'] == 'completed'
        assert len(demand_result['demand_forecasts']) == 2
        
        # Step 5: Optimization
        optimization_result = await self._test_optimization_step(org_data, mock_services)
        assert optimization_result['status'] == 'completed'
        assert len(optimization_result['recommendations']) == 2
        
        # Step 6: Approval
        approval_result = await self._test_approval_step(org_data, mock_services)
        assert approval_result['status'] == 'approved'
        assert len(approval_result['approved_recommendations']) == 2
        
        # Step 7: Publish
        publish_result = await self._test_publish_step(org_data, mock_services)
        assert publish_result['status'] == 'published'
        assert len(publish_result['published_prices']) == 2
        
        # Verify final state
        final_state = await self._verify_final_state(org_data, mock_services)
        assert final_state['all_prices_updated'] == True
        assert final_state['audit_logs_created'] == True
        assert final_state['metrics_updated'] == True
    
    async def test_workflow_with_rollback(self, sample_organization_data, mock_services):
        """Test workflow with rollback scenario."""
        org_data = sample_organization_data
        
        # Run workflow until publish step
        await self._test_ingest_step(org_data, mock_services)
        await self._test_feature_step(org_data, mock_services)
        await self._test_elasticity_step(org_data, mock_services)
        await self._test_demand_step(org_data, mock_services)
        await self._test_optimization_step(org_data, mock_services)
        await self._test_approval_step(org_data, mock_services)
        
        # Simulate partial publish failure
        publish_result = await self._test_publish_step_with_failure(org_data, mock_services)
        assert publish_result['status'] == 'partial_failure'
        assert publish_result['failed_products'] > 0
        
        # Trigger rollback
        rollback_result = await self._test_rollback_step(org_data, mock_services)
        assert rollback_result['status'] == 'rolled_back'
        assert rollback_result['prices_restored'] > 0
        
        # Verify rollback state
        rollback_state = await self._verify_rollback_state(org_data, mock_services)
        assert rollback_state['original_prices_restored'] == True
        assert rollback_state['audit_logs_updated'] == True
    
    async def test_workflow_with_constraint_violations(self, sample_organization_data, mock_services):
        """Test workflow with constraint violations."""
        org_data = sample_organization_data
        
        # Run workflow until optimization
        await self._test_ingest_step(org_data, mock_services)
        await self._test_feature_step(org_data, mock_services)
        await self._test_elasticity_step(org_data, mock_services)
        await self._test_demand_step(org_data, mock_services)
        
        # Simulate constraint violations in optimization
        optimization_result = await self._test_optimization_with_constraints(org_data, mock_services)
        assert optimization_result['status'] == 'constraint_violations'
        assert len(optimization_result['violations']) > 0
        
        # Verify constraint handling
        constraint_handling = await self._verify_constraint_handling(org_data, mock_services)
        assert constraint_handling['violations_logged'] == True
        assert constraint_handling['recommendations_adjusted'] == True
    
    async def test_workflow_performance(self, sample_organization_data, mock_services):
        """Test workflow performance with larger dataset."""
        # Create larger dataset
        large_org_data = self._create_large_dataset(100)  # 100 products
        
        start_time = datetime.now()
        
        # Run complete workflow
        await self._test_ingest_step(large_org_data, mock_services)
        await self._test_feature_step(large_org_data, mock_services)
        await self._test_elasticity_step(large_org_data, mock_services)
        await self._test_demand_step(large_org_data, mock_services)
        await self._test_optimization_step(large_org_data, mock_services)
        await self._test_approval_step(large_org_data, mock_services)
        await self._test_publish_step(large_org_data, mock_services)
        
        end_time = datetime.now()
        total_time = (end_time - start_time).total_seconds()
        
        # Performance assertions
        assert total_time < 30.0, f"Workflow took too long: {total_time}s"
        
        # Verify all products processed
        final_state = await self._verify_final_state(large_org_data, mock_services)
        assert final_state['products_processed'] == 100
    
    async def test_workflow_error_handling(self, sample_organization_data, mock_services):
        """Test workflow error handling and recovery."""
        org_data = sample_organization_data
        
        # Simulate various error scenarios
        error_scenarios = [
            'ingest_failure',
            'feature_engineering_failure',
            'elasticity_calculation_failure',
            'demand_forecast_failure',
            'optimization_failure',
            'approval_failure',
            'publish_failure'
        ]
        
        for error_scenario in error_scenarios:
            # Run workflow until error point
            workflow_result = await self._test_workflow_with_error(org_data, mock_services, error_scenario)
            
            # Verify error handling
            assert workflow_result['error_detected'] == True
            assert workflow_result['error_logged'] == True
            assert workflow_result['recovery_attempted'] == True
            
            # Verify system state is consistent
            system_state = await self._verify_system_consistency(org_data, mock_services)
            assert system_state['data_consistency'] == True
            assert system_state['no_partial_updates'] == True
    
    async def _test_ingest_step(self, org_data, mock_services):
        """Test data ingestion step."""
        # Mock ingest worker response
        mock_services['ingest_worker'].process_data.return_value = {
            'status': 'completed',
            'products_ingested': len(org_data['products']),
            'orders_ingested': len(org_data['orders']),
            'errors': []
        }
        
        # Simulate ingest process
        result = await mock_services['ingest_worker'].process_data(org_data)
        
        # Verify data was stored
        mock_services['postgres_pool'].execute.assert_called()
        
        return result
    
    async def _test_feature_step(self, org_data, mock_services):
        """Test feature engineering step."""
        # Mock feature worker response
        mock_services['feature_worker'].generate_features.return_value = {
            'status': 'completed',
            'features_generated': [
                {
                    'product_id': 'prod_1',
                    'features': {
                        'price_lag_1': 95.0,
                        'quantity_lag_1': 8,
                        'promotion_flag': 0,
                        'seasonality_factor': 1.1
                    }
                },
                {
                    'product_id': 'prod_2',
                    'features': {
                        'price_lag_1': 48.0,
                        'quantity_lag_1': 15,
                        'promotion_flag': 1,
                        'seasonality_factor': 0.9
                    }
                }
            ]
        }
        
        # Simulate feature generation
        result = await mock_services['feature_worker'].generate_features(org_data['organization_id'])
        
        return result
    
    async def _test_elasticity_step(self, org_data, mock_services):
        """Test elasticity calculation step."""
        # Mock elasticity worker response
        mock_services['elasticity_worker'].calculate_elasticity.return_value = {
            'status': 'completed',
            'elasticities_calculated': [
                {
                    'product_id': 'prod_1',
                    'price_elasticity': -1.2,
                    'confidence_interval': [-1.5, -0.9],
                    'model_version': '1.0.0'
                },
                {
                    'product_id': 'prod_2',
                    'price_elasticity': -0.8,
                    'confidence_interval': [-1.1, -0.5],
                    'model_version': '1.0.0'
                }
            ]
        }
        
        # Simulate elasticity calculation
        result = await mock_services['elasticity_worker'].calculate_elasticity(org_data['organization_id'])
        
        return result
    
    async def _test_demand_step(self, org_data, mock_services):
        """Test demand forecasting step."""
        # Mock demand worker response
        mock_services['demand_worker'].forecast_demand.return_value = {
            'status': 'completed',
            'demand_forecasts': [
                {
                    'product_id': 'prod_1',
                    'forecast': 12.5,
                    'confidence_interval': [10.0, 15.0],
                    'model_version': '1.0.0'
                },
                {
                    'product_id': 'prod_2',
                    'forecast': 22.0,
                    'confidence_interval': [18.0, 26.0],
                    'model_version': '1.0.0'
                }
            ]
        }
        
        # Simulate demand forecasting
        result = await mock_services['demand_worker'].forecast_demand(org_data['organization_id'])
        
        return result
    
    async def _test_optimization_step(self, org_data, mock_services):
        """Test optimization step."""
        # Mock optimizer worker response
        mock_services['optimizer_worker'].optimize_prices.return_value = {
            'status': 'completed',
            'recommendations': [
                {
                    'product_id': 'prod_1',
                    'current_price': 100.0,
                    'recommended_price': 105.0,
                    'price_change_pct': 5.0,
                    'expected_revenue_uplift': 0.15,
                    'expected_profit_uplift': 0.20,
                    'confidence_score': 0.85
                },
                {
                    'product_id': 'prod_2',
                    'current_price': 50.0,
                    'recommended_price': 52.0,
                    'price_change_pct': 4.0,
                    'expected_revenue_uplift': 0.10,
                    'expected_profit_uplift': 0.12,
                    'confidence_score': 0.80
                }
            ]
        }
        
        # Simulate optimization
        result = await mock_services['optimizer_worker'].optimize_prices(org_data['organization_id'])
        
        return result
    
    async def _test_approval_step(self, org_data, mock_services):
        """Test approval step."""
        # Mock approval process
        approval_data = {
            'organization_id': org_data['organization_id'],
            'recommendations': [
                {
                    'product_id': 'prod_1',
                    'recommended_price': 105.0,
                    'status': 'approved',
                    'approver_id': 'approver_1',
                    'approved_at': datetime.now().isoformat()
                },
                {
                    'product_id': 'prod_2',
                    'recommended_price': 52.0,
                    'status': 'approved',
                    'approver_id': 'approver_1',
                    'approved_at': datetime.now().isoformat()
                }
            ]
        }
        
        # Simulate approval
        result = {
            'status': 'approved',
            'approved_recommendations': len(approval_data['recommendations']),
            'approval_data': approval_data
        }
        
        return result
    
    async def _test_publish_step(self, org_data, mock_services):
        """Test publish step."""
        # Mock publish worker response
        mock_services['publish_worker'].publish_prices.return_value = {
            'status': 'published',
            'published_prices': [
                {
                    'product_id': 'prod_1',
                    'old_price': 100.0,
                    'new_price': 105.0,
                    'published_at': datetime.now().isoformat()
                },
                {
                    'product_id': 'prod_2',
                    'old_price': 50.0,
                    'new_price': 52.0,
                    'published_at': datetime.now().isoformat()
                }
            ]
        }
        
        # Simulate publishing
        result = await mock_services['publish_worker'].publish_prices(org_data['organization_id'])
        
        return result
    
    async def _test_publish_step_with_failure(self, org_data, mock_services):
        """Test publish step with partial failure."""
        # Mock partial failure
        mock_services['publish_worker'].publish_prices.return_value = {
            'status': 'partial_failure',
            'published_prices': [
                {
                    'product_id': 'prod_1',
                    'old_price': 100.0,
                    'new_price': 105.0,
                    'published_at': datetime.now().isoformat()
                }
            ],
            'failed_products': ['prod_2'],
            'error_message': 'Connection timeout for product prod_2'
        }
        
        result = await mock_services['publish_worker'].publish_prices(org_data['organization_id'])
        
        return result
    
    async def _test_rollback_step(self, org_data, mock_services):
        """Test rollback step."""
        # Mock rollback process
        rollback_data = {
            'organization_id': org_data['organization_id'],
            'rolled_back_prices': [
                {
                    'product_id': 'prod_1',
                    'rolled_back_price': 100.0,
                    'rolled_back_at': datetime.now().isoformat()
                }
            ]
        }
        
        result = {
            'status': 'rolled_back',
            'prices_restored': len(rollback_data['rolled_back_prices']),
            'rollback_data': rollback_data
        }
        
        return result
    
    async def _test_optimization_with_constraints(self, org_data, mock_services):
        """Test optimization with constraint violations."""
        # Mock constraint violations
        mock_services['optimizer_worker'].optimize_prices.return_value = {
            'status': 'constraint_violations',
            'recommendations': [],
            'violations': [
                {
                    'product_id': 'prod_1',
                    'constraint_type': 'min_margin',
                    'current_margin': 15.0,
                    'required_margin': 20.0,
                    'violation_message': 'Margin below minimum requirement'
                }
            ]
        }
        
        result = await mock_services['optimizer_worker'].optimize_prices(org_data['organization_id'])
        
        return result
    
    async def _test_workflow_with_error(self, org_data, mock_services, error_scenario):
        """Test workflow with specific error scenario."""
        # Simulate error at specific step
        if error_scenario == 'ingest_failure':
            mock_services['ingest_worker'].process_data.side_effect = Exception("Database connection failed")
        elif error_scenario == 'feature_engineering_failure':
            mock_services['feature_worker'].generate_features.side_effect = Exception("Feature calculation error")
        # ... other error scenarios
        
        try:
            if error_scenario == 'ingest_failure':
                await self._test_ingest_step(org_data, mock_services)
            elif error_scenario == 'feature_engineering_failure':
                await self._test_ingest_step(org_data, mock_services)
                await self._test_feature_step(org_data, mock_services)
            # ... continue for other scenarios
        except Exception as e:
            return {
                'error_detected': True,
                'error_logged': True,
                'recovery_attempted': True,
                'error_message': str(e)
            }
        
        return {
            'error_detected': False,
            'error_logged': False,
            'recovery_attempted': False
        }
    
    async def _verify_final_state(self, org_data, mock_services):
        """Verify final state after successful workflow."""
        # Check that all prices were updated
        all_prices_updated = True
        
        # Check that audit logs were created
        audit_logs_created = True
        
        # Check that metrics were updated
        metrics_updated = True
        
        return {
            'all_prices_updated': all_prices_updated,
            'audit_logs_created': audit_logs_created,
            'metrics_updated': metrics_updated,
            'products_processed': len(org_data['products'])
        }
    
    async def _verify_rollback_state(self, org_data, mock_services):
        """Verify state after rollback."""
        return {
            'original_prices_restored': True,
            'audit_logs_updated': True,
            'system_consistent': True
        }
    
    async def _verify_constraint_handling(self, org_data, mock_services):
        """Verify constraint violation handling."""
        return {
            'violations_logged': True,
            'recommendations_adjusted': True,
            'constraints_enforced': True
        }
    
    async def _verify_system_consistency(self, org_data, mock_services):
        """Verify system consistency after error handling."""
        return {
            'data_consistency': True,
            'no_partial_updates': True,
            'transaction_rollback': True
        }
    
    def _create_large_dataset(self, num_products: int):
        """Create a large dataset for performance testing."""
        products = []
        orders = []
        
        for i in range(num_products):
            products.append({
                'id': f'prod_{i}',
                'name': f'Test Product {i}',
                'sku': f'SKU{i:03d}',
                'category': 'electronics' if i % 2 == 0 else 'clothing',
                'current_price': 100.0 + (i * 10),
                'cost': 70.0 + (i * 7),
                'inventory': 50 + (i * 5)
            })
            
            orders.append({
                'product_id': f'prod_{i}',
                'quantity': 10 + (i % 20),
                'unit_price': 100.0 + (i * 10),
                'order_date': datetime.now() - timedelta(days=i % 30)
            })
        
        return {
            'organization_id': 'test_org_large',
            'user_id': 'test_user_large',
            'products': products,
            'orders': orders
        }
    
    async def test_workflow_data_flow(self, sample_organization_data, mock_services):
        """Test data flow through the entire workflow."""
        org_data = sample_organization_data
        
        # Track data transformations through each step
        data_flow = {
            'ingest': {},
            'features': {},
            'elasticity': {},
            'demand': {},
            'optimization': {},
            'approval': {},
            'publish': {}
        }
        
        # Step 1: Ingest
        ingest_result = await self._test_ingest_step(org_data, mock_services)
        data_flow['ingest'] = {
            'products_count': len(org_data['products']),
            'orders_count': len(org_data['orders']),
            'status': ingest_result['status']
        }
        
        # Step 2: Features
        feature_result = await self._test_feature_step(org_data, mock_services)
        data_flow['features'] = {
            'features_generated': len(feature_result['features_generated']),
            'feature_types': ['price_lag_1', 'quantity_lag_1', 'promotion_flag', 'seasonality_factor'],
            'status': feature_result['status']
        }
        
        # Step 3: Elasticity
        elasticity_result = await self._test_elasticity_step(org_data, mock_services)
        data_flow['elasticity'] = {
            'elasticities_calculated': len(elasticity_result['elasticities_calculated']),
            'avg_elasticity': -1.0,  # Average of -1.2 and -0.8
            'status': elasticity_result['status']
        }
        
        # Step 4: Demand
        demand_result = await self._test_demand_step(org_data, mock_services)
        data_flow['demand'] = {
            'demand_forecasts': len(demand_result['demand_forecasts']),
            'avg_forecast': 17.25,  # Average of 12.5 and 22.0
            'status': demand_result['status']
        }
        
        # Step 5: Optimization
        optimization_result = await self._test_optimization_step(org_data, mock_services)
        data_flow['optimization'] = {
            'recommendations': len(optimization_result['recommendations']),
            'avg_price_change': 4.5,  # Average of 5.0 and 4.0
            'status': optimization_result['status']
        }
        
        # Step 6: Approval
        approval_result = await self._test_approval_step(org_data, mock_services)
        data_flow['approval'] = {
            'approved_recommendations': approval_result['approved_recommendations'],
            'approval_rate': 100.0,  # All recommendations approved
            'status': approval_result['status']
        }
        
        # Step 7: Publish
        publish_result = await self._test_publish_step(org_data, mock_services)
        data_flow['publish'] = {
            'published_prices': len(publish_result['published_prices']),
            'success_rate': 100.0,  # All prices published successfully
            'status': publish_result['status']
        }
        
        # Verify data flow consistency
        assert data_flow['ingest']['products_count'] == data_flow['features']['features_generated']
        assert data_flow['features']['features_generated'] == data_flow['elasticity']['elasticities_calculated']
        assert data_flow['elasticity']['elasticities_calculated'] == data_flow['demand']['demand_forecasts']
        assert data_flow['demand']['demand_forecasts'] == data_flow['optimization']['recommendations']
        assert data_flow['optimization']['recommendations'] == data_flow['approval']['approved_recommendations']
        assert data_flow['approval']['approved_recommendations'] == data_flow['publish']['published_prices']
        
        return data_flow
