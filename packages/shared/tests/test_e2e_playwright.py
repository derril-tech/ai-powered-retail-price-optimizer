"""
End-to-end tests using Playwright for complete workflow
"""

import pytest
import asyncio
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

class TestE2EPlaywright:
    """End-to-end tests using Playwright."""
    
    @pytest.fixture
    async def browser_context(self):
        """Setup browser context for testing."""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            
            yield page, context, browser
            
            await browser.close()
    
    @pytest.fixture
    def test_data(self):
        """Test data for E2E testing."""
        return {
            'organization_id': 'test_org_e2e',
            'user_credentials': {
                'email': 'test@example.com',
                'password': 'test_password_123'
            },
            'shopify_credentials': {
                'shop_domain': 'test-shop.myshopify.com',
                'access_token': 'test_access_token',
                'api_key': 'test_api_key',
                'api_secret': 'test_api_secret'
            },
            'test_products': [
                {
                    'id': 'prod_e2e_1',
                    'name': 'E2E Test Product 1',
                    'sku': 'E2E-SKU-001',
                    'current_price': 100.0,
                    'cost': 70.0,
                    'category': 'electronics'
                },
                {
                    'id': 'prod_e2e_2',
                    'name': 'E2E Test Product 2',
                    'sku': 'E2E-SKU-002',
                    'current_price': 50.0,
                    'cost': 35.0,
                    'category': 'clothing'
                }
            ]
        }
    
    async def test_complete_e2e_workflow(self, browser_context, test_data):
        """Test complete E2E workflow."""
        page, context, browser = browser_context
        
        # Step 1: Login to the application
        await self._login_to_application(page, test_data['user_credentials'])
        
        # Step 2: Import data
        import_result = await self._import_test_data(page, test_data)
        assert import_result['status'] == 'success'
        assert import_result['products_imported'] == len(test_data['test_products'])
        
        # Step 3: Run optimization
        optimization_result = await self._run_optimization(page, test_data)
        assert optimization_result['status'] == 'completed'
        assert len(optimization_result['recommendations']) > 0
        
        # Step 4: Approve recommendations
        approval_result = await self._approve_recommendations(page, test_data)
        assert approval_result['status'] == 'approved'
        assert approval_result['approved_count'] > 0
        
        # Step 5: Publish to Shopify sandbox
        publish_result = await self._publish_to_shopify_sandbox(page, test_data)
        assert publish_result['status'] == 'published'
        assert publish_result['published_count'] > 0
        
        # Step 6: Verify prices in Shopify
        verification_result = await self._verify_shopify_prices(page, test_data)
        assert verification_result['status'] == 'verified'
        assert verification_result['prices_match'] == True
        
        # Step 7: Analyze uplift
        uplift_result = await self._analyze_uplift(page, test_data)
        assert uplift_result['status'] == 'completed'
        assert uplift_result['uplift_detected'] == True
        
        return {
            'import': import_result,
            'optimization': optimization_result,
            'approval': approval_result,
            'publish': publish_result,
            'verification': verification_result,
            'uplift': uplift_result
        }
    
    async def test_e2e_error_handling(self, browser_context, test_data):
        """Test E2E error handling scenarios."""
        page, context, browser = browser_context
        
        # Login
        await self._login_to_application(page, test_data['user_credentials'])
        
        # Test import failure
        import_result = await self._test_import_failure(page, test_data)
        assert import_result['status'] == 'error_handled'
        
        # Test optimization failure
        optimization_result = await self._test_optimization_failure(page, test_data)
        assert optimization_result['status'] == 'error_handled'
        
        # Test approval rejection
        approval_result = await self._test_approval_rejection(page, test_data)
        assert approval_result['status'] == 'rejected'
        
        # Test publish failure
        publish_result = await self._test_publish_failure(page, test_data)
        assert publish_result['status'] == 'error_handled'
        
        return {
            'import_error': import_result,
            'optimization_error': optimization_result,
            'approval_rejection': approval_result,
            'publish_error': publish_result
        }
    
    async def test_e2e_performance(self, browser_context, test_data):
        """Test E2E performance with larger dataset."""
        page, context, browser = browser_context
        
        # Login
        await self._login_to_application(page, test_data['user_credentials'])
        
        # Create larger dataset
        large_test_data = self._create_large_dataset(100)  # 100 products
        
        start_time = time.time()
        
        # Run complete workflow with large dataset
        import_result = await self._import_test_data(page, large_test_data)
        optimization_result = await self._run_optimization(page, large_test_data)
        approval_result = await self._approve_recommendations(page, large_test_data)
        publish_result = await self._publish_to_shopify_sandbox(page, large_test_data)
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # Performance assertions
        assert total_time < 300, f"E2E workflow took too long: {total_time}s"
        assert import_result['products_imported'] == 100
        assert len(optimization_result['recommendations']) > 50
        
        return {
            'total_time': total_time,
            'import_result': import_result,
            'optimization_result': optimization_result,
            'approval_result': approval_result,
            'publish_result': publish_result
        }
    
    async def _login_to_application(self, page: Page, credentials: Dict[str, str]):
        """Login to the application."""
        # Navigate to login page
        await page.goto('http://localhost:3000/login')
        
        # Fill login form
        await page.fill('#email', credentials['email'])
        await page.fill('#password', credentials['password'])
        
        # Submit form
        await page.click('#login-button')
        
        # Wait for successful login
        await page.wait_for_selector('#dashboard', timeout=10000)
        
        # Verify login success
        dashboard_text = await page.text_content('#dashboard')
        assert 'Dashboard' in dashboard_text
    
    async def _import_test_data(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Import test data into the system."""
        # Navigate to import page
        await page.goto('http://localhost:3000/import')
        
        # Upload test data file
        test_file_path = self._create_test_data_file(test_data)
        await page.set_input_files('#file-upload', test_file_path)
        
        # Start import
        await page.click('#start-import-button')
        
        # Wait for import completion
        await page.wait_for_selector('#import-complete', timeout=60000)
        
        # Get import results
        import_status = await page.text_content('#import-status')
        products_imported = await page.text_content('#products-imported')
        
        return {
            'status': 'success' if 'Complete' in import_status else 'failed',
            'products_imported': int(products_imported) if products_imported else 0
        }
    
    async def _run_optimization(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Run optimization process."""
        # Navigate to optimization page
        await page.goto('http://localhost:3000/optimize')
        
        # Select products for optimization
        for product in test_data['test_products']:
            await page.check(f'#product-{product["id"]}')
        
        # Set optimization parameters
        await page.fill('#min-margin', '20')
        await page.fill('#max-price-change', '15')
        
        # Start optimization
        await page.click('#start-optimization-button')
        
        # Wait for optimization completion
        await page.wait_for_selector('#optimization-complete', timeout=120000)
        
        # Get optimization results
        optimization_status = await page.text_content('#optimization-status')
        recommendations_count = await page.text_content('#recommendations-count')
        
        # Extract recommendations
        recommendations = []
        recommendation_elements = await page.query_selector_all('.recommendation-item')
        
        for element in recommendation_elements:
            product_id = await element.get_attribute('data-product-id')
            recommended_price = await element.text_content('.recommended-price')
            expected_uplift = await element.text_content('.expected-uplift')
            
            recommendations.append({
                'product_id': product_id,
                'recommended_price': float(recommended_price.replace('$', '')),
                'expected_uplift': float(expected_uplift.replace('%', ''))
            })
        
        return {
            'status': 'completed' if 'Complete' in optimization_status else 'failed',
            'recommendations': recommendations,
            'recommendations_count': len(recommendations)
        }
    
    async def _approve_recommendations(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Approve optimization recommendations."""
        # Navigate to approval page
        await page.goto('http://localhost:3000/approve')
        
        # Wait for recommendations to load
        await page.wait_for_selector('.recommendation-item', timeout=10000)
        
        # Approve all recommendations
        approve_buttons = await page.query_selector_all('.approve-button')
        approved_count = 0
        
        for button in approve_buttons:
            await button.click()
            approved_count += 1
            await page.wait_for_timeout(1000)  # Wait for approval to process
        
        # Submit approvals
        await page.click('#submit-approvals-button')
        
        # Wait for approval completion
        await page.wait_for_selector('#approval-complete', timeout=30000)
        
        return {
            'status': 'approved',
            'approved_count': approved_count
        }
    
    async def _publish_to_shopify_sandbox(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Publish approved recommendations to Shopify sandbox."""
        # Navigate to publish page
        await page.goto('http://localhost:3000/publish')
        
        # Configure Shopify sandbox connection
        await page.fill('#shop-domain', test_data['shopify_credentials']['shop_domain'])
        await page.fill('#access-token', test_data['shopify_credentials']['access_token'])
        
        # Select sandbox environment
        await page.select_option('#environment', 'sandbox')
        
        # Start publishing
        await page.click('#start-publish-button')
        
        # Wait for publish completion
        await page.wait_for_selector('#publish-complete', timeout=60000)
        
        # Get publish results
        publish_status = await page.text_content('#publish-status')
        published_count = await page.text_content('#published-count')
        
        return {
            'status': 'published' if 'Complete' in publish_status else 'failed',
            'published_count': int(published_count) if published_count else 0
        }
    
    async def _verify_shopify_prices(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Verify prices in Shopify sandbox."""
        # Navigate to verification page
        await page.goto('http://localhost:3000/verify')
        
        # Start verification
        await page.click('#start-verification-button')
        
        # Wait for verification completion
        await page.wait_for_selector('#verification-complete', timeout=30000)
        
        # Get verification results
        verification_status = await page.text_content('#verification-status')
        prices_match = await page.text_content('#prices-match')
        
        # Check individual product verifications
        verification_items = await page.query_selector_all('.verification-item')
        verified_products = []
        
        for item in verification_items:
            product_id = await item.get_attribute('data-product-id')
            expected_price = await item.text_content('.expected-price')
            actual_price = await item.text_content('.actual-price')
            status = await item.text_content('.verification-status')
            
            verified_products.append({
                'product_id': product_id,
                'expected_price': float(expected_price.replace('$', '')),
                'actual_price': float(actual_price.replace('$', '')),
                'status': status
            })
        
        return {
            'status': 'verified' if 'Complete' in verification_status else 'failed',
            'prices_match': 'Yes' in prices_match,
            'verified_products': verified_products
        }
    
    async def _analyze_uplift(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Analyze uplift after price changes."""
        # Navigate to uplift analysis page
        await page.goto('http://localhost:3000/analyze')
        
        # Set analysis parameters
        await page.fill('#analysis-period', '30')
        await page.select_option('#analysis-type', 'revenue')
        
        # Start analysis
        await page.click('#start-analysis-button')
        
        # Wait for analysis completion
        await page.wait_for_selector('#analysis-complete', timeout=60000)
        
        # Get analysis results
        analysis_status = await page.text_content('#analysis-status')
        total_uplift = await page.text_content('#total-uplift')
        uplift_percentage = await page.text_content('#uplift-percentage')
        
        # Extract detailed results
        uplift_items = await page.query_selector_all('.uplift-item')
        uplift_details = []
        
        for item in uplift_items:
            product_id = await item.get_attribute('data-product-id')
            before_revenue = await item.text_content('.before-revenue')
            after_revenue = await item.text_content('.after-revenue')
            uplift = await item.text_content('.uplift')
            
            uplift_details.append({
                'product_id': product_id,
                'before_revenue': float(before_revenue.replace('$', '').replace(',', '')),
                'after_revenue': float(after_revenue.replace('$', '').replace(',', '')),
                'uplift': float(uplift.replace('%', ''))
            })
        
        return {
            'status': 'completed' if 'Complete' in analysis_status else 'failed',
            'total_uplift': float(total_uplift.replace('$', '').replace(',', '')),
            'uplift_percentage': float(uplift_percentage.replace('%', '')),
            'uplift_detected': float(uplift_percentage.replace('%', '')) > 0,
            'uplift_details': uplift_details
        }
    
    async def _test_import_failure(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Test import failure scenario."""
        # Navigate to import page
        await page.goto('http://localhost:3000/import')
        
        # Upload invalid file
        invalid_file_path = self._create_invalid_data_file()
        await page.set_input_files('#file-upload', invalid_file_path)
        
        # Start import
        await page.click('#start-import-button')
        
        # Wait for error
        await page.wait_for_selector('#import-error', timeout=30000)
        
        # Verify error handling
        error_message = await page.text_content('#error-message')
        retry_button = await page.query_selector('#retry-button')
        
        return {
            'status': 'error_handled',
            'error_message': error_message,
            'retry_available': retry_button is not None
        }
    
    async def _test_optimization_failure(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Test optimization failure scenario."""
        # Navigate to optimization page
        await page.goto('http://localhost:3000/optimize')
        
        # Set invalid parameters
        await page.fill('#min-margin', '150')  # Invalid margin
        await page.fill('#max-price-change', '200')  # Invalid change
        
        # Start optimization
        await page.click('#start-optimization-button')
        
        # Wait for error
        await page.wait_for_selector('#optimization-error', timeout=60000)
        
        # Verify error handling
        error_message = await page.text_content('#error-message')
        
        return {
            'status': 'error_handled',
            'error_message': error_message
        }
    
    async def _test_approval_rejection(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Test approval rejection scenario."""
        # Navigate to approval page
        await page.goto('http://localhost:3000/approve')
        
        # Wait for recommendations to load
        await page.wait_for_selector('.recommendation-item', timeout=10000)
        
        # Reject all recommendations
        reject_buttons = await page.query_selector_all('.reject-button')
        rejected_count = 0
        
        for button in reject_buttons:
            await button.click()
            rejected_count += 1
            await page.wait_for_timeout(1000)
        
        # Submit rejections
        await page.click('#submit-rejections-button')
        
        # Wait for rejection completion
        await page.wait_for_selector('#rejection-complete', timeout=30000)
        
        return {
            'status': 'rejected',
            'rejected_count': rejected_count
        }
    
    async def _test_publish_failure(self, page: Page, test_data: Dict) -> Dict[str, Any]:
        """Test publish failure scenario."""
        # Navigate to publish page
        await page.goto('http://localhost:3000/publish')
        
        # Use invalid Shopify credentials
        await page.fill('#shop-domain', 'invalid-shop.myshopify.com')
        await page.fill('#access-token', 'invalid_token')
        
        # Start publishing
        await page.click('#start-publish-button')
        
        # Wait for error
        await page.wait_for_selector('#publish-error', timeout=60000)
        
        # Verify error handling
        error_message = await page.text_content('#error-message')
        rollback_button = await page.query_selector('#rollback-button')
        
        return {
            'status': 'error_handled',
            'error_message': error_message,
            'rollback_available': rollback_button is not None
        }
    
    def _create_test_data_file(self, test_data: Dict) -> str:
        """Create test data file for import."""
        import tempfile
        import csv
        
        # Create temporary CSV file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            writer = csv.writer(f)
            writer.writerow(['product_id', 'name', 'sku', 'current_price', 'cost', 'category'])
            
            for product in test_data['test_products']:
                writer.writerow([
                    product['id'],
                    product['name'],
                    product['sku'],
                    product['current_price'],
                    product['cost'],
                    product['category']
                ])
            
            return f.name
    
    def _create_invalid_data_file(self) -> str:
        """Create invalid data file for testing error handling."""
        import tempfile
        
        # Create temporary file with invalid format
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("This is not a valid CSV file\n")
            f.write("Invalid format for testing error handling\n")
            
            return f.name
    
    def _create_large_dataset(self, num_products: int) -> Dict:
        """Create large dataset for performance testing."""
        test_products = []
        
        for i in range(num_products):
            test_products.append({
                'id': f'prod_e2e_large_{i}',
                'name': f'E2E Large Test Product {i}',
                'sku': f'E2E-LARGE-SKU-{i:03d}',
                'current_price': 100.0 + (i * 10),
                'cost': 70.0 + (i * 7),
                'category': 'electronics' if i % 2 == 0 else 'clothing'
            })
        
        return {
            'organization_id': 'test_org_e2e_large',
            'user_credentials': {
                'email': 'test@example.com',
                'password': 'test_password_123'
            },
            'shopify_credentials': {
                'shop_domain': 'test-shop.myshopify.com',
                'access_token': 'test_access_token',
                'api_key': 'test_api_key',
                'api_secret': 'test_api_secret'
            },
            'test_products': test_products
        }
    
    async def test_e2e_data_consistency(self, browser_context, test_data):
        """Test data consistency throughout E2E workflow."""
        page, context, browser = browser_context
        
        # Login
        await self._login_to_application(page, test_data['user_credentials'])
        
        # Run complete workflow
        workflow_result = await self.test_complete_e2e_workflow(browser_context, test_data)
        
        # Verify data consistency
        consistency_checks = await self._verify_data_consistency(page, test_data, workflow_result)
        
        # All consistency checks should pass
        for check_name, check_result in consistency_checks.items():
            assert check_result['passed'], f"Data consistency check failed: {check_name}"
        
        return consistency_checks
    
    async def _verify_data_consistency(self, page: Page, test_data: Dict, workflow_result: Dict) -> Dict[str, Any]:
        """Verify data consistency throughout the workflow."""
        consistency_checks = {}
        
        # Check 1: Imported products match test data
        imported_products = workflow_result['import']['products_imported']
        expected_products = len(test_data['test_products'])
        consistency_checks['product_count_match'] = {
            'passed': imported_products == expected_products,
            'expected': expected_products,
            'actual': imported_products
        }
        
        # Check 2: Optimization recommendations match imported products
        recommendations = workflow_result['optimization']['recommendations']
        consistency_checks['recommendations_match_products'] = {
            'passed': len(recommendations) == expected_products,
            'expected': expected_products,
            'actual': len(recommendations)
        }
        
        # Check 3: Approved recommendations match optimization results
        approved_count = workflow_result['approval']['approved_count']
        consistency_checks['approved_match_recommendations'] = {
            'passed': approved_count == len(recommendations),
            'expected': len(recommendations),
            'actual': approved_count
        }
        
        # Check 4: Published products match approved recommendations
        published_count = workflow_result['publish']['published_count']
        consistency_checks['published_match_approved'] = {
            'passed': published_count == approved_count,
            'expected': approved_count,
            'actual': published_count
        }
        
        # Check 5: Verified prices match published recommendations
        verified_products = workflow_result['verification']['verified_products']
        consistency_checks['verified_match_published'] = {
            'passed': len(verified_products) == published_count,
            'expected': published_count,
            'actual': len(verified_products)
        }
        
        return consistency_checks
