# src/database/repositories/logistics_repository.py
"""
Logistics Repository for handling logistics-related database operations.
Manages shipments, deliveries, carriers, and transportation for Beaver's Choice Paper Company.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.config.logging import get_logger
from src.core.exceptions import NotFoundError, RepositoryError, ValidationError
from src.database.core.models import (
    CarrierType,
    DeliveryRoute,
    DeliverySchedule,
    LogisticsCarrier,
    LogisticsShipment,
    Order,
    ShipmentStatus,
    ShipmentTracking,
    TransportationCost,
    Warehouse,
)
from src.database.crud.base_crud import BaseRepository

logger = get_logger(__name__)


class LogisticsRepository(BaseRepository):
    """
    Repository for logistics operations including shipments, carriers, routes, and deliveries.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def create_shipment(
        self,
        order_id: str,
        origin_warehouse_id: str,
        destination_address: Dict[str, Any],
        carrier_id: str,
        shipment_date: datetime,
        estimated_delivery: datetime,
        package_details: Dict[str, Any],
        priority: str = "standard",
        insurance_amount: Optional[Decimal] = None,
        special_instructions: Optional[str] = None,
    ) -> LogisticsShipment:
        """
        Create a new shipment.

        Args:
            order_id: Associated order ID
            origin_warehouse_id: Origin warehouse ID
            destination_address: Destination address details
            carrier_id: Carrier ID
            shipment_date: Planned shipment date
            estimated_delivery: Estimated delivery date
            package_details: Package details (weight, dimensions, etc.)
            priority: Shipment priority (standard, expedited, overnight)
            insurance_amount: Insurance amount for shipment
            special_instructions: Special handling instructions

        Returns:
            Created LogisticsShipment object
        """
        try:
            # Generate unique tracking number
            tracking_number = self._generate_tracking_number()

            # Create shipment
            shipment = LogisticsShipment(
                shipment_id=f"SHIP_{uuid.uuid4().hex[:12].upper()}",
                tracking_number=tracking_number,
                order_id=order_id,
                origin_warehouse_id=origin_warehouse_id,
                destination_address=destination_address,
                carrier_id=carrier_id,
                shipment_date=shipment_date,
                estimated_delivery=estimated_delivery,
                actual_delivery=None,
                status=ShipmentStatus.PROCESSING.value,
                priority=priority,
                package_details=package_details,
                insurance_amount=insurance_amount,
                special_instructions=special_instructions,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

            self.session.add(shipment)
            await self.session.flush()

            # Create initial tracking entry
            tracking = ShipmentTracking(
                tracking_id=f"TRACK_{uuid.uuid4().hex[:8].upper()}",
                shipment_id=shipment.shipment_id,
                status=ShipmentStatus.PROCESSING.value,
                location=origin_warehouse_id,
                description="Shipment created and processing",
                timestamp=datetime.now(timezone.utc),
            )
            self.session.add(tracking)

            logger.info(f"Created shipment {shipment.shipment_id} for order {order_id}")
            return shipment

        except Exception as e:
            logger.error(f"Failed to create shipment for order {order_id}: {e}")
            raise RepositoryError(f"Failed to create shipment: {e}")

    def _generate_tracking_number(self) -> str:
        """Generate unique tracking number"""
        timestamp = datetime.now(timezone.utc).strftime("%y%m%d")
        random_part = uuid.uuid4().hex[:8].upper()
        return f"BCPC{timestamp}{random_part}"

    async def get_shipment_by_id(self, shipment_id: str) -> Optional[LogisticsShipment]:
        """Get shipment by ID with all related data"""
        try:
            query = (
                select(LogisticsShipment)
                .options(
                    selectinload(LogisticsShipment.carrier),
                    selectinload(LogisticsShipment.tracking_history),
                    selectinload(LogisticsShipment.order),
                    selectinload(LogisticsShipment.origin_warehouse),
                )
                .where(LogisticsShipment.shipment_id == shipment_id)
            )

            result = await self.session.execute(query)
            shipment = result.scalar_one_or_none()

            if shipment:
                logger.debug(f"Retrieved shipment {shipment_id}")
            else:
                logger.warning(f"Shipment {shipment_id} not found")

            return shipment

        except Exception as e:
            logger.error(f"Failed to get shipment {shipment_id}: {e}")
            raise RepositoryError(f"Failed to get shipment: {e}")

    async def get_shipment_by_tracking(
        self, tracking_number: str
    ) -> Optional[LogisticsShipment]:
        """Get shipment by tracking number"""
        try:
            query = (
                select(LogisticsShipment)
                .options(
                    selectinload(LogisticsShipment.carrier),
                    selectinload(LogisticsShipment.tracking_history),
                )
                .where(LogisticsShipment.tracking_number == tracking_number)
            )

            result = await self.session.execute(query)
            shipment = result.scalar_one_or_none()

            return shipment

        except Exception as e:
            logger.error(f"Failed to get shipment by tracking {tracking_number}: {e}")
            raise RepositoryError(f"Failed to get shipment: {e}")

    async def update_shipment_status(
        self,
        shipment_id: str,
        status: ShipmentStatus,
        location: Optional[str] = None,
        description: Optional[str] = None,
        estimated_delivery: Optional[datetime] = None,
    ) -> bool:
        """
        Update shipment status and create tracking entry.

        Args:
            shipment_id: Shipment ID
            status: New status
            location: Current location
            description: Status description
            estimated_delivery: Updated estimated delivery (optional)

        Returns:
            True if successful
        """
        try:
            # Get shipment
            shipment = await self.get_shipment_by_id(shipment_id)
            if not shipment:
                raise NotFoundError(f"Shipment {shipment_id} not found")

            # Update shipment
            shipment.status = status.value
            shipment.updated_at = datetime.now(timezone.utc)

            if estimated_delivery:
                shipment.estimated_delivery = estimated_delivery

            if status == ShipmentStatus.DELIVERED.value:
                shipment.actual_delivery = datetime.now(timezone.utc)

            # Create tracking entry
            tracking = ShipmentTracking(
                tracking_id=f"TRACK_{uuid.uuid4().hex[:8].upper()}",
                shipment_id=shipment_id,
                status=status.value,
                location=location
                or shipment.destination_address.get("city", "Unknown"),
                description=description or f"Status updated to {status.value}",
                timestamp=datetime.now(timezone.utc),
            )
            self.session.add(tracking)

            await self.session.flush()
            logger.info(f"Updated shipment {shipment_id} status to {status.value}")
            return True

        except Exception as e:
            logger.error(f"Failed to update shipment {shipment_id} status: {e}")
            raise RepositoryError(f"Failed to update shipment status: {e}")

    async def get_shipments_by_status(
        self, status: ShipmentStatus, limit: int = 100, offset: int = 0
    ) -> List[LogisticsShipment]:
        """Get shipments by status"""
        try:
            query = (
                select(LogisticsShipment)
                .options(selectinload(LogisticsShipment.carrier))
                .where(LogisticsShipment.status == status.value)
                .order_by(LogisticsShipment.shipment_date.desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(query)
            shipments = result.scalars().all()

            logger.debug(
                f"Retrieved {len(shipments)} shipments with status {status.value}"
            )
            return shipments

        except Exception as e:
            logger.error(f"Failed to get shipments by status {status}: {e}")
            raise RepositoryError(f"Failed to get shipments: {e}")

    async def get_shipments_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime,
        status: Optional[ShipmentStatus] = None,
    ) -> List[LogisticsShipment]:
        """Get shipments within date range"""
        try:
            query = select(LogisticsShipment).options(
                selectinload(LogisticsShipment.carrier)
            )

            # Apply date filter
            query = query.where(
                LogisticsShipment.shipment_date.between(start_date, end_date)
            )

            # Apply status filter if provided
            if status:
                query = query.where(LogisticsShipment.status == status.value)

            query = query.order_by(LogisticsShipment.shipment_date.desc())

            result = await self.session.execute(query)
            shipments = result.scalars().all()

            logger.debug(
                f"Retrieved {len(shipments)} shipments between {start_date} and {end_date}"
            )
            return shipments

        except Exception as e:
            logger.error(f"Failed to get shipments by date range: {e}")
            raise RepositoryError(f"Failed to get shipments: {e}")

    async def create_carrier(
        self,
        name: str,
        carrier_type: CarrierType,
        contact_info: Dict[str, Any],
        service_levels: List[str],
        coverage_areas: List[str],
        pricing_model: Dict[str, Any],
        reliability_score: Optional[float] = None,
        contract_expiry: Optional[datetime] = None,
    ) -> LogisticsCarrier:
        """
        Create a new carrier.

        Args:
            name: Carrier name
            carrier_type: Type of carrier
            contact_info: Contact information
            service_levels: Available service levels
            coverage_areas: Geographic coverage
            pricing_model: Pricing structure
            reliability_score: Historical reliability score (0-1)
            contract_expiry: Contract expiry date

        Returns:
            Created LogisticsCarrier object
        """
        try:
            carrier = LogisticsCarrier(
                carrier_id=f"CAR_{uuid.uuid4().hex[:8].upper()}",
                name=name,
                carrier_type=carrier_type.value,
                contact_info=contact_info,
                service_levels=service_levels,
                coverage_areas=coverage_areas,
                pricing_model=pricing_model,
                reliability_score=reliability_score or 0.8,  # Default
                is_active=True,
                contract_expiry=contract_expiry,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

            self.session.add(carrier)
            await self.session.flush()

            logger.info(f"Created carrier {carrier.carrier_id}: {name}")
            return carrier

        except Exception as e:
            logger.error(f"Failed to create carrier {name}: {e}")
            raise RepositoryError(f"Failed to create carrier: {e}")

    async def get_carrier_by_id(self, carrier_id: str) -> Optional[LogisticsCarrier]:
        """Get carrier by ID"""
        try:
            query = select(LogisticsCarrier).where(
                LogisticsCarrier.carrier_id == carrier_id
            )
            result = await self.session.execute(query)
            carrier = result.scalar_one_or_none()

            return carrier

        except Exception as e:
            logger.error(f"Failed to get carrier {carrier_id}: {e}")
            raise RepositoryError(f"Failed to get carrier: {e}")

    async def get_active_carriers(self) -> List[LogisticsCarrier]:
        """Get all active carriers"""
        try:
            query = (
                select(LogisticsCarrier)
                .where(LogisticsCarrier.is_active == True)
                .order_by(LogisticsCarrier.name)
            )

            result = await self.session.execute(query)
            carriers = result.scalars().all()

            return carriers

        except Exception as e:
            logger.error(f"Failed to get active carriers: {e}")
            raise RepositoryError(f"Failed to get carriers: {e}")

    async def update_carrier_reliability(
        self, carrier_id: str, successful_deliveries: int, total_deliveries: int
    ) -> bool:
        """Update carrier reliability score"""
        try:
            if total_deliveries == 0:
                raise ValidationError("Total deliveries cannot be zero")

            reliability_score = successful_deliveries / total_deliveries

            query = (
                update(LogisticsCarrier)
                .where(LogisticsCarrier.carrier_id == carrier_id)
                .values(
                    reliability_score=reliability_score,
                    updated_at=datetime.now(timezone.utc),
                )
            )

            await self.session.execute(query)
            logger.info(
                f"Updated carrier {carrier_id} reliability to {reliability_score:.2f}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to update carrier {carrier_id} reliability: {e}")
            raise RepositoryError(f"Failed to update carrier reliability: {e}")

    async def create_delivery_route(
        self,
        route_name: str,
        origin_warehouse_id: str,
        destination_region: str,
        distance_km: float,
        estimated_duration_hours: float,
        primary_carrier_id: str,
        alternate_carrier_ids: List[str],
        route_details: Dict[str, Any],
    ) -> DeliveryRoute:
        """
        Create a delivery route.

        Args:
            route_name: Route name/identifier
            origin_warehouse_id: Origin warehouse ID
            destination_region: Destination region/city
            distance_km: Route distance in kilometers
            estimated_duration_hours: Estimated duration in hours
            primary_carrier_id: Primary carrier for this route
            alternate_carrier_ids: Alternate carriers
            route_details: Additional route details

        Returns:
            Created DeliveryRoute object
        """
        try:
            route = DeliveryRoute(
                route_id=f"ROUTE_{uuid.uuid4().hex[:8].upper()}",
                route_name=route_name,
                origin_warehouse_id=origin_warehouse_id,
                destination_region=destination_region,
                distance_km=distance_km,
                estimated_duration_hours=estimated_duration_hours,
                primary_carrier_id=primary_carrier_id,
                alternate_carrier_ids=alternate_carrier_ids,
                is_active=True,
                route_details=route_details,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

            self.session.add(route)
            await self.session.flush()

            logger.info(f"Created delivery route {route.route_id}: {route_name}")
            return route

        except Exception as e:
            logger.error(f"Failed to create delivery route {route_name}: {e}")
            raise RepositoryError(f"Failed to create delivery route: {e}")

    async def get_optimal_route(
        self,
        origin_warehouse_id: str,
        destination_city: str,
        priority: str = "standard",
    ) -> Optional[DeliveryRoute]:
        """
        Find optimal delivery route based on origin, destination, and priority.

        Args:
            origin_warehouse_id: Origin warehouse ID
            destination_city: Destination city
            priority: Shipment priority

        Returns:
            Optimal DeliveryRoute or None
        """
        try:
            query = (
                select(DeliveryRoute)
                .where(
                    and_(
                        DeliveryRoute.origin_warehouse_id == origin_warehouse_id,
                        DeliveryRoute.destination_region.ilike(f"%{destination_city}%"),
                        DeliveryRoute.is_active == True,
                    )
                )
                .order_by(DeliveryRoute.estimated_duration_hours)
            )

            result = await self.session.execute(query)
            routes = result.scalars().all()

            if not routes:
                logger.warning(
                    f"No routes found from {origin_warehouse_id} to {destination_city}"
                )
                return None

            # For expedited shipments, prioritize shorter duration
            if priority == "expedited":
                return routes[0]

            # For standard, consider reliability and cost
            optimal_route = None
            best_score = -1

            for route in routes:
                # Get carrier reliability
                carrier = await self.get_carrier_by_id(route.primary_carrier_id)
                if not carrier or not carrier.reliability_score:
                    continue

                # Simple scoring: reliability * (1/duration) * cost_factor
                # Assuming lower duration is better, normalize
                duration_score = 1 / (route.estimated_duration_hours + 1)
                reliability_score = carrier.reliability_score
                route_score = reliability_score * duration_score

                if route_score > best_score:
                    best_score = route_score
                    optimal_route = route

            return optimal_route or routes[0]

        except Exception as e:
            logger.error(f"Failed to find optimal route: {e}")
            raise RepositoryError(f"Failed to find optimal route: {e}")

    async def create_delivery_schedule(
        self,
        route_id: str,
        departure_time: datetime,
        estimated_arrival: datetime,
        carrier_id: str,
        capacity_kg: float,
        available_space_kg: float,
        vehicle_details: Dict[str, Any],
    ) -> DeliverySchedule:
        """
        Create a delivery schedule.

        Args:
            route_id: Route ID
            departure_time: Scheduled departure time
            estimated_arrival: Estimated arrival time
            carrier_id: Carrier ID
            capacity_kg: Vehicle capacity in kg
            available_space_kg: Available space in kg
            vehicle_details: Vehicle information

        Returns:
            Created DeliverySchedule object
        """
        try:
            schedule = DeliverySchedule(
                schedule_id=f"SCHED_{uuid.uuid4().hex[:8].upper()}",
                route_id=route_id,
                departure_time=departure_time,
                estimated_arrival=estimated_arrival,
                carrier_id=carrier_id,
                capacity_kg=capacity_kg,
                available_space_kg=available_space_kg,
                vehicle_details=vehicle_details,
                status="scheduled",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

            self.session.add(schedule)
            await self.session.flush()

            logger.info(f"Created delivery schedule {schedule.schedule_id}")
            return schedule

        except Exception as e:
            logger.error(f"Failed to create delivery schedule: {e}")
            raise RepositoryError(f"Failed to create delivery schedule: {e}")

    async def assign_shipment_to_schedule(
        self, shipment_id: str, schedule_id: str, space_required_kg: float
    ) -> bool:
        """
        Assign shipment to a delivery schedule.

        Args:
            shipment_id: Shipment ID
            schedule_id: Schedule ID
            space_required_kg: Space required by shipment

        Returns:
            True if successful
        """
        try:
            # Get schedule
            query = select(DeliverySchedule).where(
                DeliverySchedule.schedule_id == schedule_id
            )
            result = await self.session.execute(query)
            schedule = result.scalar_one_or_none()

            if not schedule:
                raise NotFoundError(f"Schedule {schedule_id} not found")

            # Check available space
            if schedule.available_space_kg < space_required_kg:
                raise ValidationError(
                    f"Insufficient space on schedule {schedule_id}. "
                    f"Required: {space_required_kg}kg, Available: {schedule.available_space_kg}kg"
                )

            # Update shipment
            shipment_query = (
                update(LogisticsShipment)
                .where(LogisticsShipment.shipment_id == shipment_id)
                .values(schedule_id=schedule_id, updated_at=datetime.now(timezone.utc))
            )
            await self.session.execute(shipment_query)

            # Update schedule available space
            schedule.available_space_kg -= space_required_kg
            schedule.updated_at = datetime.now(timezone.utc)

            await self.session.flush()
            logger.info(f"Assigned shipment {shipment_id} to schedule {schedule_id}")
            return True

        except Exception as e:
            logger.error(
                f"Failed to assign shipment {shipment_id} to schedule {schedule_id}: {e}"
            )
            raise RepositoryError(f"Failed to assign shipment: {e}")

    async def record_transportation_cost(
        self,
        shipment_id: str,
        carrier_id: str,
        base_cost: Decimal,
        fuel_surcharge: Decimal,
        accessorial_charges: Decimal,
        total_cost: Decimal,
        invoice_number: Optional[str] = None,
        payment_status: str = "pending",
    ) -> TransportationCost:
        """
        Record transportation cost for a shipment.

        Args:
            shipment_id: Shipment ID
            carrier_id: Carrier ID
            base_cost: Base transportation cost
            fuel_surcharge: Fuel surcharge
            accessorial_charges: Additional charges
            total_cost: Total cost
            invoice_number: Carrier invoice number
            payment_status: Payment status

        Returns:
            Created TransportationCost object
        """
        try:
            cost = TransportationCost(
                cost_id=f"COST_{uuid.uuid4().hex[:8].upper()}",
                shipment_id=shipment_id,
                carrier_id=carrier_id,
                base_cost=base_cost,
                fuel_surcharge=fuel_surcharge,
                accessorial_charges=accessorial_charges,
                total_cost=total_cost,
                invoice_number=invoice_number,
                payment_status=payment_status,
                recorded_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

            self.session.add(cost)
            await self.session.flush()

            logger.info(
                f"Recorded transportation cost {cost.cost_id} for shipment {shipment_id}"
            )
            return cost

        except Exception as e:
            logger.error(
                f"Failed to record transportation cost for shipment {shipment_id}: {e}"
            )
            raise RepositoryError(f"Failed to record transportation cost: {e}")

    async def get_shipment_costs(self, shipment_id: str) -> List[TransportationCost]:
        """Get all costs for a shipment"""
        try:
            query = (
                select(TransportationCost)
                .where(TransportationCost.shipment_id == shipment_id)
                .order_by(TransportationCost.recorded_at.desc())
            )

            result = await self.session.execute(query)
            costs = result.scalars().all()

            return costs

        except Exception as e:
            logger.error(f"Failed to get costs for shipment {shipment_id}: {e}")
            raise RepositoryError(f"Failed to get shipment costs: {e}")

    async def get_delayed_shipments(
        self, delay_threshold_hours: int = 24
    ) -> List[LogisticsShipment]:
        """
        Get shipments that are delayed beyond threshold.

        Args:
            delay_threshold_hours: Hours after estimated delivery to consider delayed

        Returns:
            List of delayed shipments
        """
        try:
            cutoff_time = datetime.now(timezone.utc) - timedelta(
                hours=delay_threshold_hours
            )

            query = (
                select(LogisticsShipment)
                .options(selectinload(LogisticsShipment.carrier))
                .where(
                    and_(
                        LogisticsShipment.status.in_(
                            [
                                ShipmentStatus.IN_TRANSIT.value,
                                ShipmentStatus.OUT_FOR_DELIVERY.value,
                                ShipmentStatus.PROCESSING.value,
                            ]
                        ),
                        LogisticsShipment.estimated_delivery < cutoff_time,
                        LogisticsShipment.actual_delivery.is_(None),
                    )
                )
                .order_by(LogisticsShipment.estimated_delivery)
            )

            result = await self.session.execute(query)
            shipments = result.scalars().all()

            logger.info(f"Found {len(shipments)} delayed shipments")
            return shipments

        except Exception as e:
            logger.error(f"Failed to get delayed shipments: {e}")
            raise RepositoryError(f"Failed to get delayed shipments: {e}")

    async def get_carrier_performance(
        self, carrier_id: str, start_date: datetime, end_date: datetime
    ) -> Dict[str, Any]:
        """
        Get carrier performance metrics.

        Args:
            carrier_id: Carrier ID
            start_date: Start date for analysis
            end_date: End date for analysis

        Returns:
            Carrier performance metrics
        """
        try:
            # Get shipments for carrier in date range
            query = select(LogisticsShipment).where(
                and_(
                    LogisticsShipment.carrier_id == carrier_id,
                    LogisticsShipment.shipment_date.between(start_date, end_date),
                )
            )

            result = await self.session.execute(query)
            shipments = result.scalars().all()

            if not shipments:
                return {
                    "carrier_id": carrier_id,
                    "total_shipments": 0,
                    "delivered_on_time": 0,
                    "delayed": 0,
                    "cancelled": 0,
                    "on_time_rate": 0,
                    "average_delay_hours": 0,
                }

            total = len(shipments)
            delivered_on_time = 0
            delayed = 0
            cancelled = 0
            total_delay_hours = 0

            for shipment in shipments:
                if shipment.status == ShipmentStatus.DELIVERED.value:
                    if shipment.actual_delivery and shipment.estimated_delivery:
                        if shipment.actual_delivery <= shipment.estimated_delivery:
                            delivered_on_time += 1
                        else:
                            delayed += 1
                            delay_hours = (
                                shipment.actual_delivery - shipment.estimated_delivery
                            ).total_seconds() / 3600
                            total_delay_hours += delay_hours
                elif shipment.status == ShipmentStatus.CANCELLED.value:
                    cancelled += 1

            on_time_rate = (
                delivered_on_time / (delivered_on_time + delayed)
                if (delivered_on_time + delayed) > 0
                else 0
            )
            average_delay = total_delay_hours / delayed if delayed > 0 else 0

            metrics = {
                "carrier_id": carrier_id,
                "total_shipments": total,
                "delivered_on_time": delivered_on_time,
                "delayed": delayed,
                "cancelled": cancelled,
                "on_time_rate": round(on_time_rate, 3),
                "average_delay_hours": round(average_delay, 1),
                "analysis_period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                },
            }

            return metrics

        except Exception as e:
            logger.error(f"Failed to get carrier performance for {carrier_id}: {e}")
            raise RepositoryError(f"Failed to get carrier performance: {e}")

    async def get_logistics_dashboard_stats(self) -> Dict[str, Any]:
        """Get logistics dashboard statistics"""
        try:
            # Get current date for calculations
            now = datetime.now(timezone.utc)
            today_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
            week_start = today_start - timedelta(days=today_start.weekday())
            month_start = datetime(now.year, now.month, 1)

            # Total shipments
            total_query = select(func.count(LogisticsShipment.shipment_id))
            total_result = await self.session.execute(total_query)
            total_shipments = total_result.scalar() or 0

            # Today's shipments
            today_query = select(func.count(LogisticsShipment.shipment_id)).where(
                LogisticsShipment.shipment_date >= today_start
            )
            today_result = await self.session.execute(today_query)
            today_shipments = today_result.scalar() or 0

            # In transit shipments
            in_transit_query = select(func.count(LogisticsShipment.shipment_id)).where(
                LogisticsShipment.status == ShipmentStatus.IN_TRANSIT.value
            )
            in_transit_result = await self.session.execute(in_transit_query)
            in_transit = in_transit_result.scalar() or 0

            # Delayed shipments
            delayed_query = select(func.count(LogisticsShipment.shipment_id)).where(
                and_(
                    LogisticsShipment.status == ShipmentStatus.DELAYED.value,
                    LogisticsShipment.shipment_date >= month_start,
                )
            )
            delayed_result = await self.session.execute(delayed_query)
            delayed = delayed_result.scalar() or 0

            # Active carriers
            carriers_query = select(func.count(LogisticsCarrier.carrier_id)).where(
                LogisticsCarrier.is_active == True
            )
            carriers_result = await self.session.execute(carriers_query)
            active_carriers = carriers_result.scalar() or 0

            # Monthly cost
            monthly_cost_query = select(func.sum(TransportationCost.total_cost)).where(
                TransportationCost.recorded_at >= month_start
            )
            monthly_cost_result = await self.session.execute(monthly_cost_query)
            monthly_cost = monthly_cost_result.scalar() or Decimal("0")

            stats = {
                "overview": {
                    "total_shipments": total_shipments,
                    "today_shipments": today_shipments,
                    "in_transit_shipments": in_transit,
                    "delayed_shipments": delayed,
                    "active_carriers": active_carriers,
                    "monthly_cost": float(monthly_cost),
                },
                "period": {
                    "today": today_start.isoformat(),
                    "week_start": week_start.isoformat(),
                    "month_start": month_start.isoformat(),
                },
                "generated_at": now.isoformat(),
            }

            return stats

        except Exception as e:
            logger.error(f"Failed to get logistics dashboard stats: {e}")
            raise RepositoryError(f"Failed to get logistics dashboard stats: {e}")

    async def search_shipments(
        self, search_term: str, limit: int = 50, offset: int = 0
    ) -> List[LogisticsShipment]:
        """
        Search shipments by various criteria.

        Args:
            search_term: Search term (tracking number, order ID, destination city, etc.)
            limit: Maximum results
            offset: Results offset

        Returns:
            List of matching shipments
        """
        try:
            query = (
                select(LogisticsShipment)
                .options(selectinload(LogisticsShipment.carrier))
                .where(
                    or_(
                        LogisticsShipment.tracking_number.ilike(f"%{search_term}%"),
                        LogisticsShipment.order_id.ilike(f"%{search_term}%"),
                        LogisticsShipment.destination_address["city"].astext.ilike(
                            f"%{search_term}%"
                        ),
                        LogisticsShipment.destination_address[
                            "postal_code"
                        ].astext.ilike(f"%{search_term}%"),
                    )
                )
                .order_by(LogisticsShipment.shipment_date.desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(query)
            shipments = result.scalars().all()

            logger.debug(f"Found {len(shipments)} shipments matching '{search_term}'")
            return shipments

        except Exception as e:
            logger.error(f"Failed to search shipments: {e}")
            raise RepositoryError(f"Failed to search shipments: {e}")

    async def update_shipment(
        self, shipment_id: str, update_data: Dict[str, Any]
    ) -> bool:
        """
        Update shipment details.

        Args:
            shipment_id: Shipment ID
            update_data: Dictionary of fields to update

        Returns:
            True if successful
        """
        try:
            query = (
                update(LogisticsShipment)
                .where(LogisticsShipment.shipment_id == shipment_id)
                .values(**update_data, updated_at=datetime.now(timezone.utc))
            )

            await self.session.execute(query)
            logger.info(f"Updated shipment {shipment_id} with data {update_data}")
            return True

        except Exception as e:
            logger.error(f"Failed to update shipment {shipment_id}: {e}")
            raise RepositoryError(f"Failed to update shipment: {e}")

    async def get_shipment(self, shipment_id: str) -> Optional[LogisticsShipment]:
        """Get shipment by shipment ID"""
        try:
            query = select(LogisticsShipment).where(
                LogisticsShipment.shipment_id == shipment_id
            )
            result = await self.session.execute(query)
            shipment = result.scalar_one_or_none()

            return shipment

        except Exception as e:
            logger.error(f"Failed to get shipment by ID {shipment_id}: {e}")
            raise RepositoryError(f"Failed to get shipment: {e}")

    async def save_shipment(self, shipment: LogisticsShipment) -> LogisticsShipment:
        """
        Save a new shipment to the database.

        Args:
            shipment: LogisticsShipment object to save

        Returns:
            Saved LogisticsShipment object
        """
        try:
            self.session.add(shipment)
            await self.session.flush()

            logger.info(f"Saved new shipment {shipment.shipment_id}")
            return shipment

        except Exception as e:
            logger.error(f"Failed to save shipment {shipment.shipment_id}: {e}")
            raise RepositoryError(f"Failed to save shipment: {e}")
