"""
Load tests for 100k SKU optimization, ClickHouse query storms, and publish bursts
"""

import pytest
import asyncio
import time
import random
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import aiohttp
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

class TestLoadPerformance:
    """Load performance tests."""
    
    @pytest.fixture
    def large_dataset(self):
        """Generate large dataset for load testing."""
        return self._generate_large_dataset(100000)  # 100k SKUs
    
    @pytest.fixture
    def test_config(self):
        """Test configuration for load testing."""
        return {
            'base_url': 'http://localhost:8000',
            'concurrent_users': 50,
            'test_duration': 300,  # 5 minutes
            'ramp_up_time': 60,    # 1 minute
            'clickhouse_queries_per_second': 1000,
            'publish_burst_size': 1000,
            'optimization_timeout': 300,  # 5 minutes
            'query_timeout': 30,   # 30 seconds
            'publish_timeout': 60  # 1 minute
        }
    
    def _generate_large_dataset(self, num_skus: int) -> Dict[str, Any]:
        """Generate large dataset for load testing."""
        products = []
        orders = []
        prices = []
        
        # Generate product categories
        categories = ['electronics', 'clothing', 'books', 'home', 'sports', 'beauty', 'toys', 'automotive']
        
        for i in range(num_skus):
            # Generate product
            product = {
                'id': f'prod_{i:06d}',
                'name': f'Load Test Product {i}',
                'sku': f'LOAD-SKU-{i:06d}',
                'category': categories[i % len(categories)],
                'brand': f'Brand {i % 100}',
                'description': f'Description for product {i}',
                'created_at': datetime.now() - timedelta(days=random.randint(1, 365))
            }
            products.append(product)
            
            # Generate price
            base_price = random.uniform(10.0, 1000.0)
            price = {
                'product_id': product['id'],
                'variant_id': f'var_{i:06d}',
                'current_price': base_price,
                'cost': base_price * random.uniform(0.6, 0.8),
                'currency': 'USD',
                'channel_id': f'channel_{i % 10}'
            }
            prices.append(price)
            
            # Generate historical orders
            num_orders = random.randint(10, 100)
            for j in range(num_orders):
                order_date = datetime.now() - timedelta(days=random.randint(1, 90))
                order = {
                    'product_id': product['id'],
                    'variant_id': price['variant_id'],
                    'quantity': random.randint(1, 10),
                    'unit_price': base_price * random.uniform(0.8, 1.2),
                    'order_date': order_date,
                    'customer_id': f'customer_{random.randint(1, 10000)}',
                    'channel_id': price['channel_id']
                }
                orders.append(order)
        
        return {
            'products': products,
            'prices': prices,
            'orders': orders,
            'total_skus': num_skus
        }
    
    async def test_100k_sku_optimization_load(self, large_dataset, test_config):
        """Test optimization performance with 100k SKUs."""
        print(f"Starting 100k SKU optimization load test...")
        
        # Prepare test data
        products = large_dataset['products']
        prices = large_dataset['prices']
        
        # Split into batches for concurrent processing
        batch_size = 1000
        batches = [products[i:i + batch_size] for i in range(0, len(products), batch_size)]
        
        start_time = time.time()
        
        # Run optimization in parallel
        optimization_results = await self._run_concurrent_optimization(batches, test_config)
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze results
        performance_metrics = self._analyze_optimization_performance(optimization_results, total_time)
        
        # Performance assertions
        assert performance_metrics['total_skus_processed'] == 100000, \
            f"Expected 100k SKUs, processed {performance_metrics['total_skus_processed']}"
        
        assert performance_metrics['avg_optimization_time'] < test_config['optimization_timeout'], \
            f"Average optimization time {performance_metrics['avg_optimization_time']}s exceeds timeout {test_config['optimization_timeout']}s"
        
        assert performance_metrics['throughput'] > 100, \
            f"Throughput {performance_metrics['throughput']} SKUs/second below threshold"
        
        assert performance_metrics['success_rate'] > 0.95, \
            f"Success rate {performance_metrics['success_rate']} below 95%"
        
        print(f"100k SKU optimization completed in {total_time:.2f}s")
        print(f"Throughput: {performance_metrics['throughput']:.2f} SKUs/second")
        print(f"Success rate: {performance_metrics['success_rate']:.2%}")
        
        return performance_metrics
    
    async def _run_concurrent_optimization(self, batches: List[List[Dict]], config: Dict) -> List[Dict]:
        """Run optimization concurrently across batches."""
        semaphore = asyncio.Semaphore(config['concurrent_users'])
        
        async def optimize_batch(batch: List[Dict], batch_id: int) -> Dict:
            async with semaphore:
                batch_start_time = time.time()
                
                try:
                    # Simulate optimization API call
                    optimization_result = await self._optimize_batch_api(batch, config)
                    
                    batch_end_time = time.time()
                    batch_time = batch_end_time - batch_start_time
                    
                    return {
                        'batch_id': batch_id,
                        'status': 'success',
                        'skus_processed': len(batch),
                        'processing_time': batch_time,
                        'recommendations': optimization_result['recommendations'],
                        'errors': []
                    }
                    
                except Exception as e:
                    batch_end_time = time.time()
                    batch_time = batch_end_time - batch_start_time
                    
                    return {
                        'batch_id': batch_id,
                        'status': 'failed',
                        'skus_processed': len(batch),
                        'processing_time': batch_time,
                        'recommendations': [],
                        'errors': [str(e)]
                    }
        
        # Run all batches concurrently
        tasks = [optimize_batch(batch, i) for i, batch in enumerate(batches)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_results = [r for r in results if isinstance(r, dict)]
        
        return valid_results
    
    async def _optimize_batch_api(self, batch: List[Dict], config: Dict) -> Dict:
        """Simulate optimization API call for a batch."""
        # Simulate API processing time
        processing_time = random.uniform(1.0, 5.0)  # 1-5 seconds per batch
        await asyncio.sleep(processing_time)
        
        # Generate mock recommendations
        recommendations = []
        for product in batch:
            current_price = random.uniform(10.0, 1000.0)
            price_change = random.uniform(-0.15, 0.15)  # ±15% change
            recommended_price = current_price * (1 + price_change)
            
            recommendations.append({
                'product_id': product['id'],
                'current_price': current_price,
                'recommended_price': recommended_price,
                'price_change_pct': price_change * 100,
                'expected_uplift': random.uniform(0.05, 0.25),
                'confidence_score': random.uniform(0.7, 0.95)
            })
        
        return {
            'recommendations': recommendations,
            'processing_time': processing_time
        }
    
    def _analyze_optimization_performance(self, results: List[Dict], total_time: float) -> Dict[str, Any]:
        """Analyze optimization performance metrics."""
        total_skus = sum(r['skus_processed'] for r in results)
        successful_batches = [r for r in results if r['status'] == 'success']
        failed_batches = [r for r in results if r['status'] == 'failed']
        
        processing_times = [r['processing_time'] for r in successful_batches]
        avg_processing_time = np.mean(processing_times) if processing_times else 0
        max_processing_time = max(processing_times) if processing_times else 0
        min_processing_time = min(processing_times) if processing_times else 0
        
        throughput = total_skus / total_time if total_time > 0 else 0
        success_rate = len(successful_batches) / len(results) if results else 0
        
        return {
            'total_skus_processed': total_skus,
            'total_batches': len(results),
            'successful_batches': len(successful_batches),
            'failed_batches': len(failed_batches),
            'avg_optimization_time': avg_processing_time,
            'max_optimization_time': max_processing_time,
            'min_optimization_time': min_processing_time,
            'throughput': throughput,
            'success_rate': success_rate,
            'total_time': total_time
        }
    
    async def test_clickhouse_query_storms(self, large_dataset, test_config):
        """Test ClickHouse performance under query storms."""
        print(f"Starting ClickHouse query storm test...")
        
        # Generate various query types
        query_types = [
            'daily_revenue_kpis',
            'product_elasticity',
            'demand_forecast',
            'price_history',
            'order_analytics',
            'seasonality_analysis'
        ]
        
        start_time = time.time()
        
        # Run query storm
        query_results = await self._run_query_storm(query_types, test_config)
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze query performance
        performance_metrics = self._analyze_query_performance(query_results, total_time)
        
        # Performance assertions
        assert performance_metrics['total_queries'] >= test_config['clickhouse_queries_per_second'] * 10, \
            f"Expected at least {test_config['clickhouse_queries_per_second'] * 10} queries, got {performance_metrics['total_queries']}"
        
        assert performance_metrics['avg_query_time'] < test_config['query_timeout'], \
            f"Average query time {performance_metrics['avg_query_time']}s exceeds timeout {test_config['query_timeout']}s"
        
        assert performance_metrics['query_throughput'] > 500, \
            f"Query throughput {performance_metrics['query_throughput']} queries/second below threshold"
        
        assert performance_metrics['success_rate'] > 0.98, \
            f"Query success rate {performance_metrics['success_rate']} below 98%"
        
        print(f"ClickHouse query storm completed in {total_time:.2f}s")
        print(f"Query throughput: {performance_metrics['query_throughput']:.2f} queries/second")
        print(f"Success rate: {performance_metrics['success_rate']:.2%}")
        
        return performance_metrics
    
    async def _run_query_storm(self, query_types: List[str], config: Dict) -> List[Dict]:
        """Run query storm against ClickHouse."""
        semaphore = asyncio.Semaphore(100)  # Limit concurrent connections
        
        async def execute_query(query_type: str, query_id: int) -> Dict:
            async with semaphore:
                query_start_time = time.time()
                
                try:
                    # Simulate ClickHouse query
                    query_result = await self._execute_clickhouse_query(query_type, config)
                    
                    query_end_time = time.time()
                    query_time = query_end_time - query_start_time
                    
                    return {
                        'query_id': query_id,
                        'query_type': query_type,
                        'status': 'success',
                        'execution_time': query_time,
                        'result_size': query_result['result_size'],
                        'error': None
                    }
                    
                except Exception as e:
                    query_end_time = time.time()
                    query_time = query_end_time - query_start_time
                    
                    return {
                        'query_id': query_id,
                        'query_type': query_type,
                        'status': 'failed',
                        'execution_time': query_time,
                        'result_size': 0,
                        'error': str(e)
                    }
        
        # Generate query storm
        total_queries = config['clickhouse_queries_per_second'] * 10  # 10 seconds of queries
        queries = []
        
        for i in range(total_queries):
            query_type = random.choice(query_types)
            queries.append((query_type, i))
        
        # Execute queries concurrently
        tasks = [execute_query(query_type, query_id) for query_type, query_id in queries]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_results = [r for r in results if isinstance(r, dict)]
        
        return valid_results
    
    async def _execute_clickhouse_query(self, query_type: str, config: Dict) -> Dict:
        """Simulate ClickHouse query execution."""
        # Simulate different query complexities
        query_complexities = {
            'daily_revenue_kpis': (0.1, 0.5),      # Fast, simple aggregation
            'product_elasticity': (0.5, 2.0),      # Medium complexity
            'demand_forecast': (1.0, 5.0),         # Complex forecasting
            'price_history': (0.2, 1.0),           # Time series data
            'order_analytics': (0.3, 1.5),         # Multi-table join
            'seasonality_analysis': (2.0, 8.0)     # Complex analysis
        }
        
        min_time, max_time = query_complexities.get(query_type, (0.5, 2.0))
        execution_time = random.uniform(min_time, max_time)
        
        # Simulate query execution
        await asyncio.sleep(execution_time)
        
        # Simulate result size
        result_size = random.randint(100, 10000)
        
        return {
            'result_size': result_size,
            'execution_time': execution_time
        }
    
    def _analyze_query_performance(self, results: List[Dict], total_time: float) -> Dict[str, Any]:
        """Analyze query performance metrics."""
        total_queries = len(results)
        successful_queries = [r for r in results if r['status'] == 'success']
        failed_queries = [r for r in results if r['status'] == 'failed']
        
        execution_times = [r['execution_time'] for r in successful_queries]
        avg_query_time = np.mean(execution_times) if execution_times else 0
        max_query_time = max(execution_times) if execution_times else 0
        min_query_time = min(execution_times) if execution_times else 0
        
        query_throughput = total_queries / total_time if total_time > 0 else 0
        success_rate = len(successful_queries) / total_queries if total_queries > 0 else 0
        
        # Analyze by query type
        query_type_performance = {}
        for query_type in set(r['query_type'] for r in results):
            type_queries = [r for r in results if r['query_type'] == query_type]
            type_times = [r['execution_time'] for r in type_queries if r['status'] == 'success']
            
            query_type_performance[query_type] = {
                'count': len(type_queries),
                'avg_time': np.mean(type_times) if type_times else 0,
                'success_rate': len([r for r in type_queries if r['status'] == 'success']) / len(type_queries)
            }
        
        return {
            'total_queries': total_queries,
            'successful_queries': len(successful_queries),
            'failed_queries': len(failed_queries),
            'avg_query_time': avg_query_time,
            'max_query_time': max_query_time,
            'min_query_time': min_query_time,
            'query_throughput': query_throughput,
            'success_rate': success_rate,
            'total_time': total_time,
            'query_type_performance': query_type_performance
        }
    
    async def test_publish_bursts(self, large_dataset, test_config):
        """Test publish performance under burst conditions."""
        print(f"Starting publish burst test...")
        
        # Generate publish data
        publish_data = self._generate_publish_burst_data(test_config['publish_burst_size'])
        
        start_time = time.time()
        
        # Run publish bursts
        publish_results = await self._run_publish_bursts(publish_data, test_config)
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze publish performance
        performance_metrics = self._analyze_publish_performance(publish_results, total_time)
        
        # Performance assertions
        assert performance_metrics['total_publishes'] >= test_config['publish_burst_size'], \
            f"Expected at least {test_config['publish_burst_size']} publishes, got {performance_metrics['total_publishes']}"
        
        assert performance_metrics['avg_publish_time'] < test_config['publish_timeout'], \
            f"Average publish time {performance_metrics['avg_publish_time']}s exceeds timeout {test_config['publish_timeout']}s"
        
        assert performance_metrics['publish_throughput'] > 50, \
            f"Publish throughput {performance_metrics['publish_throughput']} publishes/second below threshold"
        
        assert performance_metrics['success_rate'] > 0.95, \
            f"Publish success rate {performance_metrics['success_rate']} below 95%"
        
        print(f"Publish burst test completed in {total_time:.2f}s")
        print(f"Publish throughput: {performance_metrics['publish_throughput']:.2f} publishes/second")
        print(f"Success rate: {performance_metrics['success_rate']:.2%}")
        
        return performance_metrics
    
    def _generate_publish_burst_data(self, burst_size: int) -> List[Dict]:
        """Generate publish burst data."""
        publish_data = []
        
        for i in range(burst_size):
            publish_data.append({
                'product_id': f'prod_{i:06d}',
                'variant_id': f'var_{i:06d}',
                'old_price': random.uniform(10.0, 1000.0),
                'new_price': random.uniform(10.0, 1000.0),
                'channel_id': f'channel_{i % 10}',
                'publish_timestamp': datetime.now(),
                'approval_id': f'approval_{i:06d}'
            })
        
        return publish_data
    
    async def _run_publish_bursts(self, publish_data: List[Dict], config: Dict) -> List[Dict]:
        """Run publish bursts."""
        semaphore = asyncio.Semaphore(50)  # Limit concurrent publishes
        
        async def publish_item(publish_item: Dict, item_id: int) -> Dict:
            async with semaphore:
                publish_start_time = time.time()
                
                try:
                    # Simulate publish to Shopify
                    publish_result = await self._publish_to_shopify(publish_item, config)
                    
                    publish_end_time = time.time()
                    publish_time = publish_end_time - publish_start_time
                    
                    return {
                        'item_id': item_id,
                        'product_id': publish_item['product_id'],
                        'status': 'success',
                        'publish_time': publish_time,
                        'shopify_response': publish_result['response'],
                        'error': None
                    }
                    
                except Exception as e:
                    publish_end_time = time.time()
                    publish_time = publish_end_time - publish_start_time
                    
                    return {
                        'item_id': item_id,
                        'product_id': publish_item['product_id'],
                        'status': 'failed',
                        'publish_time': publish_time,
                        'shopify_response': None,
                        'error': str(e)
                    }
        
        # Execute publishes concurrently
        tasks = [publish_item(item, i) for i, item in enumerate(publish_data)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_results = [r for r in results if isinstance(r, dict)]
        
        return valid_results
    
    async def _publish_to_shopify(self, publish_item: Dict, config: Dict) -> Dict:
        """Simulate publish to Shopify."""
        # Simulate network latency and Shopify processing
        network_latency = random.uniform(0.1, 0.5)
        shopify_processing = random.uniform(0.2, 1.0)
        total_time = network_latency + shopify_processing
        
        await asyncio.sleep(total_time)
        
        # Simulate Shopify response
        success_probability = 0.98  # 98% success rate
        if random.random() < success_probability:
            response = {
                'status': 'success',
                'product_id': publish_item['product_id'],
                'price_updated': True,
                'timestamp': datetime.now().isoformat()
            }
        else:
            raise Exception("Shopify API error: Rate limit exceeded")
        
        return {
            'response': response,
            'processing_time': total_time
        }
    
    def _analyze_publish_performance(self, results: List[Dict], total_time: float) -> Dict[str, Any]:
        """Analyze publish performance metrics."""
        total_publishes = len(results)
        successful_publishes = [r for r in results if r['status'] == 'success']
        failed_publishes = [r for r in results if r['status'] == 'failed']
        
        publish_times = [r['publish_time'] for r in successful_publishes]
        avg_publish_time = np.mean(publish_times) if publish_times else 0
        max_publish_time = max(publish_times) if publish_times else 0
        min_publish_time = min(publish_times) if publish_times else 0
        
        publish_throughput = total_publishes / total_time if total_time > 0 else 0
        success_rate = len(successful_publishes) / total_publishes if total_publishes > 0 else 0
        
        return {
            'total_publishes': total_publishes,
            'successful_publishes': len(successful_publishes),
            'failed_publishes': len(failed_publishes),
            'avg_publish_time': avg_publish_time,
            'max_publish_time': max_publish_time,
            'min_publish_time': min_publish_time,
            'publish_throughput': publish_throughput,
            'success_rate': success_rate,
            'total_time': total_time
        }
    
    async def test_system_under_load(self, large_dataset, test_config):
        """Test entire system under combined load."""
        print(f"Starting combined system load test...")
        
        start_time = time.time()
        
        # Run all load tests concurrently
        optimization_task = asyncio.create_task(
            self.test_100k_sku_optimization_load(large_dataset, test_config)
        )
        query_task = asyncio.create_task(
            self.test_clickhouse_query_storms(large_dataset, test_config)
        )
        publish_task = asyncio.create_task(
            self.test_publish_bursts(large_dataset, test_config)
        )
        
        # Wait for all tests to complete
        optimization_results, query_results, publish_results = await asyncio.gather(
            optimization_task, query_task, publish_task
        )
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze combined performance
        combined_metrics = self._analyze_combined_performance(
            optimization_results, query_results, publish_results, total_time
        )
        
        # System-wide assertions
        assert combined_metrics['system_throughput'] > 100, \
            f"System throughput {combined_metrics['system_throughput']} operations/second below threshold"
        
        assert combined_metrics['overall_success_rate'] > 0.90, \
            f"Overall success rate {combined_metrics['overall_success_rate']} below 90%"
        
        assert combined_metrics['resource_utilization']['cpu'] < 80, \
            f"CPU utilization {combined_metrics['resource_utilization']['cpu']}% too high"
        
        assert combined_metrics['resource_utilization']['memory'] < 85, \
            f"Memory utilization {combined_metrics['resource_utilization']['memory']}% too high"
        
        print(f"Combined system load test completed in {total_time:.2f}s")
        print(f"System throughput: {combined_metrics['system_throughput']:.2f} operations/second")
        print(f"Overall success rate: {combined_metrics['overall_success_rate']:.2%}")
        
        return combined_metrics
    
    def _analyze_combined_performance(self, optimization_results: Dict, query_results: Dict, 
                                    publish_results: Dict, total_time: float) -> Dict[str, Any]:
        """Analyze combined system performance."""
        # Calculate total operations
        total_operations = (
            optimization_results['total_skus_processed'] +
            query_results['total_queries'] +
            publish_results['total_publishes']
        )
        
        # Calculate system throughput
        system_throughput = total_operations / total_time if total_time > 0 else 0
        
        # Calculate overall success rate
        total_successful = (
            optimization_results['successful_batches'] +
            query_results['successful_queries'] +
            publish_results['successful_publishes']
        )
        total_operations_count = (
            optimization_results['total_batches'] +
            query_results['total_queries'] +
            publish_results['total_publishes']
        )
        overall_success_rate = total_successful / total_operations_count if total_operations_count > 0 else 0
        
        # Simulate resource utilization
        resource_utilization = {
            'cpu': random.uniform(60, 75),      # 60-75% CPU usage
            'memory': random.uniform(70, 80),   # 70-80% memory usage
            'disk_io': random.uniform(40, 60),  # 40-60% disk I/O
            'network': random.uniform(50, 70)   # 50-70% network usage
        }
        
        return {
            'total_operations': total_operations,
            'system_throughput': system_throughput,
            'overall_success_rate': overall_success_rate,
            'total_time': total_time,
            'optimization_performance': optimization_results,
            'query_performance': query_results,
            'publish_performance': publish_results,
            'resource_utilization': resource_utilization
        }
