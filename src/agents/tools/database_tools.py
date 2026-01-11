# src/agents/tools/database_tools.py
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple, Union

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError, ValidationError
from src.database.core.database import AsyncDatabase
from src.utils.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    async_circuit_breaker_decorator,
)
from src.utils.resilience.retry import RetryConfig, retry_with_backoff

logger = get_logger(__name__)


class DatabaseTools:
    """Comprehensive database interaction tools with error handling and resilience"""

    def __init__(self, db: AsyncDatabase = None, max_retries: int = 3):
        self.db = db or AsyncDatabase()
        self.max_retries = max_retries

        # Import CircuitBreakerConfig for proper initialization
        from src.utils.resilience.circuit_breaker import CircuitBreakerConfig

        circuit_config = CircuitBreakerConfig(
            failure_threshold=5, reset_timeout=60.0, name="database_tools"
        )
        self.circuit_breaker = CircuitBreaker(circuit_config)

        # Cache for frequently accessed data
        self._cache: Dict[str, Tuple[Any, datetime]] = {}
        self._cache_ttl = 300  # 5 minutes

        # Query templates for common operations
        self._query_templates = self._initialize_query_templates()

    def _initialize_query_templates(self) -> Dict[str, str]:
        """Initialize SQL query templates"""
        return {
            "select_customer": """
                SELECT customer_id, name, email, company, phone, 
                       customer_type, created_at, last_order_date,
                       total_orders, total_spent, discount_rate
                FROM customers 
                WHERE {condition}
            """,
            "select_product": """
                SELECT product_id, sku, name, description, category,
                       unit_price, weight_g, dimensions, color,
                       recycled_content, brightness, opacity,
                       stock_quantity, reorder_level, is_active
                FROM products 
                WHERE {condition}
            """,
            "select_inventory": """
                SELECT i.inventory_id, i.product_id, p.name as product_name,
                       p.sku, i.warehouse_id, w.name as warehouse_name,
                       i.quantity, i.reserved_quantity, i.available_quantity,
                       i.last_updated, i.reorder_point
                FROM inventory i
                JOIN products p ON i.product_id = p.product_id
                JOIN warehouses w ON i.warehouse_id = w.warehouse_id
                WHERE {condition}
            """,
            "select_order": """
                SELECT o.order_id, o.customer_id, c.name as customer_name,
                       o.order_date, o.total_amount, o.status,
                       o.shipping_address, o.billing_address,
                       o.payment_method, o.tracking_number,
                       o.estimated_delivery, o.actual_delivery,
                       COUNT(oi.item_id) as item_count
                FROM orders o
                JOIN customers c ON o.customer_id = c.customer_id
                LEFT JOIN order_items oi ON o.order_id = oi.order_id
                WHERE {condition}
                GROUP BY o.order_id, c.name
            """,
            "select_order_items": """
                SELECT oi.item_id, oi.order_id, oi.product_id,
                       p.name as product_name, p.sku,
                       oi.quantity, oi.unit_price, oi.total_price,
                       oi.discount_percentage, oi.discount_amount
                FROM order_items oi
                JOIN products p ON oi.product_id = p.product_id
                WHERE {condition}
            """,
        }

    @asynccontextmanager
    async def _get_connection(self):
        """Get database connection with automatic cleanup"""
        connection = None
        try:
            connection = await self.db.get_db_connection()
            yield connection
        finally:
            if connection:
                await connection.disconnect()

    @retry_with_backoff(RetryConfig(max_retries=3, base_delay=2.0))
    @async_circuit_breaker_decorator(CircuitBreakerConfig(name="database_query"))
    async def execute_query(
        self, query: str, params: Dict[str, Any] = None, fetch: bool = True
    ) -> Union[List[Dict[str, Any]], int]:
        """Execute a database query with retry and circuit breaker"""
        try:
            async with self._get_connection() as conn:
                if fetch:
                    results = await conn.fetch_all(query, params or {})
                    return [dict(row) for row in results]
                else:
                    result = await conn.execute(query, params or {})
                    return result.rowcount if result else 0

        except Exception as e:
            logger.error(
                f"Database query failed: {e}",
                extra={
                    "query": query[:200],
                    "params": str(params)[:200] if params else None,
                },
            )
            raise DatabaseError(f"Query execution failed: {str(e)}")

    async def get_customer(
        self, customer_id: str = None, email: str = None, phone: str = None
    ) -> Optional[Dict[str, Any]]:
        """Get customer by ID, email, or phone with caching"""
        cache_key = f"customer_{customer_id or email or phone}"

        # Check cache first
        cached_data = self._get_from_cache(cache_key)
        if cached_data:
            logger.debug(f"Returning cached customer data for {cache_key}")
            return cached_data

        try:
            conditions = []
            params = {}

            if customer_id:
                conditions.append("customer_id = :customer_id")
                params["customer_id"] = customer_id
            elif email:
                conditions.append("email = :email")
                params["email"] = email
            elif phone:
                conditions.append("phone = :phone")
                params["phone"] = phone
            else:
                raise ValidationError("Must provide customer_id, email, or phone")

            query = self._query_templates["select_customer"].format(
                condition=" AND ".join(conditions)
            )

            results = await self.execute_query(query, params)

            if results:
                customer_data = results[0]
                # Cache the result
                self._set_cache(cache_key, customer_data)
                return customer_data

            return None

        except Exception as e:
            logger.error(f"Failed to get customer: {e}")
            return None

    async def search_customers(
        self, search_term: str, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Search customers by name, email, or company"""
        try:
            query = """
                SELECT customer_id, name, email, company, phone,
                       customer_type, created_at, total_orders
                FROM customers
                WHERE name ILIKE :search_term 
                   OR email ILIKE :search_term 
                   OR company ILIKE :search_term
                ORDER BY 
                    CASE 
                        WHEN name ILIKE :search_term THEN 1
                        WHEN email ILIKE :search_term THEN 2
                        WHEN company ILIKE :search_term THEN 3
                    END,
                    total_orders DESC
                LIMIT :limit
            """

            params = {"search_term": f"%{search_term}%", "limit": limit}

            return await self.execute_query(query, params)

        except Exception as e:
            logger.error(f"Failed to search customers: {e}")
            return []

    async def get_product(
        self, product_id: str = None, sku: str = None
    ) -> Optional[Dict[str, Any]]:
        """Get product by ID or SKU"""
        try:
            conditions = []
            params = {}

            if product_id:
                conditions.append("product_id = :product_id")
                params["product_id"] = product_id
            elif sku:
                conditions.append("sku = :sku")
                params["sku"] = sku
            else:
                raise ValidationError("Must provide product_id or sku")

            query = self._query_templates["select_product"].format(
                condition=" AND ".join(conditions)
            )

            results = await self.execute_query(query, params)
            return results[0] if results else None

        except Exception as e:
            logger.error(f"Failed to get product: {e}")
            return None

    async def search_products(
        self,
        search_term: str,
        category: str = None,
        min_price: float = None,
        max_price: float = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Search products with filters"""
        try:
            query = """
                SELECT product_id, sku, name, description, category,
                       unit_price, stock_quantity, recycled_content,
                       brightness, opacity, is_active
                FROM products
                WHERE (name ILIKE :search_term 
                    OR description ILIKE :search_term 
                    OR sku ILIKE :search_term)
                    AND is_active = true
            """

            params = {"search_term": f"%{search_term}%"}

            conditions = []
            if category:
                conditions.append("category = :category")
                params["category"] = category

            if min_price is not None:
                conditions.append("unit_price >= :min_price")
                params["min_price"] = min_price

            if max_price is not None:
                conditions.append("unit_price <= :max_price")
                params["max_price"] = max_price

            if conditions:
                query += " AND " + " AND ".join(conditions)

            query += " ORDER BY unit_price ASC LIMIT :limit"
            params["limit"] = limit

            return await self.execute_query(query, params)

        except Exception as e:
            logger.error(f"Failed to search products: {e}")
            return []

    async def check_inventory(
        self, product_id: str, warehouse_id: str = None
    ) -> Dict[str, Any]:
        """Check inventory levels for a product"""
        try:
            conditions = ["i.product_id = :product_id"]
            params = {"product_id": product_id}

            if warehouse_id:
                conditions.append("i.warehouse_id = :warehouse_id")
                params["warehouse_id"] = warehouse_id

            query = self._query_templates["select_inventory"].format(
                condition=" AND ".join(conditions)
            )

            results = await self.execute_query(query, params)

            if not results:
                # Get product info for better error message
                product = await self.get_product(product_id)
                return {
                    "available": False,
                    "message": f"Product '{product.get('name', product_id)}' not found in inventory",
                    "stock_level": 0,
                    "warehouses": [],
                }

            # Calculate total availability
            total_quantity = sum(item["quantity"] for item in results)
            total_available = sum(item["available_quantity"] for item in results)

            warehouse_info = []
            for item in results:
                warehouse_info.append(
                    {
                        "warehouse_id": item["warehouse_id"],
                        "warehouse_name": item["warehouse_name"],
                        "quantity": item["quantity"],
                        "available": item["available_quantity"],
                        "reserved": item["reserved_quantity"],
                        "reorder_point": item["reorder_point"],
                    }
                )

            return {
                "available": total_available > 0,
                "product_id": product_id,
                "total_quantity": total_quantity,
                "total_available": total_available,
                "warehouses": warehouse_info,
                "message": f"Total available: {total_available} units across {len(warehouse_info)} warehouse(s)",
            }

        except Exception as e:
            logger.error(f"Failed to check inventory: {e}")
            return {
                "available": False,
                "message": f"Error checking inventory: {str(e)}",
            }

    async def reserve_inventory(
        self, product_id: str, quantity: int, warehouse_id: str = None
    ) -> Dict[str, Any]:
        """Reserve inventory for an order"""
        try:
            # First check availability
            inventory_check = await self.check_inventory(product_id, warehouse_id)

            if not inventory_check["available"]:
                return {
                    "success": False,
                    "message": inventory_check["message"],
                    "reserved": 0,
                }

            if inventory_check["total_available"] < quantity:
                return {
                    "success": False,
                    "message": f"Insufficient inventory. Available: {inventory_check['total_available']}, Requested: {quantity}",
                    "available": inventory_check["total_available"],
                    "reserved": 0,
                }

            # Reserve from specific warehouse or distribute
            if warehouse_id:
                # Reserve from specific warehouse
                query = """
                    UPDATE inventory 
                    SET reserved_quantity = reserved_quantity + :quantity,
                        available_quantity = quantity - (reserved_quantity + :quantity),
                        last_updated = NOW()
                    WHERE product_id = :product_id 
                    AND warehouse_id = :warehouse_id
                    AND available_quantity >= :quantity
                    RETURNING inventory_id, available_quantity
                """

                params = {
                    "product_id": product_id,
                    "warehouse_id": warehouse_id,
                    "quantity": quantity,
                }

                results = await self.execute_query(query, params, fetch=True)

            else:
                # Distribute reservation across warehouses (FIFO)
                query = """
                    WITH available_inventory AS (
                        SELECT inventory_id, warehouse_id, 
                               available_quantity,
                               ROW_NUMBER() OVER (ORDER BY last_updated) as rn
                        FROM inventory
                        WHERE product_id = :product_id
                        AND available_quantity > 0
                    )
                    UPDATE inventory i
                    SET reserved_quantity = reserved_quantity + ai.available_quantity,
                        available_quantity = 0,
                        last_updated = NOW()
                    FROM available_inventory ai
                    WHERE i.inventory_id = ai.inventory_id
                    AND ai.rn <= (
                        SELECT COUNT(*)
                        FROM available_inventory
                        WHERE SUM(available_quantity) OVER (ORDER BY rn) <= :quantity
                    )
                    RETURNING i.inventory_id, i.warehouse_id, ai.available_quantity as reserved_qty
                """

                params = {"product_id": product_id, "quantity": quantity}

                results = await self.execute_query(query, params, fetch=True)

            if not results:
                return {
                    "success": False,
                    "message": "Failed to reserve inventory",
                    "reserved": 0,
                }

            total_reserved = sum(item.get("reserved_qty", 0) for item in results)

            return {
                "success": True,
                "message": f"Successfully reserved {total_reserved} units",
                "reserved": total_reserved,
                "details": results,
            }

        except Exception as e:
            logger.error(f"Failed to reserve inventory: {e}")
            return {
                "success": False,
                "message": f"Error reserving inventory: {str(e)}",
                "reserved": 0,
            }

    async def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order details"""
        try:
            query = self._query_templates["select_order"].format(
                condition="o.order_id = :order_id"
            )

            params = {"order_id": order_id}

            results = await self.execute_query(query, params)

            if results:
                order = results[0]

                # Get order items
                items_query = self._query_templates["select_order_items"].format(
                    condition="oi.order_id = :order_id"
                )

                items = await self.execute_query(items_query, params)
                order["items"] = items

                return order

            return None

        except Exception as e:
            logger.error(f"Failed to get order: {e}")
            return None

    async def create_order(
        self,
        customer_id: str,
        items: List[Dict[str, Any]],
        shipping_address: Dict[str, Any],
        billing_address: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """Create a new order with transaction"""
        try:
            async with self._get_connection() as conn:
                # Start transaction
                await conn.begin()

                try:
                    # Generate order ID
                    order_id = f"ORD{datetime.now().strftime('%Y%m%d%H%M%S')}"

                    # Calculate totals
                    subtotal = 0
                    order_items = []

                    for item in items:
                        product_id = item["product_id"]
                        quantity = item["quantity"]

                        # Get product price
                        product = await self.get_product(product_id)
                        if not product:
                            raise ValidationError(f"Product {product_id} not found")

                        unit_price = product["unit_price"]
                        item_total = unit_price * quantity
                        subtotal += item_total

                        order_items.append(
                            {
                                "product_id": product_id,
                                "quantity": quantity,
                                "unit_price": unit_price,
                                "total_price": item_total,
                            }
                        )

                    # Apply customer discount if any
                    customer = await self.get_customer(customer_id)
                    discount_rate = customer.get("discount_rate", 0) if customer else 0
                    discount_amount = subtotal * (discount_rate / 100)
                    total = subtotal - discount_amount

                    # Create order record
                    order_query = """
                        INSERT INTO orders (
                            order_id, customer_id, order_date, subtotal,
                            discount_amount, total_amount, shipping_address,
                            billing_address, status
                        ) VALUES (
                            :order_id, :customer_id, NOW(), :subtotal,
                            :discount_amount, :total_amount, :shipping_address,
                            :billing_address, 'pending'
                        ) RETURNING order_id
                    """

                    order_params = {
                        "order_id": order_id,
                        "customer_id": customer_id,
                        "subtotal": subtotal,
                        "discount_amount": discount_amount,
                        "total_amount": total,
                        "shipping_address": json.dumps(shipping_address),
                        "billing_address": json.dumps(
                            billing_address or shipping_address
                        ),
                    }

                    await conn.execute(order_query, order_params)

                    # Create order items
                    for item in order_items:
                        item_query = """
                            INSERT INTO order_items (
                                order_id, product_id, quantity,
                                unit_price, total_price
                            ) VALUES (
                                :order_id, :product_id, :quantity,
                                :unit_price, :total_price
                            )
                        """

                        item_params = {
                            "order_id": order_id,
                            "product_id": item["product_id"],
                            "quantity": item["quantity"],
                            "unit_price": item["unit_price"],
                            "total_price": item["total_price"],
                        }

                        await conn.execute(item_query, item_params)

                    # Commit transaction
                    await conn.commit()

                    return {
                        "success": True,
                        "order_id": order_id,
                        "message": "Order created successfully",
                        "order_details": {
                            "subtotal": subtotal,
                            "discount": discount_amount,
                            "total": total,
                            "item_count": len(order_items),
                        },
                    }

                except Exception as e:
                    await conn.rollback()
                    raise

        except Exception as e:
            logger.error(f"Failed to create order: {e}")
            return {"success": False, "message": f"Error creating order: {str(e)}"}

    async def update_order_status(
        self, order_id: str, status: str, tracking_number: str = None
    ) -> bool:
        """Update order status"""
        try:
            query = """
                UPDATE orders 
                SET status = :status,
                    updated_at = NOW()
            """

            params = {"order_id": order_id, "status": status}

            if tracking_number:
                query += ", tracking_number = :tracking_number"
                params["tracking_number"] = tracking_number

            query += " WHERE order_id = :order_id"

            rows_affected = await self.execute_query(query, params, fetch=False)

            return rows_affected > 0

        except Exception as e:
            logger.error(f"Failed to update order status: {e}")
            return False

    async def get_sales_data(
        self, start_date: str = None, end_date: str = None, category: str = None
    ) -> Dict[str, Any]:
        """Get sales data for reporting"""
        try:
            conditions = ["o.status = 'completed'"]
            params = {}

            if start_date:
                conditions.append("o.order_date >= :start_date")
                params["start_date"] = start_date

            if end_date:
                conditions.append("o.order_date <= :end_date")
                params["end_date"] = end_date

            where_clause = " AND ".join(conditions) if conditions else "1=1"

            # Sales summary
            summary_query = f"""
                SELECT 
                    COUNT(DISTINCT o.order_id) as total_orders,
                    COUNT(DISTINCT o.customer_id) as total_customers,
                    SUM(o.total_amount) as total_revenue,
                    AVG(o.total_amount) as avg_order_value,
                    MIN(o.order_date) as first_order_date,
                    MAX(o.order_date) as last_order_date
                FROM orders o
                WHERE {where_clause}
            """

            summary = await self.execute_query(summary_query, params)

            # Top products
            products_query = f"""
                SELECT 
                    p.product_id,
                    p.name as product_name,
                    p.category,
                    COUNT(DISTINCT oi.order_id) as order_count,
                    SUM(oi.quantity) as total_quantity,
                    SUM(oi.total_price) as total_revenue
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.order_id
                JOIN products p ON oi.product_id = p.product_id
                WHERE {where_clause}
                GROUP BY p.product_id, p.name, p.category
                ORDER BY total_revenue DESC
                LIMIT 10
            """

            top_products = await self.execute_query(products_query, params)

            # Sales by category
            if category:
                category_filter = "AND p.category = :category"
                params["category"] = category
            else:
                category_filter = ""

            category_query = f"""
                SELECT 
                    p.category,
                    COUNT(DISTINCT oi.order_id) as order_count,
                    SUM(oi.quantity) as total_quantity,
                    SUM(oi.total_price) as total_revenue
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.order_id
                JOIN products p ON oi.product_id = p.product_id
                WHERE {where_clause} {category_filter}
                GROUP BY p.category
                ORDER BY total_revenue DESC
            """

            category_sales = await self.execute_query(category_query, params)

            return {
                "summary": summary[0] if summary else {},
                "top_products": top_products,
                "category_sales": category_sales,
                "time_period": {"start": start_date, "end": end_date},
            }

        except Exception as e:
            logger.error(f"Failed to get sales data: {e}")
            return {}

    def _get_from_cache(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        if key in self._cache:
            value, timestamp = self._cache[key]
            if datetime.now() - timestamp < timedelta(seconds=self._cache_ttl):
                return value
            else:
                # Cache expired
                del self._cache[key]
        return None

    def _set_cache(self, key: str, value: Any):
        """Set value in cache"""
        self._cache[key] = (value, datetime.now())

        # Cleanup expired cache entries if cache is too large
        if len(self._cache) > 1000:
            expired_keys = [
                k
                for k, (_, timestamp) in self._cache.items()
                if datetime.now() - timestamp > timedelta(seconds=self._cache_ttl)
            ]
            for k in expired_keys:
                del self._cache[k]

    async def health_check(self) -> Dict[str, Any]:
        """Perform database health check"""
        try:
            start_time = datetime.now()

            # Test connection
            test_query = "SELECT 1 as test"
            result = await self.execute_query(test_query)

            latency = (datetime.now() - start_time).total_seconds() * 1000

            return {
                "status": "healthy" if result else "unhealthy",
                "latency_ms": round(latency, 2),
                "cache_size": len(self._cache),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }

    async def query_database(
        self,
        query_type: str,
        filters: Dict[str, Any] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Generic database query method for flexible data retrieval

        Args:
            query_type: Type of query (customers, products, orders, inventory, sales)
            filters: Dictionary of filter conditions
            limit: Maximum number of results
            offset: Number of results to skip

        Returns:
            Dictionary with query results and metadata
        """
        try:
            filters = filters or {}

            if query_type == "customers":
                return await self._query_customers(filters, limit, offset)
            elif query_type == "products":
                return await self._query_products(filters, limit, offset)
            elif query_type == "orders":
                return await self._query_orders(filters, limit, offset)
            elif query_type == "inventory":
                return await self._query_inventory(filters, limit, offset)
            elif query_type == "sales":
                return await self._query_sales(filters, limit, offset)
            else:
                raise ValidationError(f"Unknown query type: {query_type}")

        except Exception as e:
            logger.error(f"Query failed for type {query_type}: {e}")
            return {"success": False, "error": str(e), "results": [], "count": 0}

    async def _query_customers(
        self, filters: Dict[str, Any], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Query customers with filters"""
        query = """
            SELECT customer_id, name, email, company, phone,
                customer_type, created_at, total_orders, total_spent
            FROM customers
            WHERE 1=1
        """
        params = {"limit": limit, "offset": offset}

        if filters.get("customer_type"):
            query += " AND customer_type = :customer_type"
            params["customer_type"] = filters["customer_type"]

        if filters.get("min_orders"):
            query += " AND total_orders >= :min_orders"
            params["min_orders"] = filters["min_orders"]

        if filters.get("min_spent"):
            query += " AND total_spent >= :min_spent"
            params["min_spent"] = filters["min_spent"]

        query += " ORDER BY created_at DESC LIMIT :limit OFFSET :offset"

        results = await self.execute_query(query, params)

        return {
            "success": True,
            "results": results,
            "count": len(results),
            "query_type": "customers",
        }

    async def _query_products(
        self, filters: Dict[str, Any], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Query products with filters"""
        query = """
            SELECT product_id, sku, name, category, unit_price,
                stock_quantity, recycled_content, is_active
            FROM products
            WHERE is_active = true
        """
        params = {"limit": limit, "offset": offset}

        if filters.get("category"):
            query += " AND category = :category"
            params["category"] = filters["category"]

        if filters.get("min_price"):
            query += " AND unit_price >= :min_price"
            params["min_price"] = filters["min_price"]

        if filters.get("max_price"):
            query += " AND unit_price <= :max_price"
            params["max_price"] = filters["max_price"]

        if filters.get("in_stock_only"):
            query += " AND stock_quantity > 0"

        query += " ORDER BY name ASC LIMIT :limit OFFSET :offset"

        results = await self.execute_query(query, params)

        return {
            "success": True,
            "results": results,
            "count": len(results),
            "query_type": "products",
        }

    async def _query_orders(
        self, filters: Dict[str, Any], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Query orders with filters"""
        query = """
            SELECT o.order_id, o.customer_id, c.name as customer_name,
                o.order_date, o.total_amount, o.status
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            WHERE 1=1
        """
        params = {"limit": limit, "offset": offset}

        if filters.get("status"):
            query += " AND o.status = :status"
            params["status"] = filters["status"]

        if filters.get("customer_id"):
            query += " AND o.customer_id = :customer_id"
            params["customer_id"] = filters["customer_id"]

        if filters.get("start_date"):
            query += " AND o.order_date >= :start_date"
            params["start_date"] = filters["start_date"]

        if filters.get("end_date"):
            query += " AND o.order_date <= :end_date"
            params["end_date"] = filters["end_date"]

        query += " ORDER BY o.order_date DESC LIMIT :limit OFFSET :offset"

        results = await self.execute_query(query, params)

        return {
            "success": True,
            "results": results,
            "count": len(results),
            "query_type": "orders",
        }

    async def _query_inventory(
        self, filters: Dict[str, Any], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Query inventory with filters"""
        query = """
            SELECT i.inventory_id, i.product_id, p.name as product_name,
                i.warehouse_id, w.name as warehouse_name,
                i.quantity, i.available_quantity, i.reserved_quantity
            FROM inventory i
            JOIN products p ON i.product_id = p.product_id
            JOIN warehouses w ON i.warehouse_id = w.warehouse_id
            WHERE 1=1
        """
        params = {"limit": limit, "offset": offset}

        if filters.get("warehouse_id"):
            query += " AND i.warehouse_id = :warehouse_id"
            params["warehouse_id"] = filters["warehouse_id"]

        if filters.get("low_stock"):
            query += " AND i.available_quantity < i.reorder_point"

        if filters.get("product_id"):
            query += " AND i.product_id = :product_id"
            params["product_id"] = filters["product_id"]

        query += " ORDER BY i.available_quantity ASC LIMIT :limit OFFSET :offset"

        results = await self.execute_query(query, params)

        return {
            "success": True,
            "results": results,
            "count": len(results),
            "query_type": "inventory",
        }

    async def _query_sales(
        self, filters: Dict[str, Any], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Query sales data with filters"""
        query = """
            SELECT o.order_id, o.order_date, o.total_amount,
                c.name as customer_name, COUNT(oi.item_id) as item_count
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN order_items oi ON o.order_id = oi.order_id
            WHERE o.status = 'completed'
        """
        params = {"limit": limit, "offset": offset}

        if filters.get("start_date"):
            query += " AND o.order_date >= :start_date"
            params["start_date"] = filters["start_date"]

        if filters.get("end_date"):
            query += " AND o.order_date <= :end_date"
            params["end_date"] = filters["end_date"]

        query += " GROUP BY o.order_id, o.order_date, o.total_amount, c.name"
        query += " ORDER BY o.order_date DESC LIMIT :limit OFFSET :offset"

        results = await self.execute_query(query, params)

        return {
            "success": True,
            "results": results,
            "count": len(results),
            "query_type": "sales",
        }
