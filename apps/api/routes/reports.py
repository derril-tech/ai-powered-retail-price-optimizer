"""
Report API Routes - PDF/XLSX/JSON exports and business review templates
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timezone
import json
import logging

from shared.models import (
    ReportRequest, ReportResponse, ReportType, ReportStatus
)
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event
from shared.auth import get_current_user, User
from shared.validation import validate_organization_access
from shared.storage import get_storage_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])

@router.post("/generate", response_model=ReportResponse)
async def generate_report(
    request: ReportRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user)
):
    """Generate a report"""
    
    # Validate organization access
    await validate_organization_access(current_user, request.organization_id)
    
    # Generate report ID
    report_id = str(uuid.uuid4())
    
    # Validate report type
    if request.report_type not in ["business_review", "price_list", "optimization_summary", "simulation_report", "pdf_review_pack", "comprehensive_export"]:
        raise HTTPException(status_code=400, detail="Invalid report type")
    
    # Validate simulation_id for simulation reports
    if request.report_type == "simulation_report" and not request.report_config.get("simulation_id"):
        raise HTTPException(status_code=400, detail="simulation_id is required for simulation reports")
    
    # Start background report generation
    background_tasks.add_task(
        run_report_worker,
        request.organization_id,
        request.report_type,
        request.report_config,
        report_id
    )
    
    return ReportResponse(
        report_id=report_id,
        organization_id=request.organization_id,
        report_type=request.report_type,
        status="processing",
        created_at=datetime.now(timezone.utc),
        estimated_completion=None
    )

@router.get("/{report_id}/status")
async def get_report_status(
    report_id: str,
    organization_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get report generation status"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Get report status from storage
    storage_client = get_storage_client()
    
    # Check if report files exist
    pdf_key = f"reports/{organization_id}/business_review_{report_id}.pdf"
    xlsx_key = f"reports/{organization_id}/price_list_{report_id}.xlsx"
    json_key = f"reports/{organization_id}/business_review_{report_id}.json"
    
    # Try to find the report file
    report_files = []
    if await storage_client.file_exists(pdf_key):
        report_files.append({
            "type": "pdf",
            "url": f"/storage/{pdf_key}",
            "filename": f"business_review_{report_id}.pdf"
        })
    elif await storage_client.file_exists(xlsx_key):
        report_files.append({
            "type": "xlsx",
            "url": f"/storage/{xlsx_key}",
            "filename": f"price_list_{report_id}.xlsx"
        })
        # Also check for CSV
        csv_key = f"reports/{organization_id}/price_list_{report_id}.csv"
        if await storage_client.file_exists(csv_key):
            report_files.append({
                "type": "csv",
                "url": f"/storage/{csv_key}",
                "filename": f"price_list_{report_id}.csv"
            })
    
    # Check for JSON metadata
    json_metadata = None
    if await storage_client.file_exists(json_key):
        json_content = await storage_client.download_file(json_key)
        json_metadata = json.loads(json_content.decode())
    
    status = "completed" if report_files else "processing"
    
    return {
        "report_id": report_id,
        "organization_id": organization_id,
        "status": status,
        "files": report_files,
        "metadata": json_metadata,
        "last_updated": datetime.now(timezone.utc)
    }

@router.get("/organization/{organization_id}/history")
async def get_report_history(
    organization_id: str,
    limit: int = 10,
    offset: int = 0,
    current_user: User = Depends(get_current_user)
):
    """Get report history for organization"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Get report history from storage
    storage_client = get_storage_client()
    
    # List files in reports directory
    reports_prefix = f"reports/{organization_id}/"
    files = await storage_client.list_files(reports_prefix)
    
    # Parse report metadata from JSON files
    reports = []
    for file_key in files:
        if file_key.endswith('.json'):
            try:
                content = await storage_client.download_file(file_key)
                metadata = json.loads(content.decode())
                
                # Extract report ID from filename
                filename = file_key.split('/')[-1]
                report_id = filename.replace('.json', '').split('_')[-1]
                
                report_info = {
                    "report_id": report_id,
                    "report_type": metadata.get("report_type"),
                    "generated_at": metadata.get("generated_at"),
                    "files": []
                }
                
                # Find associated files
                base_key = file_key.replace('.json', '')
                if await storage_client.file_exists(f"{base_key}.pdf"):
                    report_info["files"].append({
                        "type": "pdf",
                        "url": f"/storage/{base_key}.pdf"
                    })
                if await storage_client.file_exists(f"{base_key}.xlsx"):
                    report_info["files"].append({
                        "type": "xlsx",
                        "url": f"/storage/{base_key}.xlsx"
                    })
                if await storage_client.file_exists(f"{base_key}.csv"):
                    report_info["files"].append({
                        "type": "csv",
                        "url": f"/storage/{base_key}.csv"
                    })
                
                reports.append(report_info)
                
            except Exception as e:
                logger.warning(f"Failed to parse report metadata from {file_key}: {e}")
                continue
    
    # Sort by generation date
    reports.sort(key=lambda x: x.get("generated_at", ""), reverse=True)
    
    # Apply pagination
    paginated_reports = reports[offset:offset + limit]
    
    return {
        "organization_id": organization_id,
        "reports": paginated_reports,
        "total_count": len(reports),
        "limit": limit,
        "offset": offset
    }

