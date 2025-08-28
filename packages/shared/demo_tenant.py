"""
Demo tenant system with sandbox connectors, runbooks, and on-call infrastructure
"""

import asyncio
import json
import uuid
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from enum import Enum
import logging

logger = logging.getLogger(__name__)

class TenantStatus(str, Enum):
    """Demo tenant status."""
    ACTIVE = "active"
    SUSPENDED = "suspended"
    MAINTENANCE = "maintenance"
    DELETED = "deleted"

class SandboxType(str, Enum):
    """Sandbox connector types."""
    SHOPIFY = "shopify"
    WOOCOMMERCE = "woocommerce"
    MAGENTO = "magento"
    BIGCOMMERCE = "bigcommerce"
    CUSTOM = "custom"

class RunbookType(str, Enum):
    """Runbook types."""
    INCIDENT_RESPONSE = "incident_response"
    DEPLOYMENT = "deployment"
    MAINTENANCE = "maintenance"
    TROUBLESHOOTING = "troubleshooting"
    ONBOARDING = "onboarding"

class OnCallLevel(str, Enum):
    """On-call escalation levels."""
    P1 = "p1"  # Critical
    P2 = "p2"  # High
    P3 = "p3"  # Medium
    P4 = "p4"  # Low

@dataclass
class DemoTenant:
    """Demo tenant configuration."""
    tenant_id: str
    organization_name: str
    status: TenantStatus
    created_at: datetime
    sandbox_connectors: List[Dict[str, Any]]
    runbooks: List[Dict[str, Any]]
    on_call_config: Dict[str, Any]
    usage_limits: Dict[str, Any]
    metadata: Dict[str, Any]

@dataclass
class SandboxConnector:
    """Sandbox connector configuration."""
    connector_id: str
    tenant_id: str
    connector_type: SandboxType
    config: Dict[str, Any]
    status: str
    last_sync: Optional[datetime]
    sync_interval: int  # seconds
    metadata: Dict[str, Any]

