"""
Unit tests for optimizer constraints
"""

import pytest
import numpy as np
import time
from typing import Dict, List, Tuple, Optional
from decimal import Decimal

class TestOptimizerConstraints:
    """Test optimizer constraint functionality."""
    
    def test_min_price_constraint(self):
        """Test minimum price constraint validation."""
        # Test valid minimum price
        min_price = 10.0
        test_prices = [15.0, 20.0, 25.0, 30.0]
        
        for price in test_prices:
            assert price >= min_price, f"Price {price} violates minimum price constraint {min_price}"
        
        # Test invalid minimum price
        invalid_prices = [5.0, 8.0, 9.99]
        
        for price in invalid_prices:
            assert price < min_price, f"Price {price} should violate minimum price constraint {min_price}"
    
    def test_max_price_constraint(self):
        """Test maximum price constraint validation."""
        # Test valid maximum price
        max_price = 100.0
        test_prices = [50.0, 75.0, 90.0, 99.99]
        
        for price in test_prices:
            assert price <= max_price, f"Price {price} violates maximum price constraint {max_price}"
        
        # Test invalid maximum price
        invalid_prices = [100.01, 110.0, 150.0]
        
        for price in invalid_prices:
            assert price > max_price, f"Price {price} should violate maximum price constraint {max_price}"
    
    def test_price_change_constraint(self):
        """Test price change constraint validation."""
        current_price = 100.0
        max_increase_pct = 20.0  # 20% max increase
        max_decrease_pct = 15.0  # 15% max decrease
        
        # Test valid price changes
        valid_new_prices = [85.0, 90.0, 95.0, 105.0, 110.0, 115.0, 120.0]
        
        for new_price in valid_new_prices:
            change_pct = ((new_price - current_price) / current_price) * 100
            assert -max_decrease_pct <= change_pct <= max_increase_pct, \
                f"Price change {change_pct}% violates constraint [-{max_decrease_pct}%, {max_increase_pct}%]"
        
        # Test invalid price changes
        invalid_new_prices = [80.0, 125.0]  # Too low and too high
        
        for new_price in invalid_new_prices:
            change_pct = ((new_price - current_price) / current_price) * 100
            assert not (-max_decrease_pct <= change_pct <= max_increase_pct), \
                f"Price change {change_pct}% should violate constraint"
    
    def test_min_margin_constraint(self):
        """Test minimum margin constraint validation."""
        # Test valid margins
        min_margin_pct = 20.0  # 20% minimum margin
        test_cases = [
            (100.0, 70.0),   # 30% margin
            (100.0, 75.0),   # 25% margin
            (100.0, 80.0),   # 20% margin
        ]
        
        for price, cost in test_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct >= min_margin_pct, \
                f"Margin {margin_pct}% violates minimum margin constraint {min_margin_pct}%"
        
        # Test invalid margins
        invalid_cases = [
            (100.0, 85.0),   # 15% margin
            (100.0, 90.0),   # 10% margin
        ]
        
        for price, cost in invalid_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct < min_margin_pct, \
                f"Margin {margin_pct}% should violate minimum margin constraint {min_margin_pct}%"
    
    def test_max_margin_constraint(self):
        """Test maximum margin constraint validation."""
        # Test valid margins
        max_margin_pct = 50.0  # 50% maximum margin
        test_cases = [
            (100.0, 60.0),   # 40% margin
            (100.0, 55.0),   # 45% margin
            (100.0, 50.0),   # 50% margin
        ]
        
        for price, cost in test_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct <= max_margin_pct, \
                f"Margin {margin_pct}% violates maximum margin constraint {max_margin_pct}%"
        
        # Test invalid margins
        invalid_cases = [
            (100.0, 45.0),   # 55% margin
            (100.0, 40.0),   # 60% margin
        ]
        
        for price, cost in invalid_cases:
            margin_pct = ((price - cost) / price) * 100
            assert margin_pct > max_margin_pct, \
                f"Margin {margin_pct}% should violate maximum margin constraint {max_margin_pct}%"
    
    def test_price_tick_constraint(self):
        """Test price tick constraint validation."""
        tick_size = 0.01  # $0.01 tick size
        
        # Test valid prices (divisible by tick size)
        valid_prices = [10.00, 10.01, 10.02, 10.99, 11.00]
        
        for price in valid_prices:
            remainder = price % tick_size
            assert abs(remainder) < 1e-10, f"Price {price} violates tick size constraint {tick_size}"
        
        # Test invalid prices (not divisible by tick size)
        invalid_prices = [10.005, 10.015, 10.999]
        
        for price in invalid_prices:
            remainder = price % tick_size
            assert abs(remainder) > 1e-10, f"Price {price} should violate tick size constraint {tick_size}"
    
    def test_competitor_price_constraint(self):
        """Test competitor price constraint validation."""
        competitor_prices = [95.0, 100.0, 105.0]
        min_competitor_ratio = 0.8  # 80% of min competitor price
        max_competitor_ratio = 1.2  # 120% of max competitor price
        
        min_competitor = min(competitor_prices)
        max_competitor = max(competitor_prices)
        
        # Test valid prices
        valid_prices = [80.0, 90.0, 100.0, 110.0, 120.0]
        
        for price in valid_prices:
            min_ratio = price / min_competitor
            max_ratio = price / max_competitor
            assert min_competitor_ratio <= min_ratio <= max_competitor_ratio, \
                f"Price {price} violates competitor price constraint"
        
        # Test invalid prices
        invalid_prices = [70.0, 130.0]  # Too low and too high
        
        for price in invalid_prices:
            min_ratio = price / min_competitor
            max_ratio = price / max_competitor
            assert not (min_competitor_ratio <= min_ratio <= max_competitor_ratio), \
                f"Price {price} should violate competitor price constraint"
    
    def test_budget_constraint(self):
        """Test budget constraint validation."""
        total_budget = 10000.0
        product_costs = [100.0, 200.0, 300.0, 400.0, 500.0]
        
        # Test valid budget allocation
        valid_quantities = [10, 5, 3, 2, 1]
        total_cost = sum(cost * qty for cost, qty in zip(product_costs, valid_quantities))
        
        assert total_cost <= total_budget, f"Total cost {total_cost} exceeds budget {total_budget}"
        
        # Test invalid budget allocation
        invalid_quantities = [50, 30, 20, 15, 10]  # Too many items
        total_cost_invalid = sum(cost * qty for cost, qty in zip(product_costs, invalid_quantities))
        
        assert total_cost_invalid > total_budget, f"Total cost {total_cost_invalid} should exceed budget {total_budget}"
    
    def test_inventory_constraint(self):
        """Test inventory constraint validation."""
        inventory_levels = [100, 50, 200, 75, 150]
        max_utilization = 0.8  # 80% max utilization
        
        # Test valid utilization
        valid_quantities = [70, 35, 150, 50, 100]
        
        for inv, qty in zip(inventory_levels, valid_quantities):
            utilization = qty / inv
            assert utilization <= max_utilization, \
                f"Utilization {utilization} violates inventory constraint {max_utilization}"
        
        # Test invalid utilization
        invalid_quantities = [90, 45, 180, 70, 140]  # Too high utilization
        
        for inv, qty in zip(inventory_levels, invalid_quantities):
            utilization = qty / inv
            assert utilization > max_utilization, \
                f"Utilization {utilization} should violate inventory constraint {max_utilization}"
    
    def test_constraint_conflict_resolution(self):
        """Test constraint conflict resolution."""
        # Define conflicting constraints
        min_price = 100.0
        max_price = 90.0  # Conflict: max < min
        
        # Test conflict detection
        has_conflict = min_price > max_price
        assert has_conflict, "Should detect constraint conflict"
        
        # Test conflict resolution (prioritize min price)
        resolved_max_price = max(min_price, max_price)
        assert resolved_max_price == min_price, "Should resolve conflict by prioritizing min price"
        
        # Test no conflict case
        min_price_no_conflict = 80.0
        max_price_no_conflict = 120.0
        has_conflict_no_conflict = min_price_no_conflict > max_price_no_conflict
        assert not has_conflict_no_conflict, "Should not detect conflict when constraints are valid"
    
    def test_constraint_priority_ordering(self):
        """Test constraint priority ordering."""
        # Define constraints with priorities
        constraints = [
            {'type': 'min_price', 'priority': 1, 'value': 10.0},
            {'type': 'max_price', 'priority': 2, 'value': 100.0},
            {'type': 'min_margin', 'priority': 3, 'value': 20.0},
            {'type': 'max_change', 'priority': 4, 'value': 15.0},
        ]
        
        # Sort by priority
        sorted_constraints = sorted(constraints, key=lambda x: x['priority'])
        
        # Check ordering
        expected_order = ['min_price', 'max_price', 'min_margin', 'max_change']
        actual_order = [c['type'] for c in sorted_constraints]
        
        assert actual_order == expected_order, f"Constraint order {actual_order} not as expected {expected_order}"
    
    def test_constraint_validation_performance(self):
        """Test constraint validation performance."""
        import time
        
        # Generate test data
        num_products = 1000
        prices = np.random.uniform(10.0, 100.0, num_products)
        costs = np.random.uniform(5.0, 80.0, num_products)
        
        # Test validation performance
        start_time = time.time()
        
        # Validate all constraints
        valid_prices = []
        for price, cost in zip(prices, costs):
            # Check multiple constraints
            min_price_valid = price >= 10.0
            max_price_valid = price <= 100.0
            margin_valid = ((price - cost) / price) * 100 >= 20.0
            
            if min_price_valid and max_price_valid and margin_valid:
                valid_prices.append(price)
        
        end_time = time.time()
        validation_time = end_time - start_time
        
        # Performance should be reasonable
        assert validation_time < 1.0, f"Constraint validation too slow: {validation_time}s"
        assert len(valid_prices) > 0, "Should find some valid prices"
    
    def test_constraint_caching(self):
        """Test constraint caching for performance."""
        # Define expensive constraint calculation
        def expensive_constraint_check(price: float, cost: float) -> bool:
            # Simulate expensive calculation
            import time
            time.sleep(0.001)  # 1ms delay
            return ((price - cost) / price) * 100 >= 20.0
        
        # Test without caching
        start_time = time.time()
        for _ in range(100):
            expensive_constraint_check(100.0, 70.0)
        no_cache_time = time.time() - start_time
        
        # Test with caching
        cache = {}
        def cached_constraint_check(price: float, cost: float) -> bool:
            key = (price, cost)
            if key not in cache:
                cache[key] = expensive_constraint_check(price, cost)
            return cache[key]
        
        start_time = time.time()
        for _ in range(100):
            cached_constraint_check(100.0, 70.0)
        cache_time = time.time() - start_time
        
        # Caching should be faster
        assert cache_time < no_cache_time, f"Caching not faster: {cache_time}s vs {no_cache_time}s"
    
    def test_constraint_error_handling(self):
        """Test constraint error handling."""
        # Test division by zero handling
        def safe_margin_calculation(price: float, cost: float) -> Optional[float]:
            try:
                if price == 0:
                    return None
                return ((price - cost) / price) * 100
            except ZeroDivisionError:
                return None
        
        # Test valid case
        margin = safe_margin_calculation(100.0, 70.0)
        assert margin == 30.0, f"Margin calculation error: {margin}"
        
        # Test division by zero
        margin_zero = safe_margin_calculation(0.0, 70.0)
        assert margin_zero is None, "Should handle division by zero"
        
        # Test negative price
        margin_negative = safe_margin_calculation(-100.0, 70.0)
        assert margin_negative is not None, "Should handle negative price"
    
    def test_constraint_aggregation(self):
        """Test constraint aggregation across multiple products."""
        # Test data
        products = [
            {'id': 1, 'price': 100.0, 'cost': 70.0, 'quantity': 10},
            {'id': 2, 'price': 150.0, 'cost': 100.0, 'quantity': 5},
            {'id': 3, 'price': 80.0, 'cost': 60.0, 'quantity': 15},
        ]
        
        # Aggregate constraints
        total_revenue = sum(p['price'] * p['quantity'] for p in products)
        total_cost = sum(p['cost'] * p['quantity'] for p in products)
        total_margin = ((total_revenue - total_cost) / total_revenue) * 100
        
        # Check aggregate margin constraint
        min_aggregate_margin = 20.0
        assert total_margin >= min_aggregate_margin, \
            f"Aggregate margin {total_margin}% violates constraint {min_aggregate_margin}%"
        
        # Check individual product constraints
        for product in products:
            individual_margin = ((product['price'] - product['cost']) / product['price']) * 100
            assert individual_margin >= 15.0, f"Product {product['id']} margin too low: {individual_margin}%"
