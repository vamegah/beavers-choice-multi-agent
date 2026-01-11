# src/agents/operations/inventory_agent.py
import asyncio
import logging
import math
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.database_tools import DatabaseTools
from src.core.schemas import Message
from src.database.repositories.inventory_repository import InventoryRepository
from src.database.repositories.product_repository import ProductRepository
from src.utils.llm.client import LLMClient
from src.utils.llm.prompt_templates import AgentRole

# Set up module-level logger
logger = logging.getLogger(__name__)


class InventoryAgent(SpecializedAgent):
    """Inventory management agent for tracking, forecasting, and optimizing stock levels"""

    def __init__(
        self,
        inventory_repo: InventoryRepository = None,
        product_repo: ProductRepository = None,
        forecasting_horizon: int = 30,  # days
    ):
        super().__init__(
            role=AgentRole.INVENTORY,
            name="Inventory Manager",
            description="Manages inventory levels, forecasts demand, optimizes stock, and handles inventory-related queries",
            capabilities=[
                "inventory_tracking",
                "stock_forecasting",
                "reorder_planning",
                "warehouse_management",
                "inventory_optimization",
                "stock_alerts",
            ],
        )

        self.inventory_repo = inventory_repo or InventoryRepository()
        self.product_repo = product_repo or ProductRepository()
        self.forecasting_horizon = forecasting_horizon
        self.db_tools = DatabaseTools()

        # Inventory thresholds and parameters
        # product_id -> safety_stock
        self.safety_stock_levels: Dict[str, float] = {}
        self.reorder_points: Dict[str, int] = {}
        self.lead_times: Dict[str, int] = {}  # product_id -> lead_time_days

        # Initialize inventory tools
        self._initialize_inventory_tools()

        # System prompt for inventory management
        self.system_prompt = self._inventory_system_prompt()

        # Start background monitoring
        self._monitoring_task: Optional[asyncio.Task] = None

    def _inventory_system_prompt(self) -> str:
        """Inventory-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are the Inventory Manager for Beaver's Choice Paper Company.
Your responsibilities:
1. Track current inventory levels across all warehouses
2. Forecast demand and plan reorders
3. Optimize stock levels to minimize costs
4. Handle inventory queries and provide stock information
5. Generate inventory reports and alerts
6. Coordinate with logistics for stock transfers

Key Metrics:
- Safety Stock Levels
- Reorder Points (ROP)
- Economic Order Quantity (EOQ)
- Service Level Targets (95% for A items, 90% for B items, 85% for C items)
- Turnover Ratios

Always provide accurate, timely inventory information.
        """

    def _initialize_inventory_tools(self):
        """Initialize inventory-specific tools"""
        self.add_tool(
            name="get_inventory_levels",
            tool_func=self._get_inventory_levels,
            description="Get current inventory levels for products across warehouses",
        )

        self.add_tool(
            name="check_stock_availability",
            tool_func=self._check_stock_availability,
            description="Check if specific products are available in required quantities",
        )

        self.add_tool(
            name="forecast_demand",
            tool_func=self._forecast_demand,
            description="Forecast demand for products based on historical data",
        )

        self.add_tool(
            name="calculate_reorder_points",
            tool_func=self._calculate_reorder_points,
            description="Calculate reorder points and quantities for products",
        )

        self.add_tool(
            name="generate_inventory_report",
            tool_func=self._generate_inventory_report,
            description="Generate comprehensive inventory report",
        )

        self.add_tool(
            name="reserve_stock",
            tool_func=self._reserve_stock,
            description="Reserve stock for orders or transfers",
        )

        self.add_tool(
            name="update_inventory",
            tool_func=self._update_inventory,
            description="Update inventory levels after shipments or receipts",
        )

        self.add_tool(
            name="optimize_stock_levels",
            tool_func=self._optimize_stock_levels,
            description="Optimize stock levels based on demand patterns and costs",
        )

        self.add_tool(
            name="get_stock_alerts",
            tool_func=self._get_stock_alerts,
            description="Get alerts for low stock, expired items, or excess inventory",
        )

    async def _get_inventory_levels(
        self,
        product_ids: List[str] = None,
        warehouse_ids: List[str] = None,
        include_reserved: bool = False,
        **kwargs,
    ) -> List[Dict[str, Any]]:
        """Get current inventory levels"""
        try:
            inventory_data = await self.inventory_repo.get_inventory_levels(
                product_ids=product_ids, warehouse_ids=warehouse_ids
            )

            # Format response
            formatted_data = []
            for item in inventory_data:
                available_qty = item.get("quantity", 0)
                reserved_qty = item.get("reserved", 0)

                if include_reserved:
                    available_qty -= reserved_qty

                # Calculate days of supply if we have forecast
                days_of_supply = None
                if item.get("product_id") in self.safety_stock_levels:
                    daily_demand = await self._get_daily_demand(item["product_id"])
                    if daily_demand > 0:
                        days_of_supply = available_qty / daily_demand

                formatted_item = {
                    "product_id": item.get("product_id"),
                    "product_name": item.get("product_name", "Unknown"),
                    "warehouse_id": item.get("warehouse_id"),
                    "warehouse_name": item.get("warehouse_name", "Unknown"),
                    "available_quantity": max(available_qty, 0),
                    "reserved_quantity": reserved_qty,
                    "total_quantity": item.get("quantity", 0),
                    "unit_of_measure": item.get("unit", "units"),
                    "last_updated": item.get("last_updated"),
                    "location": item.get("location"),
                    "days_of_supply": days_of_supply,
                    "status": self._get_stock_status(
                        item.get("product_id"), available_qty
                    ),
                }
                formatted_data.append(formatted_item)

            return formatted_data

        except Exception as e:
            logger.error(f"Failed to get inventory levels: {e}")
            return []

    async def _check_stock_availability(
        self,
        product_requirements: List[Dict[str, Any]],
        warehouse_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Check stock availability for specific requirements"""
        try:
            results = []
            total_available = True
            unavailable_items = []

            for req in product_requirements:
                product_id = req.get("product_id")
                required_qty = req.get("quantity", 1)

                # Get current inventory
                inventory = await self._get_inventory_levels(
                    product_ids=[product_id],
                    warehouse_ids=[warehouse_id] if warehouse_id else None,
                    include_reserved=True,
                )

                if not inventory:
                    total_available = False
                    unavailable_items.append(
                        {
                            "product_id": product_id,
                            "required": required_qty,
                            "available": 0,
                            "message": "Product not found in inventory",
                        }
                    )
                    continue

                # Sum across warehouses if specific warehouse not specified
                total_available_qty = sum(
                    item["available_quantity"] for item in inventory
                )

                is_available = total_available_qty >= required_qty

                if not is_available:
                    total_available = False

                result = {
                    "product_id": product_id,
                    "product_name": (
                        inventory[0]["product_name"] if inventory else "Unknown"
                    ),
                    "required_quantity": required_qty,
                    "available_quantity": total_available_qty,
                    "available": is_available,
                    "shortage": max(0, required_qty - total_available_qty),
                    "warehouses": inventory if warehouse_id else [],
                    "suggestion": await self._get_availability_suggestion(
                        product_id, required_qty, total_available_qty
                    ),
                }
                results.append(result)

                if not is_available:
                    unavailable_items.append(result)

            return {
                "all_available": total_available,
                "results": results,
                "unavailable_items": unavailable_items,
                "summary": {
                    "total_items": len(product_requirements),
                    "available_items": len([r for r in results if r["available"]]),
                    "unavailable_items": len(unavailable_items),
                    "total_shortage": sum(
                        item["shortage"] for item in unavailable_items
                    ),
                },
            }

        except Exception as e:
            logger.error(f"Failed to check stock availability: {e}")
            return {"all_available": False, "error": str(e), "results": []}

    async def _forecast_demand(
        self,
        product_id: str = None,
        forecast_days: int = None,
        method: str = "moving_average",
        **kwargs,
    ) -> Dict[str, Any]:
        """Forecast demand for products"""
        try:
            forecast_days = forecast_days or self.forecasting_horizon

            # Get historical sales data
            historical_data = await self.inventory_repo.get_sales_history(
                product_id=product_id, days=90  # Last 90 days
            )

            if not historical_data:
                return {
                    "product_id": product_id,
                    "forecast": [],
                    "message": "Insufficient historical data for forecasting",
                    "confidence": "low",
                }

            # Calculate forecasts based on method
            if method == "moving_average":
                forecast = self._moving_average_forecast(historical_data, forecast_days)
            elif method == "exponential_smoothing":
                forecast = self._exponential_smoothing_forecast(
                    historical_data, forecast_days
                )
            else:
                forecast = self._simple_forecast(historical_data, forecast_days)

            # Calculate forecast accuracy metrics if we have recent actuals
            accuracy_metrics = await self._calculate_forecast_accuracy(product_id)

            # Update safety stock based on forecast
            if product_id:
                await self._update_safety_stock(product_id, forecast)

            return {
                "product_id": product_id,
                "forecast_method": method,
                "forecast_period_days": forecast_days,
                "daily_forecast": forecast,
                "total_forecast": sum(forecast),
                "average_daily_demand": (
                    sum(forecast) / len(forecast) if forecast else 0
                ),
                "peak_demand": max(forecast) if forecast else 0,
                "accuracy_metrics": accuracy_metrics,
                "confidence": self._get_forecast_confidence(
                    historical_data, accuracy_metrics
                ),
            }

        except Exception as e:
            logger.error(f"Failed to forecast demand: {e}")
            return {"error": str(e), "forecast": []}

    def _moving_average_forecast(
        self, historical_data: List[Dict[str, Any]], forecast_days: int
    ) -> List[float]:
        """Calculate moving average forecast"""
        # Extract daily quantities
        daily_quantities = [item.get("quantity", 0) for item in historical_data]

        if not daily_quantities:
            return [0] * forecast_days

        # Use 7-day moving average
        window_size = min(7, len(daily_quantities))
        moving_avg = sum(daily_quantities[-window_size:]) / window_size

        # Apply seasonality factor if available
        seasonality = self._get_seasonality_factor()

        return [moving_avg * seasonality] * forecast_days

    def _exponential_smoothing_forecast(
        self, historical_data: List[Dict[str, Any]], forecast_days: int
    ) -> List[float]:
        """Calculate exponential smoothing forecast"""
        # Simple implementation - in production would use proper algorithm
        quantities = [item.get("quantity", 0) for item in historical_data]

        if not quantities:
            return [0] * forecast_days

        # Simple exponential smoothing
        alpha = 0.3  # Smoothing factor
        forecast = quantities[-1]  # Start with last known value

        forecasts = []
        for _ in range(forecast_days):
            forecast = alpha * quantities[-1] + (1 - alpha) * forecast
            forecasts.append(forecast)

        return forecasts

    async def _calculate_reorder_points(
        self, product_ids: List[str] = None, service_level: float = 0.95, **kwargs
    ) -> List[Dict[str, Any]]:
        """Calculate reorder points and quantities"""
        try:
            if not product_ids:
                # Get all active products
                products = await self.product_repo.get_active_products()
                product_ids = [p["product_id"] for p in products]

            reorder_points = []

            for product_id in product_ids:
                # Get demand forecast
                forecast_result = await self._forecast_demand(product_id)
                daily_demand = forecast_result.get("average_daily_demand", 0)

                # Get lead time (default 5 days)
                lead_time = self.lead_times.get(product_id, 5)

                # Calculate safety stock
                demand_std = await self._get_demand_std(product_id)
                safety_stock = self._calculate_safety_stock(
                    demand_std, lead_time, service_level
                )

                # Calculate reorder point
                reorder_point = (daily_demand * lead_time) + safety_stock

                # Calculate economic order quantity
                eoq = await self._calculate_eoq(product_id, daily_demand)

                # Update internal tracking
                self.safety_stock_levels[product_id] = safety_stock
                self.reorder_points[product_id] = int(reorder_point)

                # Get current stock
                current_stock = await self._get_current_stock(product_id)

                reorder_points.append(
                    {
                        "product_id": product_id,
                        "product_name": await self._get_product_name(product_id),
                        "daily_demand": daily_demand,
                        "lead_time_days": lead_time,
                        "safety_stock": safety_stock,
                        "reorder_point": int(reorder_point),
                        "economic_order_quantity": int(eoq),
                        "current_stock": current_stock,
                        "need_to_order": current_stock <= reorder_point,
                        "order_quantity": (
                            max(int(eoq), int(reorder_point - current_stock))
                            if current_stock <= reorder_point
                            else 0
                        ),
                        "service_level": service_level,
                    }
                )

            return reorder_points

        except Exception as e:
            logger.error(f"Failed to calculate reorder points: {e}")
            return []

    def _calculate_safety_stock(
        self, demand_std: float, lead_time: int, service_level: float
    ) -> float:
        """Calculate safety stock using service level"""
        # Z-score for service level (simplified)
        z_scores = {
            0.85: 1.04,  # 85% service level
            0.90: 1.28,  # 90% service level
            0.95: 1.65,  # 95% service level
            0.99: 2.33,  # 99% service level
        }

        z = z_scores.get(service_level, 1.65)
        return z * demand_std * math.sqrt(lead_time)

    async def _calculate_eoq(self, product_id: str, annual_demand: float) -> float:
        """Calculate Economic Order Quantity"""
        try:
            # Get product cost data
            product = await self.product_repo.get_product(product_id)
            if not product:
                return 100  # Default

            # Convert daily to annual demand
            annual_demand_total = annual_demand * 250  # Working days

            # Cost parameters (simplified)
            ordering_cost = 50  # Fixed cost per order
            holding_cost_rate = 0.25  # 25% of unit cost
            unit_cost = product.get("cost", 10)
            holding_cost = unit_cost * holding_cost_rate

            # EOQ formula
            if holding_cost == 0:
                return 100

            eoq = math.sqrt((2 * annual_demand_total * ordering_cost) / holding_cost)
            return max(eoq, 1)

        except Exception as e:
            logger.error(f"Failed to calculate EOQ: {e}")
            return 100

    async def _generate_inventory_report(
        self, report_type: str = "summary", warehouse_ids: List[str] = None, **kwargs
    ) -> Dict[str, Any]:
        """Generate inventory report"""
        try:
            now = datetime.now()

            if report_type == "summary":
                return await self._generate_summary_report(warehouse_ids)
            elif report_type == "detailed":
                return await self._generate_detailed_report(warehouse_ids)
            elif report_type == "abc_analysis":
                return await self._generate_abc_analysis()
            elif report_type == "aging":
                return await self._generate_aging_report()
            else:
                return await self._generate_custom_report(report_type, warehouse_ids)

        except Exception as e:
            logger.error(f"Failed to generate inventory report: {e}")
            return {"error": str(e), "report_type": report_type}

    async def _generate_summary_report(
        self, warehouse_ids: List[str] = None
    ) -> Dict[str, Any]:
        """Generate summary inventory report"""
        # Get all inventory
        inventory = await self._get_inventory_levels(warehouse_ids=warehouse_ids)

        # Calculate totals
        total_items = len(inventory)
        total_value = sum(
            item.get("available_quantity", 0) * item.get("unit_cost", 0)
            for item in inventory
        )

        # Count by status
        status_counts = {}
        for item in inventory:
            status = item.get("status", "unknown")
            status_counts[status] = status_counts.get(status, 0) + 1

        # Get low stock items
        low_stock = [item for item in inventory if item.get("status") == "low"]

        # Get stock alerts
        alerts = await self._get_stock_alerts()

        return {
            "report_type": "summary",
            "generated_at": datetime.now().isoformat(),
            "warehouses": warehouse_ids or ["all"],
            "summary": {
                "total_products": total_items,
                "total_inventory_value": total_value,
                "status_distribution": status_counts,
                "low_stock_items": len(low_stock),
                "out_of_stock_items": status_counts.get("out", 0),
                "excess_stock_items": status_counts.get("excess", 0),
            },
            "key_alerts": alerts.get("critical_alerts", [])[:5],
            "recommendations": await self._generate_recommendations(inventory),
        }

    async def _reserve_stock(
        self,
        order_id: str,
        items: List[Dict[str, Any]],
        warehouse_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Reserve stock for an order"""
        try:
            # Check availability first
            availability = await self._check_stock_availability(items, warehouse_id)

            if not availability["all_available"]:
                return {
                    "success": False,
                    "order_id": order_id,
                    "message": "Insufficient stock available",
                    "unavailable_items": availability["unavailable_items"],
                }

            # Reserve stock for each item
            reservations = []
            for item in items:
                product_id = item["product_id"]
                quantity = item["quantity"]

                # Find best warehouse(s) to reserve from
                reservation_result = await self.inventory_repo.reserve_stock(
                    order_id=order_id,
                    product_id=product_id,
                    quantity=quantity,
                    warehouse_id=warehouse_id,
                )

                if reservation_result["success"]:
                    reservations.append(reservation_result)
                else:
                    # If reservation fails, release previous reservations
                    await self._release_reservations(order_id)
                    return {
                        "success": False,
                        "order_id": order_id,
                        "message": f"Failed to reserve {product_id}: {reservation_result.get('message')}",
                        "failed_product": product_id,
                    }

            return {
                "success": True,
                "order_id": order_id,
                "reservations": reservations,
                "message": f"Successfully reserved stock for order {order_id}",
                "reservation_id": f"RES_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            }

        except Exception as e:
            logger.error(f"Failed to reserve stock: {e}")
            return {
                "success": False,
                "order_id": order_id,
                "message": f"Reservation failed: {str(e)}",
            }

    async def _update_inventory(
        self,
        transaction_type: str,
        items: List[Dict[str, Any]],
        warehouse_id: str,
        reference_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Update inventory levels"""
        try:
            transaction_id = f"INV_{datetime.now().strftime('%Y%m%d%H%M%S')}"

            updates = []
            for item in items:
                product_id = item["product_id"]
                quantity = item["quantity"]

                update_result = await self.inventory_repo.update_inventory_level(
                    product_id=product_id,
                    warehouse_id=warehouse_id,
                    new_level=(
                        quantity if transaction_type == "receipt" else -quantity
                    ),
                    transaction_type=transaction_type,
                    reference_id=reference_id or transaction_id,
                )

                updates.append(
                    {
                        "product_id": product_id,
                        "quantity": quantity,
                        "success": update_result["success"],
                        "message": update_result.get("message", ""),
                    }
                )

            # Log transaction
            await self._log_inventory_transaction(
                transaction_id=transaction_id,
                transaction_type=transaction_type,
                warehouse_id=warehouse_id,
                items=items,
                reference_id=reference_id,
            )

            return {
                "success": all(u["success"] for u in updates),
                "transaction_id": transaction_id,
                "transaction_type": transaction_type,
                "updates": updates,
                "message": f"Inventory updated for {len(items)} items",
            }

        except Exception as e:
            logger.error(f"Failed to update inventory: {e}")
            return {"success": False, "error": str(e)}

    async def _optimize_stock_levels(
        self, products: List[str] = None, optimization_target: str = "cost", **kwargs
    ) -> Dict[str, Any]:
        """Optimize stock levels"""
        try:
            # Get current stock and forecasts
            if not products:
                products_data = await self.product_repo.get_active_products()
                products = [p["product_id"] for p in products_data]

            optimizations = []
            total_savings = 0
            total_reduction = 0

            for product_id in products:
                # Get current stock
                current_stock = await self._get_current_stock(product_id)

                # Get forecast and calculate optimal stock
                forecast = await self._forecast_demand(product_id)
                optimal_stock = self._calculate_optimal_stock(
                    forecast.get("daily_forecast", []),
                    current_stock,
                    optimization_target,
                )

                # Calculate adjustment
                adjustment = optimal_stock - current_stock

                if abs(adjustment) > 0:
                    # Calculate potential savings
                    savings = await self._calculate_stock_adjustment_savings(
                        product_id, adjustment
                    )

                    optimizations.append(
                        {
                            "product_id": product_id,
                            "product_name": await self._get_product_name(product_id),
                            "current_stock": current_stock,
                            "optimal_stock": optimal_stock,
                            "adjustment": adjustment,
                            "adjustment_type": (
                                "increase" if adjustment > 0 else "decrease"
                            ),
                            "savings_estimate": savings,
                            "priority": self._get_optimization_priority(
                                product_id, abs(adjustment), savings
                            ),
                        }
                    )

                    total_savings += savings
                    total_reduction += abs(adjustment) if adjustment < 0 else 0

            # Sort by priority
            optimizations.sort(key=lambda x: x["priority"], reverse=True)

            return {
                "optimization_target": optimization_target,
                "total_products_analyzed": len(products),
                "products_needing_adjustment": len(optimizations),
                "estimated_total_savings": total_savings,
                "total_stock_reduction": total_reduction,
                "optimizations": optimizations[:20],  # Top 20
                "recommendations": await self._generate_optimization_recommendations(
                    optimizations
                ),
            }

        except Exception as e:
            logger.error(f"Failed to optimize stock levels: {e}")
            return {"error": str(e)}

    async def _get_stock_alerts(
        self, alert_types: List[str] = None, severity: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Get stock alerts"""
        try:
            alert_types = alert_types or [
                "low_stock",
                "out_of_stock",
                "excess_stock",
                "expiring_soon",
            ]

            all_alerts = []
            critical_alerts = []

            # Check for low stock alerts
            if "low_stock" in alert_types:
                low_stock_alerts = await self._check_low_stock()
                all_alerts.extend(low_stock_alerts)
                critical_alerts.extend(
                    [a for a in low_stock_alerts if a.get("severity") == "critical"]
                )

            # Check for excess stock
            if "excess_stock" in alert_types:
                excess_alerts = await self._check_excess_stock()
                all_alerts.extend(excess_alerts)

            # Check for expiring items
            if "expiring_soon" in alert_types:
                expiring_alerts = await self._check_expiring_items()
                all_alerts.extend(expiring_alerts)
                critical_alerts.extend(
                    [a for a in expiring_alerts if a.get("severity") == "critical"]
                )

            # Filter by severity if specified
            if severity:
                all_alerts = [a for a in all_alerts if a.get("severity") == severity]
                critical_alerts = [
                    a for a in critical_alerts if a.get("severity") == severity
                ]

            return {
                "total_alerts": len(all_alerts),
                "critical_alerts": len(critical_alerts),
                "alerts": all_alerts,
                "critical_items": critical_alerts,
                "generated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get stock alerts: {e}")
            return {"error": str(e)}

    async def _check_low_stock(self) -> List[Dict[str, Any]]:
        """Check for low stock items"""
        alerts = []

        # Get reorder points for all products
        reorder_points = await self._calculate_reorder_points()

        for rp in reorder_points:
            if rp["need_to_order"]:
                product_id = rp["product_id"]
                current_stock = rp["current_stock"]
                reorder_point = rp["reorder_point"]

                # Calculate severity
                if current_stock <= 0:
                    severity = "critical"
                    message = f"OUT OF STOCK: {rp['product_name']}"
                elif current_stock <= reorder_point * 0.5:
                    severity = "high"
                    message = (
                        f"VERY LOW STOCK: {rp['product_name']} ({current_stock} left)"
                    )
                else:
                    severity = "medium"
                    message = f"LOW STOCK: {rp['product_name']} ({current_stock} left, reorder at {reorder_point})"

                alerts.append(
                    {
                        "product_id": product_id,
                        "product_name": rp["product_name"],
                        "alert_type": "low_stock",
                        "severity": severity,
                        "message": message,
                        "current_stock": current_stock,
                        "reorder_point": reorder_point,
                        "suggested_order": rp["order_quantity"],
                        "timestamp": datetime.now().isoformat(),
                    }
                )

        return alerts

    async def start_monitoring(self):
        """Start background monitoring for inventory"""
        if not self._monitoring_task:
            self._monitoring_task = asyncio.create_task(self._monitor_inventory())
            logger.info("Inventory monitoring started")

    async def stop_monitoring(self):
        """Stop background monitoring"""
        if self._monitoring_task:
            self._monitoring_task.cancel()
            try:
                await self._monitoring_task
            except asyncio.CancelledError:
                pass
            self._monitoring_task = None
            logger.info("Inventory monitoring stopped")

    async def _monitor_inventory(self):
        """Background task to monitor inventory"""
        while True:
            try:
                # Check for alerts
                alerts = await self._get_stock_alerts()

                # Send critical alerts
                for alert in alerts.get("critical_alerts", []):
                    await self._send_alert_notification(alert)

                # Update forecasts periodically
                await self._update_all_forecasts()

                # Sleep for 1 hour
                await asyncio.sleep(3600)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Inventory monitoring error: {e}")
                await asyncio.sleep(300)  # Retry in 5 minutes

    # Helper methods
    async def _get_current_stock(self, product_id: str) -> int:
        """Get current stock for a product"""
        inventory = await self._get_inventory_levels(product_ids=[product_id])
        return sum(item["available_quantity"] for item in inventory) if inventory else 0

    async def _get_product_name(self, product_id: str) -> str:
        """Get product name"""
        product = await self.product_repo.get_product(product_id)
        return product.get("name", "Unknown") if product else "Unknown"

    async def _get_daily_demand(self, product_id: str) -> float:
        """Get average daily demand"""
        forecast = await self._forecast_demand(product_id)
        return forecast.get("average_daily_demand", 0)

    async def _get_demand_std(self, product_id: str) -> float:
        """Get demand standard deviation"""
        # Simplified - in production would calculate from historical data
        daily_demand = await self._get_daily_demand(product_id)
        return daily_demand * 0.3  # Assume 30% variability

    def _get_stock_status(self, product_id: str, quantity: float) -> str:
        """Get stock status based on quantity"""
        safety_stock = self.safety_stock_levels.get(product_id, 0)

        if quantity <= 0:
            return "out"
        elif quantity <= safety_stock:
            return "low"
        elif quantity > safety_stock * 3:
            return "excess"
        else:
            return "normal"

    async def _get_availability_suggestion(
        self, product_id: str, required: int, available: int
    ) -> str:
        """Get suggestion for unavailable items"""
        if available >= required:
            return "Available"

        shortage = required - available

        # Check other warehouses
        all_inventory = await self._get_inventory_levels(product_ids=[product_id])
        total_available = sum(item["available_quantity"] for item in all_inventory)

        if total_available >= required:
            return f"Available in other warehouses (total: {total_available})"

        # Check lead time
        lead_time = self.lead_times.get(product_id, 5)

        # Get next expected receipt
        next_receipt = await self.inventory_repo.get_next_receipt(product_id)

        if next_receipt:
            return f"Next shipment in {next_receipt.get('days_until', lead_time)} days"
        else:
            return f"Lead time: {lead_time} days"

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process inventory-related inquiries"""
        # Add inventory-specific context
        inventory_context = {
            **(context or {}),
            "agent_type": "inventory",
            "forecasting_horizon": self.forecasting_horizon,
        }

        return await super().process(message, inventory_context)

    async def _locate_inventory(
        self,
        product_id: str,
        required_quantity: int = 1,
        warehouse_ids: List[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Locate inventory for a specific product"""
        try:
            # Get inventory levels
            inventory = await self._get_inventory_levels(
                product_ids=[product_id],
                warehouse_ids=warehouse_ids,
                include_reserved=True,
            )

            if not inventory:
                return {
                    "product_id": product_id,
                    "available": False,
                    "message": "Product not found in inventory",
                }

            # Find locations with sufficient stock
            locations = []
            total_available = 0

            for item in inventory:
                available_qty = item["available_quantity"]
                if available_qty >= required_quantity:
                    locations.append(
                        {
                            "warehouse_id": item["warehouse_id"],
                            "warehouse_name": item["warehouse_name"],
                            "available_quantity": available_qty,
                            "location": item.get("location"),
                        }
                    )
                    total_available += available_qty

            return {
                "product_id": product_id,
                "available": total_available >= required_quantity,
                "total_available_quantity": total_available,
                "locations": locations,
                "message": (
                    f"Found {len(locations)} locations with sufficient stock"
                    if locations
                    else "No locations with sufficient stock"
                ),
            }

        except Exception as e:
            logger.error(f"Failed to locate inventory: {e}")
            return {"error": str(e), "available": False}

    # Helper methods for inventory operations would go here
    async def _simple_forecast(
        self, historical_data: List[Dict[str, Any]], forecast_days: int
    ) -> List[float]:
        """Calculate simple average forecast"""
        # Extract daily quantities
        daily_quantities = [item.get("quantity", 0) for item in historical_data]

        if not daily_quantities:
            return [0] * forecast_days

        average_demand = sum(daily_quantities) / len(daily_quantities)

        return [average_demand] * forecast_days

    async def _calculate_forecast_accuracy(self, product_id: str) -> Dict[str, float]:
        """Calculate forecast accuracy metrics"""
        # Simplified - in production would compare past forecasts to actuals
        return {
            "mape": 15.0,  # Mean Absolute Percentage Error
            "mae": 10.0,  # Mean Absolute Error
            "rmse": 12.0,  # Root Mean Squared Error
        }

    async def _update_safety_stock(self, product_id: str, forecast: List[float]):
        """Update safety stock level based on forecast"""
        # Simplified - in production would use more sophisticated method
        daily_demand = sum(forecast) / len(forecast) if forecast else 0
        demand_std = daily_demand * 0.3  # Assume 30% variability
        lead_time = self.lead_times.get(product_id, 5)
        service_level = 0.95

        safety_stock = self._calculate_safety_stock(
            demand_std, lead_time, service_level
        )

        self.safety_stock_levels[product_id] = safety_stock

    async def _get_forecast_confidence(
        self,
        historical_data: List[Dict[str, Any]],
        accuracy_metrics: Dict[str, float],
    ) -> str:
        """Determine forecast confidence level"""
        mape = accuracy_metrics.get("mape", 100)

        if mape < 10:
            return "high"
        elif mape < 20:
            return "medium"
        else:
            return "low"

    async def _get_seasonality_factor(self) -> float:
        """Get seasonality factor"""
        # Simplified - in production would analyze historical data
        current_month = datetime.now().month
        if current_month in [11, 12]:  # Holiday season
            return 1.2
        elif current_month in [6, 7, 8]:  # Summer
            return 0.9
        else:
            return 1.0

    async def _generate_detailed_report(
        self, warehouse_ids: List[str] = None
    ) -> Dict[str, Any]:
        """Generate detailed inventory report"""
        # Get all inventory
        inventory = await self._get_inventory_levels(warehouse_ids=warehouse_ids)

        # Group by product and warehouse
        detailed_data = {}
        for item in inventory:
            product_id = item["product_id"]
            warehouse_id = item["warehouse_id"]

            if product_id not in detailed_data:
                detailed_data[product_id] = {
                    "product_name": item.get("product_name", "Unknown"),
                    "warehouses": {},
                }

            detailed_data[product_id]["warehouses"][warehouse_id] = {
                "warehouse_name": item.get("warehouse_name", "Unknown"),
                "available_quantity": item.get("available_quantity", 0),
                "reserved_quantity": item.get("reserved_quantity", 0),
                "unit_cost": item.get("unit_cost", 0),
                "total_value": item.get("available_quantity", 0)
                * item.get("unit_cost", 0),
                "status": item.get("status", "unknown"),
            }

        return {
            "report_type": "detailed",
            "generated_at": datetime.now().isoformat(),
            "warehouses": warehouse_ids or ["all"],
            "detailed_inventory": detailed_data,
        }

    async def _generate_abc_analysis(self) -> Dict[str, Any]:
        """Generate ABC analysis report"""
        # Get all inventory
        inventory = await self._get_inventory_levels()

        # Calculate total value per product
        product_values = {}
        for item in inventory:
            product_id = item["product_id"]
            total_value = item.get("available_quantity", 0) * item.get("unit_cost", 0)

            if product_id not in product_values:
                product_values[product_id] = {
                    "product_name": item.get("product_name", "Unknown"),
                    "total_value": 0,
                }

            product_values[product_id]["total_value"] += total_value

        # Sort products by total value
        sorted_products = sorted(
            product_values.items(),
            key=lambda x: x[1]["total_value"],
            reverse=True,
        )

        # Calculate cumulative value and classify
        total_inventory_value = sum(p[1]["total_value"] for p in sorted_products)
        cumulative_value = 0
        abc_classification = []

        for product_id, data in sorted_products:
            cumulative_value += data["total_value"]
            cumulative_percentage = (cumulative_value / total_inventory_value) * 100

            if cumulative_percentage <= 70:
                classification = "A"
            elif cumulative_percentage <= 90:
                classification = "B"
            else:
                classification = "C"

            abc_classification.append(
                {
                    "product_id": product_id,
                    "product_name": data["product_name"],
                    "total_value": data["total_value"],
                    "cumulative_percentage": cumulative_percentage,
                    "classification": classification,
                }
            )

        return {
            "report_type": "abc_analysis",
            "generated_at": datetime.now().isoformat(),
            "total_inventory_value": total_inventory_value,
            "abc_classification": abc_classification,
        }

    async def _generate_aging_report(self) -> Dict[str, Any]:
        """Generate inventory aging report"""
        # Get all inventory with receipt dates
        inventory = await self.inventory_repo.get_inventory_with_receipt_dates()

        aging_buckets = {
            "0-30_days": [],
            "31-60_days": [],
            "61-90_days": [],
            "91-180_days": [],
            "181+_days": [],
        }

        now = datetime.now()

        for item in inventory:
            receipt_date = item.get("receipt_date")
            if not receipt_date:
                continue

            age_days = (now - receipt_date).days

            if age_days <= 30:
                bucket = "0-30_days"
            elif age_days <= 60:
                bucket = "31-60_days"
            elif age_days <= 90:
                bucket = "61-90_days"
            elif age_days <= 180:
                bucket = "91-180_days"
            else:
                bucket = "181+_days"

            aging_buckets[bucket].append(
                {
                    "product_id": item["product_id"],
                    "product_name": item.get("product_name", "Unknown"),
                    "warehouse_id": item["warehouse_id"],
                    "available_quantity": item.get("available_quantity", 0),
                    "age_days": age_days,
                }
            )

        return {
            "report_type": "aging",
            "generated_at": datetime.now().isoformat(),
            "aging_buckets": aging_buckets,
        }

    async def _generate_custom_report(
        self, report_type: str, warehouse_ids: List[str] = None
    ) -> Dict[str, Any]:
        """Generate custom inventory report"""
        # Placeholder for custom report logic
        return {
            "report_type": report_type,
            "generated_at": datetime.now().isoformat(),
            "warehouses": warehouse_ids or ["all"],
            "data": [],
            "message": "Custom report generation not implemented yet.",
        }

    async def _generate_recommendations(
        self, inventory: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Generate inventory management recommendations"""
        recommendations = []

        # Example recommendation: review low stock items
        low_stock_items = [item for item in inventory if item.get("status") == "low"]

        if low_stock_items:
            recommendations.append(
                {
                    "type": "review_low_stock",
                    "message": f"Review {len(low_stock_items)} low stock items for replenishment.",
                    "items": [
                        {
                            "product_id": item["product_id"],
                            "product_name": item.get("product_name", "Unknown"),
                            "available_quantity": item.get("available_quantity", 0),
                        }
                        for item in low_stock_items
                    ],
                }
            )

        return recommendations

    async def _log_inventory_transaction(
        self,
        transaction_id: str,
        transaction_type: str,
        warehouse_id: str,
        items: List[Dict[str, Any]],
        reference_id: str = None,
    ):
        """Log inventory transaction"""
        await self.inventory_repo.log_transaction(
            transaction_id=transaction_id,
            transaction_type=transaction_type,
            warehouse_id=warehouse_id,
            items=items,
            reference_id=reference_id,
        )

    async def _calculate_optimal_stock(
        self,
        daily_forecast: List[float],
        current_stock: int,
        optimization_target: str,
    ) -> int:
        """Calculate optimal stock level based on forecast and target"""
        average_daily_demand = (
            sum(daily_forecast) / len(daily_forecast) if daily_forecast else 0
        )

        lead_time = 7  # Assume 7 days lead time
        safety_stock = self.safety_stock_levels.get("default", 50)

        if optimization_target == "cost":
            optimal_stock = int(average_daily_demand * lead_time + safety_stock * 0.8)
        elif optimization_target == "service_level":
            optimal_stock = int(average_daily_demand * lead_time + safety_stock * 1.2)
        else:
            optimal_stock = int(average_daily_demand * lead_time + safety_stock)

        return max(optimal_stock, 0)

    async def _calculate_stock_adjustment_savings(
        self, product_id: str, adjustment: int
    ) -> float:
        """Calculate estimated savings from stock adjustment"""
        unit_cost = 10.0  # Placeholder for unit cost
        holding_cost_rate = 0.2  # 20% annual holding cost

        annual_holding_cost = unit_cost * holding_cost_rate

        if adjustment < 0:
            # Savings from reducing excess stock
            savings = (
                abs(adjustment) * annual_holding_cost / 365 * 30
            )  # Monthly savings
        else:
            # Cost of additional stock
            savings = -adjustment * annual_holding_cost / 365 * 30  # Monthly cost

        return round(savings, 2)

    async def _get_optimization_priority(
        self, product_id: str, adjustment_magnitude: int, savings: float
    ) -> float:
        """Determine optimization priority score"""
        # Higher savings and larger adjustments get higher priority
        priority = (savings * 0.7) + (adjustment_magnitude * 0.3)
        return priority

    async def _generate_optimization_recommendations(
        self, optimizations: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Generate recommendations based on optimizations"""
        recommendations = []

        for opt in optimizations:
            if opt["adjustment_type"] == "increase":
                message = (
                    f"Consider increasing stock of {opt['product_name']} "
                    f"by {opt['adjustment']} units to meet forecasted demand."
                )
            else:
                message = (
                    f"Consider decreasing stock of {opt['product_name']} "
                    f"by {abs(opt['adjustment'])} units to reduce holding costs."
                )

            recommendations.append(
                {
                    "product_id": opt["product_id"],
                    "product_name": opt["product_name"],
                    "adjustment": opt["adjustment"],
                    "savings_estimate": opt["savings_estimate"],
                    "message": message,
                }
            )

        return recommendations

    async def _check_excess_stock(self) -> List[Dict[str, Any]]:
        """Check for excess stock items"""
        alerts = []

        # Get all inventory
        inventory = await self._get_inventory_levels()

        for item in inventory:
            status = item.get("status")
            if status == "excess":
                product_id = item["product_id"]
                current_stock = item["available_quantity"]
                safety_stock = self.safety_stock_levels.get(product_id, 0)

                severity = "medium" if current_stock <= safety_stock * 4 else "low"
                message = f"EXCESS STOCK: {item.get('product_name', 'Unknown')} ({current_stock} units available)"

                alerts.append(
                    {
                        "product_id": product_id,
                        "product_name": item.get("product_name", "Unknown"),
                        "alert_type": "excess_stock",
                        "severity": severity,
                        "message": message,
                        "current_stock": current_stock,
                        "safety_stock": safety_stock,
                        "timestamp": datetime.now().isoformat(),
                    }
                )

        return alerts

    async def _check_expiring_items(self) -> List[Dict[str, Any]]:
        """Check for items nearing expiration"""
        alerts = []

        # Get all inventory
        inventory = await self._get_inventory_levels()

        for item in inventory:
            expiration_date_str = item.get("expiration_date")
            if expiration_date_str:
                expiration_date = datetime.fromisoformat(expiration_date_str)
                days_to_expire = (expiration_date - datetime.now()).days

                if days_to_expire <= 30:  # Threshold for expiring soon
                    product_id = item["product_id"]
                    current_stock = item["available_quantity"]
                    message = (
                        f"EXPIRING SOON: {item.get('product_name', 'Unknown')} "
                        f"expires in {days_to_expire} days ({current_stock} units available)"
                    )

                    alerts.append(
                        {
                            "product_id": product_id,
                            "product_name": item.get("product_name", "Unknown"),
                            "alert_type": "expiring_soon",
                            "severity": "high" if days_to_expire <= 7 else "medium",
                            "message": message,
                            "current_stock": current_stock,
                            "expiration_date": expiration_date_str,
                            "timestamp": datetime.now().isoformat(),
                        }
                    )

        return alerts

    async def _send_alert_notification(self, alert: Dict[str, Any]) -> None:
        """Send alert notification"""
        # TODO: Placeholder for sending notification logic
        print(f"ALERT: {alert['message']}")

    async def _update_all_forecasts(self) -> None:
        """Update all demand forecasts"""
        # TODO:  Placeholder for updating forecasts logic
        print("Updating all demand forecasts...")