@dataclass
class Runbook:
    """Runbook configuration."""
    runbook_id: str
    tenant_id: str
    title: str
    description: str
    runbook_type: RunbookType
    steps: List[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    author: str
    tags: List[str]

@dataclass
class OnCallConfig:
    """On-call configuration."""
    tenant_id: str
    primary_contact: Dict[str, Any]
    escalation_policy: List[Dict[str, Any]]
    notification_channels: List[Dict[str, Any]]
    business_hours: Dict[str, Any]
    auto_escalation: bool
    response_time_sla: Dict[str, int]  # minutes per level

class DemoTenantService:
    """Service for managing demo tenants."""
    
    def __init__(self):
        self.tenants: Dict[str, DemoTenant] = {}
        self.sandbox_connectors: Dict[str, SandboxConnector] = {}
        self.runbooks: Dict[str, Runbook] = {}
        self.on_call_configs: Dict[str, OnCallConfig] = {}
        self.incidents: List[Dict[str, Any]] = []
    
    async def create_demo_tenant(self, organization_name: str, 
                               sandbox_config: Dict[str, Any] = None,
                               runbooks_config: Dict[str, Any] = None,
                               on_call_config: Dict[str, Any] = None) -> DemoTenant:
        """Create a new demo tenant."""
        tenant_id = f"demo_{uuid.uuid4().hex[:8]}"
        
        # Default sandbox connectors
        default_sandbox_connectors = [
            {
                "connector_id": f"shopify_{tenant_id}",
                "connector_type": SandboxType.SHOPIFY,
                "config": {
                    "shop_domain": f"{tenant_id}.myshopify.com",
                    "api_version": "2024-01",
                    "webhook_url": f"https://api.example.com/webhooks/{tenant_id}",
                    "sandbox_mode": True
                },
                "status": "active",
                "sync_interval": 300  # 5 minutes
            },
            {
                "connector_id": f"woocommerce_{tenant_id}",
                "connector_type": SandboxType.WOOCOMMERCE,
                "config": {
                    "site_url": f"https://{tenant_id}.wordpress.com",
                    "consumer_key": f"ck_{uuid.uuid4().hex[:32]}",
                    "consumer_secret": f"cs_{uuid.uuid4().hex[:32]}",
                    "sandbox_mode": True
                },
                "status": "active",
                "sync_interval": 300
            }
        ]
        
        # Default runbooks
        default_runbooks = [
            {
                "runbook_id": f"onboarding_{tenant_id}",
                "title": "Demo Tenant Onboarding",
                "description": "Step-by-step guide for setting up a demo tenant",
                "runbook_type": RunbookType.ONBOARDING,
                "steps": [
                    {
                        "step": 1,
                        "title": "Verify Sandbox Connectors",
                        "description": "Ensure all sandbox connectors are properly configured",
                        "commands": [
                            "curl -X GET https://api.example.com/connectors/{tenant_id}/status",
                            "python scripts/verify_connectors.py --tenant {tenant_id}"
                        ],
                        "expected_output": "All connectors active and syncing"
                    },
                    {
                        "step": 2,
                        "title": "Import Sample Data",
                        "description": "Import sample products and orders for testing",
                        "commands": [
                            "python scripts/import_sample_data.py --tenant {tenant_id}",
                            "python scripts/verify_data_import.py --tenant {tenant_id}"
                        ],
                        "expected_output": "1000 products and 5000 orders imported"
                    },
                    {
                        "step": 3,
                        "title": "Run Initial Optimization",
                        "description": "Execute first optimization run to test the system",
                        "commands": [
                            "python scripts/run_optimization.py --tenant {tenant_id} --dry-run",
                            "python scripts/verify_optimization.py --tenant {tenant_id}"
                        ],
                        "expected_output": "Optimization completed with 95% confidence"
                    }
                ],
                "author": "System",
                "tags": ["onboarding", "demo", "setup"]
            },
            {
                "runbook_id": f"troubleshooting_{tenant_id}",
                "title": "Common Issues Troubleshooting",
                "description": "Troubleshooting guide for common demo tenant issues",
                "runbook_type": RunbookType.TROUBLESHOOTING,
                "steps": [
                    {
                        "step": 1,
                        "title": "Check Connector Status",
                        "description": "Verify all connectors are online and syncing",
                        "commands": [
                            "python scripts/check_connectors.py --tenant {tenant_id}",
                            "python scripts/test_connector_health.py --tenant {tenant_id}"
                        ],
                        "expected_output": "All connectors healthy"
                    },
                    {
                        "step": 2,
                        "title": "Verify Data Pipeline",
                        "description": "Check data ingestion and processing pipeline",
                        "commands": [
                            "python scripts/check_data_pipeline.py --tenant {tenant_id}",
                            "python scripts/verify_data_quality.py --tenant {tenant_id}"
                        ],
                        "expected_output": "Pipeline healthy, data quality 98%"
                    },
                    {
                        "step": 3,
                        "title": "Test Optimization Engine",
                        "description": "Verify optimization engine is working correctly",
                        "commands": [
                            "python scripts/test_optimization.py --tenant {tenant_id}",
                            "python scripts/verify_optimization_results.py --tenant {tenant_id}"
                        ],
                        "expected_output": "Optimization engine healthy"
                    }
                ],
                "author": "System",
                "tags": ["troubleshooting", "debug", "health"]
            }
        ]
        
        # Default on-call configuration
        default_on_call_config = {
            "primary_contact": {
                "name": "Demo Support Team",
                "email": f"demo-support-{tenant_id}@example.com",
                "phone": "+1-555-0123",
                "slack": f"#demo-support-{tenant_id}"
            },
            "escalation_policy": [
                {
                    "level": OnCallLevel.P1,
                    "description": "Critical - System down or data loss",
                    "response_time": 5,  # minutes
                    "contacts": [
                        {"name": "Primary On-Call", "email": "primary-oncall@example.com"},
                        {"name": "Secondary On-Call", "email": "secondary-oncall@example.com"}
                    ]
                },
                {
                    "level": OnCallLevel.P2,
                    "description": "High - Major functionality impacted",
                    "response_time": 15,  # minutes
                    "contacts": [
                        {"name": "Primary On-Call", "email": "primary-oncall@example.com"}
                    ]
                },
                {
                    "level": OnCallLevel.P3,
                    "description": "Medium - Minor functionality impacted",
                    "response_time": 60,  # minutes
                    "contacts": [
                        {"name": "Support Team", "email": "support@example.com"}
                    ]
                },
                {
                    "level": OnCallLevel.P4,
                    "description": "Low - Informational or minor issues",
                    "response_time": 240,  # minutes
                    "contacts": [
                        {"name": "Support Team", "email": "support@example.com"}
                    ]
                }
            ],
            "notification_channels": [
                {"type": "email", "config": {"addresses": [f"demo-support-{tenant_id}@example.com"]}},
                {"type": "slack", "config": {"channel": f"#demo-support-{tenant_id}"}},
                {"type": "pagerduty", "config": {"service_id": f"demo-{tenant_id}"}}
            ],
            "business_hours": {
                "timezone": "UTC",
                "start_time": "09:00",
                "end_time": "17:00",
                "days": ["monday", "tuesday", "wednesday", "thursday", "friday"]
            },
            "auto_escalation": True,
            "response_time_sla": {
                "p1": 5,
                "p2": 15,
                "p3": 60,
                "p4": 240
            }
        }
        
        # Default usage limits
        default_usage_limits = {
            "max_products": 10000,
            "max_optimization_runs_per_day": 100,
            "max_api_calls_per_minute": 1000,
            "max_storage_gb": 100,
            "max_concurrent_optimizations": 10
        }
        
        # Create tenant
        tenant = DemoTenant(
            tenant_id=tenant_id,
            organization_name=organization_name,
            status=TenantStatus.ACTIVE,
            created_at=datetime.now(),
            sandbox_connectors=sandbox_config or default_sandbox_connectors,
            runbooks=runbooks_config or default_runbooks,
            on_call_config=on_call_config or default_on_call_config,
            usage_limits=default_usage_limits,
            metadata={
                "demo_tenant": True,
                "created_by": "system",
                "environment": "sandbox"
            }
        )
        
        self.tenants[tenant_id] = tenant
        
        # Create sandbox connectors
        for connector_config in tenant.sandbox_connectors:
            await self._create_sandbox_connector(tenant_id, connector_config)
        
        # Create runbooks
        for runbook_config in tenant.runbooks:
            await self._create_runbook(tenant_id, runbook_config)
        
        # Create on-call configuration
        await self._create_on_call_config(tenant_id, tenant.on_call_config)
        
        logger.info(f"Created demo tenant {tenant_id} for {organization_name}")
        return tenant
    
    async def _create_sandbox_connector(self, tenant_id: str, connector_config: Dict[str, Any]) -> SandboxConnector:
        """Create a sandbox connector."""
        connector = SandboxConnector(
            connector_id=connector_config["connector_id"],
            tenant_id=tenant_id,
            connector_type=SandboxType(connector_config["connector_type"]),
            config=connector_config["config"],
            status=connector_config["status"],
            last_sync=None,
            sync_interval=connector_config["sync_interval"],
            metadata={"sandbox": True}
        )
        
        self.sandbox_connectors[connector.connector_id] = connector
        
        # Start sync process
        asyncio.create_task(self._start_connector_sync(connector))
        
        return connector
    
    async def _create_runbook(self, tenant_id: str, runbook_config: Dict[str, Any]) -> Runbook:
        """Create a runbook."""
        runbook = Runbook(
            runbook_id=runbook_config["runbook_id"],
            tenant_id=tenant_id,
            title=runbook_config["title"],
            description=runbook_config["description"],
            runbook_type=RunbookType(runbook_config["runbook_type"]),
            steps=runbook_config["steps"],
            created_at=datetime.now(),
            updated_at=datetime.now(),
            author=runbook_config["author"],
            tags=runbook_config["tags"]
        )
        
        self.runbooks[runbook.runbook_id] = runbook
        return runbook
    
    async def _create_on_call_config(self, tenant_id: str, on_call_config: Dict[str, Any]) -> OnCallConfig:
        """Create on-call configuration."""
        config = OnCallConfig(
            tenant_id=tenant_id,
            primary_contact=on_call_config["primary_contact"],
            escalation_policy=on_call_config["escalation_policy"],
            notification_channels=on_call_config["notification_channels"],
            business_hours=on_call_config["business_hours"],
            auto_escalation=on_call_config["auto_escalation"],
            response_time_sla=on_call_config["response_time_sla"]
        )
        
        self.on_call_configs[tenant_id] = config
        return config
    
    async def _start_connector_sync(self, connector: SandboxConnector):
        """Start periodic sync for a connector."""
        while True:
            try:
                await self._sync_connector(connector)
                await asyncio.sleep(connector.sync_interval)
            except Exception as e:
                logger.error(f"Error syncing connector {connector.connector_id}: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retry
    
    async def _sync_connector(self, connector: SandboxConnector):
        """Sync data from a connector."""
        logger.info(f"Syncing connector {connector.connector_id}")
        
        # Simulate sync process
        await asyncio.sleep(2)  # Simulate API calls
        
        # Update last sync time
        connector.last_sync = datetime.now()
        
        # Simulate data sync
        sync_data = {
            "connector_id": connector.connector_id,
            "sync_time": connector.last_sync.isoformat(),
            "products_synced": 100,
            "orders_synced": 50,
            "status": "success"
        }
        
        logger.info(f"Sync completed for {connector.connector_id}: {sync_data}")
    
    async def get_tenant(self, tenant_id: str) -> Optional[DemoTenant]:
        """Get a tenant by ID."""
        return self.tenants.get(tenant_id)
    
    async def list_tenants(self) -> List[DemoTenant]:
        """List all tenants."""
        return list(self.tenants.values())
    
    async def update_tenant_status(self, tenant_id: str, status: TenantStatus) -> bool:
        """Update tenant status."""
        if tenant_id not in self.tenants:
            return False
        
        self.tenants[tenant_id].status = status
        logger.info(f"Updated tenant {tenant_id} status to {status}")
        return True
    
    async def get_connectors(self, tenant_id: str) -> List[SandboxConnector]:
        """Get connectors for a tenant."""
        return [
            connector for connector in self.sandbox_connectors.values()
            if connector.tenant_id == tenant_id
        ]
    
    async def get_runbooks(self, tenant_id: str) -> List[Runbook]:
        """Get runbooks for a tenant."""
        return [
            runbook for runbook in self.runbooks.values()
            if runbook.tenant_id == tenant_id
        ]
    
    async def get_on_call_config(self, tenant_id: str) -> Optional[OnCallConfig]:
        """Get on-call configuration for a tenant."""
        return self.on_call_configs.get(tenant_id)
    
    async def create_incident(self, tenant_id: str, level: OnCallLevel, 
                            title: str, description: str) -> Dict[str, Any]:
        """Create an incident for a tenant."""
        incident = {
            "incident_id": f"inc_{uuid.uuid4().hex[:8]}",
            "tenant_id": tenant_id,
            "level": level,
            "title": title,
            "description": description,
            "created_at": datetime.now(),
            "status": "open",
            "assigned_to": None,
            "resolution_time": None,
            "escalations": []
        }
        
        self.incidents.append(incident)
        
        # Trigger on-call notification
        await self._trigger_on_call_notification(tenant_id, incident)
        
        logger.info(f"Created incident {incident['incident_id']} for tenant {tenant_id}")
        return incident
    
    async def _trigger_on_call_notification(self, tenant_id: str, incident: Dict[str, Any]):
        """Trigger on-call notification for an incident."""
        on_call_config = self.on_call_configs.get(tenant_id)
        if not on_call_config:
            logger.warning(f"No on-call config found for tenant {tenant_id}")
            return
        
        # Find appropriate escalation level
        escalation = next(
            (e for e in on_call_config.escalation_policy if e["level"] == incident["level"]),
            None
        )
        
        if not escalation:
            logger.warning(f"No escalation policy found for level {incident['level']}")
            return
        
        # Send notifications
        for contact in escalation["contacts"]:
            await self._send_notification(contact, incident, on_call_config)
        
        logger.info(f"Sent notifications for incident {incident['incident_id']}")
    
    async def _send_notification(self, contact: Dict[str, Any], incident: Dict[str, Any], 
                               on_call_config: OnCallConfig):
        """Send notification to a contact."""
        # Simulate sending notifications
        notification = {
            "to": contact,
            "subject": f"[{incident['level'].upper()}] {incident['title']}",
            "body": f"""
Incident: {incident['incident_id']}
Level: {incident['level']}
Title: {incident['title']}
Description: {incident['description']}
Created: {incident['created_at']}
Response Time SLA: {on_call_config.response_time_sla[incident['level']]} minutes

Please respond within the SLA timeframe.
            """.strip(),
            "sent_at": datetime.now()
        }
        
        logger.info(f"Sent notification to {contact['name']}: {notification['subject']}")
    
    async def execute_runbook(self, runbook_id: str, tenant_id: str, 
                            parameters: Dict[str, Any] = None) -> Dict[str, Any]:
        """Execute a runbook."""
        runbook = self.runbooks.get(runbook_id)
        if not runbook or runbook.tenant_id != tenant_id:
            raise ValueError(f"Runbook {runbook_id} not found for tenant {tenant_id}")
        
        execution_id = f"exec_{uuid.uuid4().hex[:8]}"
        results = {
            "execution_id": execution_id,
            "runbook_id": runbook_id,
            "tenant_id": tenant_id,
            "started_at": datetime.now(),
            "steps_completed": [],
            "status": "running"
        }
        
        logger.info(f"Executing runbook {runbook_id} for tenant {tenant_id}")
        
        try:
            for step in runbook.steps:
                step_result = await self._execute_runbook_step(step, tenant_id, parameters)
                results["steps_completed"].append(step_result)
                
                if step_result["status"] == "failed":
                    results["status"] = "failed"
                    results["error"] = step_result["error"]
                    break
            
            if results["status"] == "running":
                results["status"] = "completed"
            
            results["completed_at"] = datetime.now()
            
        except Exception as e:
            results["status"] = "failed"
            results["error"] = str(e)
            results["completed_at"] = datetime.now()
        
        logger.info(f"Runbook execution {execution_id} completed with status {results['status']}")
        return results
    
    async def _execute_runbook_step(self, step: Dict[str, Any], tenant_id: str, 
                                  parameters: Dict[str, Any] = None) -> Dict[str, Any]:
        """Execute a single runbook step."""
        step_result = {
            "step": step["step"],
            "title": step["title"],
            "status": "running",
            "started_at": datetime.now(),
            "output": None,
            "error": None
        }
        
        try:
            # Simulate step execution
            await asyncio.sleep(2)  # Simulate processing time
            
            # Replace placeholders in commands
            commands = step.get("commands", [])
            for i, command in enumerate(commands):
                commands[i] = command.format(tenant_id=tenant_id, **(parameters or {}))
            
            # Simulate command execution
            output = f"Executed: {'; '.join(commands)}"
            step_result["output"] = output
            step_result["status"] = "completed"
            
        except Exception as e:
            step_result["status"] = "failed"
            step_result["error"] = str(e)
        
        step_result["completed_at"] = datetime.now()
        return step_result
    
    async def get_tenant_health(self, tenant_id: str) -> Dict[str, Any]:
        """Get health status for a tenant."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return {"status": "not_found"}
        
        # Check connector health
        connectors = await self.get_connectors(tenant_id)
        connector_health = []
        for connector in connectors:
            health = {
                "connector_id": connector.connector_id,
                "status": connector.status,
                "last_sync": connector.last_sync.isoformat() if connector.last_sync else None,
                "healthy": connector.status == "active" and (
                    connector.last_sync is None or 
                    (datetime.now() - connector.last_sync).seconds < connector.sync_interval * 2
                )
            }
            connector_health.append(health)
        
        # Check recent incidents
        recent_incidents = [
            incident for incident in self.incidents
            if incident["tenant_id"] == tenant_id and 
            incident["created_at"] > datetime.now() - timedelta(hours=24)
        ]
        
        # Overall health assessment
        all_connectors_healthy = all(c["healthy"] for c in connector_health)
        no_critical_incidents = not any(
            incident["level"] == OnCallLevel.P1 and incident["status"] == "open"
            for incident in recent_incidents
        )
        
        overall_health = "healthy" if all_connectors_healthy and no_critical_incidents else "degraded"
        
        return {
            "tenant_id": tenant_id,
            "status": tenant.status.value,
            "overall_health": overall_health,
            "connectors": connector_health,
            "recent_incidents": len(recent_incidents),
            "open_incidents": len([i for i in recent_incidents if i["status"] == "open"]),
            "last_updated": datetime.now().isoformat()
        }

# Global service instance
_demo_tenant_service: Optional[DemoTenantService] = None

async def get_demo_tenant_service() -> DemoTenantService:
    """Get the global demo tenant service instance."""
    global _demo_tenant_service
    if _demo_tenant_service is None:
        _demo_tenant_service = DemoTenantService()
    return _demo_tenant_service

async def close_demo_tenant_service():
    """Close the demo tenant service."""
    global _demo_tenant_service
    if _demo_tenant_service:
        _demo_tenant_service = None
