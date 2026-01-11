"""
Authentication and authorization management
"""

import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jwt.exceptions import InvalidTokenError, ExpiredSignatureError

from src.config.settings import settings
from src.core.exceptions import AuthenticationException
from src.database.repositories.user_repository import UserRepository
from src.config.logging import get_logger

logger = get_logger(__name__)

security = HTTPBearer()


class AuthManager:
    """
    Manages authentication and authorization
    """

    def __init__(self):
        self.secret_key = settings.SECRET_KEY
        self.algorithm = settings.JWT_ALGORITHM
        self.access_token_expire_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES
        self.user_repo = UserRepository()

        # Role-based access control
        self.role_permissions = {
            "admin": ["*"],
            "sales_manager": [
                "sales:read",
                "sales:write",
                "agents:read",
                "customers:read",
                "customers:write",
            ],
            "sales_agent": ["sales:read", "sales:write", "customers:read"],
            "support_agent": ["support:read", "support:write", "customers:read"],
            "viewer": ["sales:read", "customers:read"],
        }

    async def authenticate_user(
        self, username: str, password: str
    ) -> Optional[Dict[str, Any]]:
        """
        Authenticate user with username and password
        """
        try:
            # Get user from database
            user = await self.user_repo.get_user_by_username(username)
            if not user:
                return None

            # Verify password
            if not self._verify_password(password, user["password_hash"]):
                return None

            # Remove sensitive data
            user.pop("password_hash", None)

            return user

        except Exception as e:
            logger.error(f"Authentication error for user {username}: {e}")
            return None

    def create_access_token(
        self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None
    ) -> str:
        """
        Create JWT access token
        """
        to_encode = data.copy()

        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                minutes=self.access_token_expire_minutes
            )

        to_encode.update(
            {"exp": expire, "iat": datetime.now(timezone.utc), "type": "access"}
        )

        encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)

        return encoded_jwt

    def decode_token(self, token: str) -> Dict[str, Any]:
        """
        Decode and validate JWT token
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])

            # Check token type
            if payload.get("type") != "access":
                raise AuthenticationException("Invalid token type")

            return payload

        except ExpiredSignatureError:
            raise AuthenticationException("Token has expired")
        except InvalidTokenError as e:
            raise AuthenticationException(f"Invalid token: {str(e)}")

    def hash_password(self, password: str) -> str:
        """
        Hash password using bcrypt
        """
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
        return hashed.decode("utf-8")

    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify password against hash
        """
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )

    def check_permission(
        self,
        user_role: str,
        required_permission: str,
        resource_id: Optional[str] = None,
    ) -> bool:
        """
        Check if user has required permission
        """
        if user_role not in self.role_permissions:
            return False

        permissions = self.role_permissions[user_role]

        # Admin has all permissions
        if "*" in permissions:
            return True

        # Check specific permission
        return required_permission in permissions


# Dependency for protected routes
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> Dict[str, Any]:
    """
    Dependency to get current authenticated user
    """
    auth_manager = AuthManager()

    try:
        payload = auth_manager.decode_token(credentials.credentials)
        user_id = payload.get("sub")

        if user_id is None:
            raise AuthenticationException("Invalid token payload")

        # Get user from database
        user_repo = UserRepository()
        user = await user_repo.get_user_by_id(user_id)

        if user is None:
            raise AuthenticationException("User not found")

        # Add token payload to user
        user["token_payload"] = payload

        return user

    except AuthenticationException as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )


# Permission dependency
def require_permission(permission: str):
    """
    Decorator-like function for permission checking
    """

    async def permission_dependency(
        current_user: Dict[str, Any] = Depends(get_current_user),
    ):
        auth_manager = AuthManager()
        user_role = current_user.get("role", "viewer")

        if not auth_manager.check_permission(user_role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required: {permission}",
            )

        return current_user

    return permission_dependency


# Optional dependency for public routes with optional auth
async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        security, use_cache=False
    )
) -> Optional[Dict[str, Any]]:
    """
    Dependency that returns user if authenticated, None otherwise
    """
    if not credentials:
        return None

    try:
        return await get_current_user(credentials)
    except:
        return None
