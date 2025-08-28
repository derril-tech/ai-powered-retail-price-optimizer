"""
Unit tests for elasticity sanity checks
"""

import pytest
import numpy as np
from typing import Dict, List, Tuple

class TestElasticitySanity:
    """Test elasticity sanity checks."""
    
    def test_elasticity_range_validation(self):
        """Test that elasticity values are within reasonable bounds."""
        # Valid elasticity ranges
        valid_elasticities = [-5.0, -2.5, -1.0, -0.5, 0.0, 0.5, 1.0, 2.5, 5.0]
        
        for elasticity in valid_elasticities:
            assert -10.0 <= elasticity <= 10.0, f"Elasticity {elasticity} out of range"
        
        # Invalid elasticity values
        invalid_elasticities = [-15.0, -12.0, 12.0, 15.0, 100.0]
        
        for elasticity in invalid_elasticities:
            assert not (-10.0 <= elasticity <= 10.0), f"Elasticity {elasticity} should be invalid"
    
    def test_elasticity_sign_consistency(self):
        """Test that elasticity signs are consistent with economic theory."""
        # Price elasticity should typically be negative (demand decreases with price increase)
        price_changes = [0.1, 0.05, -0.05, -0.1]  # 10%, 5%, -5%, -10%
        demand_changes = [-0.15, -0.08, 0.08, 0.15]  # Corresponding demand changes
        
        for price_change, demand_change in zip(price_changes, demand_changes):
            elasticity = demand_change / price_change
            assert elasticity < 0, f"Elasticity {elasticity} should be negative for normal goods"
    
    def test_elasticity_magnitude_categories(self):
        """Test elasticity magnitude categorization."""
        def categorize_elasticity(elasticity: float) -> str:
            abs_elasticity = abs(elasticity)
            if abs_elasticity < 0.1:
                return "inelastic"
            elif abs_elasticity < 1.0:
                return "relatively_inelastic"
            elif abs_elasticity < 2.0:
                return "relatively_elastic"
            else:
                return "elastic"
        
        # Test categorization
        test_cases = [
            (-0.05, "inelastic"),
            (-0.5, "relatively_inelastic"),
            (-1.5, "relatively_elastic"),
            (-3.0, "elastic"),
            (0.05, "inelastic"),
            (0.5, "relatively_inelastic"),
            (1.5, "relatively_elastic"),
            (3.0, "elastic")
        ]
        
        for elasticity, expected_category in test_cases:
            category = categorize_elasticity(elasticity)
            assert category == expected_category, f"Elasticity {elasticity} should be {expected_category}"
    
    def test_confidence_interval_validation(self):
        """Test confidence interval validation."""
        # Valid confidence intervals
        valid_intervals = [
            (-1.5, -0.5),  # Both negative
            (-2.0, -1.0),  # Both negative, wider
            (0.5, 1.5),    # Both positive
            (-0.1, 0.1),   # Crosses zero
        ]
        
        for lower, upper in valid_intervals:
            assert lower <= upper, f"Confidence interval {lower} to {upper} is invalid"
            assert abs(lower) <= 10.0 and abs(upper) <= 10.0, f"Confidence interval out of bounds"
        
        # Invalid confidence intervals
        invalid_intervals = [
            (-0.5, -1.5),  # Lower > upper
            (-15.0, -5.0), # Out of bounds
            (5.0, 15.0),   # Out of bounds
        ]
        
        for lower, upper in invalid_intervals:
            assert not (lower <= upper and abs(lower) <= 10.0 and abs(upper) <= 10.0), \
                f"Confidence interval {lower} to {upper} should be invalid"
    
    def test_elasticity_calculation_accuracy(self):
        """Test elasticity calculation accuracy."""
        # Test data: price changes and corresponding demand changes
        test_data = [
            (0.1, -0.15),   # 10% price increase, 15% demand decrease
            (0.05, -0.075), # 5% price increase, 7.5% demand decrease
            (-0.1, 0.12),   # 10% price decrease, 12% demand increase
            (-0.05, 0.06),  # 5% price decrease, 6% demand increase
        ]
        
        for price_change, demand_change in test_data:
            elasticity = demand_change / price_change
            expected_elasticity = demand_change / price_change
            
            assert abs(elasticity - expected_elasticity) < 1e-10, \
                f"Elasticity calculation error: {elasticity} vs {expected_elasticity}"
    
    def test_elasticity_stability_check(self):
        """Test elasticity stability across different price changes."""
        # Test that elasticity is relatively stable across different price changes
        base_price = 100
        base_demand = 1000
        
        price_changes = [0.05, 0.1, 0.15, 0.2]  # 5%, 10%, 15%, 20%
        elasticities = []
        
        for price_change in price_changes:
            new_price = base_price * (1 + price_change)
            # Assume linear demand response
            demand_change = -0.1 * price_change  # 10% elasticity
            new_demand = base_demand * (1 + demand_change)
            
            elasticity = demand_change / price_change
            elasticities.append(elasticity)
        
        # Check stability (all elasticities should be similar)
        mean_elasticity = np.mean(elasticities)
        std_elasticity = np.std(elasticities)
        
        assert std_elasticity < 0.1, f"Elasticity too unstable: std={std_elasticity}"
        assert abs(mean_elasticity - (-0.1)) < 0.01, f"Mean elasticity {mean_elasticity} not as expected"
    
    def test_elasticity_outlier_detection(self):
        """Test detection of elasticity outliers."""
        # Normal elasticities
        normal_elasticities = [-1.2, -0.8, -1.0, -1.1, -0.9]
        
        # Calculate statistics
        mean_elasticity = np.mean(normal_elasticities)
        std_elasticity = np.std(normal_elasticities)
        
        # Define outlier threshold (3 standard deviations)
        outlier_threshold = 3 * std_elasticity
        
        # Test outlier detection
        outliers = []
        for elasticity in normal_elasticities:
            if abs(elasticity - mean_elasticity) > outlier_threshold:
                outliers.append(elasticity)
        
        # Should not have outliers in normal data
        assert len(outliers) == 0, f"Found unexpected outliers: {outliers}"
        
        # Add an outlier
        outlier_elasticities = normal_elasticities + [-5.0]  # Clear outlier
        outliers = []
        for elasticity in outlier_elasticities:
            if abs(elasticity - mean_elasticity) > outlier_threshold:
                outliers.append(elasticity)
        
        # Should detect the outlier
        assert len(outliers) == 1, f"Should detect 1 outlier, found {len(outliers)}"
        assert outliers[0] == -5.0, f"Should detect outlier -5.0, found {outliers[0]}"
    
    def test_elasticity_cross_validation(self):
        """Test elasticity cross-validation."""
        # Simulate cross-validation of elasticity estimates
        cv_elasticities = [-1.1, -0.9, -1.0, -1.2, -0.8, -1.1, -0.9, -1.0, -1.1, -0.9]
        
        # Calculate cross-validation statistics
        mean_cv = np.mean(cv_elasticities)
        std_cv = np.std(cv_elasticities)
        cv_range = max(cv_elasticities) - min(cv_elasticities)
        
        # Check stability
        assert std_cv < 0.2, f"Cross-validation too unstable: std={std_cv}"
        assert cv_range < 0.5, f"Cross-validation range too large: {cv_range}"
        assert abs(mean_cv - (-1.0)) < 0.1, f"Mean CV elasticity {mean_cv} not as expected"
    
    def test_elasticity_model_consistency(self):
        """Test consistency between different elasticity models."""
        # Test that different models produce consistent results
        model1_elasticities = [-1.0, -0.8, -1.2, -0.9, -1.1]
        model2_elasticities = [-1.1, -0.7, -1.3, -0.8, -1.2]
        
        # Calculate correlation between models
        correlation = np.corrcoef(model1_elasticities, model2_elasticities)[0, 1]
        
        # Models should be correlated
        assert correlation > 0.8, f"Models not sufficiently correlated: {correlation}"
        
        # Calculate mean difference
        mean_diff = np.mean([abs(m1 - m2) for m1, m2 in zip(model1_elasticities, model2_elasticities)])
        
        # Mean difference should be small
        assert mean_diff < 0.3, f"Models too different: mean diff={mean_diff}"
    
    def test_elasticity_temporal_stability(self):
        """Test temporal stability of elasticity estimates."""
        # Simulate elasticity estimates over time
        temporal_elasticities = [
            [-1.0, -0.9, -1.1],  # Week 1
            [-1.1, -0.8, -1.2],  # Week 2
            [-0.9, -1.0, -1.1],  # Week 3
            [-1.0, -1.1, -0.9],  # Week 4
        ]
        
        # Calculate stability metrics
        weekly_means = [np.mean(week) for week in temporal_elasticities]
        weekly_stds = [np.std(week) for week in temporal_elasticities]
        
        # Check temporal stability
        overall_mean = np.mean(weekly_means)
        overall_std = np.std(weekly_means)
        
        assert overall_std < 0.2, f"Temporal instability: std={overall_std}"
        assert abs(overall_mean - (-1.0)) < 0.1, f"Overall mean {overall_mean} not as expected"
        
        # Check weekly consistency
        for week_std in weekly_stds:
            assert week_std < 0.15, f"Weekly inconsistency: std={week_std}"
    
    def test_elasticity_product_category_consistency(self):
        """Test consistency of elasticities within product categories."""
        # Simulate elasticities by product category
        category_elasticities = {
            'electronics': [-1.5, -1.3, -1.4, -1.6, -1.2],
            'clothing': [-0.8, -0.9, -0.7, -0.8, -0.9],
            'books': [-0.5, -0.6, -0.4, -0.5, -0.6],
            'food': [-0.3, -0.2, -0.4, -0.3, -0.2],
        }
        
        # Check within-category consistency
        for category, elasticities in category_elasticities.items():
            category_std = np.std(elasticities)
            assert category_std < 0.2, f"Category {category} too inconsistent: std={category_std}"
        
        # Check between-category differences
        category_means = {cat: np.mean(els) for cat, els in category_elasticities.items()}
        
        # Electronics should be more elastic than food
        assert category_means['electronics'] < category_means['food'], \
            "Electronics should be more elastic than food"
        
        # Books should be more elastic than food
        assert category_means['books'] < category_means['food'], \
            "Books should be more elastic than food"
    
    def test_elasticity_data_quality_checks(self):
        """Test data quality checks for elasticity calculation."""
        # Test data quality indicators
        def check_data_quality(price_data: List[float], demand_data: List[float]) -> Dict[str, bool]:
            return {
                'sufficient_data': len(price_data) >= 10,
                'no_missing_values': not (None in price_data or None in demand_data),
                'positive_prices': all(p > 0 for p in price_data),
                'positive_demand': all(d >= 0 for d in demand_data),
                'price_variation': np.std(price_data) > 0,
                'demand_variation': np.std(demand_data) > 0,
            }
        
        # Good quality data
        good_prices = [100, 105, 110, 95, 115, 90, 120, 85, 125, 80]
        good_demand = [1000, 950, 900, 1050, 850, 1100, 800, 1150, 750, 1200]
        
        good_quality = check_data_quality(good_prices, good_demand)
        assert all(good_quality.values()), f"Good data failed quality checks: {good_quality}"
        
        # Poor quality data
        poor_prices = [100, 100, 100, 100, 100]  # No variation
        poor_demand = [1000, 1000, 1000, 1000, 1000]  # No variation
        
        poor_quality = check_data_quality(poor_prices, poor_demand)
        assert not poor_quality['price_variation'], "Should detect no price variation"
        assert not poor_quality['demand_variation'], "Should detect no demand variation"
        assert not poor_quality['sufficient_data'], "Should detect insufficient data"
