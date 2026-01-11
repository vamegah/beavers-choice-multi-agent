# src/state_management/manager/session_manager.py
"""
Session Manager for handling user/agent interaction sessions.
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.domain.message import Message
from src.core.exceptions import SessionError
from src.state_management.store.state_store import StateStore

logger = get_logger(__name__)


class Session:
    """Represents a user/agent interaction session"""

    def __init__(
        self,
        session_id: str,
        user_id: Optional[str] = None,
        agent_ids: Optional[List[str]] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        self.session_id = session_id
        self.user_id = user_id
        self.agent_ids = agent_ids or []
        self.context = context or {}
        self.created_at = datetime.now(timezone.utc)
        self.last_activity = self.created_at
        self.status = "active"  # active, paused, completed, terminated
        self.metadata: Dict[str, Any] = {}

    def update_activity(self):
        """Update last activity timestamp"""
        self.last_activity = datetime.now(timezone.utc)

    def add_agent(self, agent_id: str):
        """Add agent to session"""
        if agent_id not in self.agent_ids:
            self.agent_ids.append(agent_id)

    def remove_agent(self, agent_id: str):
        """Remove agent from session"""
        if agent_id in self.agent_ids:
            self.agent_ids.remove(agent_id)

    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary"""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "agent_ids": self.agent_ids,
            "context": self.context,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "status": self.status,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Session":
        """Create session from dictionary"""
        session = cls(
            session_id=data["session_id"],
            user_id=data.get("user_id"),
            agent_ids=data.get("agent_ids", []),
            context=data.get("context", {}),
        )
        session.created_at = datetime.fromisoformat(data["created_at"])
        session.last_activity = datetime.fromisoformat(data["last_activity"])
        session.status = data.get("status", "active")
        session.metadata = data.get("metadata", {})
        return session


