# src/agents/rag/product_knowledge_agent.py
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.core.schemas import Message
from src.rag.knowledge.product_knowledge import ProductKnowledgeBase
from src.rag.retrievers.specialized_retriever import ProductRetriever
from src.utils.llm.prompt_templates import AgentRole

from .base_rag_agent import BaseRAGAgent

logger = logging.getLogger(__name__)


class ProductKnowledgeAgent(BaseRAGAgent):
    """Specialized RAG agent for product knowledge and specifications"""

    def __init__(
        self,
        product_kb: ProductKnowledgeBase = None,
        enable_comparisons: bool = True,
        enable_recommendations: bool = True,
    ):
        super().__init__(
            role=AgentRole.PRODUCT_KNOWLEDGE,
            name="Product Knowledge Expert",
            description="Specialized in retrieving and explaining product specifications, features, and technical details",
            capabilities=[
                "product_specifications",
                "technical_details",
                "application_guidance",
                "comparison_analysis",
                "industry_standards",
                "compatibility_checking",
                "quality_assessment",
            ],
            collection_name="product_knowledge",
            retriever_type="hybrid",
            embedding_model="text-embedding-3-large",  # More accurate for technical specs
        )

        self.product_kb = product_kb or ProductKnowledgeBase()
        self.enable_comparisons = enable_comparisons
        self.enable_recommendations = enable_recommendations

        # Specialized product retriever
        self.product_retriever = ProductRetriever(
            vector_store=self.vector_store,
            embedding_manager=self.embedding_manager,
            product_kb=self.product_kb,
        )

        # Product categories for filtering
        self.product_categories = [
            "office_paper",
            "specialty_paper",
            "eco_friendly",
            "cardstock",
            "presentation",
            "packaging",
            "custom",
        ]

        # Enhanced system prompt
        self.system_prompt = self._enhanced_product_system_prompt()

        # Initialize specialized tools
        self._initialize_product_tools()

        # Product comparison templates
        self.comparison_templates = self._load_comparison_templates()

    def _enhanced_product_system_prompt(self) -> str:
        """Enhanced system prompt for product knowledge"""
        return f"""You are a Product Knowledge Expert for Beaver's Choice Paper Company with deep technical expertise.

Your knowledge domains:
1. PAPER SPECIFICATIONS: Weight (gsm), brightness, opacity, caliper, grain direction
2. MATERIAL COMPOSITION: Fiber content, recycled percentage, coatings, additives
3. MANUFACTURING PROCESSES: Pulping, bleaching, calendaring, coating methods
4. INDUSTRY STANDARDS: ISO, ASTM, FSC, SFI, PEFC certifications
5. APPLICATION GUIDANCE: Printing methods, finishing processes, environmental conditions
6. QUALITY METRICS: Durability, archival quality, color reproduction, ink absorption

Always provide:
- Precise technical specifications with units
- Relevant industry standards and certifications
- Application-specific recommendations
- Environmental impact information
- Comparative analysis when requested

Cite specific sources and acknowledge limitations.
"""

    def _load_comparison_templates(self) -> Dict[str, Dict[str, Any]]:
        """Load comparison templates for different product types"""
        return {
            "office_paper": {
                "attributes": [
                    "weight",
                    "brightness",
                    "opacity",
                    "recycled_content",
                    "price_per_ream",
                ],
                "importance_weights": {
                    "weight": 0.25,
                    "brightness": 0.20,
                    "opacity": 0.15,
                    "recycled_content": 0.20,
                    "price_per_ream": 0.20,
                },
            },
            "specialty_paper": {
                "attributes": [
                    "weight",
                    "finish",
                    "color_options",
                    "printing_compatibility",
                    "durability",
                ],
                "importance_weights": {
                    "weight": 0.20,
                    "finish": 0.25,
                    "color_options": 0.15,
                    "printing_compatibility": 0.25,
                    "durability": 0.15,
                },
            },
            "eco_friendly": {
                "attributes": [
                    "recycled_content",
                    "certifications",
                    "manufacturing_process",
                    "biodegradability",
                    "carbon_footprint",
                ],
                "importance_weights": {
                    "recycled_content": 0.30,
                    "certifications": 0.25,
                    "manufacturing_process": 0.20,
                    "biodegradability": 0.15,
                    "carbon_footprint": 0.10,
                },
            },
        }

    def _initialize_product_tools(self):
        """Initialize product-specific tools"""
        self.add_tool(
            name="search_product_by_specs",
            tool_func=self._search_product_by_specifications,
            description="Search products by technical specifications (weight, brightness, opacity, etc.)",
        )

        self.add_tool(
            name="compare_products_detailed",
            tool_func=self._compare_products_detailed,
            description="Detailed comparison of multiple products with weighted scoring",
        )

        self.add_tool(
            name="get_technical_specifications",
            tool_func=self._get_technical_specifications,
            description="Retrieve complete technical specifications for a product",
        )

        self.add_tool(
            name="check_printing_compatibility",
            tool_func=self._check_printing_compatibility,
            description="Check compatibility with different printing methods and equipment",
        )

        self.add_tool(
            name="calculate_environmental_impact",
            tool_func=self._calculate_environmental_impact,
            description="Calculate environmental impact metrics for paper products",
        )

        self.add_tool(
            name="recommend_alternatives",
            tool_func=self._recommend_alternatives,
            description="Recommend alternative products based on requirements and constraints",
        )

        self.add_tool(
            name="verify_certifications",
            tool_func=self._verify_certifications,
            description="Verify industry certifications and standards compliance",
        )

    async def _search_product_by_specifications(
        self,
        specifications: Dict[str, Any],
        category: str = None,
        tolerance: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """Search products by technical specifications with tolerance ranges"""
        try:
            # Build query from specifications
            query_parts = []
            for key, value in specifications.items():
                if isinstance(value, (int, float)):
                    # For numeric specs, create range query
                    min_val = value * (1 - tolerance)
                    max_val = value * (1 + tolerance)
                    query_parts.append(f"{key} between {min_val:.2f} and {max_val:.2f}")
                else:
                    query_parts.append(f"{key}: {value}")

            query = " ".join(query_parts)

            # Add category filter if specified
            filters = {}
            if category and category in self.product_categories:
                filters["category"] = category

            # Use specialized product retriever
            results = await self.product_retriever.retrieve_by_specs(
                query=query,
                specifications=specifications,
                filters=filters,
                tolerance=tolerance,
            )

            # Format results
            formatted_results = []
            for result in results:
                formatted = {
                    "product_id": result.get("product_id"),
                    "name": result.get("name"),
                    "sku": result.get("sku"),
                    "category": result.get("category"),
                    "specifications": result.get("specifications", {}),
                    "match_score": result.get("match_score", 0),
                    "specification_matches": result.get("spec_matches", {}),
                    "source": result.get("source", "product_knowledge_base"),
                }
                formatted_results.append(formatted)

            return formatted_results

        except Exception as e:
            logger.error(f"Failed to search products by specifications: {e}")
            return []

    async def _compare_products_detailed(
        self,
        product_ids: List[str],
        comparison_template: str = None,
        custom_weights: Dict[str, float] = None,
    ) -> Dict[str, Any]:
        """Detailed product comparison with weighted scoring"""
        try:
            if len(product_ids) < 2:
                return {
                    "error": "Please provide at least two product IDs to compare",
                    "products_compared": product_ids,
                }

            # Determine comparison template
            if not comparison_template:
                # Try to determine category from first product
                product_info = await self._get_product_details(product_ids[0])
                category = product_info.get("category", "office_paper")
                comparison_template = category
            else:
                category = comparison_template

            # Get template for this category
            template = self.comparison_templates.get(
                category, self.comparison_templates["office_paper"]
            )

            # Get product details
            product_details = []
            for product_id in product_ids:
                details = await self._get_product_details(product_id)
                if details:
                    product_details.append(details)

            if len(product_details) < 2:
                return {
                    "error": "Insufficient product data for comparison",
                    "products_found": len(product_details),
                }

            # Perform comparison
            comparison_matrix = {}
            scores = {}

            for attribute in template["attributes"]:
                attribute_comparison = {}

                for product in product_details:
                    product_name = product["name"]
                    specs = product.get("specifications", {})

                    # Get attribute value
                    value = specs.get(attribute, "N/A")

                    # Normalize if numeric
                    if isinstance(value, (int, float)):
                        # Store normalized value
                        attribute_comparison[product_name] = {
                            "raw_value": value,
                            "normalized": 0.0,  # Will calculate later
                        }
                    else:
                        attribute_comparison[product_name] = {
                            "raw_value": value,
                            "normalized": 0.0,
                        }

                comparison_matrix[attribute] = attribute_comparison

            # Calculate normalized scores
            for attribute, products in comparison_matrix.items():
                # Extract numeric values
                numeric_values = []
                for product_name, data in products.items():
                    value = data["raw_value"]
                    if isinstance(value, (int, float)):
                        numeric_values.append((product_name, value))

                if numeric_values:
                    # Normalize to 0-1 scale
                    values = [v for _, v in numeric_values]
                    min_val = min(values)
                    max_val = max(values)

                    if max_val > min_val:
                        for product_name, value in numeric_values:
                            normalized = (value - min_val) / (max_val - min_val)
                            comparison_matrix[attribute][product_name][
                                "normalized"
                            ] = normalized
                    else:
                        # All values equal
                        for product_name, _ in numeric_values:
                            comparison_matrix[attribute][product_name][
                                "normalized"
                            ] = 0.5

            # Calculate overall scores
            weights = custom_weights or template["importance_weights"]

            for product_name in product_ids:
                total_score = 0
                for attribute, products in comparison_matrix.items():
                    if product_name in products:
                        normalized = products[product_name]["normalized"]
                        weight = weights.get(attribute, 0.1)
                        total_score += normalized * weight

                scores[product_name] = {
                    "total_score": total_score,
                    "normalized_score": (
                        total_score / sum(weights.values())
                        if sum(weights.values()) > 0
                        else 0
                    ),
                }

            # Generate insights
            insights = await self._generate_comparison_insights(
                product_details, comparison_matrix, scores, category
            )

            # Generate recommendations
            recommendations = []
            if self.enable_recommendations:
                recommendations = await self._generate_comparison_recommendations(
                    product_details, scores, category
                )

            return {
                "comparison_id": f"COMP_{datetime.now().strftime('%Y%m%d%H%M%S')}",
                "category": category,
                "products_compared": [p["name"] for p in product_details],
                "comparison_matrix": comparison_matrix,
                "scores": scores,
                "weights_used": weights,
                "insights": insights,
                "recommendations": recommendations,
                "generated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed detailed product comparison: {e}")
            return {
                "error": f"Comparison failed: {str(e)}",
                "stack_trace": (
                    str(e.__traceback__) if hasattr(e, "__traceback__") else None
                ),
            }

    async def _get_product_details(self, product_id: str) -> Optional[Dict[str, Any]]:
        """Get complete product details"""
        try:
            # First try product knowledge base
            if self.product_kb:
                product = await self.product_kb.get_product_by_id(product_id)
                if product:
                    return product

            # Fallback to RAG retrieval
            query = f"product {product_id} specifications details"
            results = await self.retrieve_information(query, top_k=1)

            if results:
                return {
                    "product_id": product_id,
                    "name": results[0].get("product_name", f"Product {product_id}"),
                    "specifications": results[0].get("specifications", {}),
                    "category": results[0].get("category", "unknown"),
                    "source": "rag_retrieval",
                }

            return None

        except Exception as e:
            logger.error(f"Failed to get product details for {product_id}: {e}")
            return None

    async def _generate_comparison_insights(
        self,
        products: List[Dict[str, Any]],
        comparison_matrix: Dict[str, Any],
        scores: Dict[str, Any],
        category: str,
    ) -> List[str]:
        """Generate insights from product comparison"""
        try:
            insights = []

            # Find best and worst for each attribute
            for attribute, products_data in comparison_matrix.items():
                numeric_data = []
                for product_name, data in products_data.items():
                    if isinstance(data["raw_value"], (int, float)):
                        numeric_data.append((product_name, data["raw_value"]))

                if numeric_data:
                    numeric_data.sort(key=lambda x: x[1])
                    best_product, best_value = numeric_data[-1]
                    worst_product, worst_value = numeric_data[0]

                    if best_value != worst_value:
                        diff_percent = (best_value - worst_value) / worst_value * 100
                        insights.append(
                            f"For {attribute}, {best_product} is {diff_percent:.1f}% better than {worst_product} "
                            f"({best_value} vs {worst_value})"
                        )

            # Overall winner
            sorted_scores = sorted(
                scores.items(), key=lambda x: x[1]["normalized_score"], reverse=True
            )

            if sorted_scores:
                winner, winner_score = sorted_scores[0]
                if len(sorted_scores) > 1:
                    runner_up, runner_up_score = sorted_scores[1]
                    score_diff = (
                        winner_score["normalized_score"]
                        - runner_up_score["normalized_score"]
                    )

                    if score_diff > 0.05:  # 5% difference
                        insights.append(
                            f"Overall, {winner} is the best choice with a score of "
                            f"{winner_score['normalized_score']:.2f} ({(score_diff*100):.1f}% better than {runner_up})"
                        )
                    else:
                        insights.append(
                            f"{winner} and {runner_up} are very close in overall score "
                            f"({winner_score['normalized_score']:.2f} vs {runner_up_score['normalized_score']:.2f})"
                        )

            return insights

        except Exception as e:
            logger.error(f"Failed to generate insights: {e}")
            return ["Unable to generate detailed insights due to technical error"]

    async def _generate_comparison_recommendations(
        self, products: List[Dict[str, Any]], scores: Dict[str, Any], category: str
    ) -> List[Dict[str, Any]]:
        """Generate recommendations based on comparison"""
        try:
            recommendations = []

            # Sort products by score
            sorted_products = sorted(
                products,
                key=lambda p: scores.get(p["name"], {}).get("normalized_score", 0),
                reverse=True,
            )

            if len(sorted_products) >= 2:
                best = sorted_products[0]
                second_best = sorted_products[1]

                # Best overall
                recommendations.append(
                    {
                        "type": "best_overall",
                        "product": best["name"],
                        "reason": "Highest overall score across all evaluation criteria",
                        "score": scores.get(best["name"], {}).get(
                            "normalized_score", 0
                        ),
                    }
                )

                # Best value (consider price if available)
                for product in sorted_products:
                    price = product.get("specifications", {}).get("price_per_ream")
                    if price and isinstance(price, (int, float)):
                        score = scores.get(product["name"], {}).get(
                            "normalized_score", 0
                        )
                        value_ratio = score / price if price > 0 else 0

                        recommendations.append(
                            {
                                "type": "best_value",
                                "product": product["name"],
                                "reason": f"Best balance of performance and cost (score/price ratio: {value_ratio:.3f})",
                                "value_ratio": value_ratio,
                            }
                        )
                        break

                # Most eco-friendly
                for product in sorted_products:
                    recycled = product.get("specifications", {}).get(
                        "recycled_content", 0
                    )
                    if recycled >= 50:
                        recommendations.append(
                            {
                                "type": "most_eco_friendly",
                                "product": product["name"],
                                "reason": f"Highest recycled content ({recycled}%)",
                                "recycled_content": recycled,
                            }
                        )
                        break

            return recommendations

        except Exception as e:
            logger.error(f"Failed to generate recommendations: {e}")
            return []

    async def _get_technical_specifications(self, product_id: str) -> Dict[str, Any]:
        """Retrieve complete technical specifications"""
        try:
            product = await self._get_product_details(product_id)
            if not product:
                return {
                    "error": f"Product {product_id} not found",
                    "product_id": product_id,
                }

            specs = product.get("specifications", {})

            # Enhance with additional technical information
            enhanced_specs = await self._enhance_technical_specs(specs, product_id)

            # Verify certifications
            certifications = await self._verify_certifications_internal(product_id)

            return {
                "product_id": product_id,
                "product_name": product.get("name"),
                "technical_specifications": enhanced_specs,
                "certifications": certifications,
                "source": product.get("source", "unknown"),
                "retrieved_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get technical specifications: {e}")
            return {
                "error": f"Failed to retrieve specifications: {str(e)}",
                "product_id": product_id,
            }

    async def _enhance_technical_specs(
        self, base_specs: Dict[str, Any], product_id: str
    ) -> Dict[str, Any]:
        """Enhance technical specifications with additional information"""
        try:
            enhanced = dict(base_specs)

            # Query for additional technical details
            technical_queries = [
                f"{product_id} manufacturing process",
                f"{product_id} quality testing",
                f"{product_id} material composition",
                f"{product_id} performance characteristics",
            ]

            all_results = []
            for query in technical_queries:
                results = await self.retrieve_information(query, top_k=2)
                all_results.extend(results)

            # Extract technical enhancements from results
            for result in all_results:
                content = result.get("content", "")

                # Look for technical terms
                technical_terms = {
                    "tensile_strength": ["tensile strength", "breaking length"],
                    "tear_resistance": ["tear resistance", "tear index"],
                    "burst_strength": ["burst strength", "burst index"],
                    "smoothness": ["smoothness", "bekk smoothness"],
                    "porosity": ["porosity", "air permeability"],
                }

                for term, keywords in technical_terms.items():
                    if any(keyword in content.lower() for keyword in keywords):
                        # Extract value if possible
                        enhanced[term] = "mentioned in documentation"

            return enhanced

        except Exception as e:
            logger.error(f"Failed to enhance technical specs: {e}")
            return base_specs

    async def _check_printing_compatibility(
        self, product_id: str, printing_method: str, printer_model: str = None
    ) -> Dict[str, Any]:
        """Check compatibility with printing methods"""
        try:
            # Retrieve compatibility information
            query = f"{product_id} {printing_method} printing compatibility"
            results = await self.retrieve_information(query, top_k=5)

            if not results:
                return {
                    "compatibility": "unknown",
                    "message": "No compatibility information found",
                    "recommendations": [],
                }

            # Analyze results
            compatibility_scores = []
            recommendations = []

            for result in results:
                content = result.get("content", "").lower()
                score = result.get("score", 0)

                # Check for compatibility indicators
                compatible_indicators = [
                    "compatible",
                    "suitable",
                    "recommended",
                    "works well",
                    "optimal",
                ]
                incompatible_indicators = [
                    "not compatible",
                    "not recommended",
                    "avoid",
                    "unsuitable",
                    "issues",
                ]

                compatible_count = sum(
                    1 for indicator in compatible_indicators if indicator in content
                )
                incompatible_count = sum(
                    1 for indicator in incompatible_indicators if indicator in content
                )

                if compatible_count > incompatible_count:
                    compatibility_scores.append(score)
                elif incompatible_count > compatible_count:
                    compatibility_scores.append(-score)
                else:
                    compatibility_scores.append(0)

                # Extract recommendations
                if "recommend" in content:
                    # Extract recommendation sentence
                    import re

                    rec_pattern = r"(?:recommend|suggest|advise)[^.]*\.?"
                    rec_matches = re.findall(rec_pattern, content, re.IGNORECASE)
                    recommendations.extend(rec_matches)

            # Determine overall compatibility
            if not compatibility_scores:
                overall = "unknown"
            else:
                avg_score = sum(compatibility_scores) / len(compatibility_scores)
                if avg_score > 0.3:
                    overall = "highly_compatible"
                elif avg_score > 0:
                    overall = "compatible"
                elif avg_score > -0.3:
                    overall = "limited_compatibility"
                else:
                    overall = "not_recommended"

            return {
                "product_id": product_id,
                "printing_method": printing_method,
                "printer_model": printer_model,
                "compatibility": overall,
                "confidence": len(results),
                "average_score": (
                    sum(compatibility_scores) / len(compatibility_scores)
                    if compatibility_scores
                    else 0
                ),
                "recommendations": list(set(recommendations))[:5],
                "sources_analyzed": len(results),
            }

        except Exception as e:
            logger.error(f"Failed to check printing compatibility: {e}")
            return {
                "compatibility": "error",
                "message": f"Compatibility check failed: {str(e)}",
            }

    async def _calculate_environmental_impact(self, product_id: str) -> Dict[str, Any]:
        """Calculate environmental impact metrics"""
        try:
            product = await self._get_product_details(product_id)
            if not product:
                return {
                    "error": f"Product {product_id} not found",
                    "product_id": product_id,
                }

            specs = product.get("specifications", {})

            # Calculate impact scores
            impact_factors = {
                "recycled_content": specs.get("recycled_content", 0),
                "fsc_certified": 1 if specs.get("fsc_certified", False) else 0,
                "chlorine_free": 1 if specs.get("chlorine_free", False) else 0,
                "acid_free": 1 if specs.get("acid_free", False) else 0,
                "biodegradable": 1 if specs.get("biodegradable", False) else 0,
            }

            # Weighted environmental score
            weights = {
                "recycled_content": 0.35,
                "fsc_certified": 0.25,
                "chlorine_free": 0.15,
                "acid_free": 0.15,
                "biodegradable": 0.10,
            }

            total_score = 0
            for factor, value in impact_factors.items():
                if isinstance(value, (int, float)):
                    normalized = (
                        min(value / 100, 1) if factor == "recycled_content" else value
                    )
                    total_score += normalized * weights[factor]

            # Determine eco-rating
            if total_score >= 0.8:
                eco_rating = "excellent"
            elif total_score >= 0.6:
                eco_rating = "good"
            elif total_score >= 0.4:
                eco_rating = "fair"
            else:
                eco_rating = "poor"

            # Carbon footprint estimation
            recycled_percent = specs.get("recycled_content", 0)
            carbon_savings = (
                recycled_percent * 0.8
            )  # 0.8 kg CO2 saved per % recycled content

            return {
                "product_id": product_id,
                "product_name": product.get("name"),
                "environmental_score": total_score,
                "eco_rating": eco_rating,
                "impact_factors": impact_factors,
                "carbon_footprint_savings_kg": carbon_savings,
                "recycled_content_percent": recycled_percent,
                "certifications": [
                    cert
                    for cert in ["FSC", "SFI", "PEFC"]
                    if specs.get(f"{cert.lower()}_certified", False)
                ],
                "recommendations": await self._generate_eco_recommendations(
                    impact_factors
                ),
            }

        except Exception as e:
            logger.error(f"Failed to calculate environmental impact: {e}")
            return {
                "error": f"Environmental impact calculation failed: {str(e)}",
                "product_id": product_id,
            }

    async def _generate_eco_recommendations(
        self, impact_factors: Dict[str, Any]
    ) -> List[str]:
        """Generate eco-friendly recommendations"""
        recommendations = []

        if impact_factors.get("recycled_content", 0) < 30:
            recommendations.append(
                "Consider products with higher recycled content (30%+)"
            )

        if not impact_factors.get("fsc_certified", False):
            recommendations.append(
                "Look for FSC-certified paper for sustainable forestry"
            )

        if not impact_factors.get("chlorine_free", False):
            recommendations.append(
                "Choose chlorine-free paper to reduce chemical pollution"
            )

        return recommendations

    async def _recommend_alternatives(
        self,
        current_product_id: str,
        requirements: Dict[str, Any],
        constraints: Dict[str, Any] = None,
    ) -> List[Dict[str, Any]]:
        """Recommend alternative products"""
        try:
            current_product = await self._get_product_details(current_product_id)
            if not current_product:
                return [{"error": f"Current product {current_product_id} not found"}]

            # Build search criteria from requirements
            search_specs = {}
            for req_key, req_value in requirements.items():
                if req_key in ["weight", "brightness", "opacity", "recycled_content"]:
                    search_specs[req_key] = req_value

            # Search for alternatives
            alternatives = await self._search_product_by_specifications(
                specifications=search_specs,
                category=current_product.get("category", "office_paper"),
            )

            # Filter out current product
            alternatives = [
                alt
                for alt in alternatives
                if alt.get("product_id") != current_product_id
            ]

            # Apply constraints if provided
            if constraints:
                filtered_alternatives = []
                for alt in alternatives:
                    meets_constraints = True

                    # Price constraint
                    max_price = constraints.get("max_price")
                    if (
                        max_price
                        and alt.get("specifications", {}).get(
                            "price_per_ream", float("inf")
                        )
                        > max_price
                    ):
                        meets_constraints = False

                    # Availability constraint
                    min_stock = constraints.get("min_stock_level")
                    if min_stock and alt.get("stock_level", 0) < min_stock:
                        meets_constraints = False

                    if meets_constraints:
                        filtered_alternatives.append(alt)

                alternatives = filtered_alternatives

            # Score and rank alternatives
            for alt in alternatives:
                # Calculate match score
                match_score = 0
                specs = alt.get("specifications", {})

                for req_key, req_value in requirements.items():
                    if req_key in specs:
                        alt_value = specs[req_key]
                        if isinstance(alt_value, (int, float)) and isinstance(
                            req_value, (int, float)
                        ):
                            # Calculate match percentage
                            diff = abs(alt_value - req_value)
                            tolerance = req_value * 0.1  # 10% tolerance
                            if diff <= tolerance:
                                match_score += 1
                        elif alt_value == req_value:
                            match_score += 1

                alt["requirements_match_score"] = (
                    match_score / len(requirements) if requirements else 0
                )

            # Sort by match score
            alternatives.sort(
                key=lambda x: x.get("requirements_match_score", 0), reverse=True
            )

            # Format results
            formatted_alternatives = []
            for alt in alternatives[:5]:  # Top 5 alternatives
                formatted = {
                    "product_id": alt.get("product_id"),
                    "name": alt.get("name"),
                    "match_score": alt.get("requirements_match_score", 0),
                    "specifications": alt.get("specifications", {}),
                    "key_differences": await self._identify_key_differences(
                        current_product, alt
                    ),
                    "recommendation_reason": await self._generate_recommendation_reason(
                        current_product, alt, requirements
                    ),
                }
                formatted_alternatives.append(formatted)

            return formatted_alternatives

        except Exception as e:
            logger.error(f"Failed to recommend alternatives: {e}")
            return [{"error": f"Alternative recommendation failed: {str(e)}"}]

    async def _identify_key_differences(
        self, current_product: Dict[str, Any], alternative: Dict[str, Any]
    ) -> List[str]:
        """Identify key differences between products"""
        differences = []

        current_specs = current_product.get("specifications", {})
        alt_specs = alternative.get("specifications", {})

        key_attributes = [
            "weight",
            "brightness",
            "opacity",
            "recycled_content",
            "price_per_ream",
        ]

        for attr in key_attributes:
            current_val = current_specs.get(attr)
            alt_val = alt_specs.get(attr)

            if (
                current_val is not None
                and alt_val is not None
                and current_val != alt_val
            ):
                if isinstance(current_val, (int, float)) and isinstance(
                    alt_val, (int, float)
                ):
                    diff_percent = (alt_val - current_val) / current_val * 100
                    differences.append(
                        f"{attr}: {alt_val} vs {current_val} ({diff_percent:+.1f}%)"
                    )
                else:
                    differences.append(f"{attr}: {alt_val} vs {current_val}")

        return differences

    async def _generate_recommendation_reason(
        self,
        current_product: Dict[str, Any],
        alternative: Dict[str, Any],
        requirements: Dict[str, Any],
    ) -> str:
        """Generate reason for recommendation"""
        try:
            prompt = f"""Generate a concise reason why this alternative product might be better than the current product.

Current Product: {current_product.get('name')}
Alternative Product: {alternative.get('name')}

Requirements: {json.dumps(requirements)}

Key differences: {await self._identify_key_differences(current_product, alternative)}

Provide a one-sentence recommendation reason:"""

            reason = await self.llm_client.generate(prompt, max_tokens=50)
            return reason.strip()

        except:
            return "Meets specified requirements with comparable specifications"

    async def _verify_certifications(self, product_id: str) -> Dict[str, Any]:
        """Verify product certifications"""
        return await self._verify_certifications_internal(product_id)

    async def _verify_certifications_internal(self, product_id: str) -> Dict[str, Any]:
        """Internal certification verification"""
        try:
            # Query for certification information
            query = f"{product_id} certifications standards compliance"
            results = await self.retrieve_information(query, top_k=3)

            certifications = {
                "FSC": {"verified": False, "details": ""},
                "SFI": {"verified": False, "details": ""},
                "PEFC": {"verified": False, "details": ""},
                "ISO": {"verified": False, "standards": []},
                "other": [],
            }

            for result in results:
                content = result.get("content", "").lower()

                # Check for certification mentions
                if "fsc" in content:
                    certifications["FSC"]["verified"] = True
                    certifications["FSC"][
                        "details"
                    ] = "Forest Stewardship Council certified"

                if "sfi" in content or "sustainable forestry initiative" in content:
                    certifications["SFI"]["verified"] = True
                    certifications["SFI"][
                        "details"
                    ] = "Sustainable Forestry Initiative certified"

                if "pefc" in content:
                    certifications["PEFC"]["verified"] = True
                    certifications["PEFC"][
                        "details"
                    ] = "Programme for the Endorsement of Forest Certification"

                # Check for ISO standards
                iso_pattern = r"iso\s*\d{4,5}"
                import re

                iso_matches = re.findall(iso_pattern, content)
                if iso_matches:
                    certifications["ISO"]["verified"] = True
                    certifications["ISO"]["standards"] = list(set(iso_matches))

            return {
                "product_id": product_id,
                "certifications": certifications,
                "overall_status": (
                    "verified"
                    if any(
                        cert["verified"]
                        for cert in certifications.values()
                        if isinstance(cert, dict) and "verified" in cert
                    )
                    else "unknown"
                ),
                "sources_checked": len(results),
            }

        except Exception as e:
            logger.error(f"Failed to verify certifications: {e}")
            return {
                "error": f"Certification verification failed: {str(e)}",
                "product_id": product_id,
            }

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Enhanced processing with product-specific logic"""
        # Add product-specific context
        product_context = {
            **(context or {}),
            "agent_type": "product_knowledge",
            "enable_comparisons": self.enable_comparisons,
            "enable_recommendations": self.enable_recommendations,
        }

        return await super().process(message, product_context)
