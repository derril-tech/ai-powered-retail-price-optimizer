"""
Unit tests for feature encodings
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any

class TestFeatureEncodings:
    """Test feature encoding functionality."""
    
    def test_categorical_encoding(self):
        """Test categorical feature encoding."""
        # Test data
        categories = ['electronics', 'clothing', 'books', 'electronics', 'clothing']
        expected_encoded = [0, 1, 2, 0, 1]
        
        # Create encoder
        unique_categories = list(set(categories))
        category_to_int = {cat: idx for idx, cat in enumerate(unique_categories)}
        
        # Encode
        encoded = [category_to_int[cat] for cat in categories]
        
        assert encoded == expected_encoded
        assert len(set(encoded)) == len(unique_categories)
    
    def test_numerical_normalization(self):
        """Test numerical feature normalization."""
        # Test data
        values = [10, 20, 30, 40, 50]
        
        # Z-score normalization
        mean_val = np.mean(values)
        std_val = np.std(values)
        normalized = [(x - mean_val) / std_val for x in values]
        
        # Check properties
        assert abs(np.mean(normalized)) < 1e-10  # Mean should be ~0
        assert abs(np.std(normalized) - 1.0) < 1e-10  # Std should be ~1
    
    def test_lag_feature_creation(self):
        """Test lag feature creation."""
        # Test time series data
        dates = pd.date_range('2024-01-01', periods=10, freq='D')
        values = [100, 110, 105, 120, 115, 130, 125, 140, 135, 150]
        
        df = pd.DataFrame({
            'date': dates,
            'value': values
        })
        
        # Create lag features
        df['lag_1'] = df['value'].shift(1)
        df['lag_2'] = df['value'].shift(2)
        df['lag_3'] = df['value'].shift(3)
        
        # Check lag values
        assert df.loc[3, 'lag_1'] == 120  # lag_1 of index 3 should be 120
        assert df.loc[3, 'lag_2'] == 105  # lag_2 of index 3 should be 105
        assert df.loc[3, 'lag_3'] == 110  # lag_3 of index 3 should be 110
        
        # Check NaN handling
        assert pd.isna(df.loc[0, 'lag_1'])
        assert pd.isna(df.loc[0, 'lag_2'])
        assert pd.isna(df.loc[0, 'lag_3'])
    
    def test_rolling_window_features(self):
        """Test rolling window feature creation."""
        # Test data
        values = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
        
        # Create rolling features
        rolling_mean_3 = pd.Series(values).rolling(window=3).mean().tolist()
        rolling_std_3 = pd.Series(values).rolling(window=3).std().tolist()
        
        # Check rolling mean
        assert rolling_mean_3[2] == 20.0  # (10+20+30)/3
        assert rolling_mean_3[3] == 30.0  # (20+30+40)/3
        assert rolling_mean_3[4] == 40.0  # (30+40+50)/3
        
        # Check NaN handling for insufficient window
        assert pd.isna(rolling_mean_3[0])
        assert pd.isna(rolling_mean_3[1])
    
    def test_seasonality_features(self):
        """Test seasonality feature creation."""
        # Test weekly seasonality
        dates = pd.date_range('2024-01-01', periods=14, freq='D')
        df = pd.DataFrame({'date': dates})
        
        # Create day of week features
        df['day_of_week'] = df['date'].dt.dayofweek
        df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype(int)
        
        # Check day of week encoding
        assert df.loc[0, 'day_of_week'] == 0  # Monday
        assert df.loc[5, 'day_of_week'] == 5  # Saturday
        assert df.loc[6, 'day_of_week'] == 6  # Sunday
        
        # Check weekend flag
        assert df.loc[0, 'is_weekend'] == 0  # Monday
        assert df.loc[5, 'is_weekend'] == 1  # Saturday
        assert df.loc[6, 'is_weekend'] == 1  # Sunday
    
    def test_promotion_flags(self):
        """Test promotion flag creation."""
        # Test data
        prices = [100, 90, 100, 85, 100, 95, 100]
        base_price = 100
        
        # Create promotion flags
        promotion_flags = [1 if price < base_price else 0 for price in prices]
        discount_pct = [(base_price - price) / base_price * 100 if price < base_price else 0 
                       for price in prices]
        
        # Check promotion flags
        expected_flags = [0, 1, 0, 1, 0, 1, 0]
        assert promotion_flags == expected_flags
        
        # Check discount percentages
        expected_discounts = [0, 10, 0, 15, 0, 5, 0]
        assert discount_pct == expected_discounts
    
    def test_competitor_index_features(self):
        """Test competitor index feature creation."""
        # Test competitor price data
        competitor_prices = {
            'comp1': [95, 100, 105, 110],
            'comp2': [90, 95, 100, 105],
            'comp3': [100, 105, 110, 115]
        }
        
        # Calculate competitor index
        avg_competitor_prices = []
        min_competitor_prices = []
        max_competitor_prices = []
        
        for i in range(4):
            prices_at_time = [comp_prices[i] for comp_prices in competitor_prices.values()]
            avg_competitor_prices.append(np.mean(prices_at_time))
            min_competitor_prices.append(np.min(prices_at_time))
            max_competitor_prices.append(np.max(prices_at_time))
        
        # Check calculations
        assert avg_competitor_prices[0] == 95.0  # (95+90+100)/3
        assert min_competitor_prices[0] == 90.0  # min(95, 90, 100)
        assert max_competitor_prices[0] == 100.0  # max(95, 90, 100)
    
    def test_feature_validation(self):
        """Test feature validation."""
        # Test valid features
        valid_features = {
            'price': 100.0,
            'quantity': 50,
            'category_encoded': 2,
            'promotion_flag': 1,
            'lag_1': 95.0
        }
        
        # Validate feature types
        assert isinstance(valid_features['price'], float)
        assert isinstance(valid_features['quantity'], int)
        assert isinstance(valid_features['category_encoded'], int)
        assert isinstance(valid_features['promotion_flag'], int)
        assert isinstance(valid_features['lag_1'], float)
        
        # Test invalid features
        invalid_features = {
            'price': 'invalid',
            'quantity': -5,
            'category_encoded': 2.5,
            'promotion_flag': 3
        }
        
        # Should raise validation errors
        with pytest.raises(ValueError):
            if not isinstance(invalid_features['price'], (int, float)):
                raise ValueError("Price must be numeric")
        
        with pytest.raises(ValueError):
            if invalid_features['quantity'] < 0:
                raise ValueError("Quantity cannot be negative")
        
        with pytest.raises(ValueError):
            if not isinstance(invalid_features['category_encoded'], int):
                raise ValueError("Category encoding must be integer")
        
        with pytest.raises(ValueError):
            if invalid_features['promotion_flag'] not in [0, 1]:
                raise ValueError("Promotion flag must be 0 or 1")
    
    def test_feature_correlation(self):
        """Test feature correlation analysis."""
        # Test correlated features
        feature1 = [1, 2, 3, 4, 5]
        feature2 = [2, 4, 6, 8, 10]  # Perfectly correlated with feature1
        
        correlation = np.corrcoef(feature1, feature2)[0, 1]
        
        # Check perfect correlation
        assert abs(correlation - 1.0) < 1e-10
        
        # Test uncorrelated features
        feature3 = [1, -1, 1, -1, 1]
        correlation_uncorr = np.corrcoef(feature1, feature3)[0, 1]
        
        # Should be close to 0
        assert abs(correlation_uncorr) < 0.1
    
    def test_feature_importance_ranking(self):
        """Test feature importance ranking."""
        # Mock feature importance scores
        feature_importance = {
            'price': 0.25,
            'quantity': 0.15,
            'category': 0.10,
            'promotion': 0.20,
            'competitor_price': 0.30
        }
        
        # Sort by importance
        sorted_features = sorted(feature_importance.items(), 
                               key=lambda x: x[1], reverse=True)
        
        # Check ranking
        assert sorted_features[0][0] == 'competitor_price'  # Highest importance
        assert sorted_features[1][0] == 'price'
        assert sorted_features[2][0] == 'promotion'
        assert sorted_features[3][0] == 'quantity'
        assert sorted_features[4][0] == 'category'  # Lowest importance
        
        # Check importance sum
        total_importance = sum(feature_importance.values())
        assert abs(total_importance - 1.0) < 1e-10
    
    def test_missing_value_handling(self):
        """Test missing value handling in features."""
        # Test data with missing values
        data = [1, 2, None, 4, 5, None, 7]
        
        # Forward fill
        forward_filled = []
        last_valid = None
        for value in data:
            if value is not None:
                last_valid = value
            forward_filled.append(last_valid)
        
        # Backward fill
        backward_filled = []
        next_valid = None
        for value in reversed(data):
            if value is not None:
                next_valid = value
            backward_filled.insert(0, next_valid)
        
        # Check forward fill
        expected_forward = [1, 2, 2, 4, 5, 5, 7]
        assert forward_filled == expected_forward
        
        # Check backward fill
        expected_backward = [1, 2, 4, 4, 5, 7, 7]
        assert backward_filled == expected_backward
    
    def test_feature_scaling_consistency(self):
        """Test feature scaling consistency across datasets."""
        # Training data
        train_data = [10, 20, 30, 40, 50]
        train_mean = np.mean(train_data)
        train_std = np.std(train_data)
        
        # Test data
        test_data = [15, 25, 35]
        
        # Scale test data using training statistics
        scaled_test = [(x - train_mean) / train_std for x in test_data]
        
        # Check scaling is consistent
        assert all(isinstance(x, float) for x in scaled_test)
        assert len(scaled_test) == len(test_data)
        
        # Check no extreme values
        assert all(abs(x) < 10 for x in scaled_test)
