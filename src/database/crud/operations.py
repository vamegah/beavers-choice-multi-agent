# src/database/crud/operations.py
"""
Common database operations and utilities.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple, Type, TypeVar, Union
from uuid import UUID

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, joinedload, load_only

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError
from src.database.core.models import (
    Base,
    Customer,
    Fulfillment,
    FulfillmentEvent,
    FulfillmentItem,
    FulfillmentStatus,
    Order,
    Product,
    Warehouse,
)
from src.database.crud.base_crud import ModelType

logger = get_logger(__name__)


class DatabaseOperations:
    """Advanced database operations"""

    def __init__(self, db: Session):
        self.db = db

    async def create_record(
        db: AsyncSession,
        model: Type[ModelType],
        data: Dict[str, Any],
        commit: bool = True,
    ) -> ModelType:
        """Create a new record."""
        try:
            instance = model(**data)
            db.add(instance)

            if commit:
                await db.commit()
                await db.refresh(instance)

            logger.debug(f"Created {model.__name__}: {instance.id}")
            return instance

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to create {model.__name__}: {e}")
            raise DatabaseError(f"Failed to create {model.__name__}: {str(e)}")

    async def get_record(
        db: AsyncSession, model: Type[ModelType], record_id: Union[UUID, str, int]
    ) -> Optional[ModelType]:
        """Get a record by ID."""
        try:
            query = select(model).where(model.id == record_id)
            result = await db.execute(query)
            return result.scalar_one_or_none()

        except SQLAlchemyError as e:
            logger.error(f"Failed to get {model.__name__} {record_id}: {e}")
            raise DatabaseError(f"Failed to get {model.__name__}: {str(e)}")

    async def get_records(
        db: AsyncSession,
        model: Type[ModelType],
        filters: Optional[Dict[str, Any]] = None,
        skip: int = 0,
        limit: int = 100,
        order_by: Optional[str] = None,
        descending: bool = False,
    ) -> List[ModelType]:
        """Get multiple records with filtering and pagination."""
        try:
            query = select(model)

            if filters:
                filter_conditions = []
                for key, value in filters.items():
                    if hasattr(model, key):
                        if isinstance(value, list):
                            filter_conditions.append(getattr(model, key).in_(value))
                        elif isinstance(value, dict):
                            # Handle operators: {"gt": 10}, {"like": "pattern"}
                            for op, op_value in value.items():
                                if op == "gt":
                                    filter_conditions.append(
                                        getattr(model, key) > op_value
                                    )
                                elif op == "gte":
                                    filter_conditions.append(
                                        getattr(model, key) >= op_value
                                    )
                                elif op == "lt":
                                    filter_conditions.append(
                                        getattr(model, key) < op_value
                                    )
                                elif op == "lte":
                                    filter_conditions.append(
                                        getattr(model, key) <= op_value
                                    )
                                elif op == "like":
                                    filter_conditions.append(
                                        getattr(model, key).like(f"%{op_value}%")
                                    )
                                elif op == "ilike":
                                    filter_conditions.append(
                                        getattr(model, key).ilike(f"%{op_value}%")
                                    )
                                elif op == "in":
                                    filter_conditions.append(
                                        getattr(model, key).in_(op_value)
                                    )
                                elif op == "not_in":
                                    filter_conditions.append(
                                        getattr(model, key).notin_(op_value)
                                    )
                        else:
                            filter_conditions.append(getattr(model, key) == value)

                if filter_conditions:
                    query = query.where(and_(*filter_conditions))

            if order_by and hasattr(model, order_by):
                column = getattr(model, order_by)
                if descending:
                    column = column.desc()
                query = query.order_by(column)
            elif hasattr(model, "created_at"):
                query = query.order_by(model.created_at.desc())

            query = query.offset(skip).limit(limit)

            result = await db.execute(query)
            return result.scalars().all()

        except SQLAlchemyError as e:
            logger.error(f"Failed to get {model.__name__} records: {e}")
            raise DatabaseError(f"Failed to get {model.__name__} records: {str(e)}")

    async def update_record(
        db: AsyncSession,
        model: Type[ModelType],
        record_id: Union[UUID, str, int],
        data: Dict[str, Any],
        commit: bool = True,
    ) -> Optional[ModelType]:
        """Update a record."""
        try:
            # Get the record first
            query = select(model).where(model.id == record_id)
            result = await db.execute(query)
            instance = result.scalar_one_or_none()

            if not instance:
                return None

            # Update fields
            for key, value in data.items():
                if hasattr(instance, key) and value is not None:
                    setattr(instance, key, value)

            if hasattr(instance, "updated_at"):
                instance.updated_at = datetime.now(timezone.utc)

            if commit:
                await db.commit()
                await db.refresh(instance)

            logger.debug(f"Updated {model.__name__}: {record_id}")
            return instance

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to update {model.__name__} {record_id}: {e}")
            raise DatabaseError(f"Failed to update {model.__name__}: {str(e)}")

    async def delete_record(
        db: AsyncSession,
        model: Type[ModelType],
        record_id: Union[UUID, str, int],
        commit: bool = True,
    ) -> bool:
        """Delete a record."""
        try:
            query = select(model).where(model.id == record_id)
            result = await db.execute(query)
            instance = result.scalar_one_or_none()

            if not instance:
                return False

            await db.delete(instance)

            if commit:
                await db.commit()

            logger.debug(f"Deleted {model.__name__}: {record_id}")
            return True

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to delete {model.__name__} {record_id}: {e}")
            raise DatabaseError(f"Failed to delete {model.__name__}: {str(e)}")

    async def bulk_create(
        db: AsyncSession,
        model: Type[ModelType],
        data_list: List[Dict[str, Any]],
        commit: bool = True,
    ) -> List[ModelType]:
        """Bulk create records."""
        try:
            instances = []
            for data in data_list:
                instance = model(**data)
                db.add(instance)
                instances.append(instance)

            if commit:
                await db.commit()
                for instance in instances:
                    await db.refresh(instance)

            logger.debug(f"Bulk created {len(instances)} {model.__name__} records")
            return instances

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to bulk create {model.__name__}: {e}")
            raise DatabaseError(f"Failed to bulk create {model.__name__}: {str(e)}")

    async def bulk_update(
        db: AsyncSession,
        model: Type[ModelType],
        updates: List[Dict[str, Any]],
        commit: bool = True,
    ) -> int:
        """Bulk update records."""
        try:
            updated_count = 0

            for update_data in updates:
                record_id = update_data.pop("id", None)
                if not record_id:
                    continue

                query = select(model).where(model.id == record_id)
                result = await db.execute(query)
                instance = result.scalar_one_or_none()

                if instance:
                    for key, value in update_data.items():
                        if hasattr(instance, key) and value is not None:
                            setattr(instance, key, value)

                    if hasattr(instance, "updated_at"):
                        from datetime import datetime

                        instance.updated_at = datetime.utcnow()

                    updated_count += 1

            if commit and updated_count > 0:
                await db.commit()

            logger.debug(f"Bulk updated {updated_count} {model.__name__} records")
            return updated_count

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to bulk update {model.__name__}: {e}")
            raise DatabaseError(f"Failed to bulk update {model.__name__}: {str(e)}")

    async def execute_query(
        db: AsyncSession, query: Any, params: Optional[Dict[str, Any]] = None
    ) -> Any:
        """Execute a raw SQL query."""
        try:
            result = await db.execute(query, params or {})
            return result

        except SQLAlchemyError as e:
            logger.error(f"Failed to execute query: {e}")
            raise DatabaseError(f"Failed to execute query: {str(e)}")

    async def count_records(
        db: AsyncSession,
        model: Type[ModelType],
        filters: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Count records with optional filters."""
        try:
            query = select(func.count()).select_from(model)

            if filters:
                filter_conditions = []
                for key, value in filters.items():
                    if hasattr(model, key):
                        if isinstance(value, list):
                            filter_conditions.append(getattr(model, key).in_(value))
                        else:
                            filter_conditions.append(getattr(model, key) == value)

                if filter_conditions:
                    query = query.where(and_(*filter_conditions))

            result = await db.execute(query)
            return result.scalar()

        except SQLAlchemyError as e:
            logger.error(f"Failed to count {model.__name__}: {e}")
            raise DatabaseError(f"Failed to count {model.__name__}: {str(e)}")

    async def exists(db: AsyncSession, model: Type[ModelType], **filters) -> bool:
        """Check if a record exists with given filters."""
        try:
            query = select(func.count()).select_from(model).filter_by(**filters)
            result = await db.execute(query)
            count = result.scalar()
            return count > 0

        except SQLAlchemyError as e:
            logger.error(f"Failed to check existence of {model.__name__}: {e}")
            raise DatabaseError(f"Failed to check existence: {str(e)}")

    async def get_or_create(
        db: AsyncSession,
        model: Type[ModelType],
        defaults: Optional[Dict[str, Any]] = None,
        **filters,
    ) -> tuple[ModelType, bool]:
        """Get a record or create it if it doesn't exist."""
        try:
            query = select(model).filter_by(**filters)
            result = await db.execute(query)
            instance = result.scalar_one_or_none()

            if instance:
                return instance, False

            # Create new instance
            create_data = {**filters, **(defaults or {})}
            instance = model(**create_data)
            db.add(instance)
            await db.commit()
            await db.refresh(instance)

            logger.debug(f"Created {model.__name__}: {instance.id}")
            return instance, True

        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Failed to get or create {model.__name__}: {e}")
            raise DatabaseError(f"Failed to get or create {model.__name__}: {str(e)}")

    # ========== Fulfillment Operations ==========

    def get_fulfillment_with_details(
        self, fulfillment_id: UUID
    ) -> Optional[Fulfillment]:
        """Get fulfillment with all related details"""
        try:
            return (
                self.db.query(Fulfillment)
                .options(
                    joinedload(Fulfillment.order),
                    joinedload(Fulfillment.customer),
                    joinedload(Fulfillment.items),
                    joinedload(Fulfillment.events),
                )
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )
        except Exception as e:
            logger.error(f"Error getting fulfillment details {fulfillment_id}: {e}")
            return None

    def calculate_fulfillment_metrics(self, fulfillment: Fulfillment) -> Dict[str, Any]:
        """Calculate fulfillment metrics"""
        try:
            metrics = {}

            if fulfillment.created_at and fulfillment.completed_at:
                total_time = (
                    fulfillment.completed_at - fulfillment.created_at
                ).total_seconds()
                metrics["total_fulfillment_time"] = total_time / 3600  # in hours

            if fulfillment.processing_started_at and fulfillment.completed_at:
                processing_time = (
                    fulfillment.completed_at - fulfillment.processing_started_at
                ).total_seconds()
                metrics["processing_time"] = processing_time / 3600  # in hours

            if fulfillment.picking_started_at and fulfillment.completed_at:
                picking_time = (
                    fulfillment.completed_at - fulfillment.picking_started_at
                ).total_seconds()
                metrics["picking_time"] = picking_time / 3600  # in hours

            if fulfillment.packing_started_at and fulfillment.completed_at:
                packing_time = (
                    fulfillment.completed_at - fulfillment.packing_started_at
                ).total_seconds()
                metrics["packing_time"] = packing_time / 3600  # in hours

            return metrics

        except Exception as e:
            logger.error(f"Error calculating fulfillment metrics: {e}")
            return {}

    # ========== Fulfillment Status Operations ==========

    def get_fulfillments_by_status(
        self,
        status: FulfillmentStatus,
        warehouse_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Fulfillment]:
        """Get fulfillments by status, optionally filtered by warehouse"""
        try:
            query = self.db.query(Fulfillment).filter(Fulfillment.status == status)

            if warehouse_id:
                query = query.filter(Fulfillment.warehouse_id == warehouse_id)

            return (
                query.order_by(Fulfillment.created_at.desc())
                .offset(skip)
                .limit(limit)
                .all()
            )

        except Exception as e:
            logger.error(f"Error getting fulfillments by status {status}: {e}")
            return []

    def update_fulfillment_status(
        self,
        fulfillment_id: UUID,
        new_status: FulfillmentStatus,
        actor_type: str = "system",
        actor_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Tuple[bool, Optional[Fulfillment]]:
        """Update fulfillment status with audit trail"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return False, None

            # Store previous status
            previous_status = fulfillment.status
            fulfillment.previous_status = previous_status
            fulfillment.status = new_status
            fulfillment.status_changed_at = datetime.now(timezone.utc)

            # Update timestamps based on status
            now = datetime.now(timezone.utc)
            if (
                new_status == FulfillmentStatus.PROCESSING
                and not fulfillment.processing_started_at
            ):
                fulfillment.processing_started_at = now
            elif (
                new_status == FulfillmentStatus.PICKING
                and not fulfillment.picking_started_at
            ):
                fulfillment.picking_started_at = now
            elif (
                new_status == FulfillmentStatus.PACKING
                and not fulfillment.packing_started_at
            ):
                fulfillment.packing_started_at = now
            elif new_status == FulfillmentStatus.SHIPPED and not fulfillment.shipped_at:
                fulfillment.shipped_at = now
            elif (
                new_status == FulfillmentStatus.DELIVERED
                and not fulfillment.completed_at
            ):
                fulfillment.completed_at = now

            # Create audit event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type="status_change",
                from_status=previous_status,
                to_status=new_status,
                description=f"Status changed from {previous_status.value} to {new_status.value}",
                actor_type=actor_type,
                actor_id=actor_id,
                metadata={"notes": notes, "timestamp": now.isoformat()},
            )
            self.db.add(event)

            self.db.commit()
            self.db.refresh(fulfillment)

            logger.info(
                f"Updated fulfillment {fulfillment_id} status: {previous_status} -> {new_status}"
            )
            return True, fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating fulfillment status {fulfillment_id}: {e}")
            return False, None

    def assign_fulfillment_to_warehouse(
        self, fulfillment_id: UUID, warehouse_id: str, assigner_id: Optional[str] = None
    ) -> bool:
        """Assign fulfillment to a warehouse"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return False

            # Update warehouse assignment
            fulfillment.warehouse_id = warehouse_id

            # Get warehouse details
            warehouse = (
                self.db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
            )

            if warehouse:
                fulfillment.warehouse_location = warehouse.location

            # Create audit event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type="assignment",
                event_subtype="warehouse_assignment",
                description=f"Assigned to warehouse {warehouse_id}",
                actor_type="system" if not assigner_id else "agent",
                actor_id=assigner_id,
                metadata={
                    "warehouse_id": warehouse_id,
                    "warehouse_name": warehouse.name if warehouse else None,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
            self.db.add(event)

            self.db.commit()

            logger.info(
                f"Assigned fulfillment {fulfillment_id} to warehouse {warehouse_id}"
            )
            return True

        except Exception as e:
            self.db.rollback()
            logger.error(
                f"Error assigning fulfillment {fulfillment_id} to warehouse: {e}"
            )
            return False

    def get_fulfillment_stats(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        warehouse_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get fulfillment statistics"""
        try:
            query = self.db.query(Fulfillment)

            # Apply date filters
            if start_date:
                query = query.filter(Fulfillment.created_at >= start_date)
            if end_date:
                query = query.filter(Fulfillment.created_at <= end_date)
            if warehouse_id:
                query = query.filter(Fulfillment.warehouse_id == warehouse_id)

            # Calculate statistics
            total = query.count()

            # Count by status
            status_counts = {}
            for status in FulfillmentStatus:
                count = query.filter(Fulfillment.status == status).count()
                status_counts[status.value] = count

            # Average fulfillment time
            completed_fulfillments = (
                query.filter(Fulfillment.status == FulfillmentStatus.DELIVERED)
                .filter(Fulfillment.completed_at.isnot(None))
                .filter(Fulfillment.created_at.isnot(None))
            )

            avg_time = None
            if completed_fulfillments.count() > 0:
                # Calculate average time in hours
                time_expr = (
                    func.extract(
                        "epoch", Fulfillment.completed_at - Fulfillment.created_at
                    )
                    / 3600
                )
                avg_time = (
                    self.db.query(func.avg(time_expr))
                    .filter(Fulfillment.status == FulfillmentStatus.DELIVERED)
                    .scalar()
                )

            return {
                "total_fulfillments": total,
                "status_distribution": status_counts,
                "average_fulfillment_time_hours": (
                    round(avg_time, 2) if avg_time else None
                ),
                "time_period": {
                    "start": start_date.isoformat() if start_date else None,
                    "end": end_date.isoformat() if end_date else None,
                },
                "warehouse_filter": warehouse_id,
            }

        except Exception as e:
            logger.error(f"Error getting fulfillment stats: {e}")
            return {}

    # ========== Inventory and Warehouse Operations ==========

    def check_inventory_availability(
        self, product_id: UUID, quantity: int, warehouse_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Check if inventory is available for fulfillment"""
        try:
            query = self.db.query(Product)

            if warehouse_id:
                # If warehouse specified, check that warehouse's inventory
                query = query.filter(
                    Product.id == product_id, Product.warehouse_location == warehouse_id
                )
            else:
                query = query.filter(Product.id == product_id)

            product = query.first()

            if not product:
                return {
                    "available": False,
                    "reason": "product_not_found",
                    "available_quantity": 0,
                    "requested_quantity": quantity,
                }

            # Check stock
            available = product.stock_quantity >= quantity
            backorder_quantity = max(0, quantity - product.stock_quantity)

            return {
                "available": available,
                "product_id": str(product_id),
                "product_name": product.name,
                "product_sku": product.sku,
                "current_stock": product.stock_quantity,
                "requested_quantity": quantity,
                "available_quantity": min(product.stock_quantity, quantity),
                "backorder_quantity": backorder_quantity,
                "warehouse": product.warehouse_location,
                "can_partial_ship": True,  # Business rule
                "reorder_level": product.reorder_level,
                "needs_reorder": product.stock_quantity <= product.reorder_level,
            }

        except Exception as e:
            logger.error(f"Error checking inventory for product {product_id}: {e}")
            return {"available": False, "reason": "error", "error": str(e)}

    def allocate_inventory_for_fulfillment(
        self,
        fulfillment_id: UUID,
        product_id: UUID,
        quantity: int,
        allocator_id: Optional[str] = None,
    ) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Allocate inventory for a fulfillment item"""
        try:
            # Check availability
            availability = self.check_inventory_availability(product_id, quantity)

            if not availability["available"]:
                return False, availability

            # Get the product
            product = self.db.query(Product).filter(Product.id == product_id).first()
            if not product:
                return False, None

            # Update product stock
            product.stock_quantity -= availability["available_quantity"]

            # Create or update fulfillment item
            fulfillment_item = (
                self.db.query(FulfillmentItem)
                .filter(
                    FulfillmentItem.fulfillment_id == fulfillment_id,
                    FulfillmentItem.product_id == product_id,
                )
                .first()
            )

            if fulfillment_item:
                # Update existing item
                fulfillment_item.quantity_shipped += availability["available_quantity"]
                fulfillment_item.quantity_backordered = availability[
                    "backorder_quantity"
                ]
            else:
                # Create new fulfillment item
                fulfillment_item = FulfillmentItem(
                    fulfillment_id=fulfillment_id,
                    product_id=product_id,
                    quantity_ordered=quantity,
                    quantity_shipped=availability["available_quantity"],
                    quantity_backordered=availability["backorder_quantity"],
                    product_name=product.name,
                    product_sku=product.sku,
                    unit_price=product.unit_price,
                    warehouse_location=product.warehouse_location,
                )
                self.db.add(fulfillment_item)

            # Create inventory transaction
            from src.database.core.models import InventoryTransaction

            transaction = InventoryTransaction(
                product_id=product_id,
                warehouse_id=product.warehouse_location,
                transaction_type="shipment",
                quantity=availability["available_quantity"],
                reference_type="fulfillment",
                reference_id=fulfillment_id,
                actor_id=allocator_id or "system",
            )
            self.db.add(transaction)

            # Create audit event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type="inventory",
                event_subtype="allocation",
                description=f"Allocated {availability['available_quantity']} of {product.sku} for fulfillment",
                actor_type="system" if not allocator_id else "agent",
                actor_id=allocator_id,
                metadata={
                    "product_id": str(product_id),
                    "product_sku": product.sku,
                    "requested_quantity": quantity,
                    "allocated_quantity": availability["available_quantity"],
                    "backordered_quantity": availability["backorder_quantity"],
                    "remaining_stock": product.stock_quantity,
                },
            )
            self.db.add(event)

            self.db.commit()

            logger.info(
                f"Allocated inventory for fulfillment {fulfillment_id}: "
                f"{availability['available_quantity']} of {product.sku}"
            )

            return True, availability

        except Exception as e:
            self.db.rollback()
            logger.error(
                f"Error allocating inventory for fulfillment {fulfillment_id}: {e}"
            )
            return False, None

    def get_warehouse_capacity(self, warehouse_id: str) -> Dict[str, Any]:
        """Get warehouse capacity and utilization"""
        try:
            warehouse = (
                self.db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
            )

            if not warehouse:
                return {"warehouse_id": warehouse_id, "error": "warehouse_not_found"}

            # Get active fulfillments in this warehouse
            active_fulfillments = (
                self.db.query(Fulfillment)
                .filter(
                    Fulfillment.warehouse_id == warehouse_id,
                    Fulfillment.status.in_(
                        [
                            FulfillmentStatus.PROCESSING,
                            FulfillmentStatus.PICKING,
                            FulfillmentStatus.PACKING,
                        ]
                    ),
                )
                .count()
            )

            # Get recent shipments
            recent_shipments = (
                self.db.query(Fulfillment)
                .filter(
                    Fulfillment.warehouse_id == warehouse_id,
                    Fulfillment.status == FulfillmentStatus.SHIPPED,
                    Fulfillment.shipped_at
                    >= datetime.now(timezone.utc) - timedelta(days=7),
                )
                .count()
            )

            return {
                "warehouse_id": warehouse.id,
                "warehouse_name": warehouse.name,
                "location": warehouse.location,
                "total_capacity": (
                    float(warehouse.total_capacity)
                    if warehouse.total_capacity
                    else None
                ),
                "used_capacity": (
                    float(warehouse.used_capacity) if warehouse.used_capacity else None
                ),
                "capacity_utilization": (
                    (warehouse.used_capacity / warehouse.total_capacity * 100)
                    if warehouse.total_capacity and warehouse.used_capacity
                    else None
                ),
                "is_active": warehouse.is_active,
                "active_fulfillments": active_fulfillments,
                "recent_shipments_7d": recent_shipments,
                "manager": warehouse.manager,
                "contact": {"phone": warehouse.phone, "email": warehouse.email},
            }

        except Exception as e:
            logger.error(f"Error getting warehouse capacity for {warehouse_id}: {e}")
            return {"warehouse_id": warehouse_id, "error": str(e)}

    # ========== Reporting and Analytics ==========

    def get_fulfillment_performance_metrics(
        self, period_days: int = 30, warehouse_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get fulfillment performance metrics"""
        try:
            end_date = datetime.now(timezone.utc)
            start_date = end_date - timedelta(days=period_days)

            # Base query
            query = self.db.query(Fulfillment).filter(
                Fulfillment.created_at.between(start_date, end_date)
            )

            if warehouse_id:
                query = query.filter(Fulfillment.warehouse_id == warehouse_id)

            # Total fulfillments
            total = query.count()

            # Completed fulfillments
            completed = query.filter(
                Fulfillment.status == FulfillmentStatus.DELIVERED
            ).count()

            # Average time to delivery
            avg_delivery_time = None
            if completed > 0:
                delivery_times = self.db.query(
                    func.extract(
                        "epoch", Fulfillment.completed_at - Fulfillment.created_at
                    )
                    / 3600
                ).filter(
                    Fulfillment.status == FulfillmentStatus.DELIVERED,
                    Fulfillment.created_at.between(start_date, end_date),
                    Fulfillment.completed_at.isnot(None),
                )

                if warehouse_id:
                    delivery_times = delivery_times.filter(
                        Fulfillment.warehouse_id == warehouse_id
                    )

                avg_delivery_time = delivery_times.scalar()

            # On-time delivery rate
            # Assuming standard shipping is 3-5 business days
            # This is a simplified calculation
            on_time_deliveries = 0
            if completed > 0:
                # Get all completed fulfillments with shipping dates
                deliveries = (
                    query.filter(Fulfillment.status == FulfillmentStatus.DELIVERED)
                    .filter(Fulfillment.estimated_delivery.isnot(None))
                    .filter(Fulfillment.actual_delivery.isnot(None))
                    .all()
                )

                for delivery in deliveries:
                    if delivery.actual_delivery <= delivery.estimated_delivery:
                        on_time_deliveries += 1

            on_time_rate = (
                (on_time_deliveries / completed * 100) if completed > 0 else 0
            )

            # Backorder rate
            fulfillment_items = (
                self.db.query(FulfillmentItem)
                .join(Fulfillment)
                .filter(Fulfillment.created_at.between(start_date, end_date))
            )

            if warehouse_id:
                fulfillment_items = fulfillment_items.filter(
                    Fulfillment.warehouse_id == warehouse_id
                )

            total_items = fulfillment_items.count()
            backordered_items = fulfillment_items.filter(
                FulfillmentItem.quantity_backordered > 0
            ).count()

            backorder_rate = (
                (backordered_items / total_items * 100) if total_items > 0 else 0
            )

            return {
                "period": {
                    "start": start_date.isoformat(),
                    "end": end_date.isoformat(),
                    "days": period_days,
                },
                "warehouse": warehouse_id,
                "total_fulfillments": total,
                "completed_fulfillments": completed,
                "completion_rate": (completed / total * 100) if total > 0 else 0,
                "average_delivery_time_hours": (
                    round(avg_delivery_time, 2) if avg_delivery_time else None
                ),
                "on_time_delivery_rate": round(on_time_rate, 2),
                "backorder_rate": round(backorder_rate, 2),
                "metrics": {
                    "total_items": total_items,
                    "backordered_items": backordered_items,
                    "on_time_deliveries": on_time_deliveries,
                },
            }

        except Exception as e:
            logger.error(f"Error getting fulfillment performance metrics: {e}")
            return {
                "error": str(e),
                "period_days": period_days,
                "warehouse_id": warehouse_id,
            }

    def get_pending_fulfillments_by_priority(
        self, warehouse_id: Optional[str] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get pending fulfillments sorted by priority"""
        try:
            query = (
                self.db.query(Fulfillment)
                .filter(
                    Fulfillment.status.in_(
                        [FulfillmentStatus.PENDING, FulfillmentStatus.PROCESSING]
                    )
                )
                .order_by(
                    Fulfillment.priority.desc(),
                    Fulfillment.is_rush_order.desc(),
                    Fulfillment.created_at.asc(),
                )
            )

            if warehouse_id:
                query = query.filter(Fulfillment.warehouse_id == warehouse_id)

            fulfillments = query.limit(limit).all()

            result = []
            for fulfillment in fulfillments:
                result.append(
                    {
                        "id": str(fulfillment.id),
                        "order_id": str(fulfillment.order_id),
                        "customer_id": str(fulfillment.customer_id),
                        "status": fulfillment.status.value,
                        "priority": fulfillment.priority,
                        "is_rush_order": fulfillment.is_rush_order,
                        "created_at": fulfillment.created_at.isoformat(),
                        "warehouse_id": fulfillment.warehouse_id,
                        "items_count": len(fulfillment.items),
                        "estimated_delivery": (
                            fulfillment.estimated_delivery.isoformat()
                            if fulfillment.estimated_delivery
                            else None
                        ),
                    }
                )

            return result

        except Exception as e:
            logger.error(f"Error getting pending fulfillments: {e}")
            return []