class SessionManager:
    """
    Manages user sessions across multiple agents and interactions.
    Supports session persistence, timeouts, and context management.
    """

    def __init__(self, state_store: StateStore, session_timeout: int = 1800):
        self.state_store = state_store
        self.session_timeout = session_timeout  # seconds
        self.active_sessions: Dict[str, Session] = {}
        self.session_cleanup_task = None

    async def initialize(self):
        """Initialize session manager"""
        if not self.state_store.connected:
            await self.state_store.connect()

        # Start session cleanup task
        self.session_cleanup_task = asyncio.create_task(
            self._cleanup_expired_sessions()
        )
        logger.info("Session Manager initialized")

    async def shutdown(self):
        """Shutdown session manager"""
        if self.session_cleanup_task:
            self.session_cleanup_task.cancel()
            try:
                await self.session_cleanup_task
            except asyncio.CancelledError:
                pass

        logger.info("Session Manager shutdown")

    async def create_session(
        self,
        user_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Session:
        """Create a new session"""
        try:
            session_id = f"session_{uuid.uuid4().hex[:16]}"
            session = Session(session_id, user_id, context=context)

            if metadata:
                session.metadata = metadata

            # Store in memory and persistent store
            self.active_sessions[session_id] = session
            await self.state_store.save_session(
                session_id, session.to_dict(), ttl=self.session_timeout
            )

            logger.info(f"Created session: {session_id} for user: {user_id}")
            return session

        except Exception as e:
            logger.error(f"Failed to create session: {e}")
            raise SessionError(f"Failed to create session: {e}")

    async def get_session(self, session_id: str) -> Optional[Session]:
        """Get session by ID"""
        try:
            # Check memory first
            if session_id in self.active_sessions:
                session = self.active_sessions[session_id]
                session.update_activity()
                return session

            # Load from persistent store
            session_data = await self.state_store.get_session(session_id)
            if session_data:
                session = Session.from_dict(session_data)
                self.active_sessions[session_id] = session
                session.update_activity()
                return session

            return None

        except Exception as e:
            logger.error(f"Failed to get session {session_id}: {e}")
            return None

    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session properties"""
        try:
            session = await self.get_session(session_id)
            if not session:
                raise SessionError(f"Session {session_id} not found")

            # Apply updates
            for key, value in updates.items():
                if hasattr(session, key):
                    setattr(session, key, value)
                else:
                    session.metadata[key] = value

            session.update_activity()

            # Update stores
            self.active_sessions[session_id] = session
            await self.state_store.save_session(
                session_id, session.to_dict(), ttl=self.session_timeout
            )

            logger.debug(f"Updated session: {session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update session {session_id}: {e}")
            return False

    async def add_agent_to_session(self, session_id: str, agent_id: str) -> bool:
        """Add agent to session"""
        try:
            session = await self.get_session(session_id)
            if not session:
                raise SessionError(f"Session {session_id} not found")

            session.add_agent(agent_id)
            session.update_activity()

            # Update stores
            self.active_sessions[session_id] = session
            await self.state_store.save_session(
                session_id, session.to_dict(), ttl=self.session_timeout
            )

            logger.debug(f"Added agent {agent_id} to session {session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to add agent to session: {e}")
            return False

    async def remove_agent_from_session(self, session_id: str, agent_id: str) -> bool:
        """Remove agent from session"""
        try:
            session = await self.get_session(session_id)
            if not session:
                raise SessionError(f"Session {session_id} not found")

            session.remove_agent(agent_id)
            session.update_activity()

            # Update stores
            self.active_sessions[session_id] = session
            await self.state_store.save_session(
                session_id, session.to_dict(), ttl=self.session_timeout
            )

            logger.debug(f"Removed agent {agent_id} from session {session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to remove agent from session: {e}")
            return False

    async def end_session(self, session_id: str) -> bool:
        """End a session"""
        try:
            session = await self.get_session(session_id)
            if not session:
                return False

            session.status = "completed"
            session.update_activity()

            # Remove from memory, keep in persistent store with shorter TTL
            if session_id in self.active_sessions:
                del self.active_sessions[session_id]

            await self.state_store.save_session(
                session_id,
                session.to_dict(),
                ttl=300,  # Keep for 5 minutes after ending
            )

            logger.info(f"Ended session: {session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to end session {session_id}: {e}")
            return False

    async def get_user_sessions(
        self, user_id: str, include_inactive: bool = False
    ) -> List[Session]:
        """Get all sessions for a user"""
        try:
            sessions = []

            # Check active sessions in memory
            for session in self.active_sessions.values():
                if session.user_id == user_id:
                    if include_inactive or session.status == "active":
                        sessions.append(session)

            # Query persistent store for sessions not in memory
            # This ensures we get all user sessions, including recently expired ones
            try:
                # Get all session keys for this user from the state store
                stored_session_data = await self.state_store.get_user_sessions(user_id)

                if stored_session_data:
                    for session_data in stored_session_data:
                        session_id = session_data.get("session_id")

                        # Skip if already loaded from active sessions
                        if session_id in self.active_sessions:
                            continue

                        # Convert to Session object
                        session = Session.from_dict(session_data)

                        # Filter by status if needed
                        if include_inactive or session.status == "active":
                            sessions.append(session)

            except AttributeError:
                # If state_store doesn't have get_user_sessions method,
                # fall back to memory-only search
                logger.warning(
                    f"StateStore does not support get_user_sessions, "
                    f"returning memory-only results for user {user_id}"
                )

            # Sort by last activity (most recent first)
            sessions.sort(key=lambda s: s.last_activity, reverse=True)

            logger.debug(
                f"Found {len(sessions)} sessions for user {user_id} "
                f"(include_inactive={include_inactive})"
            )

            return sessions

        except Exception as e:
            logger.error(f"Failed to get sessions for user {user_id}: {e}")
            return []

    async def get_active_sessions_count(self) -> int:
        """Get count of active sessions"""
        return len([s for s in self.active_sessions.values() if s.status == "active"])

    async def _cleanup_expired_sessions(self):
        """Background task to cleanup expired sessions"""
        while True:
            try:
                await asyncio.sleep(60)  # Run every minute

                now = datetime.now(timezone.utc)
                expired_sessions = []

                for session_id, session in list(self.active_sessions.items()):
                    timeout = timedelta(seconds=self.session_timeout)
                    if now - session.last_activity > timeout:
                        expired_sessions.append(session_id)

                for session_id in expired_sessions:
                    session = self.active_sessions[session_id]
                    session.status = "timeout"

                    # Update in persistent store
                    await self.state_store.save_session(
                        session_id,
                        session.to_dict(),
                        ttl=300,  # Keep for 5 minutes after timeout
                    )

                    # Remove from memory
                    del self.active_sessions[session_id]

                    logger.info(f"Session timed out: {session_id}")

                if expired_sessions:
                    logger.debug(f"Cleaned up {len(expired_sessions)} expired sessions")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Session cleanup error: {e}")
                await asyncio.sleep(60)

    async def get_session_stats(self) -> Dict[str, Any]:
        """Get session manager statistics"""
        active_sessions = [
            s for s in self.active_sessions.values() if s.status == "active"
        ]

        stats = {
            "total_sessions": len(self.active_sessions),
            "active_sessions": len(active_sessions),
            "session_timeout": self.session_timeout,
            "sessions_by_status": {},
            "agents_per_session": {},
        }

        # Count by status
        for session in self.active_sessions.values():
            status = session.status
            stats["sessions_by_status"][status] = (
                stats["sessions_by_status"].get(status, 0) + 1
            )

            # Track agent distribution
            agent_count = len(session.agent_ids)
            stats["agents_per_session"][agent_count] = (
                stats["agents_per_session"].get(agent_count, 0) + 1
            )

        return stats
