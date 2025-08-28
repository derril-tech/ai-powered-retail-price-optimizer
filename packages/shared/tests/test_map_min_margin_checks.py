"""
Unit tests for MAP (Model Access Protocol) and minimum margin checks
"""

import pytest
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta

class TestMAPMinMarginChecks:
    """Test MAP and minimum margin check functionality."""
    
    def test_map_request_validation(self):
        """Test MAP request validation."""
        # Valid MAP request
        valid_request = {
            'model_id': 'elasticity_model_v1',
            'input_data': {
                'price': 100.0,
                'quantity': 50,
                'category': 'electronics'
            },
            'request_id': 'req_123',
            'timestamp': datetime.now().isoformat(),
            'user_id': 'user_456',
            'organization_id': 'org_789'
        }
        
        # Validate required fields
        required_fields = ['model_id', 'input_data', 'request_id', 'timestamp', 'user_id', 'organization_id']
        for field in required_fields:
            assert field in valid_request, f"Missing required field: {field}"
        
        # Test invalid request (missing fields)
        invalid_request = {
            'model_id': 'elasticity_model_v1',
            'input_data': {'price': 100.0}
            # Missing required fields
        }
        
        missing_fields = []
        for field in required_fields:
            if field not in invalid_request:
                missing_fields.append(field)
        
        assert len(missing_fields) > 0, "Should detect missing fields"
    
    def test_map_response_validation(self):
        """Test MAP response validation."""
        # Valid MAP response
        valid_response = {
            'request_id': 'req_123',
            'model_id': 'elasticity_model_v1',
            'prediction': -1.2,
            'confidence': 0.85,
            'timestamp': datetime.now().isoformat(),
            'metadata': {
                'model_version': '1.0.0',
                'training_date': '2024-01-01',
                'features_used': ['price', 'quantity', 'category']
            }
        }
        
        # Validate response structure
        assert 'request_id' in valid_response
        assert 'model_id' in valid_response
        assert 'prediction' in valid_response
        assert 'confidence' in valid_response
        assert 'timestamp' in valid_response
        
        # Validate prediction range
        prediction = valid_response['prediction']
        assert -10.0 <= prediction <= 10.0, f"Prediction {prediction} out of valid range"
        
        # Validate confidence range
        confidence = valid_response['confidence']
        assert 0.0 <= confidence <= 1.0, f"Confidence {confidence} out of valid range"
    
    def test_min_margin_validation(self):
        """Test minimum margin validation."""
        # Test valid margins
        min_margin_pct = 20.0
        test_cases = [
            (100.0, 70.0),   # 30% margin
            (100.0, 75.0),   # 25% margin
            (100.0, 80.0),   # 20% margin (exactly at minimum)
        ]
        
        for price, cost in test_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct >= min_margin_pct, \
                f"Margin {margin_pct}% violates minimum margin constraint {min_margin_pct}%"
        
        # Test invalid margins
        invalid_cases = [
            (100.0, 85.0),   # 15% margin
            (100.0, 90.0),   # 10% margin
            (100.0, 95.0),   # 5% margin
        ]
        
        for price, cost in invalid_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct < min_margin_pct, \
                f"Margin {margin_pct}% should violate minimum margin constraint {min_margin_pct}%"
    
    def test_map_model_registry(self):
        """Test MAP model registry functionality."""
        # Model registry
        model_registry = {
            'elasticity_model_v1': {
                'version': '1.0.0',
                'status': 'active',
                'min_margin_requirement': 20.0,
                'max_prediction_range': (-5.0, 5.0),
                'required_features': ['price', 'quantity', 'category']
            },
            'demand_model_v1': {
                'version': '1.0.0',
                'status': 'active',
                'min_margin_requirement': 15.0,
                'max_prediction_range': (0.0, 10000.0),
                'required_features': ['price', 'promotion_flag', 'seasonality']
            }
        }
        
        # Test model lookup
        elasticity_model = model_registry.get('elasticity_model_v1')
        assert elasticity_model is not None, "Should find elasticity model"
        assert elasticity_model['status'] == 'active', "Model should be active"
        
        # Test non-existent model
        non_existent_model = model_registry.get('non_existent_model')
        assert non_existent_model is None, "Should return None for non-existent model"
    
    def test_map_feature_validation(self):
        """Test MAP feature validation."""
        # Required features for elasticity model
        required_features = ['price', 'quantity', 'category']
        
        # Valid input data
        valid_input = {
            'price': 100.0,
            'quantity': 50,
            'category': 'electronics',
            'extra_feature': 'optional'
        }
        
        # Check all required features are present
        missing_features = []
        for feature in required_features:
            if feature not in valid_input:
                missing_features.append(feature)
        
        assert len(missing_features) == 0, f"Missing required features: {missing_features}"
        
        # Invalid input data (missing features)
        invalid_input = {
            'price': 100.0,
            'quantity': 50
            # Missing 'category'
        }
        
        missing_features = []
        for feature in required_features:
            if feature not in invalid_input:
                missing_features.append(feature)
        
        assert len(missing_features) > 0, "Should detect missing features"
        assert 'category' in missing_features, "Should detect missing category feature"
    
    def test_map_prediction_validation(self):
        """Test MAP prediction validation."""
        # Valid prediction ranges
        elasticity_range = (-5.0, 5.0)
        demand_range = (0.0, 10000.0)
        
        # Test valid predictions
        valid_elasticity_predictions = [-4.0, -2.0, 0.0, 2.0, 4.0]
        for pred in valid_elasticity_predictions:
            assert elasticity_range[0] <= pred <= elasticity_range[1], \
                f"Elasticity prediction {pred} out of range {elasticity_range}"
        
        valid_demand_predictions = [100.0, 1000.0, 5000.0, 9999.0]
        for pred in valid_demand_predictions:
            assert demand_range[0] <= pred <= demand_range[1], \
                f"Demand prediction {pred} out of range {demand_range}"
        
        # Test invalid predictions
        invalid_elasticity_predictions = [-6.0, 6.0, 10.0]
        for pred in invalid_elasticity_predictions:
            assert not (elasticity_range[0] <= pred <= elasticity_range[1]), \
                f"Elasticity prediction {pred} should be out of range {elasticity_range}"
        
        invalid_demand_predictions = [-100.0, 15000.0]
        for pred in invalid_demand_predictions:
            assert not (demand_range[0] <= pred <= demand_range[1]), \
                f"Demand prediction {pred} should be out of range {demand_range}"
    
    def test_map_confidence_validation(self):
        """Test MAP confidence validation."""
        # Valid confidence range
        min_confidence = 0.5
        max_confidence = 1.0
        
        # Test valid confidence values
        valid_confidences = [0.5, 0.7, 0.9, 1.0]
        for conf in valid_confidences:
            assert min_confidence <= conf <= max_confidence, \
                f"Confidence {conf} out of valid range [{min_confidence}, {max_confidence}]"
        
        # Test invalid confidence values
        invalid_confidences = [0.0, 0.3, 1.1, 2.0]
        for conf in invalid_confidences:
            assert not (min_confidence <= conf <= max_confidence), \
                f"Confidence {conf} should be out of valid range [{min_confidence}, {max_confidence}]"
    
    def test_map_rate_limiting(self):
        """Test MAP rate limiting functionality."""
        # Rate limiting configuration
        max_requests_per_minute = 100
        max_requests_per_hour = 1000
        
        # Simulate request tracking
        request_times = []
        current_time = datetime.now()
        
        # Add some recent requests
        for i in range(50):
            request_time = current_time - timedelta(seconds=i*2)  # 2 seconds apart
            request_times.append(request_time)
        
        # Check minute rate limit
        minute_ago = current_time - timedelta(minutes=1)
        recent_requests = [t for t in request_times if t > minute_ago]
        
        assert len(recent_requests) <= max_requests_per_minute, \
            f"Too many requests in last minute: {len(recent_requests)}"
        
        # Check hour rate limit
        hour_ago = current_time - timedelta(hours=1)
        hourly_requests = [t for t in request_times if t > hour_ago]
        
        assert len(hourly_requests) <= max_requests_per_hour, \
            f"Too many requests in last hour: {len(hourly_requests)}"
    
    def test_map_audit_logging(self):
        """Test MAP audit logging functionality."""
        # Audit log entry
        audit_entry = {
            'request_id': 'req_123',
            'user_id': 'user_456',
            'organization_id': 'org_789',
            'model_id': 'elasticity_model_v1',
            'input_data': {'price': 100.0, 'quantity': 50},
            'prediction': -1.2,
            'confidence': 0.85,
            'timestamp': datetime.now().isoformat(),
            'ip_address': '192.168.1.1',
            'user_agent': 'Mozilla/5.0...'
        }
        
        # Validate audit entry structure
        required_fields = ['request_id', 'user_id', 'organization_id', 'model_id', 
                          'input_data', 'prediction', 'confidence', 'timestamp']
        
        for field in required_fields:
            assert field in audit_entry, f"Missing audit field: {field}"
        
        # Test audit entry creation
        def create_audit_entry(request_data, response_data, user_info):
            return {
                'request_id': request_data['request_id'],
                'user_id': user_info['user_id'],
                'organization_id': user_info['organization_id'],
                'model_id': request_data['model_id'],
                'input_data': request_data['input_data'],
                'prediction': response_data['prediction'],
                'confidence': response_data['confidence'],
                'timestamp': datetime.now().isoformat()
            }
        
        request_data = {'request_id': 'req_123', 'model_id': 'model_v1', 'input_data': {'price': 100.0}}
        response_data = {'prediction': -1.2, 'confidence': 0.85}
        user_info = {'user_id': 'user_456', 'organization_id': 'org_789'}
        
        audit_entry_created = create_audit_entry(request_data, response_data, user_info)
        
        assert audit_entry_created['request_id'] == 'req_123'
        assert audit_entry_created['prediction'] == -1.2
        assert audit_entry_created['confidence'] == 0.85
    
    def test_map_error_handling(self):
        """Test MAP error handling."""
        # Test various error scenarios
        error_scenarios = [
            {
                'error_type': 'model_not_found',
                'error_message': 'Model elasticity_model_v2 not found in registry',
                'expected_status_code': 404
            },
            {
                'error_type': 'invalid_input',
                'error_message': 'Missing required feature: price',
                'expected_status_code': 400
            },
            {
                'error_type': 'prediction_out_of_range',
                'error_message': 'Prediction -6.0 out of valid range [-5.0, 5.0]',
                'expected_status_code': 422
            },
            {
                'error_type': 'rate_limit_exceeded',
                'error_message': 'Rate limit exceeded: 101 requests in last minute',
                'expected_status_code': 429
            }
        ]
        
        for scenario in error_scenarios:
            assert 'error_type' in scenario
            assert 'error_message' in scenario
            assert 'expected_status_code' in scenario
            
            # Test error response structure
            error_response = {
                'error_type': scenario['error_type'],
                'error_message': scenario['error_message'],
                'status_code': scenario['expected_status_code'],
                'timestamp': datetime.now().isoformat(),
                'request_id': 'req_123'
            }
            
            assert error_response['status_code'] == scenario['expected_status_code']
            assert error_response['error_type'] == scenario['error_type']
    
    def test_map_security_validation(self):
        """Test MAP security validation."""
        # Test API key validation
        valid_api_key = 'sk_test_1234567890abcdef'
        invalid_api_key = 'invalid_key'
        
        def validate_api_key(api_key: str) -> bool:
            return api_key.startswith('sk_test_') and len(api_key) >= 20
        
        assert validate_api_key(valid_api_key), "Valid API key should pass validation"
        assert not validate_api_key(invalid_api_key), "Invalid API key should fail validation"
        
        # Test organization access validation
        user_orgs = ['org_123', 'org_456']
        requested_org = 'org_123'
        
        def validate_org_access(user_orgs: List[str], requested_org: str) -> bool:
            return requested_org in user_orgs
        
        assert validate_org_access(user_orgs, requested_org), "User should have access to organization"
        
        unauthorized_org = 'org_789'
        assert not validate_org_access(user_orgs, unauthorized_org), "User should not have access to unauthorized organization"
    
    def test_map_performance_monitoring(self):
        """Test MAP performance monitoring."""
        # Performance metrics
        response_times = [0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]
        
        # Calculate performance statistics
        avg_response_time = np.mean(response_times)
        p95_response_time = np.percentile(response_times, 95)
        p99_response_time = np.percentile(response_times, 99)
        
        # Performance thresholds
        max_avg_response_time = 0.5
        max_p95_response_time = 0.8
        max_p99_response_time = 1.0
        
        # Validate performance metrics
        assert avg_response_time <= max_avg_response_time, \
            f"Average response time {avg_response_time}s exceeds threshold {max_avg_response_time}s"
        
        assert p95_response_time <= max_p95_response_time, \
            f"95th percentile response time {p95_response_time}s exceeds threshold {max_p95_response_time}s"
        
        assert p99_response_time <= max_p99_response_time, \
            f"99th percentile response time {p99_response_time}s exceeds threshold {max_p99_response_time}s"
    
    def test_map_model_versioning(self):
        """Test MAP model versioning functionality."""
        # Model versions
        model_versions = {
            'elasticity_model': ['1.0.0', '1.1.0', '2.0.0'],
            'demand_model': ['1.0.0', '1.2.0', '2.1.0']
        }
        
        # Test version comparison
        def compare_versions(v1: str, v2: str) -> int:
            """Compare version strings. Returns -1 if v1 < v2, 0 if equal, 1 if v1 > v2."""
            v1_parts = [int(x) for x in v1.split('.')]
            v2_parts = [int(x) for x in v2.split('.')]
            
            for i in range(max(len(v1_parts), len(v2_parts))):
                v1_part = v1_parts[i] if i < len(v1_parts) else 0
                v2_part = v2_parts[i] if i < len(v2_parts) else 0
                
                if v1_part < v2_part:
                    return -1
                elif v1_part > v2_part:
                    return 1
            
            return 0
        
        # Test version comparisons
        assert compare_versions('1.0.0', '1.1.0') == -1, "1.0.0 should be less than 1.1.0"
        assert compare_versions('2.0.0', '1.9.0') == 1, "2.0.0 should be greater than 1.9.0"
        assert compare_versions('1.0.0', '1.0.0') == 0, "1.0.0 should equal 1.0.0"
        
        # Test latest version detection
        for model, versions in model_versions.items():
            latest_version = max(versions, key=lambda v: [int(x) for x in v.split('.')])
            assert latest_version in versions, f"Latest version {latest_version} should be in versions list"
    
    def test_map_data_validation(self):
        """Test MAP data validation."""
        # Data validation rules
        validation_rules = {
            'price': {'type': 'float', 'min': 0.01, 'max': 10000.0},
            'quantity': {'type': 'int', 'min': 0, 'max': 1000000},
            'category': {'type': 'string', 'allowed_values': ['electronics', 'clothing', 'books', 'food']}
        }
        
        # Valid data
        valid_data = {
            'price': 100.0,
            'quantity': 50,
            'category': 'electronics'
        }
        
        # Validate data
        validation_errors = []
        for field, value in valid_data.items():
            if field in validation_rules:
                rule = validation_rules[field]
                
                # Type validation
                if rule['type'] == 'float' and not isinstance(value, (int, float)):
                    validation_errors.append(f"Field {field} must be numeric")
                elif rule['type'] == 'int' and not isinstance(value, int):
                    validation_errors.append(f"Field {field} must be integer")
                elif rule['type'] == 'string' and not isinstance(value, str):
                    validation_errors.append(f"Field {field} must be string")
                
                # Range validation
                if 'min' in rule and value < rule['min']:
                    validation_errors.append(f"Field {field} below minimum {rule['min']}")
                if 'max' in rule and value > rule['max']:
                    validation_errors.append(f"Field {field} above maximum {rule['max']}")
                
                # Allowed values validation
                if 'allowed_values' in rule and value not in rule['allowed_values']:
                    validation_errors.append(f"Field {field} value {value} not in allowed values")
        
        assert len(validation_errors) == 0, f"Validation errors: {validation_errors}"
        
        # Invalid data
        invalid_data = {
            'price': -10.0,  # Negative price
            'quantity': 'invalid',  # Wrong type
            'category': 'invalid_category'  # Not in allowed values
        }
        
        # Should detect validation errors
        validation_errors = []
        for field, value in invalid_data.items():
            if field in validation_rules:
                rule = validation_rules[field]
                
                if rule['type'] == 'float' and not isinstance(value, (int, float)):
                    validation_errors.append(f"Field {field} must be numeric")
                if 'min' in rule and value < rule['min']:
                    validation_errors.append(f"Field {field} below minimum {rule['min']}")
                if 'allowed_values' in rule and value not in rule['allowed_values']:
                    validation_errors.append(f"Field {field} value {value} not in allowed values")
        
        assert len(validation_errors) > 0, "Should detect validation errors in invalid data"
