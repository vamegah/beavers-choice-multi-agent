# src/database/repositories/user_repository.py
"""
User repository for managing user data.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Union

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload

from src.config.logging import get_logger
from src.database.core.models import Agent, Customer, User, UserRole
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class UserRepository:
    """Repository for User operations"""

    def __init__(self, db: Session):
        self.db = db
        self.crud = CRUDBase(User)

    def get_user_by_id(self, user_id: Union[str, uuid.UUID]) -> Optional[User]:
        """Get user by ID"""
        return self.crud.get(self.db, user_id)

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        return self.crud.get_by_field(self.db, "email", email)

    def get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        return self.crud.get_by_field(self.db, "username", username)

    def get_users(
        self,
        skip: int = 0,
        limit: int = 100,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
        company: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[User]:
        """Get users with filtering"""
        try:
            query = self.db.query(User)

            # Apply filters
            if role:
                query = query.filter(User.role == role)

            if is_active is not None:
                query = query.filter(User.is_active == is_active)

            if company:
                query = query.filter(User.company.ilike(f"%{company}%"))

            if search:
                search_conditions = or_(
                    User.email.ilike(f"%{search}%"),
                    User.username.ilike(f"%{search}%"),
                    User.first_name.ilike(f"%{search}%"),
                    User.last_name.ilike(f"%{search}%"),
                    User.company.ilike(f"%{search}%"),
                )
                query = query.filter(search_conditions)

            # Order by created date
            query = query.order_by(User.created_at.desc())

            # Apply pagination
            return query.offset(skip).limit(limit).all()

        except Exception as e:
            logger.error(f"Error getting users: {e}")
            return []

    def create_user(self, user_data: Dict[str, Any]) -> Optional[User]:
        """Create a new user"""
        try:
            # Set default values if not provided
            if "id" not in user_data:
                user_data["id"] = uuid.uuid4()

            if "created_at" not in user_data:
                user_data["created_at"] = datetime.now(timezone.utc)

            if "updated_at" not in user_data:
                user_data["updated_at"] = datetime.now(timezone.utc)

            # Create user
            user = User(**user_data)
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)

            logger.info(f"Created user: {user.email} ({user.id})")
            return user

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating user: {e}")
            return None

    def update_user(
        self, user_id: Union[str, uuid.UUID], update_data: Dict[str, Any]
    ) -> Optional[User]:
        """Update user information"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                logger.warning(f"User not found for update: {user_id}")
                return None

            # Update user
            for key, value in update_data.items():
                if hasattr(user, key) and value is not None:
                    setattr(user, key, value)

            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(user)

            logger.info(f"Updated user: {user.email} ({user.id})")
            return user

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating user {user_id}: {e}")
            return None

    def delete_user(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Delete user (soft delete by setting is_active=False)"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                logger.warning(f"User not found for deletion: {user_id}")
                return False

            # Soft delete
            user.is_active = False
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            logger.info(f"Soft deleted user: {user.email} ({user.id})")
            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error deleting user {user_id}: {e}")
            return False

    def activate_user(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Activate a user account"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            user.is_active = True
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            logger.info(f"Activated user: {user.email} ({user.id})")
            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error activating user {user_id}: {e}")
            return False

    def deactivate_user(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Deactivate a user account"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            user.is_active = False
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            logger.info(f"Deactivated user: {user.email} ({user.id})")
            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error deactivating user {user_id}: {e}")
            return False

    def update_last_login(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Update user's last login timestamp"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            user.last_login = datetime.now(timezone.utc)
            user.failed_login_attempts = 0  # Reset failed attempts on successful login
            self.db.commit()

            return True

        except Exception as e:
            logger.error(f"Error updating last login for user {user_id}: {e}")
            return False

    def increment_failed_login(self, email: str) -> bool:
        """Increment failed login attempts for a user"""
        try:
            user = self.get_user_by_email(email)
            if not user:
                return False

            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            logger.warning(
                f"Incremented failed login attempts for user: {email} (attempt {user.failed_login_attempts})"
            )
            return True

        except Exception as e:
            logger.error(f"Error incrementing failed login for user {email}: {e}")
            return False

    def reset_failed_logins(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Reset failed login attempts"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            user.failed_login_attempts = 0
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            return True

        except Exception as e:
            logger.error(f"Error resetting failed logins for user {user_id}: {e}")
            return False

    def verify_user(self, user_id: Union[str, uuid.UUID]) -> bool:
        """Mark user as verified"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            user.is_verified = True
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            logger.info(f"Verified user: {user.email} ({user.id})")
            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error verifying user {user_id}: {e}")
            return False

    def get_user_with_agents(self, user_id: Union[str, uuid.UUID]) -> Optional[User]:
        """Get user with their associated agents"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            return (
                self.db.query(User)
                .options(joinedload(User.agents))
                .filter(User.id == user_id)
                .first()
            )

        except Exception as e:
            logger.error(f"Error getting user with agents {user_id}: {e}")
            return None

    def get_user_with_customer(self, user_id: Union[str, uuid.UUID]) -> Optional[User]:
        """Get user with their associated customer profile"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            return (
                self.db.query(User)
                .options(joinedload(User.customers))
                .filter(User.id == user_id)
                .first()
            )

        except Exception as e:
            logger.error(f"Error getting user with customer {user_id}: {e}")
            return None

    def get_user_full_profile(
        self, user_id: Union[str, uuid.UUID]
    ) -> Optional[Dict[str, Any]]:
        """Get complete user profile with all associations"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = (
                self.db.query(User)
                .options(
                    joinedload(User.agents),
                    joinedload(User.customers),
                    joinedload(User.orders),
                )
                .filter(User.id == user_id)
                .first()
            )

            if not user:
                return None

            # Build profile dictionary
            profile = {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "role": user.role.value,
                    "company": user.company,
                    "department": user.department,
                    "job_title": user.job_title,
                    "phone": user.phone,
                    "avatar_url": user.avatar_url,
                    "preferences": user.preferences,
                    "settings": user.settings,
                    "is_active": user.is_active,
                    "is_verified": user.is_verified,
                    "last_login": user.last_login.isoformat()
                    if user.last_login
                    else None,
                    "created_at": user.created_at.isoformat(),
                    "updated_at": user.updated_at.isoformat(),
                },
                "agents": [],
                "customer_profile": None,
                "order_count": len(user.orders),
            }

            # Add agents
            for agent in user.agents:
                profile["agents"].append(
                    {
                        "id": str(agent.id),
                        "name": agent.name,
                        "agent_type": agent.agent_type,
                        "status": agent.status.value,
                        "current_task": agent.current_task,
                        "tasks_completed": agent.tasks_completed,
                    }
                )

            # Add customer profile
            if user.customers:
                customer = user.customers
                profile["customer_profile"] = {
                    "id": str(customer.id),
                    "company_name": customer.company_name,
                    "contact_person": customer.contact_person,
                    "email": customer.email,
                    "phone": customer.phone,
                    "status": customer.status,
                    "tier": customer.tier,
                    "total_orders": customer.total_orders,
                    "total_spent": float(customer.total_spent)
                    if customer.total_spent
                    else 0,
                }

            return profile

        except Exception as e:
            logger.error(f"Error getting user full profile {user_id}: {e}")
            return None

    def update_user_preferences(
        self, user_id: Union[str, uuid.UUID], preferences: Dict[str, Any]
    ) -> bool:
        """Update user preferences"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            # Merge preferences
            current_prefs = user.preferences or {}
            current_prefs.update(preferences)
            user.preferences = current_prefs
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating user preferences for {user_id}: {e}")
            return False

    def update_user_settings(
        self, user_id: Union[str, uuid.UUID], settings: Dict[str, Any]
    ) -> bool:
        """Update user settings"""
        try:
            if isinstance(user_id, str):
                user_id = uuid.UUID(user_id)

            user = self.crud.get(self.db, user_id)
            if not user:
                return False

            # Merge settings
            current_settings = user.settings or {}
            current_settings.update(settings)
            user.settings = current_settings
            user.updated_at = datetime.now(timezone.utc)
            self.db.commit()

            return True

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating user settings for {user_id}: {e}")
            return False

    def get_users_by_role(
        self, role: UserRole, skip: int = 0, limit: int = 100
    ) -> List[User]:
        """Get users by role"""
        try:
            return (
                self.db.query(User)
                .filter(User.role == role, User.is_active == True)
                .order_by(User.created_at.desc())
                .offset(skip)
                .limit(limit)
                .all()
            )
        except Exception as e:
            logger.error(f"Error getting users by role {role}: {e}")
            return []

    def get_inactive_users(self, days_inactive: int = 30) -> List[User]:
        """Get users inactive for specified days"""
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_inactive)

            return (
                self.db.query(User)
                .filter(User.is_active == True, User.last_login < cutoff_date)
                .order_by(User.last_login)
                .all()
            )
        except Exception as e:
            logger.error(f"Error getting inactive users: {e}")
            return []

    def search_users(
        self, search_term: str, skip: int = 0, limit: int = 100
    ) -> List[User]:
        """Search users across multiple fields"""
        try:
            return (
                self.db.query(User)
                .filter(
                    User.is_active == True,
                    or_(
                        User.email.ilike(f"%{search_term}%"),
                        User.username.ilike(f"%{search_term}%"),
                        User.first_name.ilike(f"%{search_term}%"),
                        User.last_name.ilike(f"%{search_term}%"),
                        User.company.ilike(f"%{search_term}%"),
                    ),
                )
                .order_by(User.created_at.desc())
                .offset(skip)
                .limit(limit)
                .all()
            )
        except Exception as e:
            logger.error(f"Error searching users for '{search_term}': {e}")
            return []

    def count_users(
        self, role: Optional[UserRole] = None, is_active: Optional[bool] = None
    ) -> int:
        """Count users with optional filters"""
        try:
            query = self.db.query(func.count(User.id))

            if role:
                query = query.filter(User.role == role)

            if is_active is not None:
                query = query.filter(User.is_active == is_active)

            return query.scalar()
        except Exception as e:
            logger.error(f"Error counting users: {e}")
            return 0

    def get_user_stats(self) -> Dict[str, Any]:
        """Get user statistics"""
        try:
            stats = {
                "total_users": self.db.query(func.count(User.id)).scalar(),
                "active_users": self.db.query(func.count(User.id))
                .filter(User.is_active == True)
                .scalar(),
                "verified_users": self.db.query(func.count(User.id))
                .filter(User.is_verified == True)
                .scalar(),
                "by_role": {},
                "recent_registrations": 0,
            }

            # Count by role
            for role in UserRole:
                count = (
                    self.db.query(func.count(User.id))
                    .filter(User.role == role, User.is_active == True)
                    .scalar()
                )
                stats["by_role"][role.value] = count

            # Recent registrations (last 7 days)
            week_ago = datetime.now(timezone.utc) - timedelta(days=7)
            stats["recent_registrations"] = (
                self.db.query(func.count(User.id))
                .filter(User.created_at >= week_ago)
                .scalar()
            )

            return stats

        except Exception as e:
            logger.error(f"Error getting user stats: {e}")
            return {}

    def bulk_update_users(
        self, user_ids: List[Union[str, uuid.UUID]], update_data: Dict[str, Any]
    ) -> int:
        """Bulk update users"""
        try:
            # Convert string IDs to UUID
            uuids = []
            for user_id in user_ids:
                if isinstance(user_id, str):
                    uuids.append(uuid.UUID(user_id))
                else:
                    uuids.append(user_id)

            # Update users
            updated_count = (
                self.db.query(User)
                .filter(User.id.in_(uuids))
                .update(update_data, synchronize_session=False)
            )

            self.db.commit()
            logger.info(f"Bulk updated {updated_count} users")
            return updated_count

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error bulk updating users: {e}")
            return 0
