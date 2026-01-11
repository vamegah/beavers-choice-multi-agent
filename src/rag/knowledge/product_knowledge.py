# src/rag/knowledge/product_knowledge.py
import asyncio
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.config.settings import settings
from src.core.exceptions import KnowledgeError
from src.rag.retrievers.hybrid_retriever import HybridRetriever


class ProductKnowledgeBase:
    """Manages product-related knowledge"""

    def __init__(self):
        self.retriever = HybridRetriever(collection_name="products")
        self.initialized = False

    async def initialize(self):
        """Initialize the knowledge base"""
        if not self.initialized:
            await self.retriever.initialize()

            # Load product data if not already loaded
            await self._load_product_data()

            self.initialized = True

    async def _load_product_data(self):
        """Load product data from knowledge base directory"""
        product_dir = Path(settings.KNOWLEDGE_BASE_PATH) / "products"

        if not product_dir.exists():
            print(f"Product directory not found: {product_dir}")
            return

        documents = []

        # Load product specifications
        spec_dir = product_dir / "specifications"
        if spec_dir.exists():
            for spec_file in spec_dir.glob("*.json"):
                try:
                    with open(spec_file, "r") as f:
                        spec_data = json.load(f)

                    document = {
                        "id": f"product_spec_{spec_data.get('product_id', spec_file.stem)}",
                        "content": self._format_product_spec(spec_data),
                        "metadata": {
                            "type": "specification",
                            "product_id": spec_data.get("product_id"),
                            "category": spec_data.get("category"),
                            "source": spec_file.name,
                        },
                        "source": "product_specifications",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {spec_file}: {e}")

        # Load product manuals
        manual_dir = product_dir / "manuals"
        if manual_dir.exists():
            for manual_file in manual_dir.glob("*.txt"):
                try:
                    with open(manual_file, "r") as f:
                        content = f.read()

                    document = {
                        "id": f"manual_{manual_file.stem}",
                        "content": content,
                        "metadata": {
                            "type": "manual",
                            "product_name": manual_file.stem,
                            "source": manual_file.name,
                        },
                        "source": "product_manuals",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {manual_file}: {e}")

        # Add documents to retriever
        if documents:
            await self.retriever.add_documents("products", documents)
            print(f"Loaded {len(documents)} product documents")

    async def search_by_specifications(
        self, specifications: Dict[str, Any], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Search for products matching given specifications"""
        try:
            if not self.initialized:
                await self.initialize()

            # Build query from specifications
            query_parts = []
            for key, value in specifications.items():
                query_parts.append(f"{key}: {value}")

            query = " ".join(query_parts)

            # Search with specification type filter
            return await self.retriever.hybrid_retrieve(
                query=query,
                collection_name="products",
                top_k=top_k,
                filters={"type": "specification"},
            )

        except Exception as e:
            raise KnowledgeError(f"Specification search failed: {e}")

    def _format_product_spec(self, spec_data: Dict[str, Any]) -> str:
        """Format product specification as text"""
        lines = []

        if "name" in spec_data:
            lines.append(f"Product: {spec_data['name']}")

        if "description" in spec_data:
            lines.append(f"Description: {spec_data['description']}")

        if "specifications" in spec_data:
            lines.append("Specifications:")
            for key, value in spec_data["specifications"].items():
                lines.append(f"  - {key}: {value}")

        if "features" in spec_data:
            lines.append("Features:")
            for feature in spec_data["features"]:
                lines.append(f"  - {feature}")

        if "applications" in spec_data:
            lines.append("Applications:")
            for application in spec_data["applications"]:
                lines.append(f"  - {application}")

        return "\n".join(lines)

    async def query_products(
        self, query: str, filters: Optional[Dict[str, Any]] = None, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Query product knowledge base"""
        try:
            if not self.initialized:
                await self.initialize()

            return await self.retriever.hybrid_retrieve(
                query, "products", top_k, filters=filters
            )

        except Exception as e:
            raise KnowledgeError(f"Product query failed: {e}")

    async def find_similar_products(
        self, product_id: str, top_k: int = 3
    ) -> List[Dict[str, Any]]:
        """Find products similar to a given product"""
        try:
            if not self.initialized:
                await self.initialize()

            # Get product details
            product_query = f"product_id:{product_id}"
            product_results = await self.query_products(product_query, top_k=1)

            if not product_results:
                return []

            # Use product description to find similar
            product_text = product_results[0].get("text", "")
            similar_results = await self.query_products(product_text, top_k=top_k + 1)

            # Exclude the original product
            similar_results = [
                r
                for r in similar_results
                if r.get("metadata", {}).get("product_id") != product_id
            ][:top_k]

            return similar_results

        except Exception as e:
            raise KnowledgeError(f"Failed to find similar products: {e}")

    async def get_product_categories(self) -> List[str]:
        """Get all product categories"""
        # This would query the metadata index
        # Simplified implementation
        all_docs = await self.retriever.retrieve("", "products", top_k=1000)

        categories = set()
        for doc in all_docs:
            category = doc.get("metadata", {}).get("category")
            if category:
                categories.add(category)

        return sorted(list(categories))

    async def get_product_by_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific product by ID"""
        try:
            if not self.initialized:
                await self.initialize()

            results = await self.retriever.hybrid_retrieve(
                query=f"product_id:{product_id}",
                collection_name="products",
                top_k=1,
                filters={"product_id": product_id},
            )

            return results[0] if results else None

        except Exception as e:
            raise KnowledgeError(f"Failed to get product by ID: {e}")

    async def get_products_by_category(
        self, category: str, top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """Get products by category"""
        try:
            if not self.initialized:
                await self.initialize()

            return await self.retriever.hybrid_retrieve(
                query=category,
                collection_name="products",
                top_k=top_k,
                filters={"category": category},
            )

        except Exception as e:
            raise KnowledgeError(f"Failed to get products by category: {e}")

    async def close(self):
        """Cleanup resources"""
        await self.retriever.close()
        self.initialized = False
        print("Product knowledge base closed")