@router.get("/templates")
async def get_report_templates(
    current_user: User = Depends(get_current_user)
):
    """Get available report templates"""
    
    templates = [
        {
            "type": "business_review",
            "name": "Business Review Report",
            "description": "Comprehensive business overview with KPIs, recent activity, and performance metrics",
            "formats": ["pdf", "json"],
            "config_options": {
                "date_range": {
                    "type": "select",
                    "options": ["7d", "30d", "90d"],
                    "default": "30d",
                    "description": "Time period for the report"
                }
            }
        },
        {
            "type": "price_list",
            "name": "Price List Export",
            "description": "Current prices and recommendations in spreadsheet format",
            "formats": ["xlsx", "csv"],
            "config_options": {
                "product_ids": {
                    "type": "array",
                    "description": "Specific product IDs to include (optional, includes all if empty)"
                }
            }
        },
        {
            "type": "optimization_summary",
            "name": "Optimization Summary Report",
            "description": "Detailed optimization history, constraints, and elasticity analysis",
            "formats": ["pdf", "json"],
            "config_options": {
                "date_range": {
                    "type": "select",
                    "options": ["7d", "30d", "90d"],
                    "default": "30d",
                    "description": "Time period for optimization history"
                }
            }
        },
        {
            "type": "simulation_report",
            "name": "Simulation Analysis Report",
            "description": "What-if analysis results and tornado sensitivity charts",
            "formats": ["pdf", "json"],
            "config_options": {
                "simulation_id": {
                    "type": "string",
                    "required": True,
                    "description": "ID of the simulation to report on"
                }
            }
        }
    ]
    
    return {
        "templates": templates
    }

@router.delete("/{report_id}")
async def delete_report(
    report_id: str,
    organization_id: str,
    current_user: User = Depends(get_current_user)
):
    """Delete a report and its files"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Delete report files from storage
    storage_client = get_storage_client()
    
    # List of possible file extensions
    extensions = ['.pdf', '.xlsx', '.csv', '.json']
    base_prefix = f"reports/{organization_id}/"
    
    deleted_files = []
    for ext in extensions:
        file_key = f"{base_prefix}*_{report_id}{ext}"
        files = await storage_client.list_files(file_key)
        
        for file_key in files:
            try:
                await storage_client.delete_file(file_key)
                deleted_files.append(file_key)
            except Exception as e:
                logger.warning(f"Failed to delete file {file_key}: {e}")
    
    return {
        "report_id": report_id,
        "organization_id": organization_id,
        "deleted_files": deleted_files,
        "deleted_at": datetime.now(timezone.utc)
    }

async def run_report_worker(
    organization_id: str,
    report_type: str,
    report_config: Dict,
    report_id: str
):
    """Run report worker in background"""
    
    nats_client = await get_nats_client()
    
    # Publish report request
    await publish_event(
        nats_client,
        "report.generate",
        {
            "organization_id": organization_id,
            "report_type": report_type,
            "report_config": report_config,
            "report_id": report_id
        }
    )
