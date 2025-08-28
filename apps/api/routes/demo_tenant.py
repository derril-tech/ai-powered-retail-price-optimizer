"""
FastAPI routes for demo tenant management
"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import logging

from packages.shared.demo_tenant import (
    get_demo_tenant_service, DemoTenantService, DemoTenant, SandboxConnector,
    Runbook, OnCallConfig, TenantStatus, SandboxType, RunbookType, OnCallLevel
)
from packages.shared.telemetry import get_telemetry_service

logger = logging.getLogger(__name__)
router = APIRouter()

# Pydantic models for API requests/responses
class CreateTenantRequest(BaseModel):
    organization_name: str = Field(..., description="Organization name")
    sandbox_config: Optional[Dict[str, Any]] = Field(None, description="Custom sandbox configuration")
    runbooks_config: Optional[Dict[str, Any]] = Field(None, description="Custom runbooks configuration")
    on_call_config: Optional[Dict[str, Any]] = Field(None, description="Custom on-call configuration")

class TenantResponse(BaseModel):
    tenant_id: str
    organization_name: str
    status: str
    created_at: datetime
    sandbox_connectors: List[Dict[str, Any]]
    runbooks: List[Dict[str, Any]]
    on_call_config: Dict[str, Any]
    usage_limits: Dict[str, Any]
    metadata: Dict[str, Any]

class ConnectorResponse(BaseModel):
    connector_id: str
    tenant_id: str
    connector_type: str
    config: Dict[str, Any]
    status: str
    last_sync: Optional[datetime]
    sync_interval: int
    metadata: Dict[str, Any]

class RunbookResponse(BaseModel):
    runbook_id: str
    tenant_id: str
    title: str
    description: str
    runbook_type: str
    steps: List[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    author: str
    tags: List[str]

class OnCallConfigResponse(BaseModel):
    tenant_id: str
    primary_contact: Dict[str, Any]
    escalation_policy: List[Dict[str, Any]]
    notification_channels: List[Dict[str, Any]]
    business_hours: Dict[str, Any]
    auto_escalation: bool
    response_time_sla: Dict[str, int]

class CreateIncidentRequest(BaseModel):
    level: str = Field(..., description="Incident level (p1, p2, p3, p4)")
    title: str = Field(..., description="Incident title")
    description: str = Field(..., description="Incident description")

class ExecuteRunbookRequest(BaseModel):
    parameters: Optional[Dict[str, Any]] = Field(None, description="Runbook parameters")

class TenantHealthResponse(BaseModel):
    tenant_id: str
    status: str
    overall_health: str
    connectors: List[Dict[str, Any]]
    recent_incidents: int
    open_incidents: int
    last_updated: str

@router.post("/demo-tenants", response_model=TenantResponse)
async def create_demo_tenant(
    request: CreateTenantRequest,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Create a new demo tenant."""
    try:
        # Increment telemetry
        telemetry_service.increment_counter("demo_tenant_created_total")
        
        tenant = await demo_service.create_demo_tenant(
            organization_name=request.organization_name,
            sandbox_config=request.sandbox_config,
            runbooks_config=request.runbooks_config,
            on_call_config=request.on_call_config
        )
        
        logger.info(f"Created demo tenant {tenant.tenant_id} for {request.organization_name}")
        
        return TenantResponse(
            tenant_id=tenant.tenant_id,
            organization_name=tenant.organization_name,
            status=tenant.status.value,
            created_at=tenant.created_at,
            sandbox_connectors=tenant.sandbox_connectors,
            runbooks=tenant.runbooks,
            on_call_config=tenant.on_call_config,
            usage_limits=tenant.usage_limits,
            metadata=tenant.metadata
        )
        
    except Exception as e:
        logger.error(f"Error creating demo tenant: {e}")
        telemetry_service.increment_counter("demo_tenant_creation_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to create demo tenant: {str(e)}")

