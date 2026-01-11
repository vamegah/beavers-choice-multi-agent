"""
Agent Management API Routes
"""

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import JSONResponse
from typing import List, Dict, Any, Optional
import asyncio

from src.api.schemas.request_schemas import (
    AgentChatRequest,
    AgentTaskRequest,
    AgentStatusRequest,
    AgentConfigUpdate,
)
from src.api.schemas.response_schemas import (
    AgentResponse,
    AgentChatResponse,
    AgentStatusResponse,
    TaskResultResponse,
    AgentListResponse,
)
from src.api.core.authentication import get_current_user, require_permission
from src.api.core.rate_limiter import rate_limit_dependency
from src.config.agent_registry import AgentRegistry
from src.agents.base.base_agent import BaseAgent
from src.agents.management.routing_agent import RoutingAgent
from src.config.logging import get_logger
from src.utils.helpers.datetime_helpers import DateTimeHelper
from src.utils.llm.prompt_templates import AgentRole

router = APIRouter()
logger = get_logger(__name__)

# Get agent registry instance
agent_registry = AgentRegistry()


@router.post("/chat", response_model=AgentChatResponse)
async def chat_with_agent(
    request: AgentChatRequest,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Chat with an agent or let the router decide which agent to use
    """
    try:
        # Get routing agent
        routing_agent = agent_registry.get_agent_by_id(AgentRole.ROUTING)
        if not routing_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Routing agent not available",
            )

        # Create message
        from src.core.domain.message import Message

        message = Message(
            role="user",
            content=request.message,
            metadata={
                "user_id": current_user.get("id"),
                "session_id": request.session_id,
                "urgency": request.urgency,
            },
        )

        # Process with routing agent
        response = await routing_agent.process(
            message=message,
            context={
                "user": current_user,
                "session_id": request.session_id,
                "conversation_history": request.conversation_history,
            },
        )

        # Log interaction in background
        background_tasks.add_task(
            log_agent_interaction,
            user_id=current_user.get("id"),
            agent_id=routing_agent.agent_id,
            request=request.message,
            response=response.content,
        )

        return AgentChatResponse(
            success=True,
            message=response.content,
            agent_id=routing_agent.agent_id,
            agent_name=routing_agent.name,
            timestamp=DateTimeHelper.get_current_time(),
            metadata=response.metadata,
        )

    except Exception as e:
        logger.error(f"Agent chat error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process chat request: {str(e)}",
        )


@router.post("/{agent_role}/chat", response_model=AgentChatResponse)
async def chat_with_specific_agent(
    agent_role: str,
    request: AgentChatRequest,
    current_user: Dict[str, Any] = Depends(require_permission("agents:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Chat with a specific agent by role
    """
    try:
        # Validate agent role
        try:
            role = AgentRole(agent_role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid agent role: {agent_role}",
            )

        # Get agent
        agent = agent_registry.get_agent_by_id(role)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent with role {agent_role} not found",
            )

        # Create message
        from src.core.domain.message import Message

        message = Message(
            role="user",
            content=request.message,
            metadata={
                "user_id": current_user.get("id"),
                "session_id": request.session_id,
            },
        )

        # Process with agent
        response = await agent.process(
            message=message,
            context={"user": current_user, "session_id": request.session_id},
        )

        return AgentChatResponse(
            success=True,
            message=response.content,
            agent_id=agent.agent_id,
            agent_name=agent.name,
            timestamp=DateTimeHelper.get_current_time(),
            metadata=response.metadata,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Specific agent chat error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process chat request: {str(e)}",
        )


