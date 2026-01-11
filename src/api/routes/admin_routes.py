"""
Administration API Routes
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status

from src.api.core.authentication import get_current_user, require_permission
from src.api.core.rate_limiter import rate_limit_dependency
from src.api.schemas.request_schemas import (
    AgentDeploymentRequest,
    SystemConfigUpdate,
    SystemMaintenanceRequest,
    UserCreateRequest,
)
from src.api.schemas.response_schemas import (
    AgentDeploymentResponse,
    AuditLogResponse,
    SystemMetricsResponse,
    SystemStatusResponse,
    UserResponse,
)
from src.config.agent_registry import AgentRegistry
from src.config.logging import get_logger
from src.utils.helpers.datetime_helpers import DateTimeHelper
from src.utils.llm.prompt_templates import AgentRole

router = APIRouter()
logger = get_logger(__name__)

agent_registry = AgentRegistry()


@router.get("/system/status", response_model=SystemStatusResponse)
async def get_system_status(
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get overall system status and health
    """
    try:
        from src.observability.monitoring.health_check import HealthChecker

        health_checker = HealthChecker()

        system_status = await health_checker.get_system_status()
        agent_status = agent_registry.get_all_agents_status()

        return SystemStatusResponse(
            success=True,
            system_status=system_status.get("status", "unknown"),
            uptime=system_status.get("uptime", 0),
            agent_count=len(agent_status),
            active_agents=sum(1 for a in agent_status if a.get("status") == "active"),
            system_metrics=system_status.get("metrics", {}),
            agent_statuses=agent_status,
            timestamp=DateTimeHelper.get_current_time(),
        )

    except Exception as e:
        logger.error(f"Get system status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system status: {str(e)}",
        )


@router.put("/system/config", response_model=Dict[str, Any])
async def update_system_config(
    config_update: SystemConfigUpdate,
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Update system configuration
    """
    try:
        from src.config.agent_registry import AgentRegistry
        from src.config.settings import settings

        # Update configuration
        updated = await update_system_config(
            config_update.config_key,
            config_update.config_value,
            config_update.config_type,
        )

        if not updated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to update configuration: {config_update.config_key}",
            )

        return {
            "success": True,
            "message": f"Configuration {config_update.config_key} updated successfully",
            "config_key": config_update.config_key,
            "config_value": config_update.config_value,
            "updated_by": current_user.get("id"),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update system config error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update system configuration: {str(e)}",
        )


@router.post("/users", response_model=UserResponse)
async def create_user(
    request: UserCreateRequest,
    current_user: Dict[str, Any] = Depends(require_permission("admin:users")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Create a new system user
    """
    try:
        from src.api.core.authentication import AuthManager
        from src.database.repositories.user_repository import UserRepository

        auth_manager = AuthManager()
        user_repo = UserRepository()

        # Check if user already exists
        existing_user = await user_repo.get_user_by_username(request.username)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"User with username {request.username} already exists",
            )

        # Hash password
        hashed_password = auth_manager.hash_password(request.password)

        # Create user
        user_data = {
            "username": request.username,
            "email": request.email,
            "password_hash": hashed_password,
            "role": request.role,
            "full_name": request.full_name,
            "department": request.department,
            "is_active": True,
            "created_by": current_user.get("id"),
        }

        user = await user_repo.create_user(user_data)

        # Remove sensitive data
        user.pop("password_hash", None)

        return UserResponse(
            success=True,
            user_id=user["user_id"],
            username=user["username"],
            email=user["email"],
            role=user["role"],
            full_name=user.get("full_name"),
            department=user.get("department"),
            is_active=user.get("is_active", True),
            created_at=user.get("created_at"),
            timestamp=DateTimeHelper.get_current_time(),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create user error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create user: {str(e)}",
        )


