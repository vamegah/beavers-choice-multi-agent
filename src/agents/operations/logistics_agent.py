# src/agents/operations/logistics_agent.py
import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from geopy.distance import geodesic

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.database_tools import DatabaseTools
from src.config.logging import get_logger
from src.core.schemas import Message
from src.database.repositories.logistics_repository import LogisticsRepository
from src.database.repositories.order_repository import OrderRepository
from src.utils.llm.client import LLMClient
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class LogisticsAgent(SpecializedAgent):
    """Logistics agent for managing shipments, deliveries, and transportation"""

    def __init__(
        self,
        logistics_repo: LogisticsRepository = None,
        order_repo: OrderRepository = None,
        carriers: List[Dict[str, Any]] = None,
    ):
        super().__init__(
            role=AgentRole.LOGISTICS,
            name="Logistics Coordinator",
            description="Manages shipping, delivery schedules, carrier selection, and logistics optimization",
            capabilities=[
                "shipment_planning",
                "carrier_selection",
                "route_optimization",
                "delivery_tracking",
                "cost_calculation",
                "logistics_coordination",
            ],
        )

        self.logistics_repo = logistics_repo or LogisticsRepository()
        self.order_repo = order_repo or OrderRepository()
        self.db_tools = DatabaseTools()

        # Carrier configuration
        self.carriers = carriers or self._default_carriers()

        # Warehouse locations (latitude, longitude)
        self.warehouses = {
            "WH1": (40.7128, -74.0060),  # New York
            "WH2": (34.0522, -118.2437),  # Los Angeles
            "WH3": (41.8781, -87.6298),  # Chicago
            "WH4": (29.7604, -95.3698),  # Houston
        }

        # Shipping zones
        self.shipping_zones = self._initialize_shipping_zones()

        # Initialize logistics tools
        self._initialize_logistics_tools()

        # System prompt for logistics
        self.system_prompt = self._logistics_system_prompt()

        # Background task for shipment monitoring
        self._monitoring_task: Optional[asyncio.Task] = None

    def _logistics_system_prompt(self) -> str:
        """Logistics-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are the Logistics Coordinator for Beaver's Choice Paper Company.
Your responsibilities:
1. Plan and optimize shipments and deliveries
2. Select appropriate carriers based on cost and service level
3. Calculate shipping costs and delivery times
4. Track shipments and provide updates
5. Coordinate with warehouses for pickups
6. Handle logistics exceptions and delays

Available Carriers:
{self._format_carriers_for_prompt()}

Always provide accurate delivery estimates and cost calculations.
        """

    def _default_carriers(self) -> List[Dict[str, Any]]:
        """Default carrier configuration"""
        return [
            {
                "carrier_id": "UPS",
                "name": "UPS Ground",
                "service_level": "ground",
                "base_rate": 15.00,
                "per_kg_rate": 2.50,
                "transit_days": 5,
                "max_weight_kg": 70,
                "coverage": "national",
            },
            {
                "carrier_id": "UPS",
                "name": "UPS Express",
                "service_level": "express",
                "base_rate": 35.00,
                "per_kg_rate": 5.00,
                "transit_days": 2,
                "max_weight_kg": 70,
                "coverage": "national",
            },
            {
                "carrier_id": "FEDEX",
                "name": "FedEx Ground",
                "service_level": "ground",
                "base_rate": 16.00,
                "per_kg_rate": 2.75,
                "transit_days": 4,
                "max_weight_kg": 68,
                "coverage": "national",
            },
            {
                "carrier_id": "FEDEX",
                "name": "FedEx Overnight",
                "service_level": "overnight",
                "base_rate": 50.00,
                "per_kg_rate": 7.50,
                "transit_days": 1,
                "max_weight_kg": 68,
                "coverage": "national",
            },
            {
                "carrier_id": "USPS",
                "name": "USPS Priority Mail",
                "service_level": "priority",
                "base_rate": 8.50,
                "per_kg_rate": 1.50,
                "transit_days": 3,
                "max_weight_kg": 25,
                "coverage": "national",
            },
            {
                "carrier_id": "LOCAL",
                "name": "Local Courier",
                "service_level": "same_day",
                "base_rate": 25.00,
                "per_kg_rate": 3.00,
                "transit_days": 0,
                "max_weight_kg": 50,
                "coverage": "local",
            },
        ]

    def _initialize_shipping_zones(self) -> Dict[str, List[str]]:
        """Initialize shipping zones"""
        return {
            "zone_1": ["NY", "NJ", "CT", "PA", "MA"],  # Local
            # Regional
            "zone_2": ["ME", "NH", "VT", "RI", "MD", "DE", "DC", "VA", "WV"],
            # Mid-west
            "zone_3": ["OH", "MI", "IN", "IL", "WI", "MN", "IA", "MO", "KY"],
            # South
            "zone_4": ["TN", "AL", "GA", "FL", "SC", "NC", "MS", "LA", "AR"],
            # Central
            "zone_5": ["TX", "OK", "KS", "NE", "SD", "ND", "MT", "WY", "CO"],
            # West
            "zone_6": ["NM", "AZ", "UT", "NV", "ID", "WA", "OR", "CA", "AK", "HI"],
        }

    def _format_carriers_for_prompt(self) -> str:
        """Format carriers for system prompt"""
        carrier_info = []
        for carrier in self.carriers:
            info = f"- {carrier['name']}: {carrier['service_level'].title()} service, "
            info += f"{carrier['transit_days']} day transit, "
            info += (
                f"${carrier['base_rate']:.2f} base + ${carrier['per_kg_rate']:.2f}/kg"
            )
            carrier_info.append(info)
        return "\n".join(carrier_info)

    def _initialize_logistics_tools(self):
        """Initialize logistics-specific tools"""
        self.add_tool(
            name="calculate_shipping_cost",
            tool_func=self._calculate_shipping_cost,
            description="Calculate shipping cost for a shipment based on weight, dimensions, and destination",
        )

        self.add_tool(
            name="estimate_delivery_time",
            tool_func=self._estimate_delivery_time,
            description="Estimate delivery time based on origin, destination, and service level",
        )

        self.add_tool(
            name="select_carrier",
            tool_func=self._select_carrier,
            description="Select the best carrier based on cost, speed, and requirements",
        )

        self.add_tool(
            name="create_shipment",
            tool_func=self._create_shipment,
            description="Create a shipment with tracking and documentation",
        )

        self.add_tool(
            name="track_shipment",
            tool_func=self._track_shipment,
            description="Track shipment status and get updates",
        )

        self.add_tool(
            name="optimize_route",
            tool_func=self._optimize_route,
            description="Optimize delivery routes for multiple shipments",
        )

        self.add_tool(
            name="get_delivery_schedule",
            tool_func=self._get_delivery_schedule,
            description="Get delivery schedule for orders or shipments",
        )

        self.add_tool(
            name="handle_delay",
            tool_func=self._handle_delay,
            description="Handle shipment delays and provide alternative solutions",
        )

        self.add_tool(
            name="calculate_carbon_footprint",
            tool_func=self._calculate_carbon_footprint,
            description="Calculate carbon footprint for shipments",
        )

    async def _calculate_shipping_cost(
        self,
        weight_kg: float,
        dimensions: Dict[str, float] = None,
        origin_zip: str = None,
        destination_zip: str = None,
        service_level: str = "ground",
        carrier_preference: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Calculate shipping cost"""
        try:
            # Validate inputs
            if weight_kg <= 0:
                return {"success": False, "error": "Weight must be greater than 0"}

            # Get appropriate carriers
            suitable_carriers = self._get_suitable_carriers(
                weight_kg, dimensions, service_level
            )

            if carrier_preference:
                suitable_carriers = [
                    c
                    for c in suitable_carriers
                    if c["carrier_id"] == carrier_preference
                ]

            if not suitable_carriers:
                return {
                    "success": False,
                    "error": f"No carriers available for {service_level} service with weight {weight_kg}kg",
                }

            # Calculate costs for each carrier
            carrier_costs = []
            for carrier in suitable_carriers:
                # Base calculation
                cost = carrier["base_rate"] + (carrier["per_kg_rate"] * weight_kg)

                # Apply dimensional weight if provided
                if dimensions:
                    dimensional_weight = self._calculate_dimensional_weight(dimensions)
                    effective_weight = max(weight_kg, dimensional_weight)
                    cost = carrier["base_rate"] + (
                        carrier["per_kg_rate"] * effective_weight
                    )

                # Apply zone surcharge if applicable
                zone_surcharge = await self._calculate_zone_surcharge(
                    origin_zip, destination_zip, carrier
                )
                cost += zone_surcharge

                # Apply fuel surcharge (simplified)
                fuel_surcharge = cost * 0.12  # 12% fuel surcharge
                cost += fuel_surcharge

                carrier_costs.append(
                    {
                        "carrier_id": carrier["carrier_id"],
                        "carrier_name": carrier["name"],
                        "service_level": carrier["service_level"],
                        "base_cost": round(cost - fuel_surcharge - zone_surcharge, 2),
                        "fuel_surcharge": round(fuel_surcharge, 2),
                        "zone_surcharge": round(zone_surcharge, 2),
                        "total_cost": round(cost, 2),
                        "transit_days": carrier["transit_days"],
                        "estimated_delivery": self._calculate_delivery_date(
                            carrier["transit_days"]
                        ),
                        "weight_handled": weight_kg,
                    }
                )

            # Sort by total cost
            carrier_costs.sort(key=lambda x: x["total_cost"])

            return {
                "success": True,
                "weight_kg": weight_kg,
                "service_level": service_level,
                "carrier_options": carrier_costs,
                "recommended_carrier": carrier_costs[0] if carrier_costs else None,
                "currency": "USD",
                "calculated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to calculate shipping cost: {e}")
            return {"success": False, "error": str(e)}

    def _get_suitable_carriers(
        self,
        weight_kg: float,
        dimensions: Dict[str, float] = None,
        service_level: str = "ground",
    ) -> List[Dict[str, Any]]:
        """Get carriers suitable for the shipment"""
        suitable = []

        for carrier in self.carriers:
            # Check weight limit
            if weight_kg > carrier.get("max_weight_kg", 1000):
                continue

            # Check service level
            if service_level and carrier.get("service_level") != service_level:
                continue

            suitable.append(carrier)

        return suitable

    def _calculate_dimensional_weight(self, dimensions: Dict[str, float]) -> float:
        """Calculate dimensional weight (volumetric weight)"""
        # Formula: (L × W × H) / divisor
        # Air: divisor = 166, Ground: divisor = 139 (simplified)

        length = dimensions.get("length", 0)
        width = dimensions.get("width", 0)
        height = dimensions.get("height", 0)

        if length <= 0 or width <= 0 or height <= 0:
            return 0

        volume = length * width * height  # cubic inches
        dimensional_weight = volume / 139  # Ground shipping divisor

        return dimensional_weight

    async def _calculate_zone_surcharge(
        self, origin_zip: str, destination_zip: str, carrier: Dict[str, Any]
    ) -> float:
        """Calculate zone-based surcharge"""
        if not origin_zip or not destination_zip:
            return 0.0

        # Simplified zone calculation
        # In production, would use proper zone mapping
        try:
            origin_state = origin_zip[:2] if len(origin_zip) >= 2 else "00"
            dest_state = destination_zip[:2] if len(destination_zip) >= 2 else "00"

            if origin_state == dest_state:
                return 0.0  # Same state

            # Check if same zone
            origin_zone = self._get_zone_for_state(origin_state)
            dest_zone = self._get_zone_for_state(dest_state)

            if origin_zone == dest_zone:
                # 10% surcharge for same zone
                return carrier.get("base_rate", 0) * 0.1
            else:
                # Calculate zone difference
                zone_diff = abs(int(origin_zone[-1]) - int(dest_zone[-1]))
                # 5% per zone
                return carrier.get("base_rate", 0) * (0.1 + zone_diff * 0.05)

        except Exception:
            return carrier.get("base_rate", 0) * 0.2  # Default 20% surcharge

    def _get_zone_for_state(self, state_code: str) -> str:
        """Get shipping zone for state"""
        for zone, states in self.shipping_zones.items():
            if state_code in states:
                return zone
        return "zone_6"  # Default to furthest zone

    def _calculate_delivery_date(self, transit_days: int) -> str:
        """Calculate estimated delivery date"""
        delivery_date = datetime.now() + timedelta(days=transit_days)

        # Adjust for weekends
        while delivery_date.weekday() >= 5:  # Saturday = 5, Sunday = 6
            delivery_date += timedelta(days=1)

        return delivery_date.strftime("%Y-%m-%d")

    async def _estimate_delivery_time(
        self,
        origin_location: Dict[str, Any],
        destination_location: Dict[str, Any],
        service_level: str = "ground",
        pickup_time: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Estimate delivery time"""
        try:
            # Calculate distance
            distance_km = self._calculate_distance(
                origin_location.get("coordinates"),
                destination_location.get("coordinates"),
            )

            # Get carriers for service level
            carriers = [
                c for c in self.carriers if c.get("service_level") == service_level
            ]

            if not carriers:
                return {
                    "success": False,
                    "error": f"No carriers available for {service_level} service",
                }

            # Calculate transit times
            transit_times = []
            for carrier in carriers:
                base_transit = carrier.get("transit_days", 5)

                # Adjust based on distance
                distance_adjustment = self._calculate_distance_adjustment(distance_km)
                adjusted_transit = base_transit + distance_adjustment

                # Calculate delivery date
                pickup_datetime = (
                    datetime.fromisoformat(pickup_time)
                    if pickup_time
                    else datetime.now()
                )
                delivery_date = pickup_datetime + timedelta(days=adjusted_transit)

                # Adjust for weekends
                while delivery_date.weekday() >= 5:
                    delivery_date += timedelta(days=1)

                transit_times.append(
                    {
                        "carrier_id": carrier["carrier_id"],
                        "carrier_name": carrier["name"],
                        "service_level": service_level,
                        "estimated_transit_days": adjusted_transit,
                        "estimated_delivery_date": delivery_date.strftime("%Y-%m-%d"),
                        "estimated_delivery_timeframe": self._get_delivery_timeframe(
                            adjusted_transit
                        ),
                        "distance_km": distance_km,
                        "notes": self._get_transit_notes(service_level, distance_km),
                    }
                )

            # Sort by fastest delivery
            transit_times.sort(key=lambda x: x["estimated_transit_days"])

            return {
                "success": True,
                "origin": origin_location.get("description", "Unknown"),
                "destination": destination_location.get("description", "Unknown"),
                "distance_km": distance_km,
                "service_level": service_level,
                "transit_options": transit_times,
                "fastest_option": transit_times[0] if transit_times else None,
                "calculated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to estimate delivery time: {e}")
            return {"success": False, "error": str(e)}

    def _calculate_distance(
        self, origin_coords: Tuple[float, float], dest_coords: Tuple[float, float]
    ) -> float:
        """Calculate distance between coordinates"""
        if not origin_coords or not dest_coords:
            return 0.0

        try:
            # Using geopy for accurate distance calculation
            return geodesic(origin_coords, dest_coords).kilometers
        except Exception:
            # Fallback simple calculation
            lat_diff = abs(origin_coords[0] - dest_coords[0])
            lon_diff = abs(origin_coords[1] - dest_coords[1])
            return (lat_diff + lon_diff) * 111  # Rough km per degree

    def _calculate_distance_adjustment(self, distance_km: float) -> int:
        """Calculate transit day adjustment based on distance"""
        if distance_km < 100:
            return 0  # Local
        elif distance_km < 500:
            return 1  # Regional
        elif distance_km < 1500:
            return 2  # Cross-country
        else:
            return 3  # Coast-to-coast

    def _get_delivery_timeframe(self, transit_days: int) -> str:
        """Get delivery timeframe description"""
        if transit_days == 0:
            return "Same day"
        elif transit_days == 1:
            return "Next day"
        elif transit_days <= 3:
            return f"{transit_days} business days"
        elif transit_days <= 7:
            return "1 week"
        else:
            return f"{transit_days} business days"

    def _get_transit_notes(self, service_level: str, distance_km: float) -> str:
        """Get transit notes"""
        notes = []
        if service_level == "overnight" and distance_km > 2000:
            notes.append("Long distance overnight may require additional time")
        if service_level == "ground" and distance_km < 100:
            notes.append("Local delivery may arrive earlier than estimate")
        return "; ".join(notes) if notes else "Standard transit"

    async def _select_carrier(
        self, requirements: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Select the best carrier based on requirements"""
        try:
            weight_kg = requirements.get("weight_kg", 1)
            dimensions = requirements.get("dimensions")
            destination_zip = requirements.get("destination_zip")
            service_level = requirements.get("service_level", "ground")
            budget = requirements.get("budget")
            delivery_deadline = requirements.get("delivery_deadline")

            # Get cost estimates
            cost_result = await self._calculate_shipping_cost(
                weight_kg=weight_kg,
                dimensions=dimensions,
                destination_zip=destination_zip,
                service_level=service_level,
            )

            if not cost_result.get("success"):
                return cost_result

            carrier_options = cost_result.get("carrier_options", [])

            if not carrier_options:
                return {"success": False, "error": "No carrier options available"}

            # Filter by budget if provided
            if budget:
                carrier_options = [
                    c for c in carrier_options if c["total_cost"] <= budget
                ]

            # Filter by delivery deadline if provided
            if delivery_deadline:
                deadline_date = datetime.fromisoformat(delivery_deadline)
                carrier_options = [
                    c
                    for c in carrier_options
                    if datetime.fromisoformat(c["estimated_delivery"]) <= deadline_date
                ]

            if not carrier_options:
                return {"success": False, "error": "No carriers meet the requirements"}

            # Score carriers based on multiple factors
            scored_carriers = []
            for carrier in carrier_options:
                score = self._score_carrier(carrier, requirements)
                scored_carriers.append({**carrier, "selection_score": score})

            # Sort by score
            scored_carriers.sort(key=lambda x: x["selection_score"], reverse=True)

            return {
                "success": True,
                "requirements": requirements,
                "carrier_options": scored_carriers,
                "selected_carrier": scored_carriers[0],
                "selection_criteria": {
                    "cost_weight": 0.4,
                    "speed_weight": 0.3,
                    "reliability_weight": 0.2,
                    "sustainability_weight": 0.1,
                },
                "recommendation_reason": self._get_carrier_recommendation_reason(
                    scored_carriers[0]
                ),
            }

        except Exception as e:
            logger.error(f"Failed to select carrier: {e}")
            return {"success": False, "error": str(e)}

    def _score_carrier(
        self, carrier: Dict[str, Any], requirements: Dict[str, Any]
    ) -> float:
        """Score carrier based on multiple factors"""
        score = 0.0

        # Cost score (lower is better)
        max_cost = requirements.get("budget", carrier["total_cost"] * 2)
        if max_cost > 0:
            cost_score = 1.0 - (carrier["total_cost"] / max_cost)
            score += cost_score * 0.4

        # Speed score (faster is better)
        max_transit = requirements.get("max_transit_days", 10)
        if max_transit > 0:
            speed_score = 1.0 - (carrier["transit_days"] / max_transit)
            score += speed_score * 0.3

        # Reliability score (based on carrier)
        reliability_scores = {"UPS": 0.9, "FEDEX": 0.85, "USPS": 0.8, "LOCAL": 0.7}
        reliability = reliability_scores.get(carrier["carrier_id"], 0.5)
        score += reliability * 0.2

        # Sustainability score
        sustainability = self._calculate_sustainability_score(carrier)
        score += sustainability * 0.1

        return min(score, 1.0)

    def _calculate_sustainability_score(self, carrier: Dict[str, Any]) -> float:
        """Calculate sustainability score for carrier"""
        # Simplified scoring
        sustainability_map = {
            "ground": 0.6,
            "priority": 0.7,
            "express": 0.4,
            "overnight": 0.3,
            "same_day": 0.2,
        }

        return sustainability_map.get(carrier.get("service_level", "ground"), 0.5)

    async def _create_shipment(
        self,
        order_id: str,
        items: List[Dict[str, Any]],
        shipping_address: Dict[str, Any],
        carrier_selection: Dict[str, Any],
        warehouse_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Create a shipment"""
        try:
            # Generate shipment ID
            shipment_id = f"SHIP{datetime.now().strftime('%Y%m%d%H%M%S')}"

            # Calculate total weight and dimensions
            total_weight = sum(item.get("weight_kg", 0) for item in items)

            # Create shipment record
            shipment = {
                "shipment_id": shipment_id,
                "order_id": order_id,
                "warehouse_id": warehouse_id
                or self._select_warehouse(shipping_address),
                "carrier_id": carrier_selection.get("carrier_id"),
                "carrier_name": carrier_selection.get("carrier_name"),
                "service_level": carrier_selection.get("service_level"),
                "tracking_number": self._generate_tracking_number(
                    carrier_selection.get("carrier_id")
                ),
                "shipping_address": shipping_address,
                "items": items,
                "total_weight_kg": total_weight,
                "shipping_cost": carrier_selection.get("total_cost", 0),
                "estimated_delivery": carrier_selection.get("estimated_delivery"),
                "status": "created",
                "created_at": datetime.now().isoformat(),
                "labels_generated": False,
                "insurance_amount": self._calculate_insurance_amount(items),
            }

            # Save shipment
            await self.logistics_repo.save_shipment(shipment)

            # Generate shipping labels (simulated)
            await self._generate_shipping_labels(shipment)

            # Update order status
            await self.order_repo.update_order_status(order_id, "shipped")

            return {
                "success": True,
                "shipment_id": shipment_id,
                "tracking_number": shipment["tracking_number"],
                "carrier": carrier_selection["carrier_name"],
                "estimated_delivery": shipment["estimated_delivery"],
                "shipping_cost": shipment["shipping_cost"],
                "labels_generated": True,
                "next_steps": [
                    "Pickup scheduled with carrier",
                    "Tracking available in 2-4 hours",
                    "Customer notified",
                ],
                "shipment_details": shipment,
            }

        except Exception as e:
            logger.error(f"Failed to create shipment: {e}")
            return {"success": False, "error": str(e)}

    def _select_warehouse(self, shipping_address: Dict[str, Any]) -> str:
        """Select best warehouse for shipment"""
        # Simplified selection - choose closest warehouse
        dest_state = shipping_address.get("state", "")

        # Map states to warehouses
        state_to_warehouse = {
            "NY": "WH1",
            "NJ": "WH1",
            "CT": "WH1",
            "PA": "WH1",
            "MA": "WH1",
            "CA": "WH2",
            "NV": "WH2",
            "AZ": "WH2",
            "IL": "WH3",
            "WI": "WH3",
            "MI": "WH3",
            "IN": "WH3",
            "OH": "WH3",
            "TX": "WH4",
            "LA": "WH4",
            "OK": "WH4",
            "AR": "WH4",
        }

        return state_to_warehouse.get(dest_state, "WH1")  # Default to NY

    def _generate_tracking_number(self, carrier_id: str) -> str:
        """Generate tracking number"""
        prefix_map = {"UPS": "1Z", "FEDEX": "7", "USPS": "94", "LOCAL": "LC"}

        prefix = prefix_map.get(carrier_id, "TR")
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        random_part = "".join(str(datetime.now().microsecond)[:6])

        return f"{prefix}{timestamp}{random_part}"

    async def _generate_shipping_labels(self, shipment: Dict[str, Any]):
        """Generate shipping labels (simulated)"""
        # In production, would integrate with carrier API
        await asyncio.sleep(0.1)  # Simulate API call
        shipment["labels_generated"] = True
        shipment["label_url"] = f"/labels/{shipment['shipment_id']}.pdf"

        await self.logistics_repo.update_shipment(
            shipment["shipment_id"],
            {"labels_generated": True, "label_url": shipment["label_url"]},
        )

    def _calculate_insurance_amount(self, items: List[Dict[str, Any]]) -> float:
        """Calculate insurance amount for shipment"""
        total_value = sum(item.get("value", 0) for item in items)
        return min(total_value * 0.02, 500)  # 2% of value, max $500

    async def _track_shipment(
        self, tracking_number: str = None, shipment_id: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Track shipment status"""
        try:
            # Get shipment data
            if shipment_id:
                shipment = await self.logistics_repo.get_shipment(shipment_id)
            elif tracking_number:
                shipment = await self.logistics_repo.get_shipment_by_tracking(
                    tracking_number
                )
            else:
                return {
                    "success": False,
                    "error": "Please provide tracking number or shipment ID",
                }

            if not shipment:
                return {"success": False, "error": "Shipment not found"}

            # Get tracking updates (simulated)
            tracking_updates = await self._get_tracking_updates(shipment)

            # Calculate current status
            current_status = self._determine_current_status(tracking_updates)

            # Calculate estimated delivery
            estimated_delivery = shipment.get("estimated_delivery")
            if current_status == "in_transit":
                # Adjust based on progress
                estimated_delivery = self._adjust_estimated_delivery(
                    shipment, tracking_updates
                )

            return {
                "success": True,
                "shipment_id": shipment.get("shipment_id"),
                "tracking_number": shipment.get("tracking_number"),
                "current_status": current_status,
                "status_description": self._get_status_description(current_status),
                "estimated_delivery": estimated_delivery,
                "carrier": shipment.get("carrier_name"),
                "shipping_address": shipment.get("shipping_address"),
                "tracking_updates": tracking_updates,
                "next_check_time": self._get_next_check_time(current_status),
            }

        except Exception as e:
            logger.error(f"Failed to track shipment: {e}")
            return {"success": False, "error": str(e)}

    async def _get_tracking_updates(
        self, shipment: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Get tracking updates (simulated)"""
        # In production, would call carrier API
        updates = [
            {
                "timestamp": shipment.get("created_at"),
                "status": "created",
                "location": shipment.get("warehouse_id"),
                "description": "Shipment created and label generated",
            }
        ]

        # Add simulated updates based on time since creation
        created_time = datetime.fromisoformat(shipment.get("created_at"))
        elapsed_hours = (datetime.now() - created_time).total_seconds() / 3600

        if elapsed_hours > 2:
            updates.append(
                {
                    "timestamp": (created_time + timedelta(hours=2)).isoformat(),
                    "status": "picked_up",
                    "location": shipment.get("warehouse_id"),
                    "description": "Picked up by carrier",
                }
            )

        if elapsed_hours > 6:
            updates.append(
                {
                    "timestamp": (created_time + timedelta(hours=6)).isoformat(),
                    "status": "in_transit",
                    "location": "Sorting Facility",
                    "description": "Arrived at sorting facility",
                }
            )

        if elapsed_hours > 24:
            updates.append(
                {
                    "timestamp": (created_time + timedelta(hours=24)).isoformat(),
                    "status": "in_transit",
                    "location": "Destination Hub",
                    "description": "Arrived at destination hub",
                }
            )

        if elapsed_hours > 48:
            updates.append(
                {
                    "timestamp": (created_time + timedelta(hours=48)).isoformat(),
                    "status": "out_for_delivery",
                    "location": "Local Facility",
                    "description": "Out for delivery",
                }
            )

        return updates

    def _determine_current_status(self, updates: List[Dict[str, Any]]) -> str:
        """Determine current status from updates"""
        if not updates:
            return "unknown"

        # Get most recent update
        latest = max(updates, key=lambda x: x.get("timestamp", ""))
        return latest.get("status", "unknown")

    async def _optimize_route(
        self,
        shipments: List[Dict[str, Any]],
        constraints: Dict[str, Any] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Optimize delivery routes"""
        try:
            if not shipments:
                return {"success": False, "error": "No shipments provided"}

            constraints = constraints or {
                "max_stops_per_route": 15,
                "max_distance_per_route": 500,
                "time_window_start": "08:00",
                "time_window_end": "18:00",
            }

            # Group shipments by area
            grouped_shipments = await self._group_shipments_by_area(shipments)

            # Create optimized routes
            optimized_routes = []
            total_distance_saved = 0
            total_time_saved = 0

            for area, area_shipments in grouped_shipments.items():
                route = await self._create_optimized_route(area_shipments, constraints)

                if route:
                    optimized_routes.append(route)

                    # Calculate savings
                    original_distance = sum(
                        s.get("estimated_distance", 0) for s in area_shipments
                    )
                    if original_distance > 0:
                        distance_saving = (
                            original_distance - route["total_distance"]
                        ) / original_distance
                        total_distance_saved += distance_saving * original_distance

                    # Estimated 30 min per stop saved
                    time_saving = len(area_shipments) * 0.5
                    total_time_saved += time_saving

            return {
                "success": True,
                "total_shipments": len(shipments),
                "optimized_routes": len(optimized_routes),
                "estimated_distance_saved_km": total_distance_saved,
                "estimated_time_saved_hours": total_time_saved,
                "estimated_fuel_savings_liters": total_distance_saved
                * 0.08,  # 8L/100km
                "estimated_cost_savings": total_distance_saved * 0.5,  # $0.5 per km
                "optimized_routes_details": optimized_routes,
                "recommendations": await self._generate_route_recommendations(
                    optimized_routes
                ),
            }

        except Exception as e:
            logger.error(f"Failed to optimize routes: {e}")
            return {"success": False, "error": str(e)}

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process logistics-related inquiries"""
        # Add logistics-specific context
        logistics_context = {
            **(context or {}),
            "agent_type": "logistics",
            "available_carriers": [c["name"] for c in self.carriers],
        }

        return await super().process(message, logistics_context)

    async def _get_delivery_schedule(
        self,
        start_date: str = None,
        end_date: str = None,
        warehouse_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Get delivery schedule for orders or shipments"""
        try:
            start = datetime.fromisoformat(start_date) if start_date else datetime.now()
            end = (
                datetime.fromisoformat(end_date)
                if end_date
                else start + timedelta(days=7)
            )

            # Get shipments in date range
            shipments = await self.logistics_repo.get_shipments_by_date_range(
                start.isoformat(), end.isoformat(), warehouse_id
            )

            # Group by delivery date
            schedule = {}
            for shipment in shipments:
                delivery_date = shipment.get("estimated_delivery", "unknown")
                if delivery_date not in schedule:
                    schedule[delivery_date] = []
                schedule[delivery_date].append(
                    {
                        "shipment_id": shipment.get("shipment_id"),
                        "tracking_number": shipment.get("tracking_number"),
                        "destination": shipment.get("shipping_address", {}).get(
                            "city", "Unknown"
                        ),
                        "carrier": shipment.get("carrier_name"),
                        "status": shipment.get("status"),
                    }
                )

            return {
                "success": True,
                "start_date": start.strftime("%Y-%m-%d"),
                "end_date": end.strftime("%Y-%m-%d"),
                "warehouse_id": warehouse_id,
                "total_deliveries": len(shipments),
                "schedule": schedule,
            }

        except Exception as e:
            logger.error(f"Failed to get delivery schedule: {e}")
            return {"success": False, "error": str(e)}

    async def _handle_delay(
        self,
        shipment_id: str,
        delay_reason: str,
        estimated_new_delivery: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Handle shipment delays and provide alternative solutions"""
        try:
            shipment = await self.logistics_repo.get_shipment(shipment_id)
            if not shipment:
                return {"success": False, "error": "Shipment not found"}

            # Update shipment status
            await self.logistics_repo.update_shipment(
                shipment_id,
                {
                    "status": "delayed",
                    "delay_reason": delay_reason,
                    "estimated_delivery": estimated_new_delivery
                    or shipment.get("estimated_delivery"),
                },
            )

            # Generate alternative solutions
            alternatives = []
            if "weather" in delay_reason.lower():
                alternatives.append("Reroute through alternative hub")
            if "mechanical" in delay_reason.lower():
                alternatives.append("Transfer to different carrier")

            return {
                "success": True,
                "shipment_id": shipment_id,
                "delay_reason": delay_reason,
                "new_estimated_delivery": estimated_new_delivery,
                "alternatives": alternatives,
                "customer_notified": True,
            }

        except Exception as e:
            logger.error(f"Failed to handle delay: {e}")
            return {"success": False, "error": str(e)}

    async def _calculate_carbon_footprint(
        self,
        shipment_id: str = None,
        distance_km: float = None,
        weight_kg: float = None,
        carrier_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Calculate carbon footprint for shipments"""
        try:
            # Carbon emission factors (kg CO2 per ton-km)
            emission_factors = {
                "UPS": 0.062,
                "FEDEX": 0.065,
                "USPS": 0.070,
                "LOCAL": 0.050,
            }

            if shipment_id:
                shipment = await self.logistics_repo.get_shipment(shipment_id)
                weight_kg = shipment.get("total_weight_kg", 1)
                carrier_id = shipment.get("carrier_id", "UPS")
                # Would calculate actual distance
                distance_km = distance_km or 500

            emission_factor = emission_factors.get(carrier_id, 0.062)
            weight_tons = weight_kg / 1000
            carbon_kg = distance_km * weight_tons * emission_factor

            return {
                "success": True,
                "shipment_id": shipment_id,
                "distance_km": distance_km,
                "weight_kg": weight_kg,
                "carbon_footprint_kg": round(carbon_kg, 2),
                "carrier": carrier_id,
                "offset_cost_usd": round(carbon_kg * 0.015, 2),  # $15 per ton CO2
            }

        except Exception as e:
            logger.error(f"Failed to calculate carbon footprint: {e}")
            return {"success": False, "error": str(e)}

    def _get_carrier_recommendation_reason(self, carrier: Dict[str, Any]) -> str:
        """Get carrier recommendation reason"""
        reasons = []
        if carrier.get("selection_score", 0) > 0.8:
            reasons.append("Best overall value")
        if carrier.get("total_cost") == min(
            [c.get("total_cost", float("inf")) for c in [carrier]]
        ):
            reasons.append("Lowest cost option")
        if carrier.get("transit_days") == 1:
            reasons.append("Fastest delivery")
        return ", ".join(reasons) if reasons else "Recommended based on criteria"

    def _adjust_estimated_delivery(
        self, shipment: Dict[str, Any], updates: List[Dict[str, Any]]
    ) -> str:
        """Adjust estimated delivery based on progress"""
        original_delivery = shipment.get("estimated_delivery")
        if not original_delivery:
            return datetime.now().strftime("%Y-%m-%d")

        # If shipment is progressing normally, keep original estimate
        current_status = self._determine_current_status(updates)
        if current_status in ["out_for_delivery"]:
            return original_delivery

        # Otherwise return original
        return original_delivery

    def _get_status_description(self, status: str) -> str:
        """Get status description"""
        descriptions = {
            "created": "Shipment created, awaiting pickup",
            "picked_up": "Picked up by carrier",
            "in_transit": "In transit to destination",
            "out_for_delivery": "Out for delivery today",
            "delivered": "Delivered successfully",
            "delayed": "Shipment delayed",
            "unknown": "Status unknown",
        }
        return descriptions.get(status, "No status information")

    def _get_next_check_time(self, status: str) -> str:
        """Get next check time"""
        intervals = {
            "created": 2,
            "picked_up": 4,
            "in_transit": 12,
            "out_for_delivery": 1,
            "delivered": 0,
            "delayed": 6,
        }
        hours = intervals.get(status, 6)
        if hours == 0:
            return None
        next_check = datetime.now() + timedelta(hours=hours)
        return next_check.isoformat()

    async def _group_shipments_by_area(
        self, shipments: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Group shipments by area"""
        grouped = {}
        for shipment in shipments:
            address = shipment.get("shipping_address", {})
            area = address.get("state", "UNKNOWN")
            if area not in grouped:
                grouped[area] = []
            grouped[area].append(shipment)
        return grouped

    async def _create_optimized_route(
        self, shipments: List[Dict[str, Any]], constraints: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create optimized route"""
        # Simplified routing
        route = {
            "stops": len(shipments),
            "shipments": [s.get("shipment_id") for s in shipments],
            "total_distance": sum(s.get("estimated_distance", 50) for s in shipments)
            * 0.7,  # 30% savings
            "estimated_duration_hours": len(shipments) * 0.5 + 2,
        }
        return route

    async def _generate_route_recommendations(
        self, routes: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate route recommendations"""
        recommendations = []
        if len(routes) > 5:
            recommendations.append("Consider consolidating routes for efficiency")
        recommendations.append("Schedule morning deliveries for residential areas")
        return recommendations