@router.get("/demo-tenants", response_model=List[TenantResponse])
async def list_demo_tenants(
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """List all demo tenants."""
    try:
        telemetry_service.increment_counter("demo_tenant_list_total")
        
        tenants = await demo_service.list_tenants()
        
        return [
            TenantResponse(
                tenant_id=tenant.tenant_id,
                organization_name=tenant.organization_name,
                status=tenant.status.value,
                created_at=tenant.created_at,
                sandbox_connectors=tenant.sandbox_connectors,
                runbooks=tenant.runbooks,
                on_call_config=tenant.on_call_config,
                usage_limits=tenant.usage_limits,
                metadata=tenant.metadata
            )
            for tenant in tenants
        ]
        
    except Exception as e:
        logger.error(f"Error listing demo tenants: {e}")
        telemetry_service.increment_counter("demo_tenant_list_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to list demo tenants: {str(e)}")

@router.get("/demo-tenants/{tenant_id}", response_model=TenantResponse)
async def get_demo_tenant(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get a specific demo tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_get_total")
        
        tenant = await demo_service.get_tenant(tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="Demo tenant not found")
        
        return TenantResponse(
            tenant_id=tenant.tenant_id,
            organization_name=tenant.organization_name,
            status=tenant.status.value,
            created_at=tenant.created_at,
            sandbox_connectors=tenant.sandbox_connectors,
            runbooks=tenant.runbooks,
            on_call_config=tenant.on_call_config,
            usage_limits=tenant.usage_limits,
            metadata=tenant.metadata
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting demo tenant {tenant_id}: {e}")
        telemetry_service.increment_counter("demo_tenant_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get demo tenant: {str(e)}")

@router.put("/demo-tenants/{tenant_id}/status")
async def update_tenant_status(
    tenant_id: str,
    status: str = Query(..., description="New tenant status"),
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Update demo tenant status."""
    try:
        telemetry_service.increment_counter("demo_tenant_status_update_total")
        
        # Validate status
        try:
            tenant_status = TenantStatus(status)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
        
        success = await demo_service.update_tenant_status(tenant_id, tenant_status)
        if not success:
            raise HTTPException(status_code=404, detail="Demo tenant not found")
        
        logger.info(f"Updated tenant {tenant_id} status to {status}")
        
        return {"message": f"Tenant status updated to {status}"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating tenant status: {e}")
        telemetry_service.increment_counter("demo_tenant_status_update_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to update tenant status: {str(e)}")

@router.get("/demo-tenants/{tenant_id}/connectors", response_model=List[ConnectorResponse])
async def get_tenant_connectors(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get sandbox connectors for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_connectors_get_total")
        
        connectors = await demo_service.get_connectors(tenant_id)
        
        return [
            ConnectorResponse(
                connector_id=connector.connector_id,
                tenant_id=connector.tenant_id,
                connector_type=connector.connector_type.value,
                config=connector.config,
                status=connector.status,
                last_sync=connector.last_sync,
                sync_interval=connector.sync_interval,
                metadata=connector.metadata
            )
            for connector in connectors
        ]
        
    except Exception as e:
        logger.error(f"Error getting tenant connectors: {e}")
        telemetry_service.increment_counter("demo_tenant_connectors_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant connectors: {str(e)}")

@router.get("/demo-tenants/{tenant_id}/runbooks", response_model=List[RunbookResponse])
async def get_tenant_runbooks(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get runbooks for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_runbooks_get_total")
        
        runbooks = await demo_service.get_runbooks(tenant_id)
        
        return [
            RunbookResponse(
                runbook_id=runbook.runbook_id,
                tenant_id=runbook.tenant_id,
                title=runbook.title,
                description=runbook.description,
                runbook_type=runbook.runbook_type.value,
                steps=runbook.steps,
                created_at=runbook.created_at,
                updated_at=runbook.updated_at,
                author=runbook.author,
                tags=runbook.tags
            )
            for runbook in runbooks
        ]
        
    except Exception as e:
        logger.error(f"Error getting tenant runbooks: {e}")
        telemetry_service.increment_counter("demo_tenant_runbooks_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant runbooks: {str(e)}")

@router.get("/demo-tenants/{tenant_id}/on-call-config", response_model=OnCallConfigResponse)
async def get_tenant_on_call_config(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get on-call configuration for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_oncall_get_total")
        
        on_call_config = await demo_service.get_on_call_config(tenant_id)
        if not on_call_config:
            raise HTTPException(status_code=404, detail="On-call configuration not found")
        
        return OnCallConfigResponse(
            tenant_id=on_call_config.tenant_id,
            primary_contact=on_call_config.primary_contact,
            escalation_policy=on_call_config.escalation_policy,
            notification_channels=on_call_config.notification_channels,
            business_hours=on_call_config.business_hours,
            auto_escalation=on_call_config.auto_escalation,
            response_time_sla=on_call_config.response_time_sla
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting tenant on-call config: {e}")
        telemetry_service.increment_counter("demo_tenant_oncall_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get on-call configuration: {str(e)}")

@router.post("/demo-tenants/{tenant_id}/incidents")
async def create_incident(
    tenant_id: str,
    request: CreateIncidentRequest,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Create an incident for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_incident_created_total")
        
        # Validate incident level
        try:
            incident_level = OnCallLevel(request.level)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid incident level: {request.level}")
        
        incident = await demo_service.create_incident(
            tenant_id=tenant_id,
            level=incident_level,
            title=request.title,
            description=request.description
        )
        
        logger.info(f"Created incident {incident['incident_id']} for tenant {tenant_id}")
        
        return {
            "incident_id": incident["incident_id"],
            "tenant_id": incident["tenant_id"],
            "level": incident["level"],
            "title": incident["title"],
            "status": incident["status"],
            "created_at": incident["created_at"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating incident: {e}")
        telemetry_service.increment_counter("demo_tenant_incident_creation_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to create incident: {str(e)}")

@router.post("/demo-tenants/{tenant_id}/runbooks/{runbook_id}/execute")
async def execute_runbook(
    tenant_id: str,
    runbook_id: str,
    request: ExecuteRunbookRequest,
    background_tasks: BackgroundTasks,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Execute a runbook for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_runbook_executed_total")
        
        # Execute runbook in background
        async def execute_runbook_task():
            try:
                result = await demo_service.execute_runbook(
                    runbook_id=runbook_id,
                    tenant_id=tenant_id,
                    parameters=request.parameters
                )
                logger.info(f"Runbook execution completed: {result['execution_id']}")
            except Exception as e:
                logger.error(f"Runbook execution failed: {e}")
        
        background_tasks.add_task(execute_runbook_task)
        
        return {
            "message": "Runbook execution started",
            "runbook_id": runbook_id,
            "tenant_id": tenant_id
        }
        
    except Exception as e:
        logger.error(f"Error executing runbook: {e}")
        telemetry_service.increment_counter("demo_tenant_runbook_execution_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to execute runbook: {str(e)}")

@router.get("/demo-tenants/{tenant_id}/health", response_model=TenantHealthResponse)
async def get_tenant_health(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get health status for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_health_get_total")
        
        health = await demo_service.get_tenant_health(tenant_id)
        
        if health.get("status") == "not_found":
            raise HTTPException(status_code=404, detail="Demo tenant not found")
        
        return TenantHealthResponse(
            tenant_id=health["tenant_id"],
            status=health["status"],
            overall_health=health["overall_health"],
            connectors=health["connectors"],
            recent_incidents=health["recent_incidents"],
            open_incidents=health["open_incidents"],
            last_updated=health["last_updated"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting tenant health: {e}")
        telemetry_service.increment_counter("demo_tenant_health_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant health: {str(e)}")

@router.get("/demo-tenants/{tenant_id}/incidents")
async def get_tenant_incidents(
    tenant_id: str,
    status: Optional[str] = Query(None, description="Filter by incident status"),
    level: Optional[str] = Query(None, description="Filter by incident level"),
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get incidents for a tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_incidents_get_total")
        
        # Filter incidents by tenant
        incidents = [
            incident for incident in demo_service.incidents
            if incident["tenant_id"] == tenant_id
        ]
        
        # Apply filters
        if status:
            incidents = [i for i in incidents if i["status"] == status]
        
        if level:
            incidents = [i for i in incidents if i["level"] == level]
        
        # Sort by creation time (newest first)
        incidents.sort(key=lambda x: x["created_at"], reverse=True)
        
        return {
            "tenant_id": tenant_id,
            "incidents": incidents,
            "total_count": len(incidents)
        }
        
    except Exception as e:
        logger.error(f"Error getting tenant incidents: {e}")
        telemetry_service.increment_counter("demo_tenant_incidents_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant incidents: {str(e)}")

@router.delete("/demo-tenants/{tenant_id}")
async def delete_demo_tenant(
    tenant_id: str,
    demo_service: DemoTenantService = Depends(get_demo_tenant_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Delete a demo tenant."""
    try:
        telemetry_service.increment_counter("demo_tenant_deleted_total")
        
        # Update status to deleted
        success = await demo_service.update_tenant_status(tenant_id, TenantStatus.DELETED)
        if not success:
            raise HTTPException(status_code=404, detail="Demo tenant not found")
        
        logger.info(f"Deleted demo tenant {tenant_id}")
        
        return {"message": "Demo tenant deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting demo tenant: {e}")
        telemetry_service.increment_counter("demo_tenant_deletion_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to delete demo tenant: {str(e)}")