@router.post("/agents/deploy", response_model=AgentDeploymentResponse)
async def deploy_agent(
    request: AgentDeploymentRequest,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(require_permission("admin:agents")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Deploy a new agent instance
    """
    try:
        # Validate agent role
        try:
            role = AgentRole(request.agent_role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid agent role: {request.agent_role}",
            )

        # Deploy agent
        agent = await agent_registry.deploy_agent(
            role=role, config=request.agent_config, instance_name=request.instance_name
        )

        if not agent:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to deploy agent with role {request.agent_role}",
            )

        # Initialize agent in background
        background_tasks.add_task(initialize_deployed_agent, agent.agent_id)

        return AgentDeploymentResponse(
            success=True,
            agent_id=agent.agent_id,
            agent_role=agent.role.value,
            agent_name=agent.name,
            instance_name=request.instance_name,
            status="deployed",
            deployment_time=DateTimeHelper.get_current_time(),
            metadata={
                "deployed_by": current_user.get("id"),
                "config": request.agent_config,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Deploy agent error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to deploy agent: {str(e)}",
        )


@router.post("/system/maintenance", response_model=Dict[str, Any])
async def perform_maintenance(
    request: SystemMaintenanceRequest,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Perform system maintenance tasks
    """
    try:
        # Log maintenance start
        logger.info(
            "System maintenance started",
            maintenance_type=request.maintenance_type,
            initiated_by=current_user.get("id"),
            scheduled_time=request.scheduled_time,
        )

        # Schedule maintenance tasks
        if request.maintenance_type == "database_cleanup":
            background_tasks.add_task(perform_database_cleanup)
        elif request.maintenance_type == "cache_clear":
            background_tasks.add_task(perform_cache_clear)
        elif request.maintenance_type == "log_rotation":
            background_tasks.add_task(perform_log_rotation)
        elif request.maintenance_type == "full_system":
            background_tasks.add_task(perform_full_system_maintenance)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown maintenance type: {request.maintenance_type}",
            )

        return {
            "success": True,
            "message": f"Maintenance task {request.maintenance_type} scheduled",
            "maintenance_type": request.maintenance_type,
            "scheduled_time": request.scheduled_time
            or DateTimeHelper.get_current_time(),
            "estimated_duration": request.estimated_duration,
            "initiated_by": current_user.get("id"),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Schedule maintenance error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to schedule maintenance: {str(e)}",
        )


@router.get("/audit/logs", response_model=List[AuditLogResponse])
async def get_audit_logs(
    start_date: Optional[datetime] = Query(
        None, description="Start date for filtering"
    ),
    end_date: Optional[datetime] = Query(None, description="End date for filtering"),
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    action_type: Optional[str] = Query(None, description="Filter by action type"),
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(require_permission("admin:audit")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get system audit logs
    """
    try:
        from src.database.repositories.audit_repository import AuditRepository

        audit_repo = AuditRepository()

        logs = await audit_repo.get_audit_logs(
            start_date=start_date,
            end_date=end_date,
            user_id=user_id,
            action_type=action_type,
            limit=limit,
        )

        audit_responses = []
        for log in logs:
            audit_responses.append(
                AuditLogResponse(
                    log_id=log["log_id"],
                    user_id=log["user_id"],
                    action_type=log["action_type"],
                    action_details=log["action_details"],
                    resource_type=log.get("resource_type"),
                    resource_id=log.get("resource_id"),
                    ip_address=log.get("ip_address"),
                    user_agent=log.get("user_agent"),
                    success=log.get("success", True),
                    timestamp=log["timestamp"],
                )
            )

        return audit_responses

    except Exception as e:
        logger.error(f"Get audit logs error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get audit logs: {str(e)}",
        )


@router.get("/metrics/system", response_model=SystemMetricsResponse)
async def get_system_metrics(
    time_range: str = Query("hour", pattern="^(minute|hour|day|week|month)$"),
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get detailed system metrics
    """
    try:
        from src.observability.monitoring.metrics import MetricsCollector

        collector = MetricsCollector()
        metrics = await collector.collect_system_metrics(time_range)

        return SystemMetricsResponse(
            success=True,
            time_range=time_range,
            cpu_usage=metrics.get("cpu_usage", {}),
            memory_usage=metrics.get("memory_usage", {}),
            disk_usage=metrics.get("disk_usage", {}),
            network_io=metrics.get("network_io", {}),
            api_requests=metrics.get("api_requests", {}),
            agent_activity=metrics.get("agent_activity", {}),
            error_rates=metrics.get("error_rates", {}),
            timestamp=DateTimeHelper.get_current_time(),
        )

    except Exception as e:
        logger.error(f"Get system metrics error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system metrics: {str(e)}",
        )


@router.get("/backup/status")
async def get_backup_status(
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get system backup status
    """
    try:
        from src.state_management.persistence.backup_manager import (
            StateBackupManager as BackupManager,
        )

        backup_manager = BackupManager()
        status = await backup_manager.get_backup_status()

        return {
            "success": True,
            "last_backup": status.get("last_backup"),
            "backup_status": status.get("status"),
            "total_backups": status.get("total_backups", 0),
            "backup_size": status.get("total_size", 0),
            "next_scheduled": status.get("next_scheduled"),
            "backup_locations": status.get("locations", []),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"Get backup status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get backup status: {str(e)}",
        )


# Background task functions
async def initialize_deployed_agent(agent_id: str):
    """
    Initialize a newly deployed agent
    """
    try:
        agent = agent_registry.get_agent_by_id(agent_id)
        if agent:
            # Perform agent initialization
            await agent.initialize()
            logger.info(f"Agent {agent_id} initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize agent {agent_id}: {e}")


async def perform_database_cleanup():
    """Perform database cleanup tasks"""
    try:
        logger.info("Starting database cleanup")
        # Implementation would clean up old data, optimize tables, etc.
        await asyncio.sleep(60)  # Simulate work
        logger.info("Database cleanup completed")
    except Exception as e:
        logger.error(f"Database cleanup failed: {e}")


async def perform_cache_clear():
    """Clear system caches"""
    try:
        logger.info("Starting cache clearance")
        # Implementation would clear Redis, memory caches, etc.
        await asyncio.sleep(30)
        logger.info("Cache clearance completed")
    except Exception as e:
        logger.error(f"Cache clearance failed: {e}")


async def perform_log_rotation():
    """Rotate system logs"""
    try:
        logger.info("Starting log rotation")
        # Implementation would rotate log files
        await asyncio.sleep(45)
        logger.info("Log rotation completed")
    except Exception as e:
        logger.error(f"Log rotation failed: {e}")


async def perform_full_system_maintenance():
    """Perform full system maintenance"""
    try:
        logger.info("Starting full system maintenance")
        await perform_database_cleanup()
        await perform_cache_clear()
        await perform_log_rotation()
        logger.info("Full system maintenance completed")
    except Exception as e:
        logger.error(f"Full system maintenance failed: {e}")
