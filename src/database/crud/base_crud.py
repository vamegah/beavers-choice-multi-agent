# src/database/crud/base_crud.py
"""
Base CRUD operations for all models.
"""
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Generic, List, Optional, Type, TypeVar, Union
from uuid import UUID

from sqlalchemy import and_, asc, desc, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.declarative import DeclarativeMeta, declarative_base
from sqlalchemy.orm import Session

Base = declarative_base()

ModelType = TypeVar("ModelType", bound=DeclarativeMeta)

logger = logging.getLogger(__name__)


class CRUDBase(Generic[ModelType]):
    """Base class for CRUD operations"""

    def __init__(self, model: Type[ModelType]):
        self.model = model

    def get(self, db: Session, id: Union[UUID, str, int]) -> Optional[ModelType]:
        """Get a single record by ID"""
        try:
            return db.query(self.model).filter(self.model.id == id).first()
        except Exception as e:
            logger.error(f"Error getting {self.model.__name__} by id {id}: {e}")
            return None

    def get_multi(
        self,
        db: Session,
        *,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None,
        order_by: Optional[str] = None,
        descending: bool = False,
    ) -> List[ModelType]:
        """Get multiple records with filtering and pagination"""
        try:
            query = db.query(self.model)

            # Apply filters
            if filters:
                for key, value in filters.items():
                    if hasattr(self.model, key):
                        if isinstance(value, list):
                            # Handle list values with IN clause
                            query = query.filter(getattr(self.model, key).in_(value))
                        else:
                            query = query.filter(getattr(self.model, key) == value)

            # Apply ordering
            if order_by and hasattr(self.model, order_by):
                if descending:
                    query = query.order_by(desc(getattr(self.model, order_by)))
                else:
                    query = query.order_by(asc(getattr(self.model, order_by)))

            # Apply pagination
            return query.offset(skip).limit(limit).all()

        except Exception as e:
            logger.error(f"Error getting multiple {self.model.__name__}: {e}")
            return []

    def create(
        self, db: Session, *, obj_in: Union[Dict[str, Any], ModelType]
    ) -> ModelType:
        """Create a new record"""
        try:
            if isinstance(obj_in, dict):
                db_obj = self.model(**obj_in)
            else:
                db_obj = obj_in

            db.add(db_obj)
            db.commit()
            db.refresh(db_obj)

            logger.debug(f"Created {self.model.__name__}: {db_obj.id}")
            return db_obj

        except Exception as e:
            db.rollback()
            logger.error(f"Error creating {self.model.__name__}: {e}")
            raise

    def update(
        self,
        db: Session,
        *,
        db_obj: ModelType,
        obj_in: Union[Dict[str, Any], ModelType],
    ) -> ModelType:
        """Update an existing record"""
        try:
            update_data = obj_in if isinstance(obj_in, dict) else obj_in.dict()

            for field in update_data:
                if hasattr(db_obj, field):
                    setattr(db_obj, field, update_data[field])

            db.add(db_obj)
            db.commit()
            db.refresh(db_obj)

            logger.debug(f"Updated {self.model.__name__}: {db_obj.id}")
            return db_obj

        except Exception as e:
            db.rollback()
            logger.error(f"Error updating {self.model.__name__} {db_obj.id}: {e}")
            raise

    def delete(self, db: Session, *, id: Union[UUID, str, int]) -> bool:
        """Delete a record"""
        try:
            obj = db.query(self.model).filter(self.model.id == id).first()
            if obj:
                db.delete(obj)
                db.commit()
                logger.debug(f"Deleted {self.model.__name__}: {id}")
                return True
            return False
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting {self.model.__name__} {id}: {e}")
            return False

    def exists(self, db: Session, **kwargs) -> bool:
        """Check if a record exists with given criteria"""
        try:
            query = db.query(self.model)
            for key, value in kwargs.items():
                if hasattr(self.model, key):
                    query = query.filter(getattr(self.model, key) == value)
            return query.first() is not None
        except Exception as e:
            logger.error(f"Error checking existence for {self.model.__name__}: {e}")
            return False

    def count(self, db: Session, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count records with optional filters"""
        try:
            query = db.query(self.model)

            if filters:
                for key, value in filters.items():
                    if hasattr(self.model, key):
                        if isinstance(value, list):
                            query = query.filter(getattr(self.model, key).in_(value))
                        else:
                            query = query.filter(getattr(self.model, key) == value)

            return query.count()
        except Exception as e:
            logger.error(f"Error counting {self.model.__name__}: {e}")
            return 0

    def search(
        self,
        db: Session,
        *,
        search_term: str,
        search_fields: List[str],
        skip: int = 0,
        limit: int = 100,
    ) -> List[ModelType]:
        """Search records across multiple fields"""
        try:
            query = db.query(self.model)

            # Build OR conditions for search
            conditions = []
            for field in search_fields:
                if hasattr(self.model, field):
                    conditions.append(
                        getattr(self.model, field).ilike(f"%{search_term}%")
                    )

            if conditions:
                query = query.filter(or_(*conditions))

            return query.offset(skip).limit(limit).all()

        except Exception as e:
            logger.error(f"Error searching {self.model.__name__}: {e}")
            return []


class BaseRepository:
    """Base repository with common operations"""

    def __init__(self, db: Session):
        self.db = db

    def get_session(self) -> Session:
        """Get database session"""
        return self.db

    def commit(self):
        """Commit transaction"""
        try:
            self.db.commit()
        except SQLAlchemyError as e:
            self.db.rollback()
            logger.error(f"Error committing transaction: {e}")
            raise

    def rollback(self):
        """Rollback transaction"""
        self.db.rollback()

    def refresh(self, obj: ModelType):
        """Refresh object from database"""
        self.db.refresh(obj)

    def flush(self):
        """Flush pending changes"""
        self.db.flush()
