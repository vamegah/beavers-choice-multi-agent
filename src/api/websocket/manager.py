"""
WebSocket connection manager
"""

import asyncio
import json
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket, WebSocketDisconnect

from src.config.logging import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections
    """

    def __init__(self):
        # active_connections: {connection_id: {"websocket": WebSocket, "user_id": str, "topics": Set[str]}}
        self.active_connections: Dict[str, Dict[str, Any]] = {}

    async def connect(self, websocket: WebSocket, connection_id: str, user_id: str):
        """
        Accept WebSocket connection
        """
        await websocket.accept()

        self.active_connections[connection_id] = {
            "websocket": websocket,
            "user_id": user_id,
            "topics": set(),
            "connected_at": asyncio.get_event_loop().time(),
        }

        logger.info(f"WebSocket connected: {connection_id} for user {user_id}")

    def disconnect(self, connection_id: str):
        """
        Remove WebSocket connection
        """
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
            logger.info(f"WebSocket disconnected: {connection_id}")

    async def send_message(self, connection_id: str, message: Dict[str, Any]):
        """
        Send message to specific connection
        """
        if connection_id in self.active_connections:
            try:
                websocket = self.active_connections[connection_id]["websocket"]
                await websocket.send_json(message)
                return True
            except Exception as e:
                logger.error(f"Failed to send message to {connection_id}: {e}")
                self.disconnect(connection_id)
        return False

    async def broadcast(self, message: Dict[str, Any], topic: Optional[str] = None):
        """
        Broadcast message to all connections or connections subscribed to a topic
        """
        disconnected = []

        for connection_id, connection_info in self.active_connections.items():
            if topic is None or topic in connection_info["topics"]:
                try:
                    await connection_info["websocket"].send_json(message)
                except Exception as e:
                    logger.error(f"Failed to broadcast to {connection_id}: {e}")
                    disconnected.append(connection_id)

        # Clean up disconnected clients
        for connection_id in disconnected:
            self.disconnect(connection_id)

    def subscribe(self, connection_id: str, topic: str):
        """
        Subscribe connection to a topic
        """
        if connection_id in self.active_connections:
            self.active_connections[connection_id]["topics"].add(topic)
            logger.debug(f"Connection {connection_id} subscribed to topic: {topic}")
            return True
        return False

    def unsubscribe(self, connection_id: str, topic: str):
        """
        Unsubscribe connection from a topic
        """
        if connection_id in self.active_connections:
            self.active_connections[connection_id]["topics"].discard(topic)
            logger.debug(f"Connection {connection_id} unsubscribed from topic: {topic}")
            return True
        return False

    def get_connection_info(self, connection_id: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a connection
        """
        return self.active_connections.get(connection_id)

    def get_connections_by_user(self, user_id: str) -> Dict[str, Dict[str, Any]]:
        """
        Get all connections for a user
        """
        return {
            conn_id: info
            for conn_id, info in self.active_connections.items()
            if info["user_id"] == user_id
        }

    async def heartbeat(self, connection_id: str):
        """
        Send heartbeat to keep connection alive
        """
        message = {
            "type": "heartbeat",
            "timestamp": asyncio.get_event_loop().time(),
            "connection_id": connection_id,
        }
        return await self.send_message(connection_id, message)


class WebSocketManager:
    """
    Main WebSocket manager for the application
    """

    def __init__(self):
        self.connection_manager = ConnectionManager()
        self.message_handlers = {}

    async def handle_connection(
        self, websocket: WebSocket, connection_id: str, user_id: str
    ):
        """
        Handle a new WebSocket connection
        """
        await self.connection_manager.connect(websocket, connection_id, user_id)

        try:
            while True:
                # Receive message
                data = await websocket.receive_text()

                try:
                    message = json.loads(data)
                    await self.process_message(connection_id, message)

                except json.JSONDecodeError:
                    await self.send_error(connection_id, "Invalid JSON message")

        except WebSocketDisconnect:
            self.connection_manager.disconnect(connection_id)
        except Exception as e:
            logger.error(f"WebSocket error for {connection_id}: {e}")
            self.connection_manager.disconnect(connection_id)

    async def process_message(self, connection_id: str, message: Dict[str, Any]):
        """
        Process incoming WebSocket message
        """
        message_type = message.get("type")

        if message_type in self.message_handlers:
            try:
                await self.message_handlers[message_type](connection_id, message)
            except Exception as e:
                logger.error(f"Error handling message type {message_type}: {e}")
                await self.send_error(
                    connection_id, f"Error processing message: {str(e)}"
                )
        else:
            await self.send_error(
                connection_id, f"Unknown message type: {message_type}"
            )

    async def send_error(self, connection_id: str, error_message: str):
        """
        Send error message to connection
        """
        error_response = {
            "type": "error",
            "error": error_message,
            "timestamp": asyncio.get_event_loop().time(),
        }
        await self.connection_manager.send_message(connection_id, error_response)

    def register_handler(self, message_type: str, handler):
        """
        Register message handler
        """
        self.message_handlers[message_type] = handler

    async def send_agent_update(self, agent_id: str, update_data: Dict[str, Any]):
        """
        Send agent update to subscribed connections
        """
        message = {
            "type": "agent_update",
            "agent_id": agent_id,
            "data": update_data,
            "timestamp": asyncio.get_event_loop().time(),
        }
        await self.connection_manager.broadcast(message, topic=f"agent_{agent_id}")

    async def send_system_notification(self, notification: Dict[str, Any]):
        """
        Send system notification to all connections
        """
        message = {
            "type": "system_notification",
            "notification": notification,
            "timestamp": asyncio.get_event_loop().time(),
        }
        await self.connection_manager.broadcast(message)

    async def send_chat_message(
        self, conversation_id: str, message_data: Dict[str, Any]
    ):
        """
        Send chat message to conversation participants
        """
        message = {
            "type": "chat_message",
            "conversation_id": conversation_id,
            "message": message_data,
            "timestamp": asyncio.get_event_loop().time(),
        }
        await self.connection_manager.broadcast(
            message, topic=f"conversation_{conversation_id}"
        )


# Global WebSocket manager instance
websocket_manager = WebSocketManager()
