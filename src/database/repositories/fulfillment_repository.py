# src/database/repositories/fulfillment_repository.py
"""
Repository for fulfillment operations.
Provides business logic layer for fulfillment management.
"""
from ast import Return
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, asc, desc, func, or_
from sqlalchemy.orm import Session, joinedload

from src.config import logging
from src.core.exceptions import RepositoryError
from src.database.core.models import (
    Customer,
    Fulfillment,
    FulfillmentEvent,
    FulfillmentItem,
    FulfillmentStatus,
    Order,
    Product,
    ShippingMethod,
    Warehouse,
)
from src.database.crud.base_crud import CRUDBase
from src.database.crud.operations import DatabaseOperations

logger = logging.get_logger(__name__)


class FulfillmentRepository:
    """
    Repository for fulfillment operations.
    Encapsulates business logic for fulfillment management.
    """

    def __init__(self, db: Session):
        self.db = db
        self.fulfillment_crud = CRUDBase(Fulfillment)
        self.operations = DatabaseOperations(db)

    # ========== Basic CRUD Operations ==========

    def create_fulfillment(
        self,
        order_id: UUID,
        customer_id: UUID,
        shipping_method: ShippingMethod,
        shipping_address: Dict[str, Any],
        warehouse_id: str,
        priority: int = 1,
        is_rush_order: bool = False,
        special_instructions: Optional[str] = None,
        sales_agent_id: Optional[str] = None,
    ) -> Optional[Fulfillment]:
        """Create a new fulfillment record"""
        try:
            # Validate priority
            if not 1 <= priority <= 5:
                raise RepositoryError("Priority must be between 1 and 5")

            # Check if fulfillment already exists for this order
            existing = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.order_id == order_id)
                .first()
            )

            if existing:
                logger.warning(f"Fulfillment already exists for order {order_id}")
                return existing

            # Get customer details
            customer = (
                self.db.query(Customer).filter(Customer.id == customer_id).first()
            )
            if not customer:
                raise RepositoryError(f"Customer {customer_id} not found")

            # Get warehouse details
            warehouse = (
                self.db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
            )
            if not warehouse:
                raise RepositoryError(f"Warehouse {warehouse_id} not found")

            # Create fulfillment
            fulfillment_data = {
                "order_id": order_id,
                "customer_id": customer_id,
                "sales_agent_id": sales_agent_id,
                "status": FulfillmentStatus.PENDING,
                "shipping_method": shipping_method,
                "shipping_address": shipping_address,
                "warehouse_id": warehouse_id,
                "warehouse_location": warehouse.location,
                "priority": priority,
                "is_rush_order": is_rush_order,
                "special_instructions": special_instructions,
                "created_at": datetime.now(timezone.utc),
            }

            fulfillment = Fulfillment(**fulfillment_data)
            self.db.add(fulfillment)

            # Create initial event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment.id,
                event_type="creation",
                description=f"Fulfillment created for order {order_id}",
                actor_type="system",
                metadata={
                    "order_id": str(order_id),
                    "customer_id": str(customer_id),
                    "shipping_method": shipping_method.value,
                    "warehouse": warehouse_id,
                    "priority": priority,
                    "is_rush_order": is_rush_order,
                },
            )
            self.db.add(event)

            self.db.commit()
            self.db.refresh(fulfillment)

            logger.info(f"Created fulfillment {fulfillment.id} for order {order_id}")
            return fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating fulfillment for order {order_id}: {e}")
            raise RepositoryError(f"Failed to create fulfillment: {str(e)}")

    def get_fulfillment(self, fulfillment_id: UUID) -> Optional[Fulfillment]:
        """Get fulfillment by ID"""
        try:
            return self.operations.get_fulfillment_with_details(fulfillment_id)
        except Exception as e:
            logger.error(f"Error getting fulfillment {fulfillment_id}: {e}")
            return None

    def update_fulfillment(
        self,
        fulfillment_id: UUID,
        updates: Dict[str, Any],
        actor_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Optional[Fulfillment]:
        """Update fulfillment with audit trail"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                raise RepositoryError(f"Fulfillment {fulfillment_id} not found")

            # Track changes for audit
            changes = []

            # Apply updates
            for key, value in updates.items():
                if hasattr(fulfillment, key):
                    old_value = getattr(fulfillment, key)
                    if old_value != value:
                        setattr(fulfillment, key, value)
                        changes.append(
                            {"field": key, "old": str(old_value), "new": str(value)}
                        )

            if changes:
                # Create audit event
                event = FulfillmentEvent(
                    fulfillment_id=fulfillment_id,
                    event_type="update",
                    description=f"Fulfillment updated: {len(changes)} fields modified",
                    actor_type="agent" if actor_id else "system",
                    actor_id=actor_id,
                    metadata={
                        "changes": changes,
                        "notes": notes,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
                self.db.add(event)

                self.db.commit()
                self.db.refresh(fulfillment)

                logger.info(
                    f"Updated fulfillment {fulfillment_id}: {len(changes)} changes"
                )

            return fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating fulfillment {fulfillment_id}: {e}")
            raise RepositoryError(f"Failed to update fulfillment: {str(e)}")

    # ========== Business Logic Operations ==========

    def process_fulfillment(
        self, fulfillment_id: UUID, processor_id: str
    ) -> Tuple[bool, Optional[Fulfillment]]:
        """Start processing a fulfillment"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .options(joinedload(Fulfillment.items))
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                logger.error(f"Fulfillment {fulfillment_id} not found")
                return False, None

            # Check if already processing
            if fulfillment.status == FulfillmentStatus.PROCESSING:
                logger.warning(f"Fulfillment {fulfillment_id} is already processing")
                return True, fulfillment

            # Validate fulfillment can be processed
            if fulfillment.status not in [
                FulfillmentStatus.PENDING,
                FulfillmentStatus.ON_HOLD,
            ]:
                logger.error(
                    f"Fulfillment {fulfillment_id} cannot be processed from status {fulfillment.status}"
                )
                return False, fulfillment

            # Get order and its items
            order = (
                self.db.query(Order)
                .options(joinedload(Order.items))
                .filter(Order.id == fulfillment.order_id)
                .first()
            )

            if not order:
                logger.error(f"Order {fulfillment.order_id} not found")
                return False, None

            # Check inventory availability for all items
            inventory_status = []
            all_available = True

            for order_item in order.items:
                availability = self.operations.check_inventory_availability(
                    product_id=order_item.product_id,
                    quantity=order_item.quantity,
                    warehouse_id=fulfillment.warehouse_id,
                )
                inventory_status.append(
                    {
                        "product_id": str(order_item.product_id),
                        "quantity_needed": order_item.quantity,
                        "available": availability,
                    }
                )

                if not availability:
                    all_available = False

            # Create or update fulfillment items
            for order_item in order.items:
                existing_item = (
                    self.db.query(FulfillmentItem)
                    .filter(
                        FulfillmentItem.fulfillment_id == fulfillment_id,
                        FulfillmentItem.product_id == order_item.product_id,
                    )
                    .first()
                )

                if not existing_item:
                    fulfillment_item = FulfillmentItem(
                        fulfillment_id=fulfillment_id,
                        product_id=order_item.product_id,
                        quantity=order_item.quantity,
                        is_picked=False,
                    )
                    self.db.add(fulfillment_item)

            # Log inventory check event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type="inventory",
                event_subtype="availability_check",
                description=f"Inventory checked: {'All items available' if all_available else 'Some items unavailable'}",
                actor_type="system",
                metadata={
                    "inventory_status": inventory_status,
                    "all_available": all_available,
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            self.db.add(event)

            # Update status only if inventory is available
            if all_available:
                (
                    success,
                    updated_fulfillment,
                ) = self.operations.update_fulfillment_status(
                    fulfillment_id=fulfillment_id,
                    new_status=FulfillmentStatus.PROCESSING,
                    actor_type="agent",
                    actor_id=processor_id,
                    notes="Started processing - all items available",
                )

                if success:
                    self.db.commit()
                    self.db.refresh(updated_fulfillment)
                    logger.info(
                        f"Started processing fulfillment {fulfillment_id} by {processor_id}"
                    )
                    return True, updated_fulfillment
            else:
                # Put on hold if inventory not available
                (
                    success,
                    updated_fulfillment,
                ) = self.operations.update_fulfillment_status(
                    fulfillment_id=fulfillment_id,
                    new_status=FulfillmentStatus.ON_HOLD,
                    actor_type="system",
                    actor_id=processor_id,
                    notes="Put on hold - insufficient inventory",
                )

                if success:
                    self.db.commit()
                    self.db.refresh(updated_fulfillment)
                    logger.warning(
                        f"Fulfillment {fulfillment_id} on hold due to insufficient inventory"
                    )
                    return False, updated_fulfillment

            return False, fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error processing fulfillment {fulfillment_id}: {e}")
            return False, None

    def pick_fulfillment_items(
        self, fulfillment_id: UUID, picker_id: str, items: List[Dict[str, Any]]
    ) -> Tuple[bool, Optional[Fulfillment]]:
        """Mark fulfillment items as picked"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return False, None

            # Update status to picking if not already
            if fulfillment.status != FulfillmentStatus.PICKING:
                success, fulfillment = self.operations.update_fulfillment_status(
                    fulfillment_id=fulfillment_id,
                    new_status=FulfillmentStatus.PICKING,
                    actor_type="agent",
                    actor_id=picker_id,
                    notes="Started picking",
                )

                if not success:
                    return False, None

            # Update individual items
            now = datetime.now(timezone.utc)
            for item_data in items:
                fulfillment_item = (
                    self.db.query(FulfillmentItem)
                    .filter(
                        FulfillmentItem.fulfillment_id == fulfillment_id,
                        FulfillmentItem.product_id == UUID(item_data["product_id"]),
                    )
                    .first()
                )

                if fulfillment_item:
                    fulfillment_item.is_picked = True
                    fulfillment_item.picked_at = now
                    fulfillment_item.picker_id = picker_id
                    fulfillment_item.bin_location = item_data.get("bin_location")

            # Create audit event
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type="operation",
                event_subtype="picking",
                description=f"Picked {len(items)} items",
                actor_type="agent",
                actor_id=picker_id,
                metadata={
                    "items_picked": len(items),
                    "picker_id": picker_id,
                    "timestamp": now.isoformat(),
                },
            )
            self.db.add(event)

            # Check if all items are picked
            all_items = (
                self.db.query(FulfillmentItem)
                .filter(FulfillmentItem.fulfillment_id == fulfillment_id)
                .all()
            )

            all_picked = all(item.is_picked for item in all_items)

            if all_picked and len(all_items) > 0:
                # Move to packing
                success, fulfillment = self.operations.update_fulfillment_status(
                    fulfillment_id=fulfillment_id,
                    new_status=FulfillmentStatus.PACKING,
                    actor_type="system",
                    actor_id=picker_id,
                    notes="All items picked, moving to packing",
                )

            self.db.commit()
            self.db.refresh(fulfillment)

            logger.info(f"Picked {len(items)} items for fulfillment {fulfillment_id}")
            return True, fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error picking items for fulfillment {fulfillment_id}: {e}")
            return False, None

    def ship_fulfillment(
        self,
        fulfillment_id: UUID,
        shipping_carrier: str,
        tracking_number: str,
        shipper_id: str,
        actual_shipping_cost: Optional[float] = None,
    ) -> Tuple[bool, Optional[Fulfillment]]:
        """Mark fulfillment as shipped"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return False, None

            # Update shipping details
            fulfillment.shipping_carrier = shipping_carrier
            fulfillment.tracking_number = tracking_number
            fulfillment.shipped_at = datetime.now(timezone.utc)

            if actual_shipping_cost:
                fulfillment.shipping_cost = actual_shipping_cost

            # Update status
            success, updated_fulfillment = self.operations.update_fulfillment_status(
                fulfillment_id=fulfillment_id,
                new_status=FulfillmentStatus.SHIPPED,
                actor_type="agent",
                actor_id=shipper_id,
                notes=f"Shipped via {shipping_carrier}, tracking: {tracking_number}",
            )

            if success:
                # Calculate estimated delivery based on shipping method
                estimated_delivery = self._calculate_estimated_delivery(
                    shipping_method=fulfillment.shipping_method,
                    ship_date=fulfillment.shipped_at,
                )

                if estimated_delivery:
                    updated_fulfillment.estimated_delivery = estimated_delivery

                # Update total fulfillment cost
                self._update_fulfillment_costs(fulfillment_id)

                self.db.commit()
                self.db.refresh(updated_fulfillment)

            return success, updated_fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error shipping fulfillment {fulfillment_id}: {e}")
            return False, None

    def deliver_fulfillment(
        self,
        fulfillment_id: UUID,
        delivery_notes: Optional[str] = None,
        actor_id: Optional[str] = None,
    ) -> Tuple[bool, Optional[Fulfillment]]:
        """Mark fulfillment as delivered"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return False, None

            # Update delivery details
            fulfillment.actual_delivery = datetime.now(timezone.utc)

            # Update status
            success, updated_fulfillment = self.operations.update_fulfillment_status(
                fulfillment_id=fulfillment_id,
                new_status=FulfillmentStatus.DELIVERED,
                actor_type="agent" if actor_id else "system",
                actor_id=actor_id,
                notes=delivery_notes or "Delivered to customer",
            )

            if success:
                # Calculate actual delivery performance
                if fulfillment.estimated_delivery:
                    days_early = (
                        fulfillment.estimated_delivery - fulfillment.actual_delivery
                    ).days
                    performance = (
                        "early"
                        if days_early > 0
                        else "on_time"
                        if days_early == 0
                        else "late"
                    )

                    event = FulfillmentEvent(
                        fulfillment_id=fulfillment_id,
                        event_type="performance",
                        description=f"Delivery performance: {performance}",
                        actor_type="system",
                        metadata={
                            "estimated_delivery": fulfillment.estimated_delivery.isoformat(),
                            "actual_delivery": fulfillment.actual_delivery.isoformat(),
                            "days_difference": days_early,
                            "performance": performance,
                        },
                    )
                    self.db.add(event)

                self.db.commit()
                self.db.refresh(updated_fulfillment)

            return success, updated_fulfillment

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error delivering fulfillment {fulfillment_id}: {e}")
            return False, None

    # ========== Query Operations ==========

    def get_fulfillments_by_customer(
        self,
        customer_id: UUID,
        status: Optional[FulfillmentStatus] = None,
        limit: int = 50,
    ) -> List[Fulfillment]:
        """Get fulfillments for a specific customer"""
        try:
            query = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.customer_id == customer_id)
                .order_by(Fulfillment.created_at.desc())
            )

            if status:
                query = query.filter(Fulfillment.status == status)

            return query.limit(limit).all()

        except Exception as e:
            logger.error(f"Error getting fulfillments for customer {customer_id}: {e}")
            return []

    def get_fulfillments_by_warehouse(
        self,
        warehouse_id: str,
        status: Optional[FulfillmentStatus] = None,
        include_items: bool = False,
    ) -> List[Fulfillment]:
        """Get fulfillments for a specific warehouse"""
        try:
            query = self.db.query(Fulfillment).filter(
                Fulfillment.warehouse_id == warehouse_id
            )

            if status:
                query = query.filter(Fulfillment.status == status)

            if include_items:
                query = query.options(joinedload(Fulfillment.items))

            return query.order_by(
                Fulfillment.priority.desc(), Fulfillment.created_at.asc()
            ).all()

        except Exception as e:
            logger.error(
                f"Error getting fulfillments for warehouse {warehouse_id}: {e}"
            )
            return []

    def search_fulfillments(
        self,
        search_term: str,
        search_fields: List[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Fulfillment], int]:
        """Search fulfillments with filters"""
        try:
            query = self.db.query(Fulfillment)

            # Apply search
            if search_term and search_fields:
                conditions = []
                for field in search_fields:
                    if hasattr(Fulfillment, field):
                        conditions.append(
                            getattr(Fulfillment, field).ilike(f"%{search_term}%")
                        )

                if conditions:
                    query = query.filter(or_(*conditions))

            # Apply filters
            if filters:
                for key, value in filters.items():
                    if hasattr(Fulfillment, key):
                        if isinstance(value, list):
                            query = query.filter(getattr(Fulfillment, key).in_(value))
                        else:
                            query = query.filter(getattr(Fulfillment, key) == value)

            # Get total count
            total = query.count()

            # Get results
            results = (
                query.order_by(Fulfillment.created_at.desc())
                .offset(skip)
                .limit(limit)
                .all()
            )

            return results, total

        except Exception as e:
            logger.error(f"Error searching fulfillments: {e}")
            return [], 0

    # ========== Analytics and Reporting ==========

    def get_fulfillment_analytics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        warehouse_id: Optional[str] = None,
        customer_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """Get comprehensive fulfillment analytics"""
        try:
            # Use operations for basic stats
            stats = self.operations.get_fulfillment_stats(
                start_date=start_date, end_date=end_date, warehouse_id=warehouse_id
            )

            # Get performance metrics
            period_days = 30
            if start_date and end_date:
                period_days = (end_date - start_date).days

            performance = self.operations.get_fulfillment_performance_metrics(
                period_days=period_days, warehouse_id=warehouse_id
            )

            # Get warehouse capacity if warehouse specified
            warehouse_capacity = None
            if warehouse_id:
                warehouse_capacity = self.operations.get_warehouse_capacity(
                    warehouse_id
                )

            # Get pending fulfillments by priority
            pending = self.operations.get_pending_fulfillments_by_priority(
                warehouse_id=warehouse_id, limit=20
            )

            # Get top customers
            top_customers = self._get_top_customers(
                start_date=start_date,
                end_date=end_date,
                warehouse_id=warehouse_id,
                limit=10,
            )

            return {
                "period": {
                    "start": start_date.isoformat() if start_date else None,
                    "end": end_date.isoformat() if end_date else None,
                },
                "filters": {
                    "warehouse_id": warehouse_id,
                    "customer_id": str(customer_id) if customer_id else None,
                },
                "summary": stats,
                "performance": performance,
                "warehouse_capacity": warehouse_capacity,
                "pending_fulfillments": pending,
                "top_customers": top_customers,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            logger.error(f"Error getting fulfillment analytics: {e}")
            return {
                "error": str(e),
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

    def get_fulfillment_timeline(self, fulfillment_id: UUID) -> List[Dict[str, Any]]:
        """Get detailed timeline of fulfillment events"""
        try:
            events = (
                self.db.query(FulfillmentEvent)
                .filter(FulfillmentEvent.fulfillment_id == fulfillment_id)
                .order_by(FulfillmentEvent.created_at.asc())
                .all()
            )

            timeline = []
            for event in events:
                timeline.append(
                    {
                        "timestamp": event.created_at.isoformat(),
                        "event_type": event.event_type,
                        "event_subtype": event.event_subtype,
                        "description": event.description,
                        "actor": {"type": event.actor_type, "id": event.actor_id},
                        "metadata": event.metadata,
                        "from_status": (
                            event.from_status.value if event.from_status else None
                        ),
                        "to_status": event.to_status.value if event.to_status else None,
                    }
                )

            return timeline

        except Exception as e:
            logger.error(
                f"Error getting timeline for fulfillment {fulfillment_id}: {e}"
            )
            return []

    # ========== Helper Methods ==========

    def _calculate_estimated_delivery(
        self, shipping_method: ShippingMethod, ship_date: datetime
    ) -> Optional[datetime]:
        """Calculate estimated delivery date based on shipping method"""
        try:
            # Business days calculation (simplified)
            business_days = {
                ShippingMethod.STANDARD: 5,
                ShippingMethod.EXPEDITED: 3,
                ShippingMethod.NEXT_DAY: 1,
                ShippingMethod.TWO_DAY: 2,
                ShippingMethod.ECONOMY: 7,
                ShippingMethod.FREIGHT: 10,
                ShippingMethod.LOCAL_PICKUP: 0,
            }

            days = business_days.get(shipping_method, 5)

            # Simple date addition (ignoring weekends/holidays)
            return ship_date + timedelta(days=days)

        except Exception as e:
            logger.error(f"Error calculating estimated delivery: {e}")
            return None

    def _update_fulfillment_costs(self, fulfillment_id: UUID):
        """Update total fulfillment cost"""
        try:
            fulfillment = (
                self.db.query(Fulfillment)
                .filter(Fulfillment.id == fulfillment_id)
                .first()
            )

            if not fulfillment:
                return

            # Calculate total cost
            total = 0
            if fulfillment.shipping_cost:
                total += fulfillment.shipping_cost
            if fulfillment.handling_cost:
                total += fulfillment.handling_cost
            if fulfillment.insurance_cost:
                total += fulfillment.insurance_cost

            fulfillment.total_fulfillment_cost = total

        except Exception as e:
            logger.error(f"Error updating fulfillment costs for {fulfillment_id}: {e}")

    def _get_top_customers(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        warehouse_id: Optional[str] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Get top customers by fulfillment volume"""
        try:
            query = (
                self.db.query(
                    Customer,
                    func.count(Fulfillment.id).label("fulfillment_count"),
                    func.sum(Fulfillment.total_fulfillment_cost).label("total_cost"),
                )
                .join(Fulfillment, Customer.id == Fulfillment.customer_id)
                .group_by(Customer.id)
            )

            # Apply date filters
            if start_date:
                query = query.filter(Fulfillment.created_at >= start_date)
            if end_date:
                query = query.filter(Fulfillment.created_at <= end_date)
            if warehouse_id:
                query = query.filter(Fulfillment.warehouse_id == warehouse_id)

            # Get results
            results = query.order_by(desc("fulfillment_count")).limit(limit).all()

            top_customers = []
            for customer, count, cost in results:
                top_customers.append(
                    {
                        "customer_id": str(customer.id),
                        "company_name": customer.company_name,
                        "contact_name": customer.contact_name,
                        "email": customer.email,
                        "fulfillment_count": count,
                        "total_fulfillment_cost": float(cost) if cost else 0,
                    }
                )

            return top_customers

        except Exception as e:
            logger.error(f"Error getting top customers: {e}")
            return []

    # ========== Batch Operations ==========

    def batch_update_status(
        self,
        fulfillment_ids: List[UUID],
        new_status: FulfillmentStatus,
        actor_id: str,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Batch update fulfillment statuses"""
        try:
            results = {
                "total": len(fulfillment_ids),
                "successful": 0,
                "failed": 0,
                "errors": [],
            }

            for fulfillment_id in fulfillment_ids:
                try:
                    success, _ = self.operations.update_fulfillment_status(
                        fulfillment_id=fulfillment_id,
                        new_status=new_status,
                        actor_type="agent",
                        actor_id=actor_id,
                        notes=notes,
                    )

                    if success:
                        results["successful"] += 1
                    else:
                        results["failed"] += 1
                        results["errors"].append(
                            {
                                "fulfillment_id": str(fulfillment_id),
                                "error": "Status update failed",
                            }
                        )

                except Exception as e:
                    results["failed"] += 1
                    results["errors"].append(
                        {"fulfillment_id": str(fulfillment_id), "error": str(e)}
                    )

            return results

        except Exception as e:
            logger.error(f"Error in batch status update: {e}")
            return {
                "total": len(fulfillment_ids),
                "successful": 0,
                "failed": len(fulfillment_ids),
                "errors": [{"error": str(e)}],
            }

    def get_fulfillment_metrics(self, period) -> Dict[str, Any]:
        """Get key fulfillment metrics for a given period"""
        try:
            metrics = self.operations.calculate_fulfillment_metrics(period=period)
            return metrics
        except Exception as e:
            logger.error(f"Error getting fulfillment metrics: {e}")
            return {"error": str(e)}

    async def get_fulfillments_by_timeframe(
        self,
        start_time: datetime,
        end_time: datetime,
        status: Optional[FulfillmentStatus] = None,
    ) -> List[Fulfillment]:
        """Get fulfillments created within a specific timeframe"""
        try:
            query = self.db.query(Fulfillment).filter(
                Fulfillment.created_at >= start_time,
                Fulfillment.created_at <= end_time,
            )

            if status:
                query = query.filter(Fulfillment.status == status)

            return query.order_by(Fulfillment.created_at.asc()).all()

        except Exception as e:
            logger.error(
                f"Error getting fulfillments from {start_time} to {end_time}: {e}"
            )
            return []

    async def get_fulfillment_by_id(
        self, fulfillment_id: UUID
    ) -> Optional[Fulfillment]:
        """Get fulfillment by ID asynchronously"""
        try:
            return self.operations.get_fulfillment_with_details(fulfillment_id)
        except Exception as e:
            logger.error(f"Error getting fulfillment {fulfillment_id}: {e}")
            return None

    async def log_fulfillment_event(
        self,
        fulfillment_id: UUID,
        event_type: str,
        description: str,
        actor_type: str,
        actor_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Log an event for a fulfillment asynchronously"""
        try:
            event = FulfillmentEvent(
                fulfillment_id=fulfillment_id,
                event_type=event_type,
                description=description,
                actor_type=actor_type,
                actor_id=actor_id,
                metadata=metadata or {},
            )
            self.db.add(event)
            self.db.commit()
            return True
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error logging event for fulfillment {fulfillment_id}: {e}")
            return False

    async def create_return(self, return_data: Dict[str, Any]) -> Optional[Return]:
        """Create a new return record asynchronously"""
        try:
            return_record = Return(**return_data)
            self.db.add(return_record)
            self.db.commit()
            self.db.refresh(return_record)
            logger.info(f"Created return record {return_record.id}")
            return return_record
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating return record: {e}")
            return None
