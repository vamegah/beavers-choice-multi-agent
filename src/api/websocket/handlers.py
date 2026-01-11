"""
WebSocket message handlers
"""

import asyncio
from typing import Any, Dict

from src.api.websocket.manager import websocket_manager
from src.config.logging import get_logger

logger = get_logger(__name__)


async def handle_agent_chat(connection_id: str, message: Dict[str, Any]):
    """
    Handle agent chat messages over WebSocket
    """
    conversation_id = message.get("conversation_id")
    chat_message = message.get("message")
    agent_id = message.get("agent_id")

    if not conversation_id or not chat_message:
        await websocket_manager.send_error(
            connection_id, "Missing conversation_id or message"
        )
        return

    # Subscribe to conversation updates
    websocket_manager.connection_manager.subscribe(
        connection_id, f"conversation_{conversation_id}"
    )

    # Here you would typically:
    # 1. Process the message with the appropriate agent
    # 2. Get the agent's response
    # 3. Send the response back via WebSocket

    # For now, send an acknowledgment
    acknowledgment = {
        "type": "chat_acknowledgment",
        "conversation_id": conversation_id,
        "message_id": message.get("message_id"),
        "status": "processing",
        "timestamp": asyncio.get_event_loop().time(),
    }

    await websocket_manager.connection_manager.send_message(
        connection_id, acknowledgment
    )

    logger.info(f"Agent chat message received for conversation {conversation_id}")


async def handle_system_updates(connection_id: str, message: Dict[str, Any]):
    """
    Handle system update subscriptions
    """
    update_type = message.get("update_type")
    subscribe = message.get("subscribe", True)

    if not update_type:
        await websocket_manager.send_error(connection_id, "Missing update_type")
        return

    if subscribe:
        websocket_manager.connection_manager.subscribe(connection_id, update_type)
        response = {
            "type": "subscription_confirmation",
            "update_type": update_type,
            "subscribed": True,
            "timestamp": asyncio.get_event_loop().time(),
        }
    else:
        websocket_manager.connection_manager.unsubscribe(connection_id, update_type)
        response = {
            "type": "subscription_confirmation",
            "update_type": update_type,
            "subscribed": False,
            "timestamp": asyncio.get_event_loop().time(),
        }

    await websocket_manager.connection_manager.send_message(connection_id, response)

    logger.debug(
        f"System update subscription updated for {connection_id}: {update_type}"
    )


async def handle_notifications(connection_id: str, message: Dict[str, Any]):
    """
    Handle notification preferences
    """
    notification_type = message.get("notification_type")
    enabled = message.get("enabled", True)

    # Subscribe/unsubscribe from notification topics
    if notification_type == "agent_updates":
        topic = "agent_updates"
    elif notification_type == "system_alerts":
        topic = "system_alerts"
    elif notification_type == "sales_notifications":
        topic = "sales_notifications"
    elif notification_type == "support_tickets":
        topic = "support_tickets"
    else:
        await websocket_manager.send_error(
            connection_id, f"Unknown notification type: {notification_type}"
        )
        return

    if enabled:
        websocket_manager.connection_manager.subscribe(connection_id, topic)
    else:
        websocket_manager.connection_manager.unsubscribe(connection_id, topic)

    response = {
        "type": "notification_preference_updated",
        "notification_type": notification_type,
        "enabled": enabled,
        "timestamp": asyncio.get_event_loop().time(),
    }

    await websocket_manager.connection_manager.send_message(connection_id, response)

    logger.debug(
        f"Notification preference updated for {connection_id}: {notification_type}={enabled}"
    )


async def handle_ping(connection_id: str, message: Dict[str, Any]):
    """
    Handle ping/pong for connection health
    """
    response = {
        "type": "pong",
        "timestamp": asyncio.get_event_loop().time(),
        "original_timestamp": message.get("timestamp"),
    }

    await websocket_manager.connection_manager.send_message(connection_id, response)


async def handle_agent_status_request(connection_id: str, message: Dict[str, Any]):
    """
    Handle agent status requests
    """
    agent_id = message.get("agent_id")

    from src.config.agent_registry import AgentRegistry

    agent_registry = AgentRegistry()

    if agent_id:
        # Request for specific agent
        agent = agent_registry.get_agent_by_id(agent_id)
        if agent:
            response = {
                "type": "agent_status",
                "agent_id": agent_id,
                "status": agent.state.status,
                "last_activity": agent.state.last_activity.isoformat(),
                "capabilities": agent.capabilities,
                "timestamp": asyncio.get_event_loop().time(),
            }
        else:
            response = {
                "type": "error",
                "error": f"Agent {agent_id} not found",
                "timestamp": asyncio.get_event_loop().time(),
            }
    else:
        # Request for all agents
        agents = agent_registry.get_all_agents()
        agent_statuses = []

        for agent in agents:
            agent_statuses.append(
                {
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "role": agent.role.value,
                    "status": agent.state.status,
                    "last_activity": agent.state.last_activity.isoformat(),
                }
            )

        response = {
            "type": "agent_statuses",
            "agents": agent_statuses,
            "timestamp": asyncio.get_event_loop().time(),
        }

    await websocket_manager.connection_manager.send_message(connection_id, response)


# Register all handlers
websocket_manager.register_handler("agent_chat", handle_agent_chat)
websocket_manager.register_handler("system_updates", handle_system_updates)
websocket_manager.register_handler("notifications", handle_notifications)
websocket_manager.register_handler("ping", handle_ping)
websocket_manager.register_handler("agent_status_request", handle_agent_status_request)
