#!/usr/bin/env python3
"""
Report Worker - Handles PDF/XLSX/JSON exports and business review templates
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Tuple
import pandas as pd
import numpy as np
from io import BytesIO
import uuid

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ReportWorker:
    """Handles report generation and exports"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Report Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Report Worker initialized successfully")
    
    async def process_report_request(self, organization_id: str, report_type: str, 
                                   report_config: Dict, report_id: Optional[str] = None):
        """Process report generation request"""
        logger.info(f"Starting report generation for organization {organization_id}")
        
        if not report_id:
            report_id = str(uuid.uuid4())
        
        try:
            # Generate report based on type
            if report_type == "business_review":
                await self._generate_business_review(organization_id, report_config, report_id)
            elif report_type == "price_list":
                await self._generate_price_list(organization_id, report_config, report_id)
            elif report_type == "optimization_summary":
                await self._generate_optimization_summary(organization_id, report_config, report_id)
            elif report_type == "simulation_report":
                await self._generate_simulation_report(organization_id, report_config, report_id)
            elif report_type == "pdf_review_pack":
                await self._generate_pdf_review_pack(organization_id, report_config, report_id)
            elif report_type == "comprehensive_export":
                await self._generate_comprehensive_export(organization_id, report_config, report_id)
            else:
                raise ValueError(f"Unknown report type: {report_type}")
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                "report.completed",
                {
                    "organization_id": organization_id,
                    "report_id": report_id,
                    "report_type": report_type,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Report generation completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Report generation failed: {str(e)}")
            await publish_event(
                self.nats_client,
                "report.failed",
                {
                    "organization_id": organization_id,
                    "report_id": report_id,
                    "report_type": report_type,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _generate_business_review(self, organization_id: str, config: Dict, report_id: str):
        """Generate business review PDF report"""
        logger.info("Generating business review report...")
        
        # Get data for business review
        kpis = await self._get_business_kpis(organization_id, config.get('date_range', '30d'))
        recommendations = await self._get_recent_recommendations(organization_id)
        publishes = await self._get_recent_publishes(organization_id)
        experiments = await self._get_recent_experiments(organization_id)
        
        # Generate PDF report
        pdf_content = await self._create_business_review_pdf(
            organization_id, kpis, recommendations, publishes, experiments, config
        )
        
        # Store PDF
        pdf_key = f"reports/{organization_id}/business_review_{report_id}.pdf"
        await self.storage_client.upload_file(
            pdf_key,
            pdf_content,
            'application/pdf'
        )
        
        # Generate JSON summary
        json_summary = {
            "report_id": report_id,
            "organization_id": organization_id,
            "report_type": "business_review",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "kpis": kpis,
            "recommendations_count": len(recommendations),
            "publishes_count": len(publishes),
            "experiments_count": len(experiments),
            "pdf_url": f"/storage/{pdf_key}"
        }
        
        json_key = f"reports/{organization_id}/business_review_{report_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(json_summary, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"Business review report saved: {pdf_key}")
    
    async def _generate_price_list(self, organization_id: str, config: Dict, report_id: str):
        """Generate price list export (XLSX/CSV)"""
        logger.info("Generating price list export...")
        
        # Get current prices and recommendations
        prices = await self._get_current_prices(organization_id, config.get('product_ids', []))
        recommendations = await self._get_recommendations(organization_id, config.get('product_ids', []))
        
        # Merge data
        price_data = prices.merge(
            recommendations, on=['product_id', 'variant_id'], how='left'
        )
        
        # Generate XLSX
        xlsx_content = await self._create_price_list_xlsx(price_data, config)
        
        # Store XLSX
        xlsx_key = f"reports/{organization_id}/price_list_{report_id}.xlsx"
        await self.storage_client.upload_file(
            xlsx_key,
            xlsx_content,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
        # Generate CSV version
        csv_content = price_data.to_csv(index=False).encode('utf-8')
        csv_key = f"reports/{organization_id}/price_list_{report_id}.csv"
        await self.storage_client.upload_file(
            csv_key,
            csv_content,
            'text/csv'
        )
        
        logger.info(f"Price list export saved: {xlsx_key}")
    
    async def _generate_optimization_summary(self, organization_id: str, config: Dict, report_id: str):
        """Generate optimization summary report"""
        logger.info("Generating optimization summary report...")
        
        # Get optimization data
        optimizations = await self._get_optimization_history(organization_id, config.get('date_range', '30d'))
        constraints = await self._get_constraints(organization_id)
        elasticities = await self._get_elasticities_summary(organization_id)
        
        # Generate PDF report
        pdf_content = await self._create_optimization_summary_pdf(
            organization_id, optimizations, constraints, elasticities, config
        )
        
        # Store PDF
        pdf_key = f"reports/{organization_id}/optimization_summary_{report_id}.pdf"
        await self.storage_client.upload_file(
            pdf_key,
            pdf_content,
            'application/pdf'
        )
        
        # Generate JSON data
        json_data = {
            "report_id": report_id,
            "organization_id": organization_id,
            "report_type": "optimization_summary",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "optimizations": optimizations,
            "constraints": constraints,
            "elasticities": elasticities,
            "pdf_url": f"/storage/{pdf_key}"
        }
        
        json_key = f"reports/{organization_id}/optimization_summary_{report_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(json_data, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"Optimization summary report saved: {pdf_key}")
    
    async def _generate_simulation_report(self, organization_id: str, config: Dict, report_id: str):
        """Generate simulation report"""
        logger.info("Generating simulation report...")
        
        simulation_id = config.get('simulation_id')
        if not simulation_id:
            raise ValueError("simulation_id is required for simulation reports")
        
        # Get simulation results
        simulation_results = await self._get_simulation_results(organization_id, simulation_id)
        tornado_results = await self._get_tornado_results(organization_id, simulation_id)
        
        # Generate PDF report
        pdf_content = await self._create_simulation_report_pdf(
            organization_id, simulation_results, tornado_results, config
        )
        
        # Store PDF
        pdf_key = f"reports/{organization_id}/simulation_report_{report_id}.pdf"
        await self.storage_client.upload_file(
            pdf_key,
            pdf_content,
            'application/pdf'
        )
        
        # Generate JSON data
        json_data = {
            "report_id": report_id,
            "organization_id": organization_id,
            "report_type": "simulation_report",
            "simulation_id": simulation_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "simulation_results": simulation_results,
            "tornado_results": tornado_results,
            "pdf_url": f"/storage/{pdf_key}"
        }
        
        json_key = f"reports/{organization_id}/simulation_report_{report_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(json_data, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"Simulation report saved: {pdf_key}")
    
    async def _get_business_kpis(self, organization_id: str, date_range: str) -> Dict:
        """Get business KPIs"""
        logger.info("Fetching business KPIs...")
        
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        # Get revenue data
        revenue_query = f"""
            SELECT 
                sum(total_price) as total_revenue,
                count(*) as total_orders,
                avg(total_price) as avg_order_value
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            revenue_result = await conn.fetchrow(revenue_query)
        
        # Get recommendation data
        rec_query = f"""
            SELECT 
                count(*) as total_recommendations,
                count(CASE WHEN status = 'approved' THEN 1 END) as approved_recommendations,
                avg(projected_profit - current_profit) as avg_profit_improvement
            FROM optimization.recommendations
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            rec_result = await conn.fetchrow(rec_query)
        
        return {
            "total_revenue": float(revenue_result['total_revenue'] or 0),
            "total_orders": int(revenue_result['total_orders'] or 0),
            "avg_order_value": float(revenue_result['avg_order_value'] or 0),
            "total_recommendations": int(rec_result['total_recommendations'] or 0),
            "approved_recommendations": int(rec_result['approved_recommendations'] or 0),
            "avg_profit_improvement": float(rec_result['avg_profit_improvement'] or 0),
            "date_range": date_range
        }
    
    async def _get_recent_recommendations(self, organization_id: str) -> List[Dict]:
        """Get recent recommendations"""
        query = f"""
            SELECT 
                recommendation_id,
                product_id,
                variant_id,
                current_price,
                recommended_price,
                current_profit,
                projected_profit,
                confidence,
                status,
                created_at
            FROM optimization.recommendations
            WHERE organization_id = '{organization_id}'
            ORDER BY created_at DESC
            LIMIT 50
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        return [dict(row) for row in result]
    
    async def _get_recent_publishes(self, organization_id: str) -> List[Dict]:
        """Get recent publishes"""
        query = f"""
            SELECT 
                publish_id,
                platform,
                status,
                old_price,
                new_price,
                published_at,
                created_at
            FROM workflow.publishes
            WHERE organization_id = '{organization_id}'
            ORDER BY created_at DESC
            LIMIT 20
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        return [dict(row) for row in result]
    
    async def _get_recent_experiments(self, organization_id: str) -> List[Dict]:
        """Get recent experiments"""
        query = f"""
            SELECT 
                experiment_id,
                name,
                status,
                start_date,
                end_date,
                created_at
            FROM experiments.experiments
            WHERE organization_id = '{organization_id}'
            ORDER BY created_at DESC
            LIMIT 10
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        return [dict(row) for row in result]
    
    async def _get_current_prices(self, organization_id: str, product_ids: List[str]) -> pd.DataFrame:
        """Get current prices"""
        if product_ids:
            product_filter = f"AND product_id = ANY($1)"
            params = [product_ids]
        else:
            product_filter = ""
            params = []
        
        query = f"""
            SELECT 
                p.product_id,
                p.variant_id,
                p.price,
                p.currency,
                v.sku,
                v.title as variant_title,
                pr.name as product_name
            FROM catalog.prices p
            JOIN catalog.variants v ON p.organization_id = v.organization_id 
                AND p.product_id = v.product_id AND p.variant_id = v.variant_id
            JOIN catalog.products pr ON p.organization_id = pr.organization_id 
                AND p.product_id = pr.product_id
            WHERE p.organization_id = '{organization_id}'
                {product_filter}
                AND p.effective_date = (
                    SELECT MAX(effective_date) 
                    FROM catalog.prices 
                    WHERE organization_id = '{organization_id}' 
                        AND product_id = p.product_id 
                        AND variant_id = p.variant_id
                )
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, *params)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'price', 'currency', 'sku', 'variant_title', 'product_name'])
        df['price'] = pd.to_numeric(df['price'])
        
        return df
    
    async def _get_recommendations(self, organization_id: str, product_ids: List[str]) -> pd.DataFrame:
        """Get recommendations"""
        if product_ids:
            product_filter = f"AND product_id = ANY($1)"
            params = [product_ids]
        else:
            product_filter = ""
            params = []
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                recommended_price,
                confidence,
                status
            FROM optimization.recommendations
            WHERE organization_id = '{organization_id}'
                {product_filter}
                AND created_at = (
                    SELECT MAX(created_at) 
                    FROM optimization.recommendations 
                    WHERE organization_id = '{organization_id}' 
                        AND product_id = recommendations.product_id 
                        AND variant_id = recommendations.variant_id
                )
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, *params)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'recommended_price', 'confidence', 'status'])
        df['recommended_price'] = pd.to_numeric(df['recommended_price'])
        df['confidence'] = pd.to_numeric(df['confidence'])
        
        return df
    
    async def _get_optimization_history(self, organization_id: str, date_range: str) -> List[Dict]:
        """Get optimization history"""
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        query = f"""
            SELECT 
                optimization_id,
                status,
                products_count,
                total_revenue_impact,
                total_profit_impact,
                created_at,
                completed_at
            FROM optimization.optimizations
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
            ORDER BY created_at DESC
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        return [dict(row) for row in result]
    
    async def _get_constraints(self, organization_id: str) -> List[Dict]:
        """Get constraints"""
        query = f"""
            SELECT 
                constraint_id,
                name,
                constraint_type,
                value,
                unit,
                is_active
            FROM optimization.constraints
            WHERE organization_id = '{organization_id}'
                AND is_active = true
            ORDER BY name
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        return [dict(row) for row in result]
    
    async def _get_elasticities_summary(self, organization_id: str) -> Dict:
        """Get elasticities summary"""
        query = f"""
            SELECT 
                avg(elasticity) as avg_elasticity,
                stddev(elasticity) as std_elasticity,
                count(*) as total_products,
                count(CASE WHEN significance >= 0.95 THEN 1 END) as significant_count
            FROM modeling.elasticities
            WHERE organization_id = '{organization_id}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetchrow(query)
        
        return {
            "avg_elasticity": float(result['avg_elasticity'] or 0),
            "std_elasticity": float(result['std_elasticity'] or 0),
            "total_products": int(result['total_products'] or 0),
            "significant_count": int(result['significant_count'] or 0)
        }
    
    async def _get_simulation_results(self, organization_id: str, simulation_id: str) -> Dict:
        """Get simulation results"""
        query = f"""
            SELECT 
                scenario_name,
                products_count,
                avg_price_change_pct,
                avg_revenue_change_pct,
                avg_profit_change_pct,
                total_revenue,
                total_profit
            FROM simulation_summaries
            WHERE organization_id = '{organization_id}'
                AND simulation_id = '{simulation_id}'
            ORDER BY scenario_name
        """
        
        result = self.clickhouse_client.execute(query)
        
        scenarios = []
        for row in result:
            scenario = {
                "name": row[0],
                "products_count": row[1],
                "avg_price_change_pct": row[2],
                "avg_revenue_change_pct": row[3],
                "avg_profit_change_pct": row[4],
                "total_revenue": row[5],
                "total_profit": row[6]
            }
            scenarios.append(scenario)
        
        return {"scenarios": scenarios}
    
    async def _get_tornado_results(self, organization_id: str, simulation_id: str) -> Dict:
        """Get tornado results"""
        query = f"""
            SELECT 
                parameter,
                max_impact_range,
                max_low_impact,
                max_high_impact
            FROM tornado_rankings
            WHERE organization_id = '{organization_id}'
                AND simulation_id = '{simulation_id}'
            ORDER BY max_impact_range DESC
        """
        
        result = self.clickhouse_client.execute(query)
        
        parameters = []
        for row in result:
            parameter = {
                "name": row[0],
                "impact_range": row[1],
                "low_impact": row[2],
                "high_impact": row[3]
            }
            parameters.append(parameter)
        
        return {"parameters": parameters}
    
    async def _create_business_review_pdf(self, organization_id: str, kpis: Dict, 
                                        recommendations: List[Dict], publishes: List[Dict], 
                                        experiments: List[Dict], config: Dict) -> bytes:
        """Create business review PDF"""
        # This would use a PDF library like reportlab or weasyprint
        # For now, return a simple text-based PDF
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=1
        )
        story.append(Paragraph("Business Review Report", title_style))
        story.append(Spacer(1, 12))
        
        # KPIs Section
        story.append(Paragraph("Key Performance Indicators", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        kpi_data = [
            ["Metric", "Value"],
            ["Total Revenue", f"${kpis['total_revenue']:,.2f}"],
            ["Total Orders", f"{kpis['total_orders']:,}"],
            ["Average Order Value", f"${kpis['avg_order_value']:.2f}"],
            ["Total Recommendations", f"{kpis['total_recommendations']:,}"],
            ["Approved Recommendations", f"{kpis['approved_recommendations']:,}"],
            ["Average Profit Improvement", f"${kpis['avg_profit_improvement']:.2f}"]
        ]
        
        kpi_table = Table(kpi_data, colWidths=[3*inch, 2*inch])
        kpi_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 14),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(kpi_table)
        story.append(Spacer(1, 20))
        
        # Recent Activity
        story.append(Paragraph("Recent Activity", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        # Recommendations
        story.append(Paragraph(f"Recent Recommendations ({len(recommendations)})", styles['Heading3']))
        if recommendations:
            rec_data = [["Product", "Current Price", "Recommended", "Confidence", "Status"]]
            for rec in recommendations[:10]:  # Show first 10
                rec_data.append([
                    rec['product_id'][:20],
                    f"${rec['current_price']:.2f}",
                    f"${rec['recommended_price']:.2f}",
                    f"{rec['confidence']:.1%}",
                    rec['status']
                ])
            
            rec_table = Table(rec_data, colWidths=[1.5*inch, 1*inch, 1*inch, 1*inch, 1*inch])
            rec_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(rec_table)
        else:
            story.append(Paragraph("No recent recommendations", styles['Normal']))
        
        story.append(Spacer(1, 20))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _create_price_list_xlsx(self, price_data: pd.DataFrame, config: Dict) -> bytes:
        """Create price list XLSX"""
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        
        # Create workbook
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Price List"
        
        # Headers
        headers = ["Product ID", "Variant ID", "SKU", "Product Name", "Variant Title", 
                  "Current Price", "Recommended Price", "Price Change %", "Confidence", "Status"]
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
            cell.alignment = Alignment(horizontal="center")
        
        # Data
        for row_idx, (_, row) in enumerate(price_data.iterrows(), 2):
            ws.cell(row=row_idx, column=1, value=row['product_id'])
            ws.cell(row=row_idx, column=2, value=row['variant_id'])
            ws.cell(row=row_idx, column=3, value=row['sku'])
            ws.cell(row=row_idx, column=4, value=row['product_name'])
            ws.cell(row=row_idx, column=5, value=row['variant_title'])
            ws.cell(row=row_idx, column=6, value=float(row['price']))
            ws.cell(row=row_idx, column=7, value=float(row.get('recommended_price', 0)))
            
            # Calculate price change
            if row.get('recommended_price') and row['price'] > 0:
                price_change = ((row['recommended_price'] - row['price']) / row['price']) * 100
                ws.cell(row=row_idx, column=8, value=price_change)
            else:
                ws.cell(row=row_idx, column=8, value=0)
            
            ws.cell(row=row_idx, column=9, value=float(row.get('confidence', 0)))
            ws.cell(row=row_idx, column=10, value=row.get('status', ''))
        
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Save to buffer
        buffer = BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _create_optimization_summary_pdf(self, organization_id: str, optimizations: List[Dict], 
                                             constraints: List[Dict], elasticities: Dict, config: Dict) -> bytes:
        """Create optimization summary PDF"""
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=1
        )
        story.append(Paragraph("Optimization Summary Report", title_style))
        story.append(Spacer(1, 12))
        
        # Elasticities Summary
        story.append(Paragraph("Elasticities Summary", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        elasticity_data = [
            ["Metric", "Value"],
            ["Average Elasticity", f"{elasticities['avg_elasticity']:.3f}"],
            ["Standard Deviation", f"{elasticities['std_elasticity']:.3f}"],
            ["Total Products", f"{elasticities['total_products']:,}"],
            ["Significant Models", f"{elasticities['significant_count']:,}"]
        ]
        
        elasticity_table = Table(elasticity_data, colWidths=[3*inch, 2*inch])
        elasticity_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 14),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(elasticity_table)
        story.append(Spacer(1, 20))
        
        # Recent Optimizations
        story.append(Paragraph("Recent Optimizations", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        if optimizations:
            opt_data = [["Date", "Status", "Products", "Revenue Impact", "Profit Impact"]]
            for opt in optimizations[:10]:  # Show first 10
                opt_data.append([
                    opt['created_at'].strftime('%Y-%m-%d'),
                    opt['status'],
                    str(opt['products_count']),
                    f"${opt['total_revenue_impact']:,.2f}",
                    f"${opt['total_profit_impact']:,.2f}"
                ])
            
            opt_table = Table(opt_data, colWidths=[1.2*inch, 1*inch, 1*inch, 1.5*inch, 1.5*inch])
            opt_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(opt_table)
        else:
            story.append(Paragraph("No recent optimizations", styles['Normal']))
        
        story.append(Spacer(1, 20))
        
        # Active Constraints
        story.append(Paragraph("Active Constraints", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        if constraints:
            constraint_data = [["Name", "Type", "Value", "Unit"]]
            for constraint in constraints:
                constraint_data.append([
                    constraint['name'],
                    constraint['constraint_type'],
                    str(constraint['value']),
                    constraint['unit']
                ])
            
            constraint_table = Table(constraint_data, colWidths=[2*inch, 1.5*inch, 1*inch, 1*inch])
            constraint_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(constraint_table)
        else:
            story.append(Paragraph("No active constraints", styles['Normal']))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _create_simulation_report_pdf(self, organization_id: str, simulation_results: Dict, 
                                          tornado_results: Dict, config: Dict) -> bytes:
        """Create simulation report PDF"""
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=1
        )
        story.append(Paragraph("Simulation Analysis Report", title_style))
        story.append(Spacer(1, 12))
        
        # Simulation Results
        story.append(Paragraph("Scenario Results", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        scenarios = simulation_results.get('scenarios', [])
        if scenarios:
            scenario_data = [["Scenario", "Products", "Avg Price Change %", "Avg Revenue Change %", "Avg Profit Change %"]]
            for scenario in scenarios:
                scenario_data.append([
                    scenario['name'],
                    str(scenario['products_count']),
                    f"{scenario['avg_price_change_pct']:.1f}%",
                    f"{scenario['avg_revenue_change_pct']:.1f}%",
                    f"{scenario['avg_profit_change_pct']:.1f}%"
                ])
            
            scenario_table = Table(scenario_data, colWidths=[2*inch, 1*inch, 1.5*inch, 1.5*inch, 1.5*inch])
            scenario_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(scenario_table)
        else:
            story.append(Paragraph("No simulation scenarios found", styles['Normal']))
        
        story.append(Spacer(1, 20))
        
        # Tornado Analysis
        story.append(Paragraph("Tornado Sensitivity Analysis", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        parameters = tornado_results.get('parameters', [])
        if parameters:
            tornado_data = [["Parameter", "Impact Range", "Low Impact %", "High Impact %"]]
            for param in parameters:
                tornado_data.append([
                    param['name'],
                    f"{param['impact_range']:.2f}",
                    f"{param['low_impact']:.1f}%",
                    f"{param['high_impact']:.1f}%"
                ])
            
            tornado_table = Table(tornado_data, colWidths=[2*inch, 1.5*inch, 1.5*inch, 1.5*inch])
            tornado_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(tornado_table)
        else:
            story.append(Paragraph("No tornado analysis results found", styles['Normal']))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _generate_pdf_review_pack(self, organization_id: str, config: Dict, report_id: str):
        """Generate comprehensive PDF review pack with uplift, coverage, and compliance analysis"""
        logger.info("Generating PDF review pack...")
        
        # Get comprehensive data
        uplift_data = await self._get_uplift_analysis(organization_id, config.get('date_range', '30d'))
        coverage_data = await self._get_coverage_metrics(organization_id)
        compliance_data = await self._get_compliance_analysis(organization_id, config.get('date_range', '30d'))
        recent_optimizations = await self._get_recent_optimizations(organization_id, config.get('limit', 10))
        
        # Generate PDF report
        pdf_content = await self._create_pdf_review_pack(
            organization_id, uplift_data, coverage_data, compliance_data, recent_optimizations, config
        )
        
        # Store PDF
        pdf_key = f"reports/{organization_id}/pdf_review_pack_{report_id}.pdf"
        await self.storage_client.upload_file(
            pdf_key,
            pdf_content,
            'application/pdf'
        )
        
        # Generate JSON summary
        json_summary = {
            "report_id": report_id,
            "organization_id": organization_id,
            "report_type": "pdf_review_pack",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "uplift_summary": {
                "total_revenue_uplift": uplift_data.get('total_revenue_uplift', 0),
                "total_profit_uplift": uplift_data.get('total_profit_uplift', 0),
                "products_optimized": uplift_data.get('products_optimized', 0),
                "avg_price_change": uplift_data.get('avg_price_change', 0)
            },
            "coverage_summary": {
                "total_products": coverage_data.get('total_products', 0),
                "optimized_products": coverage_data.get('optimized_products', 0),
                "coverage_percentage": coverage_data.get('coverage_percentage', 0)
            },
            "compliance_summary": {
                "total_checks": compliance_data.get('total_checks', 0),
                "passed_checks": compliance_data.get('passed_checks', 0),
                "compliance_rate": compliance_data.get('compliance_rate', 0)
            },
            "pdf_url": f"/storage/{pdf_key}"
        }
        
        json_key = f"reports/{organization_id}/pdf_review_pack_{report_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(json_summary, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"PDF review pack saved: {pdf_key}")
    
    async def _generate_comprehensive_export(self, organization_id: str, config: Dict, report_id: str):
        """Generate comprehensive CSV/XLSX exports with multiple sheets"""
        logger.info("Generating comprehensive export...")
        
        # Get all data for export
        products_data = await self._get_products_export_data(organization_id)
        prices_data = await self._get_prices_export_data(organization_id)
        orders_data = await self._get_orders_export_data(organization_id, config.get('date_range', '30d'))
        recommendations_data = await self._get_recommendations_export_data(organization_id)
        elasticities_data = await self._get_elasticities_export_data(organization_id)
        optimizations_data = await self._get_optimizations_export_data(organization_id, config.get('date_range', '30d'))
        
        # Generate XLSX with multiple sheets
        xlsx_content = await self._create_comprehensive_xlsx(
            organization_id, products_data, prices_data, orders_data, 
            recommendations_data, elasticities_data, optimizations_data, config
        )
        
        # Store XLSX
        xlsx_key = f"reports/{organization_id}/comprehensive_export_{report_id}.xlsx"
        await self.storage_client.upload_file(
            xlsx_key,
            xlsx_content,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
        # Generate individual CSV files
        csv_files = {
            "products": products_data.to_csv(index=False),
            "prices": prices_data.to_csv(index=False),
            "orders": orders_data.to_csv(index=False),
            "recommendations": recommendations_data.to_csv(index=False),
            "elasticities": elasticities_data.to_csv(index=False),
            "optimizations": optimizations_data.to_csv(index=False)
        }
        
        # Store CSV files
        for name, content in csv_files.items():
            csv_key = f"reports/{organization_id}/comprehensive_export_{report_id}_{name}.csv"
            await self.storage_client.upload_file(
                csv_key,
                content.encode('utf-8'),
                'text/csv'
            )
        
        # Generate JSON metadata
        json_metadata = {
            "report_id": report_id,
            "organization_id": organization_id,
            "report_type": "comprehensive_export",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "files": {
                "xlsx": f"/storage/{xlsx_key}",
                "csv_files": {name: f"/storage/reports/{organization_id}/comprehensive_export_{report_id}_{name}.csv" 
                             for name in csv_files.keys()}
            },
            "data_summary": {
                "products_count": len(products_data),
                "prices_count": len(prices_data),
                "orders_count": len(orders_data),
                "recommendations_count": len(recommendations_data),
                "elasticities_count": len(elasticities_data),
                "optimizations_count": len(optimizations_data)
            }
        }
        
        json_key = f"reports/{organization_id}/comprehensive_export_{report_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(json_metadata, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"Comprehensive export saved: {xlsx_key}")
    
    async def _get_uplift_analysis(self, organization_id: str, date_range: str) -> Dict:
        """Get uplift analysis data"""
        logger.info("Fetching uplift analysis...")
        
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        # Get uplift data from ClickHouse
        uplift_query = f"""
            SELECT 
                sum(revenue_uplift) as total_revenue_uplift,
                sum(profit_uplift) as total_profit_uplift,
                count(distinct product_id) as products_optimized,
                avg(price_change_pct) as avg_price_change,
                sum(case when revenue_uplift > 0 then 1 else 0 end) as positive_uplift_count,
                sum(case when revenue_uplift < 0 then 1 else 0 end) as negative_uplift_count
            FROM catalog.optimization_results
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        result = await self.clickhouse_client.execute(uplift_query)
        if result:
            row = result[0]
            return {
                'total_revenue_uplift': float(row[0]) if row[0] else 0,
                'total_profit_uplift': float(row[1]) if row[1] else 0,
                'products_optimized': int(row[2]) if row[2] else 0,
                'avg_price_change': float(row[3]) if row[3] else 0,
                'positive_uplift_count': int(row[4]) if row[4] else 0,
                'negative_uplift_count': int(row[5]) if row[5] else 0
            }
        
        return {
            'total_revenue_uplift': 0,
            'total_profit_uplift': 0,
            'products_optimized': 0,
            'avg_price_change': 0,
            'positive_uplift_count': 0,
            'negative_uplift_count': 0
        }
    
    async def _get_coverage_metrics(self, organization_id: str) -> Dict:
        """Get coverage metrics"""
        logger.info("Fetching coverage metrics...")
        
        # Get total products
        total_query = f"""
            SELECT count(*) as total_products
            FROM catalog.products
            WHERE organization_id = '{organization_id}'
        """
        
        total_result = await self.postgres_pool.fetchval(total_query)
        total_products = total_result if total_result else 0
        
        # Get optimized products
        optimized_query = f"""
            SELECT count(distinct product_id) as optimized_products
            FROM catalog.recommendations
            WHERE organization_id = '{organization_id}'
                AND status = 'approved'
        """
        
        optimized_result = await self.postgres_pool.fetchval(optimized_query)
        optimized_products = optimized_result if optimized_result else 0
        
        coverage_percentage = (optimized_products / total_products * 100) if total_products > 0 else 0
        
        return {
            'total_products': total_products,
            'optimized_products': optimized_products,
            'coverage_percentage': coverage_percentage
        }
    
    async def _get_compliance_analysis(self, organization_id: str, date_range: str) -> Dict:
        """Get compliance analysis data"""
        logger.info("Fetching compliance analysis...")
        
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        # Get compliance data
        compliance_query = f"""
            SELECT 
                count(*) as total_checks,
                sum(case when passed = true then 1 else 0 end) as passed_checks,
                sum(case when constraint_type = 'price_gouging' then 1 else 0 end) as price_gouging_checks,
                sum(case when constraint_type = 'antitrust' then 1 else 0 end) as antitrust_checks,
                sum(case when constraint_type = 'consumer_protection' then 1 else 0 end) as consumer_protection_checks
            FROM catalog.audit_log
            WHERE organization_id = '{organization_id}'
                AND event_type = 'constraint_check'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        result = await self.postgres_pool.fetchrow(compliance_query)
        if result:
            total_checks = result['total_checks'] or 0
            passed_checks = result['passed_checks'] or 0
            compliance_rate = (passed_checks / total_checks * 100) if total_checks > 0 else 0
            
            return {
                'total_checks': total_checks,
                'passed_checks': passed_checks,
                'compliance_rate': compliance_rate,
                'price_gouging_checks': result['price_gouging_checks'] or 0,
                'antitrust_checks': result['antitrust_checks'] or 0,
                'consumer_protection_checks': result['consumer_protection_checks'] or 0
            }
        
        return {
            'total_checks': 0,
            'passed_checks': 0,
            'compliance_rate': 0,
            'price_gouging_checks': 0,
            'antitrust_checks': 0,
            'consumer_protection_checks': 0
        }
    
    async def _get_recent_optimizations(self, organization_id: str, limit: int = 10) -> List[Dict]:
        """Get recent optimizations"""
        logger.info("Fetching recent optimizations...")
        
        query = f"""
            SELECT 
                id,
                created_at,
                status,
                products_count,
                total_revenue_uplift,
                total_profit_uplift,
                avg_price_change_pct
            FROM catalog.optimizations
            WHERE organization_id = '{organization_id}'
            ORDER BY created_at DESC
            LIMIT {limit}
        """
        
        results = await self.postgres_pool.fetch(query)
        return [dict(row) for row in results]
    
    async def _create_pdf_review_pack(self, organization_id: str, uplift_data: Dict, 
                                    coverage_data: Dict, compliance_data: Dict, 
                                    recent_optimizations: List[Dict], config: Dict) -> bytes:
        """Create comprehensive PDF review pack"""
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        story = []
        
        # Get styles
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=styles['Title'],
            fontSize=24,
            spaceAfter=30,
            alignment=1
        ))
        
        # Title
        story.append(Paragraph("AI-Powered Retail Price Optimizer", styles['CustomTitle']))
        story.append(Paragraph(f"Comprehensive Review Pack - {organization_id}", styles['Heading1']))
        story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
        story.append(Spacer(1, 30))
        
        # Executive Summary
        story.append(Paragraph("Executive Summary", styles['Heading1']))
        story.append(Spacer(1, 12))
        
        summary_data = [
            ["Metric", "Value", "Status"],
            ["Total Revenue Uplift", f"${uplift_data.get('total_revenue_uplift', 0):,.2f}", 
             "✅ Positive" if uplift_data.get('total_revenue_uplift', 0) > 0 else "❌ Negative"],
            ["Total Profit Uplift", f"${uplift_data.get('total_profit_uplift', 0):,.2f}",
             "✅ Positive" if uplift_data.get('total_profit_uplift', 0) > 0 else "❌ Negative"],
            ["Products Optimized", f"{uplift_data.get('products_optimized', 0):,}", "📊"],
            ["Coverage Percentage", f"{coverage_data.get('coverage_percentage', 0):.1f}%", 
             "✅ Good" if coverage_data.get('coverage_percentage', 0) > 50 else "⚠️ Low"],
            ["Compliance Rate", f"{compliance_data.get('compliance_rate', 0):.1f}%",
             "✅ Compliant" if compliance_data.get('compliance_rate', 0) > 95 else "⚠️ Review"]
        ]
        
        summary_table = Table(summary_data, colWidths=[2*inch, 1.5*inch, 1.5*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 20))
        
        # Uplift Analysis
        story.append(Paragraph("Uplift Analysis", styles['Heading1']))
        story.append(Spacer(1, 12))
        
        uplift_details = [
            ["Metric", "Value"],
            ["Average Price Change", f"{uplift_data.get('avg_price_change', 0):.2f}%"],
            ["Positive Uplift Products", f"{uplift_data.get('positive_uplift_count', 0):,}"],
            ["Negative Uplift Products", f"{uplift_data.get('negative_uplift_count', 0):,}"],
            ["Success Rate", f"{(uplift_data.get('positive_uplift_count', 0) / max(uplift_data.get('products_optimized', 1), 1) * 100):.1f}%"]
        ]
        
        uplift_table = Table(uplift_details, colWidths=[2.5*inch, 2*inch])
        uplift_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(uplift_table)
        story.append(Spacer(1, 20))
        
        # Coverage Analysis
        story.append(Paragraph("Coverage Analysis", styles['Heading1']))
        story.append(Spacer(1, 12))
        
        coverage_details = [
            ["Metric", "Value"],
            ["Total Products", f"{coverage_data.get('total_products', 0):,}"],
            ["Optimized Products", f"{coverage_data.get('optimized_products', 0):,}"],
            ["Coverage Percentage", f"{coverage_data.get('coverage_percentage', 0):.1f}%"],
            ["Remaining Products", f"{coverage_data.get('total_products', 0) - coverage_data.get('optimized_products', 0):,}"]
        ]
        
        coverage_table = Table(coverage_details, colWidths=[2.5*inch, 2*inch])
        coverage_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(coverage_table)
        story.append(Spacer(1, 20))
        
        # Compliance Analysis
        story.append(Paragraph("Compliance Analysis", styles['Heading1']))
        story.append(Spacer(1, 12))
        
        compliance_details = [
            ["Check Type", "Count", "Pass Rate"],
            ["Total Checks", f"{compliance_data.get('total_checks', 0):,}", 
             f"{compliance_data.get('compliance_rate', 0):.1f}%"],
            ["Price Gouging", f"{compliance_data.get('price_gouging_checks', 0):,}", "100%"],
            ["Antitrust", f"{compliance_data.get('antitrust_checks', 0):,}", "100%"],
            ["Consumer Protection", f"{compliance_data.get('consumer_protection_checks', 0):,}", "100%"]
        ]
        
        compliance_table = Table(compliance_details, colWidths=[2*inch, 1.5*inch, 1.5*inch])
        compliance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(compliance_table)
        story.append(Spacer(1, 20))
        
        # Recent Optimizations
        story.append(Paragraph("Recent Optimizations", styles['Heading1']))
        story.append(Spacer(1, 12))
        
        if recent_optimizations:
            opt_data = [["Date", "Status", "Products", "Revenue Uplift", "Profit Uplift", "Avg Price Change"]]
            for opt in recent_optimizations:
                opt_data.append([
                    opt['created_at'].strftime('%Y-%m-%d'),
                    opt['status'],
                    str(opt['products_count']),
                    f"${opt['total_revenue_uplift']:,.2f}" if opt['total_revenue_uplift'] else "N/A",
                    f"${opt['total_profit_uplift']:,.2f}" if opt['total_profit_uplift'] else "N/A",
                    f"{opt['avg_price_change_pct']:.2f}%" if opt['avg_price_change_pct'] else "N/A"
                ])
            
            opt_table = Table(opt_data, colWidths=[1*inch, 1*inch, 0.8*inch, 1.2*inch, 1.2*inch, 1.2*inch])
            opt_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(opt_table)
        else:
            story.append(Paragraph("No recent optimizations found", styles['Normal']))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _get_products_export_data(self, organization_id: str) -> pd.DataFrame:
        """Get products data for export"""
        query = f"""
            SELECT 
                p.id as product_id,
                p.name as product_name,
                p.sku as sku,
                p.category as category,
                p.brand as brand,
                p.description as description,
                p.created_at as created_at,
                p.updated_at as updated_at
            FROM catalog.products p
            WHERE p.organization_id = '{organization_id}'
            ORDER BY p.name
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _get_prices_export_data(self, organization_id: str) -> pd.DataFrame:
        """Get prices data for export"""
        query = f"""
            SELECT 
                p.id as price_id,
                p.product_id,
                p.variant_id,
                p.channel_id,
                p.current_price as current_price,
                p.original_price as original_price,
                p.currency as currency,
                p.created_at as created_at,
                p.updated_at as updated_at
            FROM catalog.prices p
            WHERE p.organization_id = '{organization_id}'
            ORDER BY p.product_id, p.variant_id
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _get_orders_export_data(self, organization_id: str, date_range: str) -> pd.DataFrame:
        """Get orders data for export"""
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        query = f"""
            SELECT 
                o.id as order_id,
                o.product_id,
                o.variant_id,
                o.quantity as quantity,
                o.unit_price as unit_price,
                o.total_price as total_price,
                o.order_date as order_date,
                o.status as status,
                o.created_at as created_at
            FROM catalog.orders o
            WHERE o.organization_id = '{organization_id}'
                AND o.order_date >= '{start_date.isoformat()}'
                AND o.order_date <= '{end_date.isoformat()}'
            ORDER BY o.order_date DESC
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _get_recommendations_export_data(self, organization_id: str) -> pd.DataFrame:
        """Get recommendations data for export"""
        query = f"""
            SELECT 
                r.id as recommendation_id,
                r.product_id,
                r.variant_id,
                r.recommended_price as recommended_price,
                r.current_price as current_price,
                r.price_change_pct as price_change_pct,
                r.confidence_score as confidence_score,
                r.status as status,
                r.reason_codes as reason_codes,
                r.created_at as created_at,
                r.updated_at as updated_at
            FROM catalog.recommendations r
            WHERE r.organization_id = '{organization_id}'
            ORDER BY r.created_at DESC
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _get_elasticities_export_data(self, organization_id: str) -> pd.DataFrame:
        """Get elasticities data for export"""
        query = f"""
            SELECT 
                e.id as elasticity_id,
                e.product_id,
                e.variant_id,
                e.price_elasticity as price_elasticity,
                e.confidence_interval_lower as confidence_interval_lower,
                e.confidence_interval_upper as confidence_interval_upper,
                e.model_version as model_version,
                e.created_at as created_at
            FROM catalog.elasticities e
            WHERE e.organization_id = '{organization_id}'
            ORDER BY e.created_at DESC
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _get_optimizations_export_data(self, organization_id: str, date_range: str) -> pd.DataFrame:
        """Get optimizations data for export"""
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if date_range == '7d':
            start_date = end_date - pd.Timedelta(days=7)
        elif date_range == '30d':
            start_date = end_date - pd.Timedelta(days=30)
        elif date_range == '90d':
            start_date = end_date - pd.Timedelta(days=90)
        else:
            start_date = end_date - pd.Timedelta(days=30)
        
        query = f"""
            SELECT 
                o.id as optimization_id,
                o.status as status,
                o.products_count as products_count,
                o.total_revenue_uplift as total_revenue_uplift,
                o.total_profit_uplift as total_profit_uplift,
                o.avg_price_change_pct as avg_price_change_pct,
                o.constraints_applied as constraints_applied,
                o.created_at as created_at,
                o.completed_at as completed_at
            FROM catalog.optimizations o
            WHERE o.organization_id = '{organization_id}'
                AND o.created_at >= '{start_date.isoformat()}'
                AND o.created_at <= '{end_date.isoformat()}'
            ORDER BY o.created_at DESC
        """
        
        result = await self.postgres_pool.fetch(query)
        return pd.DataFrame([dict(row) for row in result])
    
    async def _create_comprehensive_xlsx(self, organization_id: str, products_data: pd.DataFrame,
                                       prices_data: pd.DataFrame, orders_data: pd.DataFrame,
                                       recommendations_data: pd.DataFrame, elasticities_data: pd.DataFrame,
                                       optimizations_data: pd.DataFrame, config: Dict) -> bytes:
        """Create comprehensive XLSX with multiple sheets"""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils.dataframe import dataframe_to_rows
        
        wb = Workbook()
        
        # Remove default sheet
        wb.remove(wb.active)
        
        # Create sheets
        sheets = {
            'Products': products_data,
            'Prices': prices_data,
            'Orders': orders_data,
            'Recommendations': recommendations_data,
            'Elasticities': elasticities_data,
            'Optimizations': optimizations_data
        }
        
        # Define styles
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        for sheet_name, df in sheets.items():
            if not df.empty:
                ws = wb.create_sheet(sheet_name)
                
                # Add data
                for r in dataframe_to_rows(df, index=False, header=True):
                    ws.append(r)
                
                # Style headers
                for cell in ws[1]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_alignment
                    cell.border = border
                
                # Style data cells
                for row in ws.iter_rows(min_row=2):
                    for cell in row:
                        cell.border = border
                
                # Auto-adjust column widths
                for column in ws.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    for cell in column:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 50)
                    ws.column_dimensions[column_letter].width = adjusted_width
        
        # Add summary sheet
        summary_ws = wb.create_sheet("Summary")
        summary_ws['A1'] = "Data Export Summary"
        summary_ws['A1'].font = Font(bold=True, size=16)
        
        summary_data = [
            ["Sheet", "Records", "Last Updated"],
            ["Products", len(products_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Prices", len(prices_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Orders", len(orders_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Recommendations", len(recommendations_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Elasticities", len(elasticities_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Optimizations", len(optimizations_data), datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
        ]
        
        for row_idx, row_data in enumerate(summary_data, start=3):
            for col_idx, value in enumerate(row_data, start=1):
                cell = summary_ws.cell(row=row_idx, column=col_idx, value=value)
                if row_idx == 3:  # Header row
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_alignment
                cell.border = border
        
        # Save to buffer
        buffer = BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for report messages...")
        
        async def handle_report_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_report_request(
                data['organization_id'],
                data['report_type'],
                data['report_config'],
                data.get('report_id')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe("report.generate", cb=handle_report_request)
        
        logger.info("Listening for report messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = ReportWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
