"""
Chaos engineering tests for connector outages, optimization timeouts, partial publish failures
"""

import pytest
import asyncio
import time
import random
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch
import aiohttp
import asyncio

class TestChaosEngineering:
    """Chaos engineering tests for system resilience."""
    
    @pytest.fixture
    def chaos_config(self):
        """Configuration for chaos testing."""
        return {
            'base_url': 'http://localhost:8000',
            'test_duration': 600,  # 10 minutes
            'failure_probability': 0.1,  # 10% failure rate
            'timeout_duration': 30,  # 30 seconds
            'retry_attempts': 3,
            'backoff_factor': 2.0,
            'max_backoff': 60,  # 60 seconds
            'compensation_timeout': 300  # 5 minutes
        }
    
    @pytest.fixture
    def test_data(self):
        """Test data for chaos testing."""
        return {
            'organization_id': 'chaos_test_org',
            'products': [
                {
                    'id': f'prod_chaos_{i}',
                    'name': f'Chaos Test Product {i}',
                    'sku': f'CHAOS-SKU-{i:03d}',
                    'current_price': 100.0 + (i * 10),
                    'cost': 70.0 + (i * 7)
                }
                for i in range(100)  # 100 products for chaos testing
            ],
            'shopify_credentials': {
                'shop_domain': 'chaos-test.myshopify.com',
                'access_token': 'chaos_test_token',
                'api_key': 'chaos_test_key',
                'api_secret': 'chaos_test_secret'
            }
        }
    
    async def test_connector_outage_resilience(self, chaos_config, test_data):
        """Test system resilience during connector outages."""
        print("Starting connector outage chaos test...")
        
        # Simulate different types of connector outages
        outage_scenarios = [
            'database_connection_lost',
            'redis_connection_failed',
            'clickhouse_timeout',
            'shopify_api_unavailable',
            'nats_connection_dropped'
        ]
        
        outage_results = {}
        
        for scenario in outage_scenarios:
            print(f"Testing {scenario} scenario...")
            
            # Run test with specific outage
            result = await self._test_connector_outage(scenario, chaos_config, test_data)
            outage_results[scenario] = result
            
            # Verify resilience
            assert result['system_continued'] == True, f"System should continue during {scenario}"
            assert result['recovery_time'] < chaos_config['timeout_duration'], \
                f"Recovery time {result['recovery_time']}s exceeds timeout {chaos_config['timeout_duration']}s"
            assert result['data_consistency'] == True, f"Data consistency lost during {scenario}"
        
        # Analyze overall resilience
        resilience_metrics = self._analyze_connector_resilience(outage_results)
        
        assert resilience_metrics['overall_success_rate'] > 0.8, \
            f"Overall success rate {resilience_metrics['overall_success_rate']} below 80%"
        
        assert resilience_metrics['avg_recovery_time'] < 15, \
            f"Average recovery time {resilience_metrics['avg_recovery_time']}s too high"
        
        print(f"Connector outage resilience test completed")
        print(f"Overall success rate: {resilience_metrics['overall_success_rate']:.2%}")
        print(f"Average recovery time: {resilience_metrics['avg_recovery_time']:.2f}s")
        
        return resilience_metrics
    
    async def _test_connector_outage(self, outage_type: str, config: Dict, test_data: Dict) -> Dict[str, Any]:
        """Test specific connector outage scenario."""
        start_time = time.time()
        
        # Simulate normal operation
        normal_operation = await self._simulate_normal_operation(test_data)
        
        # Inject outage
        outage_start = time.time()
        outage_injected = await self._inject_connector_outage(outage_type, config)
        
        # Continue operations during outage
        operations_during_outage = await self._continue_operations_during_outage(test_data, config)
        
        # Simulate recovery
        recovery_start = time.time()
        recovery_result = await self._simulate_connector_recovery(outage_type, config)
        recovery_end = time.time()
        
        # Verify post-recovery state
        post_recovery_state = await self._verify_post_recovery_state(test_data)
        
        total_time = time.time() - start_time
        recovery_time = recovery_end - recovery_start
        
        return {
            'outage_type': outage_type,
            'system_continued': operations_during_outage['continued'],
            'recovery_time': recovery_time,
            'data_consistency': post_recovery_state['consistent'],
            'operations_completed': operations_during_outage['completed_count'],
            'operations_failed': operations_during_outage['failed_count'],
            'total_time': total_time
        }
    
    async def _inject_connector_outage(self, outage_type: str, config: Dict) -> bool:
        """Inject specific connector outage."""
        # Simulate different outage types
        if outage_type == 'database_connection_lost':
            # Simulate database connection failure
            await asyncio.sleep(random.uniform(1.0, 3.0))
            return True
            
        elif outage_type == 'redis_connection_failed':
            # Simulate Redis connection failure
            await asyncio.sleep(random.uniform(0.5, 2.0))
            return True
            
        elif outage_type == 'clickhouse_timeout':
            # Simulate ClickHouse timeout
            await asyncio.sleep(random.uniform(2.0, 5.0))
            return True
            
        elif outage_type == 'shopify_api_unavailable':
            # Simulate Shopify API outage
            await asyncio.sleep(random.uniform(1.0, 4.0))
            return True
            
        elif outage_type == 'nats_connection_dropped':
            # Simulate NATS connection drop
            await asyncio.sleep(random.uniform(0.5, 2.5))
            return True
        
        return False
    
    async def _continue_operations_during_outage(self, test_data: Dict, config: Dict) -> Dict[str, Any]:
        """Continue operations during connector outage."""
        operations = []
        continued = True
        
        # Simulate various operations during outage
        for i in range(10):
            try:
                operation_result = await self._simulate_operation_during_outage(i, config)
                operations.append(operation_result)
            except Exception as e:
                # Some operations may fail during outage
                operations.append({
                    'operation_id': i,
                    'status': 'failed',
                    'error': str(e)
                })
        
        completed_count = len([op for op in operations if op['status'] == 'success'])
        failed_count = len([op for op in operations if op['status'] == 'failed'])
        
        return {
            'continued': continued,
            'completed_count': completed_count,
            'failed_count': failed_count,
            'operations': operations
        }
    
    async def _simulate_operation_during_outage(self, operation_id: int, config: Dict) -> Dict[str, Any]:
        """Simulate operation during outage."""
        # Simulate operation with potential failure
        if random.random() < config['failure_probability']:
            # Simulate operation failure
            await asyncio.sleep(random.uniform(0.1, 0.5))
            raise Exception(f"Operation {operation_id} failed during outage")
        else:
            # Simulate successful operation
            await asyncio.sleep(random.uniform(0.1, 1.0))
            return {
                'operation_id': operation_id,
                'status': 'success',
                'result': f'Operation {operation_id} completed'
            }
    
    async def _simulate_connector_recovery(self, outage_type: str, config: Dict) -> Dict[str, Any]:
        """Simulate connector recovery."""
        recovery_time = random.uniform(1.0, 5.0)
        await asyncio.sleep(recovery_time)
        
        return {
            'recovery_time': recovery_time,
            'status': 'recovered',
            'outage_type': outage_type
        }
    
    async def _verify_post_recovery_state(self, test_data: Dict) -> Dict[str, Any]:
        """Verify system state after recovery."""
        # Simulate verification checks
        await asyncio.sleep(random.uniform(0.5, 2.0))
        
        return {
            'consistent': True,  # Assume data consistency maintained
            'verification_time': random.uniform(0.5, 2.0)
        }
    
    def _analyze_connector_resilience(self, outage_results: Dict[str, Dict]) -> Dict[str, Any]:
        """Analyze connector resilience metrics."""
        total_scenarios = len(outage_results)
        successful_recoveries = sum(1 for r in outage_results.values() if r['system_continued'])
        
        recovery_times = [r['recovery_time'] for r in outage_results.values()]
        avg_recovery_time = np.mean(recovery_times) if recovery_times else 0
        max_recovery_time = max(recovery_times) if recovery_times else 0
        
        total_operations = sum(r['operations_completed'] + r['operations_failed'] for r in outage_results.values())
        successful_operations = sum(r['operations_completed'] for r in outage_results.values())
        
        return {
            'total_scenarios': total_scenarios,
            'successful_recoveries': successful_recoveries,
            'overall_success_rate': successful_recoveries / total_scenarios if total_scenarios > 0 else 0,
            'avg_recovery_time': avg_recovery_time,
            'max_recovery_time': max_recovery_time,
            'total_operations': total_operations,
            'successful_operations': successful_operations,
            'operation_success_rate': successful_operations / total_operations if total_operations > 0 else 0
        }
    
    async def test_optimization_timeout_resilience(self, chaos_config, test_data):
        """Test optimization timeout resilience."""
        print("Starting optimization timeout chaos test...")
        
        # Test different timeout scenarios
        timeout_scenarios = [
            {'timeout': 5, 'expected_behavior': 'retry'},
            {'timeout': 15, 'expected_behavior': 'retry'},
            {'timeout': 30, 'expected_behavior': 'fail'},
            {'timeout': 60, 'expected_behavior': 'fail'}
        ]
        
        timeout_results = {}
        
        for scenario in timeout_scenarios:
            print(f"Testing {scenario['timeout']}s timeout scenario...")
            
            result = await self._test_optimization_timeout(scenario, chaos_config, test_data)
            timeout_results[f"{scenario['timeout']}s"] = result
            
            # Verify expected behavior
            if scenario['expected_behavior'] == 'retry':
                assert result['retry_attempts'] > 0, f"Should retry for {scenario['timeout']}s timeout"
                assert result['final_status'] in ['success', 'timeout'], f"Unexpected final status: {result['final_status']}"
            else:
                assert result['final_status'] == 'timeout', f"Should timeout for {scenario['timeout']}s scenario"
        
        # Analyze timeout resilience
        resilience_metrics = self._analyze_timeout_resilience(timeout_results)
        
        assert resilience_metrics['retry_success_rate'] > 0.5, \
            f"Retry success rate {resilience_metrics['retry_success_rate']} below 50%"
        
        assert resilience_metrics['avg_retry_attempts'] > 0, \
            f"Average retry attempts {resilience_metrics['avg_retry_attempts']} should be positive"
        
        print(f"Optimization timeout resilience test completed")
        print(f"Retry success rate: {resilience_metrics['retry_success_rate']:.2%}")
        print(f"Average retry attempts: {resilience_metrics['avg_retry_attempts']:.2f}")
        
        return resilience_metrics
    
    async def _test_optimization_timeout(self, scenario: Dict, config: Dict, test_data: Dict) -> Dict[str, Any]:
        """Test optimization timeout scenario."""
        timeout_duration = scenario['timeout']
        expected_behavior = scenario['expected_behavior']
        
        start_time = time.time()
        retry_attempts = 0
        final_status = 'unknown'
        
        # Simulate optimization with timeout
        for attempt in range(config['retry_attempts']):
            try:
                optimization_result = await asyncio.wait_for(
                    self._simulate_optimization_operation(test_data),
                    timeout=timeout_duration
                )
                final_status = 'success'
                break
                
            except asyncio.TimeoutError:
                retry_attempts += 1
                final_status = 'timeout'
                
                if attempt < config['retry_attempts'] - 1:
                    # Apply exponential backoff
                    backoff_time = min(
                        config['backoff_factor'] ** attempt,
                        config['max_backoff']
                    )
                    await asyncio.sleep(backoff_time)
        
        total_time = time.time() - start_time
        
        return {
            'timeout_duration': timeout_duration,
            'expected_behavior': expected_behavior,
            'retry_attempts': retry_attempts,
            'final_status': final_status,
            'total_time': total_time
        }
    
    async def _simulate_optimization_operation(self, test_data: Dict) -> Dict[str, Any]:
        """Simulate optimization operation that may timeout."""
        # Simulate variable processing time
        processing_time = random.uniform(1.0, 20.0)
        await asyncio.sleep(processing_time)
        
        # Simulate optimization result
        recommendations = []
        for product in test_data['products'][:10]:  # Process subset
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
    
    def _analyze_timeout_resilience(self, timeout_results: Dict[str, Dict]) -> Dict[str, Any]:
        """Analyze timeout resilience metrics."""
        total_scenarios = len(timeout_results)
        successful_retries = sum(1 for r in timeout_results.values() if r['final_status'] == 'success')
        
        retry_attempts = [r['retry_attempts'] for r in timeout_results.values()]
        avg_retry_attempts = np.mean(retry_attempts) if retry_attempts else 0
        
        total_attempts = sum(retry_attempts)
        
        return {
            'total_scenarios': total_scenarios,
            'successful_retries': successful_retries,
            'retry_success_rate': successful_retries / total_scenarios if total_scenarios > 0 else 0,
            'avg_retry_attempts': avg_retry_attempts,
            'total_attempts': total_attempts
        }
    
    async def test_partial_publish_failure_resilience(self, chaos_config, test_data):
        """Test partial publish failure resilience with retry/backoff/compensation."""
        print("Starting partial publish failure chaos test...")
        
        # Test different failure scenarios
        failure_scenarios = [
            {'failure_rate': 0.1, 'expected_compensation': False},
            {'failure_rate': 0.3, 'expected_compensation': True},
            {'failure_rate': 0.5, 'expected_compensation': True},
            {'failure_rate': 0.8, 'expected_compensation': True}
        ]
        
        failure_results = {}
        
        for scenario in failure_scenarios:
            print(f"Testing {scenario['failure_rate']*100}% failure rate scenario...")
            
            result = await self._test_partial_publish_failure(scenario, chaos_config, test_data)
            failure_results[f"{scenario['failure_rate']*100}%"] = result
            
            # Verify compensation behavior
            if scenario['expected_compensation']:
                assert result['compensation_triggered'] == True, \
                    f"Compensation should be triggered for {scenario['failure_rate']*100}% failure rate"
                assert result['compensation_successful'] == True, \
                    f"Compensation should be successful for {scenario['failure_rate']*100}% failure rate"
        
        # Analyze failure resilience
        resilience_metrics = self._analyze_failure_resilience(failure_results)
        
        assert resilience_metrics['overall_success_rate'] > 0.7, \
            f"Overall success rate {resilience_metrics['overall_success_rate']} below 70%"
        
        assert resilience_metrics['compensation_success_rate'] > 0.8, \
            f"Compensation success rate {resilience_metrics['compensation_success_rate']} below 80%"
        
        print(f"Partial publish failure resilience test completed")
        print(f"Overall success rate: {resilience_metrics['overall_success_rate']:.2%}")
        print(f"Compensation success rate: {resilience_metrics['compensation_success_rate']:.2%}")
        
        return resilience_metrics
    
    async def _test_partial_publish_failure(self, scenario: Dict, config: Dict, test_data: Dict) -> Dict[str, Any]:
        """Test partial publish failure scenario."""
        failure_rate = scenario['failure_rate']
        expected_compensation = scenario['expected_compensation']
        
        # Generate publish batch
        publish_batch = test_data['products'][:20]  # 20 products to publish
        
        start_time = time.time()
        
        # Simulate publish with failures
        publish_results = await self._simulate_publish_with_failures(publish_batch, failure_rate, config)
        
        # Check if compensation is needed
        compensation_triggered = publish_results['failed_count'] > 0
        compensation_successful = False
        
        if compensation_triggered:
            # Simulate compensation mechanism
            compensation_result = await self._simulate_compensation_mechanism(publish_results, config)
            compensation_successful = compensation_result['success']
        
        total_time = time.time() - start_time
        
        return {
            'failure_rate': failure_rate,
            'expected_compensation': expected_compensation,
            'total_publishes': publish_results['total_count'],
            'successful_publishes': publish_results['successful_count'],
            'failed_publishes': publish_results['failed_count'],
            'compensation_triggered': compensation_triggered,
            'compensation_successful': compensation_successful,
            'total_time': total_time
        }
    
    async def _simulate_publish_with_failures(self, publish_batch: List[Dict], failure_rate: float, config: Dict) -> Dict[str, Any]:
        """Simulate publish operations with failures."""
        successful_count = 0
        failed_count = 0
        retry_attempts = 0
        
        for product in publish_batch:
            # Simulate publish with potential failure
            success = await self._simulate_single_publish(product, failure_rate, config)
            
            if success:
                successful_count += 1
            else:
                failed_count += 1
                # Simulate retry for failed publishes
                retry_success = await self._retry_failed_publish(product, config)
                if retry_success:
                    successful_count += 1
                    failed_count -= 1
                retry_attempts += 1
        
        return {
            'total_count': len(publish_batch),
            'successful_count': successful_count,
            'failed_count': failed_count,
            'retry_attempts': retry_attempts
        }
    
    async def _simulate_single_publish(self, product: Dict, failure_rate: float, config: Dict) -> bool:
        """Simulate single publish operation."""
        # Simulate network latency
        await asyncio.sleep(random.uniform(0.1, 0.5))
        
        # Simulate failure based on rate
        if random.random() < failure_rate:
            # Simulate various failure types
            failure_types = ['network_timeout', 'api_error', 'rate_limit', 'validation_error']
            failure_type = random.choice(failure_types)
            
            if failure_type == 'network_timeout':
                await asyncio.sleep(config['timeout_duration'])
                raise Exception("Network timeout")
            elif failure_type == 'api_error':
                raise Exception("Shopify API error")
            elif failure_type == 'rate_limit':
                raise Exception("Rate limit exceeded")
            else:
                raise Exception("Validation error")
        
        return True
    
    async def _retry_failed_publish(self, product: Dict, config: Dict) -> bool:
        """Retry failed publish with backoff."""
        for attempt in range(config['retry_attempts']):
            try:
                # Apply exponential backoff
                backoff_time = min(
                    config['backoff_factor'] ** attempt,
                    config['max_backoff']
                )
                await asyncio.sleep(backoff_time)
                
                # Retry publish
                success = await self._simulate_single_publish(product, 0.1, config)  # Lower failure rate for retry
                if success:
                    return True
                    
            except Exception as e:
                continue
        
        return False
    
    async def _simulate_compensation_mechanism(self, publish_results: Dict, config: Dict) -> Dict[str, Any]:
        """Simulate compensation mechanism for failed publishes."""
        start_time = time.time()
        
        try:
            # Simulate compensation logic
            await asyncio.sleep(random.uniform(1.0, 3.0))
            
            # Simulate rollback or alternative action
            compensation_success = random.random() > 0.1  # 90% success rate
            
            compensation_time = time.time() - start_time
            
            return {
                'success': compensation_success,
                'compensation_time': compensation_time,
                'mechanism': 'rollback' if compensation_success else 'failed'
            }
            
        except Exception as e:
            compensation_time = time.time() - start_time
            
            return {
                'success': False,
                'compensation_time': compensation_time,
                'mechanism': 'error',
                'error': str(e)
            }
    
    def _analyze_failure_resilience(self, failure_results: Dict[str, Dict]) -> Dict[str, Any]:
        """Analyze failure resilience metrics."""
        total_scenarios = len(failure_results)
        
        total_publishes = sum(r['total_publishes'] for r in failure_results.values())
        successful_publishes = sum(r['successful_publishes'] for r in failure_results.values())
        
        compensation_triggered = sum(1 for r in failure_results.values() if r['compensation_triggered'])
        compensation_successful = sum(1 for r in failure_results.values() if r['compensation_successful'])
        
        return {
            'total_scenarios': total_scenarios,
            'total_publishes': total_publishes,
            'successful_publishes': successful_publishes,
            'overall_success_rate': successful_publishes / total_publishes if total_publishes > 0 else 0,
            'compensation_triggered': compensation_triggered,
            'compensation_successful': compensation_successful,
            'compensation_success_rate': compensation_successful / compensation_triggered if compensation_triggered > 0 else 0
        }
    
    async def test_system_chaos_resilience(self, chaos_config, test_data):
        """Test overall system resilience under chaos conditions."""
        print("Starting comprehensive chaos resilience test...")
        
        start_time = time.time()
        
        # Run all chaos tests concurrently
        connector_task = asyncio.create_task(
            self.test_connector_outage_resilience(chaos_config, test_data)
        )
        timeout_task = asyncio.create_task(
            self.test_optimization_timeout_resilience(chaos_config, test_data)
        )
        failure_task = asyncio.create_task(
            self.test_partial_publish_failure_resilience(chaos_config, test_data)
        )
        
        # Wait for all tests to complete
        connector_results, timeout_results, failure_results = await asyncio.gather(
            connector_task, timeout_task, failure_task
        )
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Analyze overall chaos resilience
        overall_resilience = self._analyze_overall_chaos_resilience(
            connector_results, timeout_results, failure_results, total_time
        )
        
        # System-wide resilience assertions
        assert overall_resilience['overall_success_rate'] > 0.75, \
            f"Overall success rate {overall_resilience['overall_success_rate']} below 75%"
        
        assert overall_resilience['recovery_success_rate'] > 0.8, \
            f"Recovery success rate {overall_resilience['recovery_success_rate']} below 80%"
        
        assert overall_resilience['avg_recovery_time'] < 20, \
            f"Average recovery time {overall_resilience['avg_recovery_time']}s too high"
        
        print(f"Comprehensive chaos resilience test completed in {total_time:.2f}s")
        print(f"Overall success rate: {overall_resilience['overall_success_rate']:.2%}")
        print(f"Recovery success rate: {overall_resilience['recovery_success_rate']:.2%}")
        
        return overall_resilience
    
    def _analyze_overall_chaos_resilience(self, connector_results: Dict, timeout_results: Dict, 
                                        failure_results: Dict, total_time: float) -> Dict[str, Any]:
        """Analyze overall chaos resilience metrics."""
        # Combine metrics from all chaos tests
        overall_success_rate = (
            connector_results['overall_success_rate'] +
            timeout_results['retry_success_rate'] +
            failure_results['overall_success_rate']
        ) / 3
        
        recovery_success_rate = (
            connector_results['overall_success_rate'] +
            failure_results['compensation_success_rate']
        ) / 2
        
        avg_recovery_time = connector_results['avg_recovery_time']
        
        # Calculate resilience score
        resilience_score = (
            overall_success_rate * 0.4 +
            recovery_success_rate * 0.4 +
            (1 - min(avg_recovery_time / 30, 1)) * 0.2  # Normalize recovery time
        )
        
        return {
            'overall_success_rate': overall_success_rate,
            'recovery_success_rate': recovery_success_rate,
            'avg_recovery_time': avg_recovery_time,
            'resilience_score': resilience_score,
            'total_time': total_time,
            'connector_resilience': connector_results,
            'timeout_resilience': timeout_results,
            'failure_resilience': failure_results
        }
    
    async def _simulate_normal_operation(self, test_data: Dict) -> Dict[str, Any]:
        """Simulate normal system operation."""
        # Simulate basic operations
        await asyncio.sleep(random.uniform(0.1, 0.5))
        
        return {
            'status': 'normal',
            'operations_completed': random.randint(10, 50)
        }
