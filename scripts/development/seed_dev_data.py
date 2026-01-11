#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Development Data Seeder
This script seeds the database with sample data for development and testing.
"""

import asyncio
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any
import sys

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.database.core.database import get_db, engine
from src.database.core.models import Base
from src.database.repositories import (
    ProductRepository,
    CustomerRepository,
    OrderRepository,
    InventoryRepository,
)
from src.rag.store.vector_store import VectorStore
from src.rag.store.embedding_manager import EmbeddingManager


class DevelopmentDataSeeder:
    """Seeder for development data"""

    def __init__(self):
        self.db = next(get_db())
        self.product_repo = ProductRepository(self.db)
        self.customer_repo = CustomerRepository(self.db)
        self.order_repo = OrderRepository(self.db)
        self.inventory_repo = InventoryRepository(self.db)
        self.vector_store = VectorStore()
        self.embedding_manager = EmbeddingManager()

        # Sample data
        self.product_categories = [
            "Office Paper",
            "Packaging Paper",
            "Specialty Paper",
            "Recycled Paper",
            "Industrial Paper",
            "Art Paper",
        ]

        self.paper_grades = [
            "Premium",
            "Standard",
            "Economy",
            "Recycled",
            "Bleached",
            "Unbleached",
        ]

        self.paper_weights = ["70gsm", "80gsm", "90gsm", "100gsm", "120gsm", "150gsm"]

        self.sizes = ["A4", "A3", "Letter", "Legal", "Custom"]

    async def create_tables(self):
        """Create database tables"""
        print("Creating database tables...")
        Base.metadata.create_all(bind=engine)
        print("✓ Tables created")

    async def seed_products(self, count: int = 20):
        """Seed sample products"""
        print(f"Seeding {count} products...")

        products = []
        for i in range(count):
            category = random.choice(self.product_categories)
            grade = random.choice(self.paper_grades)
            weight = random.choice(self.paper_weights)
            size = random.choice(self.sizes)

            product = {
                "sku": f"BCP-{category[:3].upper()}-{i+1:04d}",
                "name": f"{grade} {category} {weight}",
                "description": f"High-quality {grade.lower()} {category.lower()} with {weight} weight. "
                f"Perfect for {random.choice(['office use', 'printing', 'packaging', 'art projects'])}.",
                "category": category,
                "specifications": {
                    "weight": weight,
                    "size": size,
                    "brightness": f"{random.randint(80, 98)}%",
                    "opacity": f"{random.randint(85, 99)}%",
                    "recycled_content": f"{random.choice([0, 30, 50, 80, 100])}%",
                    "acid_free": random.choice([True, False]),
                },
                "unit_price": round(random.uniform(5.0, 100.0), 2),
                "unit_of_measure": random.choice(["ream", "carton", "pallet", "roll"]),
                "minimum_order_quantity": random.choice([1, 5, 10, 50]),
                "lead_time_days": random.randint(1, 14),
                "is_active": True,
            }

            # Create product in database
            db_product = await self.product_repo.create(product)
            products.append(db_product)

            # Add to vector store for RAG
            await self._index_product_for_rag(db_product)

        print(f"✓ {len(products)} products seeded")
        return products

    async def _index_product_for_rag(self, product):
        """Index product in vector store for RAG"""
        text_to_index = f"""
        Product: {product.name}
        SKU: {product.sku}
        Category: {product.category}
        Description: {product.description}
        Specifications: {json.dumps(product.specifications)}
        Price: ${product.unit_price} per {product.unit_of_measure}
        Minimum Order: {product.minimum_order_quantity}
        Lead Time: {product.lead_time_days} days
        """

        await self.vector_store.add_document(
            collection_name="products",
            document_id=product.sku,
            text=text_to_index,
            metadata={
                "type": "product",
                "category": product.category,
                "price": product.unit_price,
                "sku": product.sku,
            },
        )

    async def seed_customers(self, count: int = 15):
        """Seed sample customers"""
        print(f"Seeding {count} customers...")

        company_types = [
            "Printing Company",
            "Publishing House",
            "Packaging Manufacturer",
            "Office Supplies",
            "School District",
            "Government Agency",
            "Hospital",
            "University",
            "Marketing Agency",
        ]

        customers = []
        for i in range(count):
            company_type = random.choice(company_types)
            customer = {
                "customer_code": f"CUST-{i+1:05d}",
                "company_name": f"{random.choice(['Acme', 'Global', 'Premium', 'Elite', 'Prime'])} {company_type}",
                "contact_name": f"{random.choice(['John', 'Sarah', 'Michael', 'Lisa', 'David'])} "
                f"{random.choice(['Smith', 'Johnson', 'Williams', 'Brown', 'Jones'])}",
                "email": f"contact{i+1}@example.com",
                "phone": f"+1-555-{random.randint(100, 999)}-{random.randint(1000, 9999)}",
                "address": {
                    "street": f"{random.randint(100, 9999)} {random.choice(['Main', 'Oak', 'Pine', 'Maple'])} St",
                    "city": random.choice(
                        ["New York", "Los Angeles", "Chicago", "Houston", "Phoenix"]
                    ),
                    "state": random.choice(["CA", "NY", "TX", "IL", "AZ"]),
                    "zip_code": f"{random.randint(10000, 99999)}",
                    "country": "USA",
                },
                "customer_type": random.choice(
                    ["Wholesale", "Retail", "Government", "Educational"]
                ),
                "credit_limit": round(random.uniform(5000.0, 100000.0), 2),
                "payment_terms": random.choice(
                    ["Net 30", "Net 60", "Due on Receipt", "2% 10 Net 30"]
                ),
                "sales_rep_id": f"SR-{random.randint(1, 5)}",
                "notes": random.choice(
                    [
                        "Prefers email communication",
                        "Large volume buyer",
                        "Seasonal orders",
                        "New customer",
                        "Long-term partner",
                    ]
                ),
            }

            db_customer = await self.customer_repo.create(customer)
            customers.append(db_customer)

            # Add to vector store
            await self._index_customer_for_rag(db_customer)

        print(f"✓ {len(customers)} customers seeded")
        return customers

    async def _index_customer_for_rag(self, customer):
        """Index customer in vector store for RAG"""
        text_to_index = f"""
        Customer: {customer.company_name}
        Code: {customer.customer_code}
        Contact: {customer.contact_name}
        Type: {customer.customer_type}
        Email: {customer.email}
        Phone: {customer.phone}
        Address: {json.dumps(customer.address)}
        Credit Limit: ${customer.credit_limit}
        Payment Terms: {customer.payment_terms}
        Notes: {customer.notes}
        """

        await self.vector_store.add_document(
            collection_name="customers",
            document_id=customer.customer_code,
            text=text_to_index,
            metadata={
                "type": "customer",
                "customer_type": customer.customer_type,
                "credit_limit": customer.credit_limit,
            },
        )

    async def seed_inventory(self, products):
        """Seed inventory levels"""
        print("Seeding inventory levels...")

        for product in products:
            inventory = {
                "product_id": product.id,
                "sku": product.sku,
                "warehouse_location": random.choice(["WH-01", "WH-02", "WH-03"]),
                "current_quantity": random.randint(0, 1000),
                "reserved_quantity": random.randint(0, 100),
                "available_quantity": None,  # Will be calculated
                "minimum_stock_level": random.randint(10, 100),
                "maximum_stock_level": random.randint(500, 5000),
                "reorder_point": random.randint(50, 200),
                "last_restocked": datetime.now()
                - timedelta(days=random.randint(1, 30)),
                "next_restock_date": datetime.now()
                + timedelta(days=random.randint(7, 30)),
            }

            inventory["available_quantity"] = (
                inventory["current_quantity"] - inventory["reserved_quantity"]
            )

            await self.inventory_repo.create(inventory)

        print("✓ Inventory seeded")

    async def seed_orders(self, customers, products, count: int = 50):
        """Seed sample orders"""
        print(f"Seeding {count} orders...")

        order_statuses = [
            "pending",
            "confirmed",
            "processing",
            "shipped",
            "delivered",
            "cancelled",
        ]

        for i in range(count):
            customer = random.choice(customers)
            order_date = datetime.now() - timedelta(days=random.randint(1, 365))

            order = {
                "order_number": f"ORD-{order_date.year}-{i+1:06d}",
                "customer_id": customer.id,
                "customer_code": customer.customer_code,
                "order_date": order_date,
                "required_date": order_date + timedelta(days=random.randint(7, 30)),
                "status": random.choice(order_statuses),
                "priority": random.choice(["low", "medium", "high", "urgent"]),
                "sales_agent_id": f"SA-{random.randint(1, 10)}",
                "shipping_address": customer.address,
                "billing_address": customer.address,
                "shipping_method": random.choice(["ground", "express", "overnight"]),
                "payment_method": random.choice(
                    ["credit_card", "invoice", "bank_transfer"]
                ),
                "payment_status": random.choice(
                    ["pending", "paid", "partial", "overdue"]
                ),
                "notes": random.choice(
                    [
                        "Rush order",
                        "Fragile items",
                        "Special packaging required",
                        "Contact before delivery",
                    ]
                ),
            }

            db_order = await self.order_repo.create(order)

            # Add order items
            num_items = random.randint(1, 5)
            total_amount = 0

            for _ in range(num_items):
                product = random.choice(products)
                quantity = random.randint(1, 100)
                unit_price = product.unit_price
                discount = round(random.uniform(0, 0.2), 2)  # 0-20% discount

                order_item = {
                    "order_id": db_order.id,
                    "product_id": product.id,
                    "sku": product.sku,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "discount": discount,
                    "line_total": quantity * unit_price * (1 - discount),
                }

                total_amount += order_item["line_total"]
                await self.order_repo.add_item(order_item)

            # Update order total
            await self.order_repo.update(db_order.id, {"total_amount": total_amount})

        print(f"✓ {count} orders seeded")

    async def seed_knowledge_base(self):
        """Seed knowledge base documents"""
        print("Seeding knowledge base...")

        # Sample policies
        policies = [
            {
                "title": "Return Policy",
                "content": """
                Beaver's Choice Paper Company Return Policy:
                
                1. Returns are accepted within 30 days of delivery.
                2. Products must be in original, undamaged packaging.
                3. Custom orders are non-returnable.
                4. Returns are subject to a 15% restocking fee.
                5. Return shipping is the customer's responsibility.
                
                Exceptions:
                - Defective products: Full refund with free return shipping.
                - Shipping errors: We cover all return costs.
                """,
            },
            {
                "title": "Pricing Policy",
                "content": """
                Pricing and Discount Policy:
                
                1. All prices are in USD and subject to change without notice.
                2. Volume discounts apply for orders over 100 units.
                3. Government and educational institutions receive 10% discount.
                4. Payment terms: Net 30 for approved accounts.
                5. Early payment discount: 2% for payment within 10 days.
                
                Minimum Order Quantity: 1 carton for standard products.
                """,
            },
        ]

        for policy in policies:
            await self.vector_store.add_document(
                collection_name="policies",
                document_id=f"policy-{policy['title'].lower().replace(' ', '-')}",
                text=policy["content"],
                metadata={
                    "type": "policy",
                    "category": "company_policies",
                    "title": policy["title"],
                },
            )

        print("✓ Knowledge base seeded")

    async def run(self):
        """Run all seeding operations"""
        print("=" * 60)
        print("Beaver's Choice Paper Company - Development Data Seeder")
        print("=" * 60)

        try:
            # Create tables
            await self.create_tables()

            # Seed data
            products = await self.seed_products(20)
            customers = await self.seed_customers(15)
            await self.seed_inventory(products)
            await self.seed_orders(customers, products, 50)
            await self.seed_knowledge_base()

            print("\n" + "=" * 60)
            print("Data seeding completed successfully!")
            print("=" * 60)
            print("\nSummary:")
            print(f"• Products: {len(products)}")
            print(f"• Customers: {len(customers)}")
            print(f"• Orders: 50")
            print(f"• Policies: 2")
            print("\nAccess the system at: http://localhost:8000")

        except Exception as e:
            print(f"\nError during seeding: {e}")
            import traceback

            traceback.print_exc()
            return 1

        return 0


if __name__ == "__main__":
    seeder = DevelopmentDataSeeder()
    exit_code = asyncio.run(seeder.run())
    sys.exit(exit_code)
