# src/rag/knowledge/sales_knowledge.py
import asyncio
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import settings
from src.core.exceptions import KnowledgeError
from src.rag.knowledge.product_knowledge import ProductKnowledgeBase
from src.rag.retrievers.hybrid_retriever import HybridRetriever


class SalesKnowledgeBase:
    """Manages sales-related knowledge including history, quotes, and deals"""

    def __init__(self):
        self.retriever = HybridRetriever(collection_name="sales")
        self.product_kb = ProductKnowledgeBase()
        self.initialized = False

    async def initialize(self):
        """Initialize the sales knowledge base"""
        if not self.initialized:
            await self.retriever.initialize()
            await self.product_kb.initialize()

            # Load sales data
            await self._load_sales_data()

            self.initialized = True

    async def _load_sales_data(self):
        """Load sales data from knowledge base directory"""
        sales_dir = Path(settings.KNOWLEDGE_BASE_PATH) / "sales"

        if not sales_dir.exists():
            print(f"Sales directory not found: {sales_dir}")
            return

        documents = []

        # Load sales history
        history_dir = sales_dir / "history"
        if history_dir.exists():
            for history_file in history_dir.glob("*.json"):
                try:
                    with open(history_file, "r") as f:
                        history_data = json.load(f)

                    for deal in history_data.get("deals", []):
                        document = {
                            "id": f"deal_{deal.get('deal_id', 'unknown')}",
                            "content": self._format_deal_content(deal),
                            "metadata": {
                                "type": "deal_history",
                                "deal_id": deal.get("deal_id"),
                                "customer_id": deal.get("customer_id"),
                                "amount": deal.get("amount"),
                                "date": deal.get("date"),
                                "status": deal.get("status"),
                                "sales_rep": deal.get("sales_rep"),
                            },
                            "source": "sales_history",
                        }
                        documents.append(document)
                except Exception as e:
                    print(f"Failed to load {history_file}: {e}")

        # Load quotes
        quotes_dir = sales_dir / "quotes"
        if quotes_dir.exists():
            for quote_file in quotes_dir.glob("*.json"):
                try:
                    with open(quote_file, "r") as f:
                        quote_data = json.load(f)

                    document = {
                        "id": f"quote_{quote_data.get('quote_id', quote_file.stem)}",
                        "content": self._format_quote_content(quote_data),
                        "metadata": {
                            "type": "quote",
                            "quote_id": quote_data.get("quote_id"),
                            "customer_id": quote_data.get("customer_id"),
                            "total_amount": quote_data.get("total_amount"),
                            "date": quote_data.get("date"),
                            "status": quote_data.get("status"),
                            "valid_until": quote_data.get("valid_until"),
                        },
                        "source": "sales_quotes",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {quote_file}: {e}")

        # Add documents to retriever
        if documents:
            await self.retriever.add_documents("sales", documents)
            print(f"Loaded {len(documents)} sales documents")

    def _format_deal_content(self, deal: Dict[str, Any]) -> str:
        """Format deal information as text"""
        lines = []

        lines.append(f"Deal ID: {deal.get('deal_id', 'Unknown')}")
        lines.append(
            f"Customer: {deal.get('customer_name', deal.get('customer_id', 'Unknown'))}"
        )
        lines.append(f"Amount: ${deal.get('amount', 0):,.2f}")
        lines.append(f"Date: {deal.get('date', 'Unknown')}")
        lines.append(f"Status: {deal.get('status', 'Unknown')}")

        if "products" in deal:
            lines.append("Products:")
            for product in deal["products"]:
                lines.append(
                    f"  - {product.get('name')} (Qty: {product.get('quantity')})"
                )

        if "notes" in deal:
            lines.append(f"Notes: {deal['notes']}")

        return "\n".join(lines)

    def _format_quote_content(self, quote: Dict[str, Any]) -> str:
        """Format quote information as text"""
        lines = []

        lines.append(f"Quote ID: {quote.get('quote_id', 'Unknown')}")
        lines.append(
            f"Customer: {quote.get('customer_name', quote.get('customer_id', 'Unknown'))}"
        )
        lines.append(f"Total Amount: ${quote.get('total_amount', 0):,.2f}")
        lines.append(f"Date: {quote.get('date', 'Unknown')}")
        lines.append(f"Status: {quote.get('status', 'Unknown')}")

        if "items" in quote:
            lines.append("Items:")
            for item in quote["items"]:
                lines.append(
                    f"  - {item.get('product_name')}: {item.get('quantity')} units @ ${item.get('unit_price', 0):,.2f}"
                )

        if "discounts" in quote:
            lines.append("Discounts Applied:")
            for discount in quote["discounts"]:
                lines.append(f"  - {discount.get('type')}: {discount.get('value')}")

        return "\n".join(lines)

    async def query_sales_history(
        self,
        customer_id: Optional[str] = None,
        date_range: Optional[tuple] = None,
        min_amount: Optional[float] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Query sales history with filters"""
        try:
            if not self.initialized:
                await self.initialize()

            filters = {"type": "deal_history"}

            if customer_id:
                filters["customer_id"] = customer_id

            if min_amount:
                # Note: Amount filtering would need special handling
                pass

            return await self.retriever.metadata_retrieve(filters, "sales", top_k)

        except Exception as e:
            raise KnowledgeError(f"Sales history query failed: {e}")

    async def find_similar_deals(
        self, product_ids: List[str], min_amount: float = 0, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Find similar deals based on products"""
        try:
            if not self.initialized:
                await self.initialize()

            # Get product information
            product_info = []
            for product_id in product_ids:
                product_results = await self.product_kb.query_products(
                    f"product_id:{product_id}", top_k=1
                )
                if product_results:
                    product_info.append(product_results[0])

            if not product_info:
                return []

            # Use product descriptions to find similar deals
            query_text = " ".join([p.get("text", "") for p in product_info])

            return await self.retriever.hybrid_retrieve(
                query_text, "sales", top_k, filters={"type": "deal_history"}
            )

        except Exception as e:
            raise KnowledgeError(f"Failed to find similar deals: {e}")

    async def get_sales_trends(self, period_days: int = 30) -> Dict[str, Any]:
        """Get sales trends for the specified period"""
        # This would analyze sales data over time
        # Simplified implementation
        all_deals = await self.query_sales_history(top_k=1000)

        trends = {
            "total_deals": len(all_deals),
            "total_amount": sum(
                float(d.get("metadata", {}).get("amount", 0)) for d in all_deals
            ),
            "by_status": {},
            "top_customers": [],
        }

        # Analyze by status
        for deal in all_deals:
            status = deal.get("metadata", {}).get("status", "unknown")
            trends["by_status"][status] = trends["by_status"].get(status, 0) + 1

        return trends

    async def close(self):
        """Cleanup resources"""
        await self.retriever.close()
        await self.product_kb.close()
        self.initialized = False
        print("Sales knowledge base closed")
