# src/database/repositories/audit_repository.py
"""
Repository for audit log operations.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, asc, desc, func, or_, text
from sqlalchemy.orm import Session, joinedload

from src.config.logging import get_logger
from src.core.exceptions import RepositoryError
from src.database.core.models import Agent, AuditAction, AuditLog, Conversation, User

logger = get_logger(__name__)


class AuditRepository:
    """
    Repository for managing audit logs.
    Provides comprehensive audit trail functionality for the multi-agent system.
    """

    def __init__(self, db_session: Optional[Session] = None):
        self.db_session = db_session

    def set_session(self, db_session: Session):
        """Set database session (for dependency injection)"""
        self.db_session = db_session

    def log_action(
        self,
        action: AuditAction,
        resource_type: str,
        resource_id: str,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        """
        Log an action to the audit trail.

        Args:
            action: The action performed
            resource_type: Type of resource (e.g., 'agent', 'session', 'order')
            resource_id: ID of the resource
            user_id: ID of the user performing the action
            agent_id: ID of the agent performing the action
            details: Additional details about the action
            ip_address: IP address of the requester
            user_agent: User agent string
            status: Status of the action (success, failure, error)
            error_message: Error message if action failed

        Returns:
            Created AuditLog object
        """
        try:
            audit_log = AuditLog(
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                user_id=user_id,
                agent_id=agent_id,
                session_id=session_id,
                conversation_id=conversation_id,
                details=details or {},
                ip_address=ip_address,
                user_agent=user_agent,
                status=status,
                error_message=error_message,
            )

            self.db_session.add(audit_log)
            self.db_session.flush()

            logger.debug(
                f"Audit log created: {action.value} on {resource_type}:{resource_id}"
            )
            return audit_log

        except Exception as e:
            logger.error(f"Failed to log audit action: {e}")
            raise RepositoryError(f"Failed to log audit action: {e}")

    def log_interaction(
        self,
        session_id: str,
        conversation_id: str,
        action: AuditAction,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        """
        Log an interaction within a session/conversation.

        Args:
            session_id: ID of the session
            conversation_id: ID of the conversation
            action: The action performed
            user_id: ID of the user (if applicable)
            agent_id: ID of the agent (if applicable)
            details: Additional details about the interaction
            status: Status of the interaction (success, failure, error)
            error_message: Error message if interaction failed

        Returns:
            Created AuditLog object
        """
        return self.log_action(
            action=action,
            resource_type="interaction",
            resource_id=conversation_id,
            user_id=user_id,
            agent_id=agent_id,
            session_id=session_id,
            conversation_id=conversation_id,
            details=details,
            status=status,
            error_message=error_message,
        )

    def log_agent_action(
        self,
        agent_id: str,
        action: AuditAction,
        resource_type: str,
        resource_id: str,
        details: Optional[Dict[str, Any]] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        """Log an action performed by an agent"""
        return self.log_action(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            agent_id=agent_id,
            details=details,
            status=status,
            error_message=error_message,
        )

    def log_user_action(
        self,
        user_id: str,
        action: AuditAction,
        resource_type: str,
        resource_id: str,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        """Log an action performed by a user"""
        return self.log_action(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            error_message=error_message,
        )

    def get_by_id(self, audit_id: int) -> Optional[AuditLog]:
        """Get audit log by ID"""
        try:
            return (
                self.db_session.query(AuditLog).filter(AuditLog.id == audit_id).first()
            )
        except Exception as e:
            logger.error(f"Failed to get audit log by ID {audit_id}: {e}")
            return None

    def get_by_resource(
        self, resource_type: str, resource_id: str, limit: int = 100, offset: int = 0
    ) -> List[AuditLog]:
        """Get audit logs for a specific resource"""
        try:
            query = (
                self.db_session.query(AuditLog)
                .filter(
                    AuditLog.resource_type == resource_type,
                    AuditLog.resource_id == resource_id,
                )
                .order_by(desc(AuditLog.timestamp))
            )

            return query.offset(offset).limit(limit).all()
        except Exception as e:
            logger.error(
                f"Failed to get audit logs for {resource_type}:{resource_id}: {e}"
            )
            return []

    def get_by_agent(
        self,
        agent_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditLog]:
        """Get audit logs for a specific agent"""
        try:
            query = self.db_session.query(AuditLog).filter(
                AuditLog.agent_id == agent_id
            )

            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            return (
                query.order_by(desc(AuditLog.timestamp))
                .offset(offset)
                .limit(limit)
                .all()
            )
        except Exception as e:
            logger.error(f"Failed to get audit logs for agent {agent_id}: {e}")
            return []

    def get_by_user(
        self,
        user_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditLog]:
        """Get audit logs for a specific user"""
        try:
            query = self.db_session.query(AuditLog).filter(AuditLog.user_id == user_id)

            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            return (
                query.order_by(desc(AuditLog.timestamp))
                .offset(offset)
                .limit(limit)
                .all()
            )
        except Exception as e:
            logger.error(f"Failed to get audit logs for user {user_id}: {e}")
            return []

    def search(
        self,
        search_filters: Dict[str, Any],
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
        sort_by: str = "timestamp",
        sort_order: str = "desc",
    ) -> Tuple[List[AuditLog], int]:
        """
        Search audit logs with filters.

        Args:
            search_filters: Dictionary of filters (resource_type, action, status, etc.)
            start_date: Start date for filtering
            end_date: End date for filtering
            limit: Maximum number of results
            offset: Result offset
            sort_by: Field to sort by
            sort_order: Sort order (asc/desc)

        Returns:
            Tuple of (audit_logs, total_count)
        """
        try:
            query = self.db_session.query(AuditLog)

            # Apply filters
            if search_filters.get("resource_type"):
                query = query.filter(
                    AuditLog.resource_type == search_filters["resource_type"]
                )
            if search_filters.get("action"):
                query = query.filter(AuditLog.action == search_filters["action"])
            if search_filters.get("status"):
                query = query.filter(AuditLog.status == search_filters["status"])
            if search_filters.get("user_id"):
                query = query.filter(AuditLog.user_id == search_filters["user_id"])
            if search_filters.get("agent_id"):
                query = query.filter(AuditLog.agent_id == search_filters["agent_id"])
            if search_filters.get("resource_id"):
                query = query.filter(
                    AuditLog.resource_id == search_filters["resource_id"]
                )

            # Apply date filters
            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            # Get total count
            total_count = query.count()

            # Apply sorting
            if sort_by == "timestamp":
                order_clause = (
                    desc(AuditLog.timestamp)
                    if sort_order == "desc"
                    else asc(AuditLog.timestamp)
                )
            elif sort_by == "id":
                order_clause = (
                    desc(AuditLog.id) if sort_order == "desc" else asc(AuditLog.id)
                )
            else:
                order_clause = desc(AuditLog.timestamp)

            query = query.order_by(order_clause)

            # Apply pagination
            audit_logs = query.offset(offset).limit(limit).all()

            return audit_logs, total_count

        except Exception as e:
            logger.error(f"Failed to search audit logs: {e}")
            return [], 0

    def get_activity_summary(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get activity summary statistics"""
        try:
            if not start_date:
                start_date = datetime.now(timezone.utc) - timedelta(days=7)
            if not end_date:
                end_date = datetime.now(timezone.utc)

            # Base query
            query = self.db_session.query(AuditLog).filter(
                AuditLog.timestamp >= start_date, AuditLog.timestamp <= end_date
            )

            # Total activities
            total_activities = query.count()

            # Activities by action
            actions_query = (
                self.db_session.query(AuditLog.action, func.count(AuditLog.id))
                .filter(
                    AuditLog.timestamp >= start_date, AuditLog.timestamp <= end_date
                )
                .group_by(AuditLog.action)
                .all()
            )

            activities_by_action = {
                action.value: count for action, count in actions_query
            }

            # Activities by resource type
            resources_query = (
                self.db_session.query(AuditLog.resource_type, func.count(AuditLog.id))
                .filter(
                    AuditLog.timestamp >= start_date, AuditLog.timestamp <= end_date
                )
                .group_by(AuditLog.resource_type)
                .all()
            )

            activities_by_resource = dict(resources_query)

            # Activities by status
            status_query = (
                self.db_session.query(AuditLog.status, func.count(AuditLog.id))
                .filter(
                    AuditLog.timestamp >= start_date, AuditLog.timestamp <= end_date
                )
                .group_by(AuditLog.status)
                .all()
            )

            activities_by_status = dict(status_query)

            # Top agents by activity
            top_agents_query = (
                self.db_session.query(
                    AuditLog.agent_id, func.count(AuditLog.id).label("activity_count")
                )
                .filter(
                    AuditLog.timestamp >= start_date,
                    AuditLog.timestamp <= end_date,
                    AuditLog.agent_id.isnot(None),
                )
                .group_by(AuditLog.agent_id)
                .order_by(desc("activity_count"))
                .limit(10)
                .all()
            )

            top_agents = [
                {"agent_id": agent_id, "activity_count": count}
                for agent_id, count in top_agents_query
            ]

            # Top users by activity
            top_users_query = (
                self.db_session.query(
                    AuditLog.user_id, func.count(AuditLog.id).label("activity_count")
                )
                .filter(
                    AuditLog.timestamp >= start_date,
                    AuditLog.timestamp <= end_date,
                    AuditLog.user_id.isnot(None),
                )
                .group_by(AuditLog.user_id)
                .order_by(desc("activity_count"))
                .limit(10)
                .all()
            )

            top_users = [
                {"user_id": user_id, "activity_count": count}
                for user_id, count in top_users_query
            ]

            # Hourly activity distribution
            hourly_query = (
                self.db_session.query(
                    func.extract("hour", AuditLog.timestamp).label("hour"),
                    func.count(AuditLog.id).label("count"),
                )
                .filter(
                    AuditLog.timestamp >= start_date, AuditLog.timestamp <= end_date
                )
                .group_by("hour")
                .order_by("hour")
                .all()
            )

            hourly_distribution = {
                int(hour): int(count) for hour, count in hourly_query
            }

            summary = {
                "period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                },
                "total_activities": total_activities,
                "activities_by_action": activities_by_action,
                "activities_by_resource": activities_by_resource,
                "activities_by_status": activities_by_status,
                "top_agents": top_agents,
                "top_users": top_users,
                "hourly_distribution": hourly_distribution,
                "error_rate": activities_by_status.get("error", 0) / total_activities
                if total_activities > 0
                else 0,
            }

            return summary

        except Exception as e:
            logger.error(f"Failed to get activity summary: {e}")
            return {"error": str(e)}

    def get_agent_activity_timeline(
        self, agent_id: str, days: int = 7
    ) -> List[Dict[str, Any]]:
        """Get agent activity timeline"""
        try:
            end_date = datetime.now(timezone.utc)
            start_date = end_date - timedelta(days=days)

            query = (
                self.db_session.query(
                    func.date(AuditLog.timestamp).label("date"),
                    AuditLog.action,
                    func.count(AuditLog.id).label("count"),
                )
                .filter(
                    AuditLog.agent_id == agent_id,
                    AuditLog.timestamp >= start_date,
                    AuditLog.timestamp <= end_date,
                )
                .group_by("date", AuditLog.action)
                .order_by("date")
                .all()
            )

            # Transform to timeline format
            timeline = []
            for date, action, count in query:
                timeline.append(
                    {
                        "date": date.isoformat()
                        if hasattr(date, "isoformat")
                        else str(date),
                        "action": action.value,
                        "count": count,
                    }
                )

            return timeline

        except Exception as e:
            logger.error(f"Failed to get agent activity timeline: {e}")
            return []

    def get_error_logs(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[AuditLog]:
        """Get audit logs with errors"""
        try:
            query = self.db_session.query(AuditLog).filter(
                or_(
                    AuditLog.status == "error",
                    AuditLog.status == "failure",
                    AuditLog.error_message.isnot(None),
                )
            )

            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            return query.order_by(desc(AuditLog.timestamp)).limit(limit).all()
        except Exception as e:
            logger.error(f"Failed to get error logs: {e}")
            return []

    def cleanup_old_logs(self, retention_days: int = 90) -> int:
        """Clean up audit logs older than retention period"""
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=retention_days)

            # Count logs to be deleted
            count_query = self.db_session.query(func.count(AuditLog.id)).filter(
                AuditLog.timestamp < cutoff_date
            )
            delete_count = count_query.scalar()

            # Delete logs
            delete_query = self.db_session.query(AuditLog).filter(
                AuditLog.timestamp < cutoff_date
            )
            delete_query.delete(synchronize_session=False)

            self.db_session.commit()

            logger.info(
                f"Cleaned up {delete_count} audit logs older than {retention_days} days"
            )
            return delete_count

        except Exception as e:
            self.db_session.rollback()
            logger.error(f"Failed to cleanup old audit logs: {e}")
            return 0

    def export_logs(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        format: str = "json",
    ) -> List[Dict[str, Any]]:
        """Export audit logs in specified format"""
        try:
            query = self.db_session.query(AuditLog)

            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            logs = query.order_by(desc(AuditLog.timestamp)).all()

            # Convert to dictionary format
            export_data = []
            for log in logs:
                log_dict = {
                    "id": log.id,
                    "timestamp": log.timestamp.isoformat(),
                    "action": log.action.value,
                    "resource_type": log.resource_type,
                    "resource_id": log.resource_id,
                    "user_id": log.user_id,
                    "agent_id": log.agent_id,
                    "session_id": log.session_id,
                    "conversation_id": log.conversation_id,
                    "details": log.details,
                    "ip_address": log.ip_address,
                    "user_agent": log.user_agent,
                    "status": log.status,
                    "error_message": log.error_message,
                }
                export_data.append(log_dict)

            return export_data

        except Exception as e:
            logger.error(f"Failed to export audit logs: {e}")
            return []

    def get_audit_stats(self) -> Dict[str, Any]:
        """Get audit repository statistics"""
        try:
            # Total audit logs
            total_logs = self.db_session.query(func.count(AuditLog.id)).scalar() or 0

            # Logs by day for last 30 days
            thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
            daily_counts = (
                self.db_session.query(
                    func.date(AuditLog.timestamp).label("date"),
                    func.count(AuditLog.id).label("count"),
                )
                .filter(AuditLog.timestamp >= thirty_days_ago)
                .group_by("date")
                .order_by("date")
                .all()
            )

            daily_stats = {str(date): count for date, count in daily_counts}

            # Error rate
            error_count = (
                self.db_session.query(func.count(AuditLog.id))
                .filter(AuditLog.status.in_(["error", "failure"]))
                .scalar()
                or 0
            )

            error_rate = error_count / total_logs if total_logs > 0 else 0

            # Most active resource types
            active_resources = (
                self.db_session.query(
                    AuditLog.resource_type, func.count(AuditLog.id).label("count")
                )
                .group_by(AuditLog.resource_type)
                .order_by(desc("count"))
                .limit(5)
                .all()
            )

            top_resources = [
                {"resource_type": rt, "count": c} for rt, c in active_resources
            ]

            stats = {
                "total_logs": total_logs,
                "error_count": error_count,
                "error_rate": round(error_rate, 4),
                "daily_stats": daily_stats,
                "top_resource_types": top_resources,
                "oldest_log": self.db_session.query(
                    func.min(AuditLog.timestamp)
                ).scalar(),
                "newest_log": self.db_session.query(
                    func.max(AuditLog.timestamp)
                ).scalar(),
            }

            return stats

        except Exception as e:
            logger.error(f"Failed to get audit stats: {e}")
            return {"error": str(e)}

    def get_audit_logs(self) -> List[Dict[str, Any]]:
        """Get all audit logs"""
        try:
            logs = (
                self.db_session.query(AuditLog).order_by(desc(AuditLog.timestamp)).all()
            )
            return [
                {
                    "id": log.id,
                    "timestamp": log.timestamp.isoformat(),
                    "action": log.action.value,
                    "resource_type": log.resource_type,
                    "resource_id": log.resource_id,
                    "user_id": log.user_id,
                    "agent_id": log.agent_id,
                    "session_id": log.session_id,
                    "conversation_id": log.conversation_id,
                    "details": log.details,
                    "ip_address": log.ip_address,
                    "user_agent": log.user_agent,
                    "status": log.status,
                    "error_message": log.error_message,
                }
                for log in logs
            ]
        except Exception as e:
            logger.error(f"Failed to get audit logs: {e}")
            return []
