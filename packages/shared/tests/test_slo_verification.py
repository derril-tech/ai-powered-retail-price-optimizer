"""
SLO (Service Level Objective) verification tests for optimize/publish/rollback/dashboard
"""

import pytest
import asyncio
import time
import random
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

class TestSLOVerification:
    """SLO verification tests for system reliability."""
    
    @pytest.fixture
    def slo_config(self):
        """SLO configuration for testing."""
        return {
            'optimize_slo': {
                'availability': 0.999,  # 99.9% availability
                'latency_p95': 30.0,    # 95th percentile latency < 30s
                'latency_p99': 60.0,    # 99th percentile latency < 60s
                'error_rate': 0.01,     # Error rate < 1%
                'throughput': 100       # 100 operations/second
            },
            'publish_slo': {
                'availability': 0.995,  # 99.5% availability
                'latency_p95': 15.0,    # 95th percentile latency < 15s
                'latency_p99': 30.0,    # 99th percentile latency < 30s
                'error_rate': 0.02,     # Error rate < 2%
                'throughput': 50        # 50 operations/second
            },
            'rollback_slo': {
                'availability': 0.999,  # 99.9% availability
                'latency_p95': 10.0,    # 95th percentile latency < 10s
                'latency_p99': 20.0,    # 99th percentile latency < 20s
                'error_rate': 0.005,    # Error rate < 0.5%
                'throughput': 200       # 200 operations/second
            },
            'dashboard_slo': {
                'availability': 0.999,  # 99.9% availability
                'latency_p95': 2.0,     # 95th percentile latency < 2s
                'latency_p99': 5.0,     # 99th percentile latency < 5s
                'error_rate': 0.01,     # Error rate < 1%
                'throughput': 1000      # 1000 operations/second
            },
            'test_duration': 3600,      # 1 hour test duration
            'measurement_interval': 60,  # 1 minute measurement intervals
            'error_budget': 0.001       # 0.1% error budget
        }
    
    @pytest.fixture
    def test_data(self):
        """Test data for SLO verification."""
        return {
            'organization_id': 'slo_test_org',
            'products': [
                {
                    'id': f'prod_slo_{i}',
                    'name': f'SLO Test Product {i}',
                    'sku': f'SLO-SKU-{i:03d}',
                    'current_price': 100.0 + (i * 10),
                    'cost': 70.0 + (i * 7)
                }
                for i in range(1000)  # 1000 products for SLO testing
            ],
            'optimization_requests': [],
            'publish_requests': [],
            'rollback_requests': [],
            'dashboard_requests': []
        }
    
    async def test_optimize_slo_verification(self, slo_config, test_data):
        """Verify optimization SLO compliance."""
        print("Starting optimization SLO verification...")
        
        # Generate optimization requests
        optimization_requests = self._generate_optimization_requests(test_data, slo_config)
        
        # Run optimization SLO test
        slo_results = await self._run_optimize_slo_test(optimization_requests, slo_config)
        
        # Verify SLO compliance
        self._verify_optimize_slo_compliance(slo_results, slo_config['optimize_slo'])
        
        # Calculate error budget consumption
        error_budget_consumption = self._calculate_error_budget_consumption(slo_results, slo_config)
        
        print(f"Optimization SLO verification completed")
        print(f"Availability: {slo_results['availability']:.4f}")
        print(f"P95 Latency: {slo_results['latency_p95']:.2f}s")
        print(f"Error Rate: {slo_results['error_rate']:.4f}")
        print(f"Error Budget Consumption: {error_budget_consumption:.4f}")
        
        return slo_results
    
    def _generate_optimization_requests(self, test_data: Dict, slo_config: Dict) -> List[Dict]:
        """Generate optimization requests for SLO testing."""
        requests = []
        test_duration = slo_config['test_duration']
        throughput = slo_config['optimize_slo']['throughput']
        total_requests = int(test_duration * throughput)
        
        for i in range(total_requests):
            # Distribute requests over time
            request_time = datetime.now() + timedelta(seconds=i / throughput)
            
            # Select random products for optimization
            num_products = random.randint(10, 100)
            selected_products = random.sample(test_data['products'], min(num_products, len(test_data['products'])))
            
            requests.append({
                'request_id': f'opt_req_{i:06d}',
                'organization_id': test_data['organization_id'],
                'products': selected_products,
                'request_time': request_time,
                'expected_completion_time': request_time + timedelta(seconds=30)
            })
        
        return requests
    
    async def _run_optimize_slo_test(self, requests: List[Dict], slo_config: Dict) -> Dict[str, Any]:
        """Run optimization SLO test."""
        start_time = time.time()
        results = []
        
        # Process requests with target throughput
        throughput = slo_config['optimize_slo']['throughput']
        interval = 1.0 / throughput
        
        for i, request in enumerate(requests):
            request_start = time.time()
            
            try:
                # Simulate optimization operation
                optimization_result = await self._simulate_optimization_operation(request, slo_config)
                
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'success',
                    'latency': latency,
                    'error': None,
                    'timestamp': request_start
                })
                
            except Exception as e:
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'error',
                    'latency': latency,
                    'error': str(e),
                    'timestamp': request_start
                })
            
            # Maintain target throughput
            if i < len(requests) - 1:
                await asyncio.sleep(max(0, interval - (time.time() - request_start)))
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Calculate SLO metrics
        slo_metrics = self._calculate_slo_metrics(results, total_time)
        
        return slo_metrics
    
    async def _simulate_optimization_operation(self, request: Dict, slo_config: Dict) -> Dict[str, Any]:
        """Simulate optimization operation."""
        # Simulate variable processing time based on number of products
        base_time = 1.0
        product_factor = len(request['products']) / 100.0
        processing_time = base_time + (product_factor * 10.0)  # 1-11 seconds
        
        # Add some randomness
        processing_time += random.uniform(-0.5, 0.5)
        processing_time = max(0.1, processing_time)
        
        await asyncio.sleep(processing_time)
        
        # Simulate occasional errors
        if random.random() < slo_config['optimize_slo']['error_rate']:
            raise Exception("Optimization failed")
        
        # Generate optimization results
        recommendations = []
        for product in request['products']:
            recommendations.append({
                'product_id': product['id'],
                'current_price': product['current_price'],
                'recommended_price': product['current_price'] * random.uniform(0.9, 1.1),
                'confidence_score': random.uniform(0.7, 0.95)
            })
        
        return {
            'recommendations': recommendations,
            'processing_time': processing_time
        }
    
    def _calculate_slo_metrics(self, results: List[Dict], total_time: float) -> Dict[str, Any]:
        """Calculate SLO metrics from test results."""
        total_requests = len(results)
        successful_requests = len([r for r in results if r['status'] == 'success'])
        failed_requests = total_requests - successful_requests
        
        # Calculate availability
        availability = successful_requests / total_requests if total_requests > 0 else 0
        
        # Calculate error rate
        error_rate = failed_requests / total_requests if total_requests > 0 else 0
        
        # Calculate latency percentiles
        latencies = [r['latency'] for r in results]
        latencies.sort()
        
        latency_p95 = np.percentile(latencies, 95) if latencies else 0
        latency_p99 = np.percentile(latencies, 99) if latencies else 0
        latency_p50 = np.percentile(latencies, 50) if latencies else 0
        
        # Calculate throughput
        throughput = total_requests / total_time if total_time > 0 else 0
        
        return {
            'total_requests': total_requests,
            'successful_requests': successful_requests,
            'failed_requests': failed_requests,
            'availability': availability,
            'error_rate': error_rate,
            'latency_p50': latency_p50,
            'latency_p95': latency_p95,
            'latency_p99': latency_p99,
            'throughput': throughput,
            'total_time': total_time
        }
    
    def _verify_optimize_slo_compliance(self, results: Dict[str, Any], slo_targets: Dict[str, Any]):
        """Verify optimization SLO compliance."""
        # Verify availability
        assert results['availability'] >= slo_targets['availability'], \
            f"Availability {results['availability']:.4f} below target {slo_targets['availability']:.4f}"
        
        # Verify latency P95
        assert results['latency_p95'] <= slo_targets['latency_p95'], \
            f"P95 latency {results['latency_p95']:.2f}s exceeds target {slo_targets['latency_p95']}s"
        
        # Verify latency P99
        assert results['latency_p99'] <= slo_targets['latency_p99'], \
            f"P99 latency {results['latency_p99']:.2f}s exceeds target {slo_targets['latency_p99']}s"
        
        # Verify error rate
        assert results['error_rate'] <= slo_targets['error_rate'], \
            f"Error rate {results['error_rate']:.4f} exceeds target {slo_targets['error_rate']:.4f}"
        
        # Verify throughput
        assert results['throughput'] >= slo_targets['throughput'], \
            f"Throughput {results['throughput']:.2f} ops/s below target {slo_targets['throughput']} ops/s"
    
    async def test_publish_slo_verification(self, slo_config, test_data):
        """Verify publish SLO compliance."""
        print("Starting publish SLO verification...")
        
        # Generate publish requests
        publish_requests = self._generate_publish_requests(test_data, slo_config)
        
        # Run publish SLO test
        slo_results = await self._run_publish_slo_test(publish_requests, slo_config)
        
        # Verify SLO compliance
        self._verify_publish_slo_compliance(slo_results, slo_config['publish_slo'])
        
        print(f"Publish SLO verification completed")
        print(f"Availability: {slo_results['availability']:.4f}")
        print(f"P95 Latency: {slo_results['latency_p95']:.2f}s")
        print(f"Error Rate: {slo_results['error_rate']:.4f}")
        
        return slo_results
    
    def _generate_publish_requests(self, test_data: Dict, slo_config: Dict) -> List[Dict]:
        """Generate publish requests for SLO testing."""
        requests = []
        test_duration = slo_config['test_duration']
        throughput = slo_config['publish_slo']['throughput']
        total_requests = int(test_duration * throughput)
        
        for i in range(total_requests):
            request_time = datetime.now() + timedelta(seconds=i / throughput)
            
            # Select random products for publishing
            num_products = random.randint(1, 20)
            selected_products = random.sample(test_data['products'], min(num_products, len(test_data['products'])))
            
            requests.append({
                'request_id': f'pub_req_{i:06d}',
                'organization_id': test_data['organization_id'],
                'products': selected_products,
                'request_time': request_time,
                'expected_completion_time': request_time + timedelta(seconds=15)
            })
        
        return requests
    
    async def _run_publish_slo_test(self, requests: List[Dict], slo_config: Dict) -> Dict[str, Any]:
        """Run publish SLO test."""
        start_time = time.time()
        results = []
        
        # Process requests with target throughput
        throughput = slo_config['publish_slo']['throughput']
        interval = 1.0 / throughput
        
        for i, request in enumerate(requests):
            request_start = time.time()
            
            try:
                # Simulate publish operation
                publish_result = await self._simulate_publish_operation(request, slo_config)
                
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'success',
                    'latency': latency,
                    'error': None,
                    'timestamp': request_start
                })
                
            except Exception as e:
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'error',
                    'latency': latency,
                    'error': str(e),
                    'timestamp': request_start
                })
            
            # Maintain target throughput
            if i < len(requests) - 1:
                await asyncio.sleep(max(0, interval - (time.time() - request_start)))
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Calculate SLO metrics
        slo_metrics = self._calculate_slo_metrics(results, total_time)
        
        return slo_metrics
    
    async def _simulate_publish_operation(self, request: Dict, slo_config: Dict) -> Dict[str, Any]:
        """Simulate publish operation."""
        # Simulate variable processing time
        base_time = 0.5
        product_factor = len(request['products']) / 20.0
        processing_time = base_time + (product_factor * 5.0)  # 0.5-5.5 seconds
        
        # Add some randomness
        processing_time += random.uniform(-0.2, 0.2)
        processing_time = max(0.1, processing_time)
        
        await asyncio.sleep(processing_time)
        
        # Simulate occasional errors
        if random.random() < slo_config['publish_slo']['error_rate']:
            raise Exception("Publish failed")
        
        # Generate publish results
        published_products = []
        for product in request['products']:
            published_products.append({
                'product_id': product['id'],
                'old_price': product['current_price'],
                'new_price': product['current_price'] * random.uniform(0.95, 1.05),
                'published_at': datetime.now().isoformat()
            })
        
        return {
            'published_products': published_products,
            'processing_time': processing_time
        }
    
    def _verify_publish_slo_compliance(self, results: Dict[str, Any], slo_targets: Dict[str, Any]):
        """Verify publish SLO compliance."""
        # Verify availability
        assert results['availability'] >= slo_targets['availability'], \
            f"Availability {results['availability']:.4f} below target {slo_targets['availability']:.4f}"
        
        # Verify latency P95
        assert results['latency_p95'] <= slo_targets['latency_p95'], \
            f"P95 latency {results['latency_p95']:.2f}s exceeds target {slo_targets['latency_p95']}s"
        
        # Verify latency P99
        assert results['latency_p99'] <= slo_targets['latency_p99'], \
            f"P99 latency {results['latency_p99']:.2f}s exceeds target {slo_targets['latency_p99']}s"
        
        # Verify error rate
        assert results['error_rate'] <= slo_targets['error_rate'], \
            f"Error rate {results['error_rate']:.4f} exceeds target {slo_targets['error_rate']:.4f}"
        
        # Verify throughput
        assert results['throughput'] >= slo_targets['throughput'], \
            f"Throughput {results['throughput']:.2f} ops/s below target {slo_targets['throughput']} ops/s"
    
    async def test_rollback_slo_verification(self, slo_config, test_data):
        """Verify rollback SLO compliance."""
        print("Starting rollback SLO verification...")
        
        # Generate rollback requests
        rollback_requests = self._generate_rollback_requests(test_data, slo_config)
        
        # Run rollback SLO test
        slo_results = await self._run_rollback_slo_test(rollback_requests, slo_config)
        
        # Verify SLO compliance
        self._verify_rollback_slo_compliance(slo_results, slo_config['rollback_slo'])
        
        print(f"Rollback SLO verification completed")
        print(f"Availability: {slo_results['availability']:.4f}")
        print(f"P95 Latency: {slo_results['latency_p95']:.2f}s")
        print(f"Error Rate: {slo_results['error_rate']:.4f}")
        
        return slo_results
    
    def _generate_rollback_requests(self, test_data: Dict, slo_config: Dict) -> List[Dict]:
        """Generate rollback requests for SLO testing."""
        requests = []
        test_duration = slo_config['test_duration']
        throughput = slo_config['rollback_slo']['throughput']
        total_requests = int(test_duration * throughput)
        
        for i in range(total_requests):
            request_time = datetime.now() + timedelta(seconds=i / throughput)
            
            # Select random products for rollback
            num_products = random.randint(1, 50)
            selected_products = random.sample(test_data['products'], min(num_products, len(test_data['products'])))
            
            requests.append({
                'request_id': f'rb_req_{i:06d}',
                'organization_id': test_data['organization_id'],
                'products': selected_products,
                'request_time': request_time,
                'expected_completion_time': request_time + timedelta(seconds=10)
            })
        
        return requests
    
    async def _run_rollback_slo_test(self, requests: List[Dict], slo_config: Dict) -> Dict[str, Any]:
        """Run rollback SLO test."""
        start_time = time.time()
        results = []
        
        # Process requests with target throughput
        throughput = slo_config['rollback_slo']['throughput']
        interval = 1.0 / throughput
        
        for i, request in enumerate(requests):
            request_start = time.time()
            
            try:
                # Simulate rollback operation
                rollback_result = await self._simulate_rollback_operation(request, slo_config)
                
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'success',
                    'latency': latency,
                    'error': None,
                    'timestamp': request_start
                })
                
            except Exception as e:
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'error',
                    'latency': latency,
                    'error': str(e),
                    'timestamp': request_start
                })
            
            # Maintain target throughput
            if i < len(requests) - 1:
                await asyncio.sleep(max(0, interval - (time.time() - request_start)))
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Calculate SLO metrics
        slo_metrics = self._calculate_slo_metrics(results, total_time)
        
        return slo_metrics
    
    async def _simulate_rollback_operation(self, request: Dict, slo_config: Dict) -> Dict[str, Any]:
        """Simulate rollback operation."""
        # Simulate variable processing time
        base_time = 0.2
        product_factor = len(request['products']) / 50.0
        processing_time = base_time + (product_factor * 3.0)  # 0.2-3.2 seconds
        
        # Add some randomness
        processing_time += random.uniform(-0.1, 0.1)
        processing_time = max(0.05, processing_time)
        
        await asyncio.sleep(processing_time)
        
        # Simulate occasional errors
        if random.random() < slo_config['rollback_slo']['error_rate']:
            raise Exception("Rollback failed")
        
        # Generate rollback results
        rolled_back_products = []
        for product in request['products']:
            rolled_back_products.append({
                'product_id': product['id'],
                'rolled_back_price': product['current_price'],
                'rolled_back_at': datetime.now().isoformat()
            })
        
        return {
            'rolled_back_products': rolled_back_products,
            'processing_time': processing_time
        }
    
    def _verify_rollback_slo_compliance(self, results: Dict[str, Any], slo_targets: Dict[str, Any]):
        """Verify rollback SLO compliance."""
        # Verify availability
        assert results['availability'] >= slo_targets['availability'], \
            f"Availability {results['availability']:.4f} below target {slo_targets['availability']:.4f}"
        
        # Verify latency P95
        assert results['latency_p95'] <= slo_targets['latency_p95'], \
            f"P95 latency {results['latency_p95']:.2f}s exceeds target {slo_targets['latency_p95']}s"
        
        # Verify latency P99
        assert results['latency_p99'] <= slo_targets['latency_p99'], \
            f"P99 latency {results['latency_p99']:.2f}s exceeds target {slo_targets['latency_p99']}s"
        
        # Verify error rate
        assert results['error_rate'] <= slo_targets['error_rate'], \
            f"Error rate {results['error_rate']:.4f} exceeds target {slo_targets['error_rate']:.4f}"
        
        # Verify throughput
        assert results['throughput'] >= slo_targets['throughput'], \
            f"Throughput {results['throughput']:.2f} ops/s below target {slo_targets['throughput']} ops/s"
    
    async def test_dashboard_slo_verification(self, slo_config, test_data):
        """Verify dashboard SLO compliance."""
        print("Starting dashboard SLO verification...")
        
        # Generate dashboard requests
        dashboard_requests = self._generate_dashboard_requests(test_data, slo_config)
        
        # Run dashboard SLO test
        slo_results = await self._run_dashboard_slo_test(dashboard_requests, slo_config)
        
        # Verify SLO compliance
        self._verify_dashboard_slo_compliance(slo_results, slo_config['dashboard_slo'])
        
        print(f"Dashboard SLO verification completed")
        print(f"Availability: {slo_results['availability']:.4f}")
        print(f"P95 Latency: {slo_results['latency_p95']:.2f}s")
        print(f"Error Rate: {slo_results['error_rate']:.4f}")
        
        return slo_results
    
    def _generate_dashboard_requests(self, test_data: Dict, slo_config: Dict) -> List[Dict]:
        """Generate dashboard requests for SLO testing."""
        requests = []
        test_duration = slo_config['test_duration']
        throughput = slo_config['dashboard_slo']['throughput']
        total_requests = int(test_duration * throughput)
        
        # Define different dashboard endpoints
        endpoints = [
            'dashboard_overview',
            'optimization_summary',
            'publish_status',
            'revenue_metrics',
            'price_analytics',
            'performance_metrics'
        ]
        
        for i in range(total_requests):
            request_time = datetime.now() + timedelta(seconds=i / throughput)
            
            requests.append({
                'request_id': f'dash_req_{i:06d}',
                'organization_id': test_data['organization_id'],
                'endpoint': random.choice(endpoints),
                'request_time': request_time,
                'expected_completion_time': request_time + timedelta(seconds=2)
            })
        
        return requests
    
    async def _run_dashboard_slo_test(self, requests: List[Dict], slo_config: Dict) -> Dict[str, Any]:
        """Run dashboard SLO test."""
        start_time = time.time()
        results = []
        
        # Process requests with target throughput
        throughput = slo_config['dashboard_slo']['throughput']
        interval = 1.0 / throughput
        
        for i, request in enumerate(requests):
            request_start = time.time()
            
            try:
                # Simulate dashboard operation
                dashboard_result = await self._simulate_dashboard_operation(request, slo_config)
                
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'success',
                    'latency': latency,
                    'error': None,
                    'timestamp': request_start
                })
                
            except Exception as e:
                request_end = time.time()
                latency = request_end - request_start
                
                results.append({
                    'request_id': request['request_id'],
                    'status': 'error',
                    'latency': latency,
                    'error': str(e),
                    'timestamp': request_start
                })
            
            # Maintain target throughput
            if i < len(requests) - 1:
                await asyncio.sleep(max(0, interval - (time.time() - request_start)))
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Calculate SLO metrics
        slo_metrics = self._calculate_slo_metrics(results, total_time)
        
        return slo_metrics
    
    async def _simulate_dashboard_operation(self, request: Dict, slo_config: Dict) -> Dict[str, Any]:
        """Simulate dashboard operation."""
        # Simulate variable processing time based on endpoint
        endpoint_times = {
            'dashboard_overview': (0.1, 0.5),
            'optimization_summary': (0.2, 1.0),
            'publish_status': (0.1, 0.3),
            'revenue_metrics': (0.3, 1.5),
            'price_analytics': (0.5, 2.0),
            'performance_metrics': (0.2, 0.8)
        }
        
        min_time, max_time = endpoint_times.get(request['endpoint'], (0.1, 1.0))
        processing_time = random.uniform(min_time, max_time)
        
        await asyncio.sleep(processing_time)
        
        # Simulate occasional errors
        if random.random() < slo_config['dashboard_slo']['error_rate']:
            raise Exception("Dashboard request failed")
        
        # Generate dashboard response
        response_data = {
            'endpoint': request['endpoint'],
            'data_points': random.randint(10, 100),
            'processing_time': processing_time
        }
        
        return response_data
    
    def _verify_dashboard_slo_compliance(self, results: Dict[str, Any], slo_targets: Dict[str, Any]):
        """Verify dashboard SLO compliance."""
        # Verify availability
        assert results['availability'] >= slo_targets['availability'], \
            f"Availability {results['availability']:.4f} below target {slo_targets['availability']:.4f}"
        
        # Verify latency P95
        assert results['latency_p95'] <= slo_targets['latency_p95'], \
            f"P95 latency {results['latency_p95']:.2f}s exceeds target {slo_targets['latency_p95']}s"
        
        # Verify latency P99
        assert results['latency_p99'] <= slo_targets['latency_p99'], \
            f"P99 latency {results['latency_p99']:.2f}s exceeds target {slo_targets['latency_p99']}s"
        
        # Verify error rate
        assert results['error_rate'] <= slo_targets['error_rate'], \
            f"Error rate {results['error_rate']:.4f} exceeds target {slo_targets['error_rate']:.4f}"
        
        # Verify throughput
        assert results['throughput'] >= slo_targets['throughput'], \
            f"Throughput {results['throughput']:.2f} ops/s below target {slo_targets['throughput']} ops/s"
    
    def _calculate_error_budget_consumption(self, results: Dict[str, Any], slo_config: Dict) -> float:
        """Calculate error budget consumption."""
        # Error budget is consumed by unavailability and high error rates
        availability_consumption = 1 - results['availability']
        error_rate_consumption = results['error_rate']
        
        # Total error budget consumption
        total_consumption = availability_consumption + error_rate_consumption
        
        return total_consumption
    
    async def test_comprehensive_slo_verification(self, slo_config, test_data):
        """Run comprehensive SLO verification for all services."""
        print("Starting comprehensive SLO verification...")
        
        start_time = time.time()
        
        # Run all SLO tests concurrently
        optimize_task = asyncio.create_task(
            self.test_optimize_slo_verification(slo_config, test_data)
        )
        publish_task = asyncio.create_task(
            self.test_publish_slo_verification(slo_config, test_data)
        )
        rollback_task = asyncio.create_task(
            self.test_rollback_slo_verification(slo_config, test_data)
        )
        dashboard_task = asyncio.create_task(
            self.test_dashboard_slo_verification(slo_config, test_data)
        )
        
        # Wait for all tests to complete
        optimize_results, publish_results, rollback_results, dashboard_results = await asyncio.gather(
            optimize_task, publish_task, rollback_task, dashboard_task
        )
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze overall SLO compliance
        overall_compliance = self._analyze_overall_slo_compliance(
            optimize_results, publish_results, rollback_results, dashboard_results, slo_config
        )
        
        # Verify overall compliance
        assert overall_compliance['overall_availability'] > 0.99, \
            f"Overall availability {overall_compliance['overall_availability']:.4f} below 99%"
        
        assert overall_compliance['overall_error_rate'] < 0.01, \
            f"Overall error rate {overall_compliance['overall_error_rate']:.4f} above 1%"
        
        assert overall_compliance['error_budget_remaining'] > 0.5, \
            f"Error budget remaining {overall_compliance['error_budget_remaining']:.4f} below 50%"
        
        print(f"Comprehensive SLO verification completed in {total_time:.2f}s")
        print(f"Overall availability: {overall_compliance['overall_availability']:.4f}")
        print(f"Overall error rate: {overall_compliance['overall_error_rate']:.4f}")
        print(f"Error budget remaining: {overall_compliance['error_budget_remaining']:.4f}")
        
        return overall_compliance
    
    def _analyze_overall_slo_compliance(self, optimize_results: Dict, publish_results: Dict, 
                                      rollback_results: Dict, dashboard_results: Dict, 
                                      slo_config: Dict) -> Dict[str, Any]:
        """Analyze overall SLO compliance across all services."""
        # Calculate weighted averages based on service importance
        service_weights = {
            'optimize': 0.3,
            'publish': 0.3,
            'rollback': 0.2,
            'dashboard': 0.2
        }
        
        # Overall availability
        overall_availability = (
            optimize_results['availability'] * service_weights['optimize'] +
            publish_results['availability'] * service_weights['publish'] +
            rollback_results['availability'] * service_weights['rollback'] +
            dashboard_results['availability'] * service_weights['dashboard']
        )
        
        # Overall error rate
        overall_error_rate = (
            optimize_results['error_rate'] * service_weights['optimize'] +
            publish_results['error_rate'] * service_weights['publish'] +
            rollback_results['error_rate'] * service_weights['rollback'] +
            dashboard_results['error_rate'] * service_weights['dashboard']
        )
        
        # Overall latency P95
        overall_latency_p95 = (
            optimize_results['latency_p95'] * service_weights['optimize'] +
            publish_results['latency_p95'] * service_weights['publish'] +
            rollback_results['latency_p95'] * service_weights['rollback'] +
            dashboard_results['latency_p95'] * service_weights['dashboard']
        )
        
        # Error budget consumption
        total_error_budget = slo_config['error_budget']
        error_budget_consumed = overall_error_rate + (1 - overall_availability)
        error_budget_remaining = max(0, total_error_budget - error_budget_consumed)
        
        return {
            'overall_availability': overall_availability,
            'overall_error_rate': overall_error_rate,
            'overall_latency_p95': overall_latency_p95,
            'error_budget_consumed': error_budget_consumed,
            'error_budget_remaining': error_budget_remaining,
            'service_results': {
                'optimize': optimize_results,
                'publish': publish_results,
                'rollback': rollback_results,
                'dashboard': dashboard_results
            }
        }