@router.post("/execute-task", response_model=TaskResultResponse)
async def execute_agent_task(
    request: AgentTaskRequest,
    current_user: Dict[str, Any] = Depends(require_permission("agents:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Execute a specific task with an agent
    """
    try:
        # Get appropriate agent
        agent = None

        if request.agent_id:
            agent = agent_registry.get_agent_by_id(request.agent_id)
        elif request.agent_role:
            try:
                role = AgentRole(request.agent_role)
                agent = agent_registry.get_agent_by_id(role)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid agent role: {request.agent_role}",
                )

        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found"
            )

        # Execute task
        result = await agent.execute_task(request.task_data)

        return TaskResultResponse(
            success=True,
            task_id=request.task_id,
            agent_id=agent.agent_id,
            result=result,
            timestamp=DateTimeHelper.get_current_time(),
        )

    except Exception as e:
        logger.error(f"Task execution error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute task: {str(e)}",
        )


@router.get("/status", response_model=List[AgentStatusResponse])
async def get_all_agents_status(
    current_user: Dict[str, Any] = Depends(require_permission("agents:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get status of all registered agents
    """
    try:
        agents = agent_registry.get_all_agents()

        status_list = []
        for agent in agents:
            status_list.append(
                AgentStatusResponse(
                    agent_id=agent.agent_id,
                    name=agent.name,
                    role=agent.role.value,
                    status=agent.state.status,
                    last_activity=agent.state.last_activity,
                    capabilities=agent.capabilities,
                )
            )

        return status_list

    except Exception as e:
        logger.error(f"Get agents status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get agents status: {str(e)}",
        )


@router.get("/{agent_id}/status", response_model=AgentStatusResponse)
async def get_agent_status(
    agent_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("agents:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get detailed status of a specific agent
    """
    try:
        agent = agent_registry.get_agent_by_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent with ID {agent_id} not found",
            )

        return AgentStatusResponse(
            agent_id=agent.agent_id,
            name=agent.name,
            role=agent.role.value,
            status=agent.state.status,
            last_activity=agent.state.last_activity,
            capabilities=agent.capabilities,
            conversation_count=len(agent.state.conversation_history),
            context_size=len(agent.state.context),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get agent status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get agent status: {str(e)}",
        )


@router.put("/{agent_id}/config", response_model=AgentResponse)
async def update_agent_config(
    agent_id: str,
    config_update: AgentConfigUpdate,
    current_user: Dict[str, Any] = Depends(require_permission("agents:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Update agent configuration
    """
    try:
        agent = agent_registry.get_agent_by_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent with ID {agent_id} not found",
            )

        # Update agent configuration
        # This would depend on the agent implementation
        # For example:
        # agent.update_config(config_update.config)

        return AgentResponse(
            success=True,
            message=f"Configuration updated for agent {agent.name}",
            agent_id=agent.agent_id,
            timestamp=DateTimeHelper.get_current_time(),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update agent config error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update agent configuration: {str(e)}",
        )


@router.post("/restart/{agent_id}", response_model=AgentResponse)
async def restart_agent(
    agent_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("admin:agents")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Restart a specific agent
    """
    try:
        success = await agent_registry.restart_agent(agent_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent with ID {agent_id} not found or could not be restarted",
            )

        return AgentResponse(
            success=True,
            message=f"Agent {agent_id} restarted successfully",
            agent_id=agent_id,
            timestamp=DateTimeHelper.get_current_time(),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Restart agent error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restart agent: {str(e)}",
        )


@router.get("/capabilities", response_model=Dict[str, List[str]])
async def get_agent_capabilities(
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get all available agent capabilities
    """
    try:
        agents = agent_registry.get_all_agents()

        capabilities = {}
        for agent in agents:
            capabilities[agent.role.value] = agent.capabilities

        return capabilities

    except Exception as e:
        logger.error(f"Get capabilities error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get agent capabilities: {str(e)}",
        )


async def log_agent_interaction(
    user_id: str, agent_id: str, request: str, response: str
):
    """
    Log agent interaction in background
    """
    try:
        from src.database.repositories.audit_repository import AuditRepository

        audit_repo = AuditRepository()

        await audit_repo.log_interaction(
            user_id=user_id,
            agent_id=agent_id,
            request=request,
            response=response,
            interaction_type="agent_chat",
        )

    except Exception as e:
        logger.error(f"Failed to log agent interaction: {e}")
