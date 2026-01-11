# src/agents/sales/upsell_agent.py
import logging
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.database_tools import DatabaseTools
from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.product_repository import ProductRepository
from src.database.repositories.sales_repository import SalesRepository
from src.utils.llm.prompt_templates import AgentRole

# Set up logger
logger = logging.getLogger(__name__)


class UpsellOpportunityType(str, Enum):
    CROSS_SELL = "cross_sell"
    UPSELL = "upsell"
    BUNDLE = "bundle"
    UPGRADE = "upgrade"
    ADD_ON = "add_on"
    RENEWAL = "renewal"
    EXPANSION = "expansion"


class UpsellAgent(SpecializedAgent):
    """Specialized agent for identifying and executing upsell opportunities"""

    def __init__(
        self,
        sales_repo: SalesRepository = None,
        customer_repo: CustomerRepository = None,
        product_repo: ProductRepository = None,
    ):
        super().__init__(
            role=AgentRole.UPSELL,
            name="Upsell & Cross-Sell Specialist",
            description="Identifies and capitalizes on upsell, cross-sell, and expansion opportunities",
            capabilities=[
                "opportunity_identification",
                "customer_segmentation",
                "product_recommendation",
                "value_proposition_development",
                "timing_optimization",
                "objection_handling",
                "relationship_building",
                "loyalty_enhancement",
                "revenue_growth",
            ],
        )

        self.sales_repo = sales_repo or SalesRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.product_repo = product_repo or ProductRepository()
        self.db_tools = DatabaseTools()

        # Upsell strategies
        self.upsell_strategies = self._load_upsell_strategies()

        # Customer segmentation rules
        self.segmentation_rules = self._load_segmentation_rules()

        # Product compatibility matrix
        self.compatibility_matrix = self._load_compatibility_matrix()

        # Initialize upsell tools
        self._initialize_upsell_tools()

        # Enhanced system prompt
        self.system_prompt = self._upsell_system_prompt()

    def _upsell_system_prompt(self) -> str:
        """Upsell-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are an Upsell & Cross-Sell Specialist for Beaver's Choice Paper Company.

CORE PRINCIPLES:
1. Add Value First: Recommendations must genuinely help the customer
2. Right Timing: Identify natural opportunities in customer journey
3. Personalization: Tailor recommendations to specific customer needs
4. Education: Help customers understand additional value
5. Relationship Focus: Strengthen relationship through helpful suggestions

UPSELL TYPES:
1. Cross-Sell: Complementary products (e.g., envelopes with paper)
2. Upsell: Higher-value version of same product category
3. Bundle: Package of related products at discounted rate
4. Upgrade: Enhanced features or services
5. Add-On: Supplementary products or services
6. Renewal: Contract or subscription extension
7. Expansion: Additional locations, departments, or use cases

SUCCESS METRICS:
• Customer satisfaction maintained or improved
• Increased customer lifetime value
• Stronger customer relationships
• Sustainable revenue growth

Always prioritize customer success over short-term gains.
        """

    def _load_upsell_strategies(self) -> Dict[str, Dict[str, Any]]:
        """Load upsell strategies"""
        return {
            "need_based": {
                "description": "Identify unmet needs in current usage",
                "approach": "Analyze current purchase patterns for gaps",
                "best_for": "Existing customers with established usage",
                "success_rate": "High",
            },
            "value_add": {
                "description": "Add complementary products that enhance value",
                "approach": "Recommend products that improve outcomes",
                "best_for": "Customers focused on quality or results",
                "success_rate": "Medium-High",
            },
            "lifecycle": {
                "description": "Match recommendations to customer lifecycle stage",
                "approach": "Timing based on relationship duration and milestones",
                "best_for": "All customers at appropriate times",
                "success_rate": "Medium",
            },
            "trigger_based": {
                "description": "Respond to specific events or triggers",
                "approach": "Monitor for expansion signals",
                "best_for": "Growing or changing businesses",
                "success_rate": "High",
            },
            "loyalty_reward": {
                "description": "Reward loyal customers with special offers",
                "approach": "Exclusive deals for long-term customers",
                "best_for": "High-value, long-term customers",
                "success_rate": "Medium-High",
            },
        }

    def _load_segmentation_rules(self) -> Dict[str, Dict[str, Any]]:
        """Load customer segmentation rules for targeting"""
        return {
            "high_value_corporate": {
                "criteria": {
                    "annual_spend": "> $50,000",
                    "relationship_length": "> 12 months",
                    "order_frequency": "> monthly",
                },
                "recommended_approaches": ["value_add", "lifecycle", "loyalty_reward"],
                "priority": "high",
            },
            "growth_business": {
                "criteria": {
                    "recent_growth": "> 20%",
                    "employee_count": "50-500",
                    "industry": "growth sectors",
                },
                "recommended_approaches": ["trigger_based", "need_based"],
                "priority": "high",
            },
            "price_sensitive": {
                "criteria": {
                    "average_order_value": "< $1,000",
                    "price_negotiation": "frequent",
                    "payment_terms": "strict",
                },
                "recommended_approaches": ["bundle", "value_add"],
                "priority": "medium",
            },
            "new_customer": {
                "criteria": {"relationship_length": "< 3 months", "order_count": "1-3"},
                "recommended_approaches": ["need_based", "value_add"],
                "priority": "low",
            },
            "seasonal": {
                "criteria": {
                    "purchase_pattern": "seasonal",
                    "industry": "retail, education, hospitality",
                },
                "recommended_approaches": ["trigger_based", "lifecycle"],
                "priority": "medium",
            },
        }

    def _load_compatibility_matrix(self) -> Dict[str, List[str]]:
        """Load product compatibility matrix"""
        return {
            "office_paper": [
                "envelopes",
                "toner_cartridges",
                "filing_supplies",
                "desk_organizers",
            ],
            "premium_paper": [
                "premium_envelopes",
                "quality_toner",
                "presentation_folders",
                "letterhead",
            ],
            "cardstock": [
                "invitation_envelopes",
                "scoring_tools",
                "cutting_guides",
                "specialty_inks",
            ],
            "eco_paper": [
                "recycled_envelopes",
                "eco_toner",
                "sustainable_packaging",
                "green_certifications",
            ],
            "custom_paper": [
                "matching_envelopes",
                "branding_services",
                "design_templates",
                "quality_assurance",
            ],
        }

    def _initialize_upsell_tools(self):
        """Initialize upsell-specific tools"""
        self.add_tool(
            name="analyze_customer_for_opportunities",
            tool_func=self._analyze_customer_for_opportunities,
            description="Analyze customer data to identify upsell and cross-sell opportunities",
        )

        self.add_tool(
            name="generate_personalized_recommendations",
            tool_func=self._generate_personalized_recommendations,
            description="Generate personalized product recommendations based on customer profile",
        )

        self.add_tool(
            name="calculate_upsell_roi",
            tool_func=self._calculate_upsell_roi,
            description="Calculate ROI for upsell recommendations",
        )

        self.add_tool(
            name="identify_best_timing",
            tool_func=self._identify_best_timing,
            description="Identify optimal timing for upsell approaches",
        )

        self.add_tool(
            name="develop_upsell_proposal",
            tool_func=self._develop_upsell_proposal,
            description="Develop comprehensive upsell proposal with value proposition",
        )

        self.add_tool(
            name="segment_customers",
            tool_func=self._segment_customers,
            description="Segment customers for targeted upsell campaigns",
        )

        self.add_tool(
            name="track_upsell_performance",
            tool_func=self._track_upsell_performance,
            description="Track and analyze upsell campaign performance",
        )

        self.add_tool(
            name="handle_upsell_objections",
            tool_func=self._handle_upsell_objections,
            description="Handle common objections to upsell offers",
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process upsell-related requests"""
        try:
            self._update_state("processing")

            # Add upsell context
            upsell_context = {
                **(context or {}),
                "agent_type": "upsell",
                "current_date": datetime.now().isoformat(),
            }

            # Check if customer information available
            customer_info = context.get("customer_info") if context else None
            if not customer_info and context and context.get("customer_id"):
                customer_info = await self.customer_repo.get_customer(
                    context["customer_id"]
                )

            # Determine request type
            request_type = await self._classify_upsell_request(
                message.content, customer_info
            )
            upsell_context["request_type"] = request_type

            # Process based on request type
            response = await self._process_upsell_request(
                request_type, message, upsell_context
            )

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Upsell agent error: {e}")
            self._update_state("error")
            return Message(
                sender_role=self.role,
                content="I apologize, but I encountered an error identifying upsell opportunities. Let me try again with more specific customer information.",
                metadata={"error": str(e)},
            )

    async def _classify_upsell_request(
        self, content: str, customer_info: Dict[str, Any] = None
    ) -> str:
        """Classify upsell request type"""
        content_lower = content.lower()

        if any(
            word in content_lower
            for word in ["recommend", "suggest", "what else", "other products"]
        ):
            return "recommendation_request"
        elif any(
            word in content_lower
            for word in ["upgrade", "better", "premium", "higher quality"]
        ):
            return "upgrade_request"
        elif any(
            word in content_lower
            for word in ["bundle", "package", "combination", "set"]
        ):
            return "bundle_request"
        elif any(
            word in content_lower for word in ["add", "additional", "extra", "more"]
        ):
            return "add_on_request"
        elif any(
            word in content_lower
            for word in ["opportunity", "potential", "grow", "expand"]
        ):
            return "opportunity_analysis"
        elif customer_info:
            return "proactive_recommendation"
        else:
            return "general_upsell"

    async def _process_upsell_request(
        self, request_type: str, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Process specific upsell request type"""
        if request_type == "recommendation_request":
            return await self._handle_recommendation_request(message, context)
        elif request_type == "upgrade_request":
            return await self._handle_upgrade_request(message, context)
        elif request_type == "bundle_request":
            return await self._handle_bundle_request(message, context)
        elif request_type == "add_on_request":
            return await self._handle_add_on_request(message, context)
        elif request_type == "opportunity_analysis":
            return await self._handle_opportunity_analysis(message, context)
        elif request_type == "proactive_recommendation":
            return await self._handle_proactive_recommendation(message, context)
        else:
            return await self._handle_general_upsell(message, context)

    async def _handle_recommendation_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle recommendation request"""
        # Extract current purchase information
        purchase_data = await self._extract_purchase_data(message.content, context)

        # Generate personalized recommendations
        recommendations = await self._generate_personalized_recommendations(
            current_products=purchase_data.get("current_products", []),
            customer_profile=purchase_data.get("customer_profile", {}),
            budget_constraints=purchase_data.get("budget", {}),
        )

        # Format response
        response = self._format_recommendation_response(recommendations, purchase_data)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "recommendation_type": "cross_sell",
                "recommendation_count": len(recommendations.get("recommendations", [])),
                "estimated_value": recommendations.get("estimated_annual_value", 0),
                "confidence_score": recommendations.get("confidence_score", 0),
            },
        )

    async def _extract_purchase_data(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract purchase data from message"""
        purchase_data = {
            "current_products": [],
            "customer_profile": context.get("customer_info", {}),
            "budget": {},
            "use_case": "general",
        }

        # Extract product mentions
        product_keywords = {
            "office paper": "office_paper",
            "premium paper": "premium_paper",
            "cardstock": "cardstock",
            "recycled paper": "eco_paper",
            "envelopes": "envelopes",
            "toner": "toner_cartridges",
        }

        content_lower = content.lower()
        for product_name, product_category in product_keywords.items():
            if product_name in content_lower:
                purchase_data["current_products"].append(
                    {"name": product_name, "category": product_category}
                )

        # Extract budget information
        import re

        budget_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if budget_matches:
            try:
                budget = float(budget_matches[0].replace(",", ""))
                purchase_data["budget"] = {"max_amount": budget, "currency": "USD"}
            except:
                pass

        # Extract use case
        use_cases = {
            "office": ["office", "administrative", "general"],
            "marketing": ["marketing", "brochure", "promotional"],
            "printing": ["printing", "press", "production"],
            "creative": ["creative", "design", "art", "craft"],
            "packaging": ["packaging", "shipping", "delivery"],
        }

        for use_case, keywords in use_cases.items():
            if any(keyword in content_lower for keyword in keywords):
                purchase_data["use_case"] = use_case
                break

        return purchase_data

    async def _generate_personalized_recommendations(
        self,
        current_products: List[Dict[str, Any]],
        customer_profile: Dict[str, Any],
        budget_constraints: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate personalized product recommendations"""
        try:
            # Analyze customer segment
            segment = await self._segment_customers(customer_profile)

            # Get compatible products
            compatible_products = []
            for product in current_products:
                category = product.get("category")
                if category in self.compatibility_matrix:
                    compatible_categories = self.compatibility_matrix[category]
                    for comp_category in compatible_categories:
                        products = await self.product_repo.get_products_by_category(
                            comp_category, limit=3
                        )
                        compatible_products.extend(products)

            # Remove duplicates
            unique_products = []
            seen_ids = set()
            for product in compatible_products:
                product_id = product.get("product_id")
                if product_id and product_id not in seen_ids:
                    seen_ids.add(product_id)
                    unique_products.append(product)

            # Apply customer segment filters
            filtered_products = self._apply_segment_filters(unique_products, segment)

            # Apply budget constraints
            budget_filtered = self._apply_budget_filters(
                filtered_products, budget_constraints
            )

            # Score and rank recommendations
            ranked_recommendations = self._score_and_rank_recommendations(
                budget_filtered, current_products, customer_profile, segment
            )

            # Calculate estimated value
            estimated_value = self._calculate_estimated_value(
                ranked_recommendations, customer_profile
            )

            # Determine confidence score
            confidence_score = self._calculate_confidence_score(
                len(current_products), len(ranked_recommendations), customer_profile
            )

            return {
                "customer_segment": segment.get("segment_name"),
                "recommendations": ranked_recommendations,
                "recommendation_count": len(ranked_recommendations),
                "estimated_annual_value": estimated_value,
                "confidence_score": confidence_score,
                "rationale": self._generate_recommendation_rationale(
                    ranked_recommendations, segment
                ),
                "next_best_actions": self._determine_next_actions(
                    ranked_recommendations, segment
                ),
            }

        except Exception as e:
            logger.error(f"Recommendation generation failed: {e}")
            return {"error": str(e)}

    async def _segment_customers(
        self, customer_profile: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Segment customer for targeting"""
        segment_name = "general"
        segment_details = {}

        if not customer_profile:
            return {"segment_name": "unknown", "details": "No customer data"}

        # Check against segmentation rules
        for segment, rules in self.segmentation_rules.items():
            criteria = rules.get("criteria", {})
            matches = 0
            total_criteria = len(criteria)

            # Simplified matching (in production would be more sophisticated)
            if "annual_spend" in criteria:
                annual_spend = customer_profile.get("annual_spend", 0)
                if "> $50,000" in criteria["annual_spend"] and annual_spend > 50000:
                    matches += 1

            if "relationship_length" in criteria:
                relationship_months = customer_profile.get("relationship_months", 0)
                if (
                    "> 12 months" in criteria["relationship_length"]
                    and relationship_months > 12
                ):
                    matches += 1

            # If matches majority of criteria
            if matches / total_criteria >= 0.5:
                segment_name = segment
                segment_details = rules
                break

        return {
            "segment_name": segment_name,
            "segment_details": segment_details,
            "customer_profile_summary": self._summarize_customer_profile(
                customer_profile
            ),
            "targeting_priority": segment_details.get("priority", "medium"),
        }

    def _summarize_customer_profile(
        self, customer_profile: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Summarize customer profile for segmentation"""
        return {
            "customer_type": customer_profile.get("customer_type", "unknown"),
            "annual_spend": customer_profile.get("annual_spend", 0),
            "relationship_months": customer_profile.get("relationship_months", 0),
            "order_frequency": customer_profile.get("order_frequency", "unknown"),
            "industry": customer_profile.get("industry", "unknown"),
            "employee_count": customer_profile.get("employee_count", "unknown"),
        }

    def _apply_segment_filters(
        self, products: List[Dict[str, Any]], segment: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Apply segment-specific filters to products"""
        segment_name = segment.get("segment_name", "general")
        segment_details = segment.get("segment_details", {})

        filtered_products = []

        for product in products:
            product_price = product.get("price", 0)
            product_category = product.get("category", "")

            # Apply segment-specific rules
            if segment_name == "price_sensitive" and product_price > 100:
                continue  # Skip expensive products for price-sensitive segment
            elif segment_name == "high_value_corporate" and product_price < 50:
                continue  # Skip very cheap products for high-value segment
            elif segment_name == "new_customer" and product.get("complexity") == "high":
                continue  # Skip complex products for new customers

            filtered_products.append(product)

        return filtered_products

    def _apply_budget_filters(
        self, products: List[Dict[str, Any]], budget_constraints: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Apply budget constraints"""
        if not budget_constraints or "max_amount" not in budget_constraints:
            return products

        max_amount = budget_constraints["max_amount"]

        return [
            product
            for product in products
            if product.get("price", 0)
            <= max_amount * 1.5  # Allow 50% over for recommendations
        ]

    def _score_and_rank_recommendations(
        self,
        products: List[Dict[str, Any]],
        current_products: List[Dict[str, Any]],
        customer_profile: Dict[str, Any],
        segment: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Score and rank product recommendations"""
        scored_products = []

        for product in products:
            score = 0

            # Compatibility score
            current_categories = [p.get("category") for p in current_products]
            product_category = product.get("category", "")

            for current_category in current_categories:
                if current_category in self.compatibility_matrix:
                    if product_category in self.compatibility_matrix[current_category]:
                        score += 30  # High compatibility

            # Customer fit score
            customer_type = customer_profile.get("customer_type", "")
            product_target = product.get("target_audience", "")

            if customer_type in product_target:
                score += 20

            # Value score (price vs features)
            product_price = product.get("price", 0)
            product_features = len(product.get("features", []))

            if product_price > 0:
                value_ratio = product_features / product_price
                score += min(int(value_ratio * 10), 20)

            # Segment alignment score
            segment_name = segment.get("segment_name", "")
            segment_priority = segment.get("segment_details", {}).get(
                "priority", "medium"
            )

            if segment_priority == "high":
                score += 15
            elif segment_priority == "medium":
                score += 10

            # Popularity score
            popularity = product.get("popularity_score", 50) / 100 * 10
            score += popularity

            scored_products.append(
                {
                    **product,
                    "recommendation_score": score,
                    "recommendation_reason": self._generate_recommendation_reason(
                        product, current_products, segment
                    ),
                }
            )

        # Sort by score
        scored_products.sort(
            key=lambda x: x.get("recommendation_score", 0), reverse=True
        )

        return scored_products[:5]  # Return top 5 recommendations

    def _generate_recommendation_reason(
        self,
        product: Dict[str, Any],
        current_products: List[Dict[str, Any]],
        segment: Dict[str, Any],
    ) -> str:
        """Generate reason for recommendation"""
        product_name = product.get("name", "product")
        current_product_names = [p.get("name", "") for p in current_products]

        reasons = []

        # Compatibility reason
        if current_product_names:
            reasons.append(f"Complements your {current_product_names[0]}")

        # Segment-based reason
        segment_name = segment.get("segment_name", "")
        if segment_name == "high_value_corporate":
            reasons.append("Premium option for established partners")
        elif segment_name == "price_sensitive":
            reasons.append("Cost-effective addition to your supplies")
        elif segment_name == "growth_business":
            reasons.append("Supports your growing business needs")

        # Feature-based reason
        features = product.get("features", [])
        if features:
            reasons.append(f"Adds {features[0]} capability")

        return "; ".join(reasons) if reasons else "Recommended based on your profile"

    def _calculate_estimated_value(
        self, recommendations: List[Dict[str, Any]], customer_profile: Dict[str, Any]
    ) -> float:
        """Calculate estimated annual value of recommendations"""
        if not recommendations:
            return 0

        base_value = sum(product.get("price", 0) for product in recommendations)

        # Adjust based on customer profile
        customer_type = customer_profile.get("customer_type", "individual")
        relationship_months = customer_profile.get("relationship_months", 0)

        multiplier = 1.0
        if customer_type == "corporate":
            multiplier = 1.5
        if relationship_months > 24:
            multiplier *= 1.2

        # Estimate annual frequency
        frequency = 4  # Quarterly by default
        if customer_profile.get("order_frequency") == "monthly":
            frequency = 12
        elif customer_profile.get("order_frequency") == "weekly":
            frequency = 52

        estimated_annual = base_value * multiplier * (frequency / 4)  # Adjust to annual

        return round(estimated_annual, 2)

    def _calculate_confidence_score(
        self,
        current_product_count: int,
        recommendation_count: int,
        customer_profile: Dict[str, Any],
    ) -> float:
        """Calculate confidence score for recommendations"""
        if current_product_count == 0 or recommendation_count == 0:
            return 0.0

        base_score = (
            min(current_product_count / 5, 1.0) * 0.4
        )  # Up to 40% for product info

        # Customer data completeness
        profile_completeness = self._calculate_profile_completeness(customer_profile)
        data_score = profile_completeness * 0.4  # Up to 40% for customer data

        # Recommendation quality
        quality_score = (
            min(recommendation_count / 5, 1.0) * 0.2
        )  # Up to 20% for number of recommendations

        total_score = base_score + data_score + quality_score

        return round(total_score, 2)  # Return as decimal (0.0-1.0)

    def _calculate_profile_completeness(
        self, customer_profile: Dict[str, Any]
    ) -> float:
        """Calculate customer profile completeness"""
        if not customer_profile:
            return 0.0

        important_fields = [
            "customer_type",
            "annual_spend",
            "relationship_months",
            "industry",
        ]
        present_fields = sum(
            1
            for field in important_fields
            if field in customer_profile and customer_profile[field]
        )

        return present_fields / len(important_fields)

    def _generate_recommendation_rationale(
        self, recommendations: List[Dict[str, Any]], segment: Dict[str, Any]
    ) -> str:
        """Generate overall rationale for recommendations"""
        segment_name = segment.get("segment_name", "general")

        rationales = {
            "high_value_corporate": "Premium additions to enhance your professional operations",
            "growth_business": "Scalable solutions to support your expansion",
            "price_sensitive": "Value-focused additions to optimize your spending",
            "new_customer": "Foundational products to build your supply ecosystem",
            "seasonal": "Timely additions for your seasonal needs",
            "general": "Recommended based on compatibility and value",
        }

        return rationales.get(segment_name, rationales["general"])

    def _determine_next_actions(
        self, recommendations: List[Dict[str, Any]], segment: Dict[str, Any]
    ) -> List[str]:
        """Determine next best actions"""
        actions = []

        if recommendations:
            actions.append("Review top 3 recommendations for immediate consideration")

        segment_name = segment.get("segment_name", "")
        if segment_name == "high_value_corporate":
            actions.append("Schedule account review to discuss strategic additions")
        elif segment_name == "new_customer":
            actions.append("Follow up in 30 days for additional recommendations")
        else:
            actions.append("Consider trial quantities before full adoption")

        actions.append("Monitor usage patterns for future optimization")

        return actions

    def _format_recommendation_response(
        self, recommendations: Dict[str, Any], purchase_data: Dict[str, Any]
    ) -> str:
        """Format recommendation response"""
        if "error" in recommendations:
            return f"I apologize, but I encountered an error generating recommendations: {recommendations['error']}"

        rec_list = recommendations.get("recommendations", [])

        if not rec_list:
            return "Based on the information provided, I don't have specific recommendations at this time. Could you provide more details about your current purchases or needs?"

        response = f"""PERSONALIZED RECOMMENDATIONS

Customer Segment: {recommendations.get('customer_segment', 'General').replace('_', ' ').title()}
Confidence Score: {recommendations.get('confidence_score', 0)}%
Estimated Annual Value: ${recommendations.get('estimated_annual_value', 0):,.2f}

TOP RECOMMENDATIONS:
"""

        for i, rec in enumerate(rec_list[:3], 1):
            response += f"""
{i}. {rec.get('name', 'Product')}
   Price: ${rec.get('price', 0):.2f}
   Reason: {rec.get('recommendation_reason', 'Compatible with your needs')}
   Score: {rec.get('recommendation_score', 0)}/100
"""

        response += f"""
Overall Rationale: {recommendations.get('rationale', '')}

NEXT ACTIONS:
"""

        for action in recommendations.get("next_best_actions", []):
            response += f"• {action}\n"

        response += "\nWould you like more details on any of these recommendations?"

        return response

    async def _handle_upgrade_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle upgrade request"""
        # Extract current product and upgrade preferences
        upgrade_data = await self._extract_upgrade_data(message.content, context)

        # Find upgrade options
        upgrade_options = await self._find_upgrade_options(upgrade_data)

        # Format response
        response = self._format_upgrade_response(upgrade_options, upgrade_data)

        return Message(
            role=self.name,
            content=response,
            metadata={
                "upgrade_type": upgrade_data.get("upgrade_type", "general"),
                "upgrade_options_count": len(upgrade_options.get("options", [])),
                "value_increase_percentage": upgrade_options.get(
                    "value_increase_percentage", 0
                ),
            },
        )

    async def _extract_upgrade_data(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract upgrade data from message"""
        upgrade_data = {
            "current_product": "",
            "upgrade_type": "quality",
            "budget_increase": 0,
            "primary_goals": [],
        }

        content_lower = content.lower()

        # Extract current product
        product_keywords = {
            "office paper": "office_paper",
            "premium paper": "premium_paper",
            "cardstock": "cardstock",
            "recycled paper": "eco_paper",
        }

        for product_name, product_category in product_keywords.items():
            if product_name in content_lower:
                upgrade_data["current_product"] = product_category
                break

        # Determine upgrade type
        if "quality" in content_lower or "better" in content_lower:
            upgrade_data["upgrade_type"] = "quality"
        elif "features" in content_lower or "capabilities" in content_lower:
            upgrade_data["upgrade_type"] = "features"
        elif "size" in content_lower or "volume" in content_lower:
            upgrade_data["upgrade_type"] = "volume"
        elif "service" in content_lower or "support" in content_lower:
            upgrade_data["upgrade_type"] = "service"

        # Extract budget increase
        import re

        percentage_matches = re.findall(r"(\d+)%", content)
        if percentage_matches:
            try:
                upgrade_data["budget_increase"] = int(percentage_matches[0])
            except:
                pass

        # Extract goals
        goal_keywords = {
            "professional": ["professional", "premium", "high-end"],
            "efficiency": ["efficiency", "productivity", "faster"],
            "sustainability": ["sustainable", "eco", "green", "environment"],
            "reliability": ["reliable", "consistent", "dependable"],
        }

        for goal, keywords in goal_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                upgrade_data["primary_goals"].append(goal)

        return upgrade_data

    async def _find_upgrade_options(
        self, upgrade_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Find upgrade options for current product"""
        current_product = upgrade_data.get("current_product")
        upgrade_type = upgrade_data.get("upgrade_type", "quality")

        if not current_product:
            return {"error": "No current product specified"}

        # Get current product details
        current_products = await self.product_repo.get_products_by_category(
            current_product, limit=1
        )
        if not current_products:
            return {"error": "Current product not found"}

        current_product_details = current_products[0]

        # Find upgrade options based on type
        upgrade_paths = {
            "office_paper": {
                "quality": ["premium_paper", "specialty_paper"],
                "features": ["custom_paper", "branded_paper"],
                "volume": ["bulk_paper", "pallet_paper"],
                "service": ["managed_inventory", "priority_support"],
            },
            "premium_paper": {
                "quality": ["ultra_premium", "certified_premium"],
                "features": ["custom_finishes", "special_coatings"],
                "volume": ["large_format", "custom_sizes"],
                "service": ["white_glove", "dedicated_support"],
            },
        }

        upgrade_categories = upgrade_paths.get(current_product, {}).get(
            upgrade_type, [current_product]
        )

        # Get upgrade products
        upgrade_options = []
        for category in upgrade_categories:
            products = await self.product_repo.get_products_by_category(
                category, limit=3
            )
            upgrade_options.extend(products)

        # Score and rank upgrades
        scored_upgrades = self._score_upgrade_options(
            upgrade_options, current_product_details, upgrade_data
        )

        # Calculate value increase
        current_price = current_product_details.get("price", 0)
        value_increase = self._calculate_upgrade_value_increase(
            scored_upgrades, current_price, upgrade_data
        )

        return {
            "current_product": current_product_details,
            "upgrade_options": scored_upgrades,
            "upgrade_type": upgrade_type,
            "value_increase_percentage": value_increase,
            "recommended_upgrade": scored_upgrades[0] if scored_upgrades else None,
            "implementation_considerations": self._get_upgrade_considerations(
                upgrade_type, current_product
            ),
        }

    def _score_upgrade_options(
        self,
        upgrade_options: List[Dict[str, Any]],
        current_product: Dict[str, Any],
        upgrade_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Score and rank upgrade options"""
        scored_options = []
        current_price = current_product.get("price", 0)
        current_features = set(current_product.get("features", []))

        for option in upgrade_options:
            score = 0
            option_price = option.get("price", 0)

            # Price appropriateness score
            if upgrade_data.get("budget_increase", 0) > 0:
                target_price = current_price * (
                    1 + upgrade_data["budget_increase"] / 100
                )
                price_diff = abs(option_price - target_price)
                price_score = max(0, 30 - (price_diff / target_price * 100))
                score += price_score
            else:
                # Default: 10-50% price increase is optimal
                price_ratio = option_price / current_price if current_price > 0 else 1
                if 1.1 <= price_ratio <= 1.5:
                    score += 30
                elif price_ratio <= 2.0:
                    score += 20
                else:
                    score += 10

            # Feature improvement score
            option_features = set(option.get("features", []))
            new_features = option_features - current_features
            feature_score = min(len(new_features) * 10, 30)
            score += feature_score

            # Goal alignment score
            primary_goals = upgrade_data.get("primary_goals", [])
            option_benefits = option.get("benefits", [])

            goal_score = 0
            for goal in primary_goals:
                if any(goal in benefit.lower() for benefit in option_benefits):
                    goal_score += 10

            score += min(goal_score, 20)

            # Quality/rating score
            option_rating = option.get("rating", 3.0)
            rating_score = (option_rating / 5.0) * 20
            score += rating_score

            scored_options.append(
                {
                    **option,
                    "upgrade_score": score,
                    "price_increase_percentage": (
                        ((option_price - current_price) / current_price * 100)
                        if current_price > 0
                        else 0
                    ),
                    "new_features": list(new_features),
                    "goal_alignment": primary_goals,
                }
            )

        # Sort by score
        scored_options.sort(key=lambda x: x.get("upgrade_score", 0), reverse=True)

        return scored_options[:5]  # Return top 5

    def _calculate_upgrade_value_increase(
        self,
        upgrade_options: List[Dict[str, Any]],
        current_price: float,
        upgrade_data: Dict[str, Any],
    ) -> float:
        """Calculate value increase percentage for upgrades"""
        if not upgrade_options or current_price <= 0:
            return 0

        # Calculate average price increase
        total_increase = 0
        for option in upgrade_options[:3]:  # Top 3 options
            option_price = option.get("price", 0)
            increase = (
                ((option_price - current_price) / current_price * 100)
                if current_price > 0
                else 0
            )
            total_increase += increase

        average_increase = total_increase / min(len(upgrade_options), 3)

        # Adjust based on upgrade type
        upgrade_type = upgrade_data.get("upgrade_type", "quality")
        type_multipliers = {
            "quality": 1.2,
            "features": 1.5,
            "volume": 1.0,
            "service": 1.8,
        }

        multiplier = type_multipliers.get(upgrade_type, 1.0)

        return round(average_increase * multiplier, 1)

    def _get_upgrade_considerations(
        self, upgrade_type: str, current_product: Dict[str, Any]
    ) -> List[str]:
        """Get implementation considerations for upgrade"""
        considerations = []

        if upgrade_type == "quality":
            considerations.append("Higher quality may require printer adjustments")
            considerations.append("Consider compatibility with existing equipment")
            considerations.append("Evaluate return on improved output quality")

        elif upgrade_type == "features":
            considerations.append(
                "New features may require training or process changes"
            )
            considerations.append("Verify compatibility with existing workflows")
            considerations.append("Assess actual need vs. nice-to-have features")

        elif upgrade_type == "volume":
            considerations.append("Ensure adequate storage capacity")
            considerations.append("Consider shelf life and usage rates")
            considerations.append("Evaluate cash flow impact of larger purchases")

        elif upgrade_type == "service":
            considerations.append("Service upgrades may involve contract changes")
            considerations.append("Verify service level agreement details")
            considerations.append("Consider total cost of ownership")

        return considerations

    def _format_upgrade_response(
        self, upgrade_options: Dict[str, Any], upgrade_data: Dict[str, Any]
    ) -> str:
        """Format upgrade response"""
        if "error" in upgrade_options:
            return f"I apologize, but I encountered an error finding upgrade options: {upgrade_options['error']}"

        current_product = upgrade_options.get("current_product", {})
        options = upgrade_options.get("upgrade_options", [])
        upgrade_type = upgrade_data.get("upgrade_type", "quality").title()

        if not options:
            return f"I couldn't find specific upgrade options for your {current_product.get('name', 'current product')}. Could you provide more details about what you're looking to improve?"

        response = f"""UPGRADE OPTIONS: {upgrade_type} Upgrade

CURRENT PRODUCT: {current_product.get('name', 'Unknown')}
Current Price: ${current_product.get('price', 0):.2f}

RECOMMENDED UPGRADES:
"""

        for i, option in enumerate(options[:3], 1):
            price_increase = option.get("price_increase_percentage", 0)
            new_features = option.get("new_features", [])

            response += f"""
{i}. {option.get('name', 'Upgrade Option')}
   Price: ${option.get('price', 0):.2f} ({price_increase:+.1f}%)
   Score: {option.get('upgrade_score', 0)}/100
   Key Benefits: {', '.join(option.get('benefits', [])[:2])}
   """

            if new_features:
                response += f"New Features: {', '.join(new_features[:2])}\n"
            else:
                response += "\n"

        response += f"""
Value Increase Estimate: {upgrade_options.get('value_increase_percentage', 0):.1f}%

CONSIDERATIONS:
"""

        for consideration in upgrade_options.get("implementation_considerations", []):
            response += f"• {consideration}\n"

        response += "\nWould you like to explore any of these upgrades in more detail?"

        return response

    async def _handle_bundle_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle bundle request"""
        # Extract bundle requirements
        bundle_data = await self._extract_bundle_data(message.content, context)

        # Create customized bundles
        bundles = await self._create_custom_bundles(bundle_data)

        # Format response
        response = self._format_bundle_response(bundles, bundle_data)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "bundle_count": len(bundles.get("bundles", [])),
                "savings_range": bundles.get("savings_range", "0-0%"),
                "bundle_types": bundles.get("bundle_types", []),
            },
        )

    async def _extract_bundle_data(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract bundle data from message"""
        bundle_data = {
            "primary_product": "",
            "complementary_needs": [],
            "budget_range": {"min": 0, "max": 1000},
            "bundle_size": "standard",
            "use_case": "general",
        }

        content_lower = content.lower()

        # Extract primary product
        product_keywords = {
            "office paper": "office_paper",
            "premium paper": "premium_paper",
            "cardstock": "cardstock",
            "recycled paper": "eco_paper",
        }

        for product_name, product_category in product_keywords.items():
            if product_name in content_lower:
                bundle_data["primary_product"] = product_category
                break

        # Extract complementary needs
        complementary_keywords = {
            "envelopes": "envelopes",
            "toner": "toner_cartridges",
            "folders": "presentation_folders",
            "labels": "shipping_labels",
            "pens": "writing_instruments",
        }

        for need, category in complementary_keywords.items():
            if need in content_lower:
                bundle_data["complementary_needs"].append(category)

        # Extract budget range
        import re

        budget_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if len(budget_matches) >= 2:
            try:
                min_budget = float(budget_matches[0].replace(",", ""))
                max_budget = float(budget_matches[1].replace(",", ""))
                bundle_data["budget_range"] = {"min": min_budget, "max": max_budget}
            except:
                pass
        elif budget_matches:
            try:
                budget = float(budget_matches[0].replace(",", ""))
                bundle_data["budget_range"] = {"min": budget * 0.8, "max": budget * 1.2}
            except:
                pass

        # Determine bundle size
        if "large" in content_lower or "comprehensive" in content_lower:
            bundle_data["bundle_size"] = "large"
        elif "small" in content_lower or "basic" in content_lower:
            bundle_data["bundle_size"] = "small"

        # Determine use case
        use_cases = {
            "office_supply": ["office", "administrative", "general"],
            "marketing": ["marketing", "promotional", "campaign"],
            "shipping": ["shipping", "mailing", "distribution"],
            "creative": ["creative", "design", "project"],
        }

        for use_case, keywords in use_cases.items():
            if any(keyword in content_lower for keyword in keywords):
                bundle_data["use_case"] = use_case
                break

        return bundle_data

    async def _create_custom_bundles(
        self, bundle_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create customized product bundles"""
        primary_product = bundle_data.get("primary_product")
        complementary_needs = bundle_data.get("complementary_needs", [])
        budget_range = bundle_data.get("budget_range", {})
        bundle_size = bundle_data.get("bundle_size", "standard")

        if not primary_product:
            return {"error": "No primary product specified"}

        # Get primary product options
        primary_products = await self.product_repo.get_products_by_category(
            primary_product, limit=5
        )
        if not primary_products:
            return {"error": f"No products found in category: {primary_product}"}

        # Get complementary products
        complementary_products = []
        for need in complementary_needs:
            products = await self.product_repo.get_products_by_category(need, limit=3)
            complementary_products.extend(products)

        # If no specific complementary needs, use compatibility matrix
        if not complementary_products:
            compatible_categories = self.compatibility_matrix.get(primary_product, [])
            for category in compatible_categories:
                products = await self.product_repo.get_products_by_category(
                    category, limit=2
                )
                complementary_products.extend(products)

        # Create different bundle types
        bundles = self._generate_bundle_variants(
            primary_products, complementary_products, budget_range, bundle_size
        )

        # Calculate savings
        savings_analysis = self._analyze_bundle_savings(bundles)

        # Determine best value bundle
        best_value = self._determine_best_value_bundle(bundles, bundle_data)

        return {
            "bundles": bundles,
            "bundle_count": len(bundles),
            "bundle_types": list(set(b.get("type") for b in bundles)),
            "savings_range": savings_analysis.get("range", "0-0%"),
            "average_savings": savings_analysis.get("average", 0),
            "best_value_bundle": best_value,
            "recommendation_rationale": self._generate_bundle_rationale(
                bundles, bundle_data
            ),
        }

    def _generate_bundle_variants(
        self,
        primary_products: List[Dict[str, Any]],
        complementary_products: List[Dict[str, Any]],
        budget_range: Dict[str, Any],
        bundle_size: str,
    ) -> List[Dict[str, Any]]:
        """Generate different bundle variants"""
        bundles = []

        # Define bundle types
        bundle_configs = {
            "starter": {
                "primary_count": 1,
                "complementary_count": 2,
                "target_discount": 0.10,  # 10%
            },
            "standard": {
                "primary_count": 2,
                "complementary_count": 3,
                "target_discount": 0.15,  # 15%
            },
            "premium": {
                "primary_count": 3,
                "complementary_count": 4,
                "target_discount": 0.20,  # 20%
            },
            "value": {
                "primary_count": 2,
                "complementary_count": 2,
                "target_discount": 0.25,  # 25%
            },
        }

        # Select appropriate config based on bundle size
        config_key = bundle_size if bundle_size in bundle_configs else "standard"
        config = bundle_configs[config_key]

        # Create multiple bundle variants
        for i in range(3):  # Create 3 variants
            # Select primary products
            selected_primary = primary_products[: config["primary_count"]]

            # Select complementary products
            selected_complementary = complementary_products[
                : config["complementary_count"]
            ]

            # Calculate bundle price
            total_individual_price = sum(
                p.get("price", 0) for p in selected_primary + selected_complementary
            )
            bundle_price = total_individual_price * (1 - config["target_discount"])

            # Apply budget constraints
            min_budget = budget_range.get("min", 0)
            max_budget = budget_range.get("max", 1000)

            if min_budget <= bundle_price <= max_budget:
                bundle = {
                    "bundle_id": f"BUND{i+1}",
                    "type": config_key,
                    "primary_products": selected_primary,
                    "complementary_products": selected_complementary,
                    "total_individual_price": round(total_individual_price, 2),
                    "bundle_price": round(bundle_price, 2),
                    "discount_percentage": round(config["target_discount"] * 100, 1),
                    "savings_amount": round(total_individual_price - bundle_price, 2),
                    "products_count": len(selected_primary)
                    + len(selected_complementary),
                    "value_score": self._calculate_bundle_value_score(
                        selected_primary,
                        selected_complementary,
                        config["target_discount"],
                    ),
                }
                bundles.append(bundle)

        # Sort by value score
        bundles.sort(key=lambda x: x.get("value_score", 0), reverse=True)

        return bundles

    def _calculate_bundle_value_score(
        self,
        primary_products: List[Dict[str, Any]],
        complementary_products: List[Dict[str, Any]],
        discount: float,
    ) -> float:
        """Calculate value score for bundle"""
        score = 0

        # Product quality score
        primary_quality = sum(p.get("rating", 3.0) for p in primary_products) / max(
            len(primary_products), 1
        )
        comp_quality = sum(p.get("rating", 3.0) for p in complementary_products) / max(
            len(complementary_products), 1
        )
        quality_score = (
            ((primary_quality + comp_quality) / 2) / 5 * 30
        )  # Up to 30 points
        score += quality_score

        # Compatibility score
        compatibility_score = min(
            len(complementary_products) * 10, 30
        )  # Up to 30 points
        score += compatibility_score

        # Discount score
        discount_score = discount * 40  # Up to 40 points (for 100% discount)
        score += discount_score

        # Product count balance score
        primary_count = len(primary_products)
        comp_count = len(complementary_products)
        if primary_count > 0 and comp_count > 0:
            balance_ratio = min(primary_count, comp_count) / max(
                primary_count, comp_count
            )
            balance_score = balance_ratio * 20  # Up to 20 points
            score += balance_score

        return round(score, 1)

    def _analyze_bundle_savings(self, bundles: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze bundle savings"""
        if not bundles:
            return {"range": "0-0%", "average": 0}

        discounts = [b.get("discount_percentage", 0) for b in bundles]
        min_discount = min(discounts)
        max_discount = max(discounts)
        avg_discount = sum(discounts) / len(discounts)

        savings = [b.get("savings_amount", 0) for b in bundles]
        avg_savings = sum(savings) / len(savings)

        return {
            "range": f"{min_discount:.1f}-{max_discount:.1f}%",
            "average": round(avg_discount, 1),
            "average_savings_amount": round(avg_savings, 2),
            "best_discount": max_discount,
            "best_savings": max(savings),
        }

    def _determine_best_value_bundle(
        self, bundles: List[Dict[str, Any]], bundle_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Determine best value bundle"""
        if not bundles:
            return {}

        # Score bundles based on multiple factors
        scored_bundles = []
        for bundle in bundles:
            score = bundle.get("value_score", 0)

            # Adjust for use case alignment
            use_case = bundle_data.get("use_case", "general")
            if use_case != "general":
                # Check if bundle products match use case
                use_case_keywords = {
                    "office_supply": ["office", "administrative", "general"],
                    "marketing": ["marketing", "promotional", "brochure"],
                    "shipping": ["shipping", "mailing", "packaging"],
                    "creative": ["creative", "design", "art"],
                }

                keywords = use_case_keywords.get(use_case, [])
                match_count = 0
                all_products = bundle.get("primary_products", []) + bundle.get(
                    "complementary_products", []
                )

                for product in all_products:
                    product_desc = (
                        product.get("description", "") + " " + product.get("name", "")
                    ).lower()
                    if any(keyword in product_desc for keyword in keywords):
                        match_count += 1

                if match_count > 0:
                    score += match_count * 5

            scored_bundles.append({**bundle, "adjusted_score": score})

        # Return bundle with highest adjusted score
        scored_bundles.sort(key=lambda x: x.get("adjusted_score", 0), reverse=True)
        return scored_bundles[0] if scored_bundles else bundles[0]

    def _generate_bundle_rationale(
        self, bundles: List[Dict[str, Any]], bundle_data: Dict[str, Any]
    ) -> str:
        """Generate rationale for bundle recommendations"""
        use_case = bundle_data.get("use_case", "general")
        bundle_size = bundle_data.get("bundle_size", "standard")

        rationales = {
            "starter": "Perfect for trying new product combinations",
            "standard": "Balanced selection for regular needs",
            "premium": "Comprehensive solution for demanding requirements",
            "value": "Maximum savings on essential items",
        }

        size_rationale = rationales.get(bundle_size, "Well-balanced product selection")

        use_case_rationales = {
            "office_supply": "Optimized for office productivity and organization",
            "marketing": "Designed for promotional and presentation needs",
            "shipping": "Tailored for mailing and distribution efficiency",
            "creative": "Curated for design projects and creative work",
        }

        use_case_rationale = use_case_rationales.get(
            use_case, "Versatile for various applications"
        )

        return f"{size_rationale}. {use_case_rationale}"

    def _format_bundle_response(
        self, bundles: Dict[str, Any], bundle_data: Dict[str, Any]
    ) -> str:
        """Format bundle response"""
        if "error" in bundles:
            return f"I apologize, but I encountered an error creating bundles: {bundles['error']}"

        bundle_list = bundles.get("bundles", [])

        if not bundle_list:
            return "I couldn't create bundles within your specified parameters. Could you adjust your budget or product preferences?"

        best_bundle = bundles.get("best_value_bundle", bundle_list[0])

        response = f"""CUSTOM BUNDLE OPTIONS

Bundle Types Available: {', '.join(bundles.get('bundle_types', []))}
Savings Range: {bundles.get('savings_range', '0-0%')}
Average Savings: {bundles.get('average_savings', 0):.1f}%

BEST VALUE BUNDLE: {best_bundle.get('bundle_id', 'Bundle')}
Type: {best_bundle.get('type', 'Standard').title()}
Discount: {best_bundle.get('discount_percentage', 0):.1f}%
Total Savings: ${best_bundle.get('savings_amount', 0):.2f}

INCLUDES:
"""

        # Primary products
        response += "Primary Products:\n"
        for product in best_bundle.get("primary_products", []):
            response += (
                f"• {product.get('name', 'Product')} - ${product.get('price', 0):.2f}\n"
            )

        # Complementary products
        response += "\nComplementary Products:\n"
        for product in best_bundle.get("complementary_products", []):
            response += (
                f"• {product.get('name', 'Product')} - ${product.get('price', 0):.2f}\n"
            )

        response += f"""
PRICING:
Individual Total: ${best_bundle.get('total_individual_price', 0):.2f}
Bundle Price: ${best_bundle.get('bundle_price', 0):.2f}
You Save: ${best_bundle.get('savings_amount', 0):.2f}

Rationale: {bundles.get('recommendation_rationale', '')}

ALTERNATIVE BUNDLES:
"""

        # Show other bundle options
        for i, bundle in enumerate(bundle_list[1:4], 2):  # Show next 3 bundles
            response += f"{i}. {bundle.get('type', 'Bundle').title()} - {bundle.get('discount_percentage', 0):.1f}% off - ${bundle.get('bundle_price', 0):.2f}\n"

        response += "\nWould you like to customize any of these bundles further?"

        return response

    async def _handle_add_on_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle add-on request"""
        # Extract add-on requirements
        add_on_data = await self._extract_add_on_data(message.content, context)

        # Find appropriate add-ons
        add_ons = await self._find_add_on_products(add_on_data)

        # Format response
        response = self._format_add_on_response(add_ons, add_on_data)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "add_on_count": len(add_ons.get("add_ons", [])),
                "add_on_types": add_ons.get("add_on_types", []),
                "estimated_impact": add_ons.get("estimated_impact", "minimal"),
            },
        )

    async def _extract_add_on_data(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract add-on data from message"""
        add_on_data = {
            "main_product": "",
            "add_on_type": "complementary",
            "budget_limit": 0,
            "purpose": "enhancement",
            "urgency": "standard",
        }

        content_lower = content.lower()

        # Extract main product
        product_keywords = {
            "paper": "paper",
            "envelopes": "envelopes",
            "toner": "toner",
            "cardstock": "cardstock",
            "labels": "labels",
        }

        for keyword, product_type in product_keywords.items():
            if keyword in content_lower:
                add_on_data["main_product"] = product_type
                break

        # Determine add-on type
        if "complement" in content_lower or "go with" in content_lower:
            add_on_data["add_on_type"] = "complementary"
        elif "enhance" in content_lower or "improve" in content_lower:
            add_on_data["add_on_type"] = "enhancement"
        elif "protect" in content_lower or "preserve" in content_lower:
            add_on_data["add_on_type"] = "protection"
        elif "organize" in content_lower or "store" in content_lower:
            add_on_data["add_on_type"] = "organization"

        # Extract budget limit
        import re

        budget_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if budget_matches:
            try:
                add_on_data["budget_limit"] = float(budget_matches[-1].replace(",", ""))
            except:
                pass

        # Determine purpose
        if "save time" in content_lower or "efficient" in content_lower:
            add_on_data["purpose"] = "efficiency"
        elif "save money" in content_lower or "cost" in content_lower:
            add_on_data["purpose"] = "cost_saving"
        elif "quality" in content_lower or "better" in content_lower:
            add_on_data["purpose"] = "quality"

        # Determine urgency
        if (
            "urgent" in content_lower
            or "immediate" in content_lower
            or "asap" in content_lower
        ):
            add_on_data["urgency"] = "urgent"

        return add_on_data

    async def _find_add_on_products(
        self, add_on_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Find appropriate add-on products"""
        main_product = add_on_data.get("main_product", "")
        add_on_type = add_on_data.get("add_on_type", "complementary")
        budget_limit = add_on_data.get("budget_limit", 0)

        if not main_product:
            return {"error": "No main product specified"}

        # Define add-on categories based on main product and type
        add_on_categories = self._determine_add_on_categories(main_product, add_on_type)

        # Get add-on products
        add_on_products = []
        for category in add_on_categories:
            products = await self.product_repo.get_products_by_category(
                category, limit=3
            )
            add_on_products.extend(products)

        # Filter by budget
        if budget_limit > 0:
            filtered_products = [
                p for p in add_on_products if p.get("price", 0) <= budget_limit
            ]
        else:
            filtered_products = add_on_products

        # Score and rank add-ons
        ranked_add_ons = self._score_add_on_products(filtered_products, add_on_data)

        # Calculate estimated impact
        estimated_impact = self._estimate_add_on_impact(ranked_add_ons, add_on_data)

        return {
            "main_product": main_product,
            "add_on_type": add_on_type,
            "add_ons": ranked_add_ons,
            "add_on_types": list(set(a.get("category") for a in ranked_add_ons)),
            "estimated_impact": estimated_impact,
            "budget_appropriate": (
                len([a for a in ranked_add_ons if a.get("price", 0) <= budget_limit])
                > 0
                if budget_limit > 0
                else True
            ),
            "recommendation_rationale": self._generate_add_on_rationale(
                ranked_add_ons, add_on_data
            ),
        }

    def _determine_add_on_categories(
        self, main_product: str, add_on_type: str
    ) -> List[str]:
        """Determine appropriate add-on categories"""
        # Define add-on mapping
        add_on_mapping = {
            "paper": {
                "complementary": ["envelopes", "toner_cartridges", "labels"],
                "enhancement": ["premium_paper", "specialty_finishes", "color_options"],
                "protection": [
                    "protective_sleeves",
                    "storage_boxes",
                    "climate_control",
                ],
                "organization": ["filing_supplies", "desk_organizers", "sorting_trays"],
            },
            "envelopes": {
                "complementary": ["paper", "labels", "stamps"],
                "enhancement": [
                    "premium_envelopes",
                    "custom_printing",
                    "security_features",
                ],
                "protection": ["protective_mailers", "bubble_wrap", "packing_tape"],
                "organization": ["mail_sorters", "address_labels", "postage_meters"],
            },
            "toner": {
                "complementary": ["paper", "maintenance_kits", "cleaning_supplies"],
                "enhancement": ["high_yield_toner", "premium_toner", "color_toner"],
                "protection": ["toner_storage", "cleaning_cloths", "protective_covers"],
                "organization": ["toner_racks", "inventory_trackers", "usage_monitors"],
            },
        }

        # Get categories or default
        categories = add_on_mapping.get(main_product, {}).get(add_on_type, [])
        if not categories:
            # Default to complementary if no specific mapping
            categories = self.compatibility_matrix.get(main_product, [])[:3]

        return categories

    def _score_add_on_products(
        self, add_on_products: List[Dict[str, Any]], add_on_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Score and rank add-on products"""
        scored_add_ons = []
        add_on_type = add_on_data.get("add_on_type", "complementary")
        purpose = add_on_data.get("purpose", "enhancement")

        for product in add_on_products:
            score = 0
            product_price = product.get("price", 0)

            # Type alignment score
            type_alignment = {
                "complementary": ["envelopes", "toner", "labels"],
                "enhancement": ["premium", "specialty", "custom"],
                "protection": ["protective", "storage", "preservation"],
                "organization": ["organizer", "sorter", "rack"],
            }

            type_keywords = type_alignment.get(add_on_type, [])
            product_name = product.get("name", "").lower()
            product_desc = product.get("description", "").lower()

            for keyword in type_keywords:
                if keyword in product_name or keyword in product_desc:
                    score += 20
                    break

            # Purpose alignment score
            purpose_multipliers = {
                "efficiency": 1.2,
                "cost_saving": 1.1,
                "quality": 1.3,
                "enhancement": 1.0,
            }

            multiplier = purpose_multipliers.get(purpose, 1.0)
            score *= multiplier

            # Price appropriateness score
            budget_limit = add_on_data.get("budget_limit", 0)
            if budget_limit > 0:
                if product_price <= budget_limit:
                    price_score = 30
                elif product_price <= budget_limit * 1.2:
                    price_score = 20
                elif product_price <= budget_limit * 1.5:
                    price_score = 10
                else:
                    price_score = 0
                score += price_score
            else:
                # Default: lower price is better for add-ons
                if product_price < 50:
                    score += 30
                elif product_price < 100:
                    score += 20
                elif product_price < 200:
                    score += 10

            # Popularity/rating score
            rating = product.get("rating", 3.0)
            rating_score = (rating / 5.0) * 20
            score += rating_score

            scored_add_ons.append(
                {
                    **product,
                    "add_on_score": score,
                    "type_alignment": add_on_type,
                    "purpose_alignment": purpose,
                }
            )

        # Sort by score
        scored_add_ons.sort(key=lambda x: x.get("add_on_score", 0), reverse=True)

        return scored_add_ons[:5]  # Return top 5

    def _estimate_add_on_impact(
        self, add_ons: List[Dict[str, Any]], add_on_data: Dict[str, Any]
    ) -> str:
        """Estimate impact of add-ons"""
        if not add_ons:
            return "minimal"

        total_price = sum(a.get("price", 0) for a in add_ons[:3])  # Top 3 add-ons
        add_on_type = add_on_data.get("add_on_type", "complementary")

        impact_levels = {
            "complementary": {100: "moderate", 250: "significant", 500: "major"},
            "enhancement": {
                50: "noticeable",
                150: "substantial",
                300: "transformative",
            },
            "protection": {75: "protective", 200: "secure", 400: "comprehensive"},
            "organization": {60: "organized", 180: "efficient", 350: "optimized"},
        }

        thresholds = impact_levels.get(add_on_type, impact_levels["complementary"])

        for threshold, impact in sorted(thresholds.items()):
            if total_price <= threshold:
                return impact

        return "major"  # Default if above all thresholds

    def _generate_add_on_rationale(
        self, add_ons: List[Dict[str, Any]], add_on_data: Dict[str, Any]
    ) -> str:
        """Generate rationale for add-on recommendations"""
        add_on_type = add_on_data.get("add_on_type", "complementary")
        purpose = add_on_data.get("purpose", "enhancement")

        type_rationales = {
            "complementary": "Completes your supply ecosystem",
            "enhancement": "Elevates your capabilities and results",
            "protection": "Safeguards your investment",
            "organization": "Streamlines your operations",
        }

        purpose_rationales = {
            "efficiency": "for improved workflow efficiency",
            "cost_saving": "to optimize total cost of ownership",
            "quality": "for enhanced output quality",
            "enhancement": "to expand your capabilities",
        }

        type_rationale = type_rationales.get(add_on_type, "Adds value to your setup")
        purpose_rationale = purpose_rationales.get(purpose, "based on your needs")

        return f"{type_rationale} {purpose_rationale}."

    def _format_add_on_response(
        self, add_ons: Dict[str, Any], add_on_data: Dict[str, Any]
    ) -> str:
        """Format add-on response"""
        if "error" in add_ons:
            return f"I apologize, but I encountered an error finding add-ons: {add_ons['error']}"

        add_on_list = add_ons.get("add_ons", [])
        main_product = add_on_data.get("main_product", "product").title()

        if not add_on_list:
            return f"I couldn't find suitable add-ons for your {main_product}. Could you provide more details about what you're looking to achieve?"

        response = f"""ADD-ON RECOMMENDATIONS for {main_product}

Add-on Type: {add_on_data.get('add_on_type', 'Complementary').title()}
Estimated Impact: {add_ons.get('estimated_impact', 'Moderate').title()}

TOP ADD-ONS:
"""

        for i, add_on in enumerate(add_on_list[:3], 1):
            response += f"""
{i}. {add_on.get('name', 'Add-on')}
   Price: ${add_on.get('price', 0):.2f}
   Category: {add_on.get('category', 'General').replace('_', ' ').title()}
   Score: {add_on.get('add_on_score', 0)}/100
   Key Benefit: {add_on.get('benefits', ['Adds value'])[0]}
"""

        response += f"""
Rationale: {add_ons.get('recommendation_rationale', '')}

BUDGET STATUS: {'Within budget' if add_ons.get('budget_appropriate', True) else 'Some options exceed budget limit'}

ADDITIONAL OPTIONS:
"""

        # Show additional categories
        categories = add_ons.get("add_on_types", [])
        if categories:
            response += "Also consider: " + ", ".join(
                [c.replace("_", " ").title() for c in categories[:3]]
            )

        response += "\n\nWould you like details on any specific add-on?"

        return response

    async def _handle_opportunity_analysis(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle opportunity analysis request"""
        # Extract analysis parameters
        analysis_data = await self._extract_analysis_parameters(
            message.content, context
        )

        # Analyze customer for opportunities
        opportunities = await self._analyze_customer_for_opportunities(analysis_data)

        # Format response
        response = self._format_opportunity_response(opportunities, analysis_data)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "opportunity_count": len(opportunities.get("opportunities", [])),
                "estimated_value": opportunities.get("total_estimated_value", 0),
                "priority_level": opportunities.get("highest_priority", "medium"),
            },
        )

    async def _extract_analysis_parameters(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract analysis parameters"""
        analysis_data = {
            "customer_id": context.get("customer_id") if context else None,
            "analysis_type": "comprehensive",
            "timeframe": "12 months",
            "focus_areas": [],
            "growth_goals": [],
        }

        content_lower = content.lower()

        # Determine analysis type
        if "quick" in content_lower or "summary" in content_lower:
            analysis_data["analysis_type"] = "quick"
        elif "detailed" in content_lower or "comprehensive" in content_lower:
            analysis_data["analysis_type"] = "detailed"
        elif "specific" in content_lower or "targeted" in content_lower:
            analysis_data["analysis_type"] = "targeted"

        # Extract timeframe
        import re

        time_matches = re.findall(r"(\d+)\s*(?:month|year)", content_lower)
        if time_matches:
            try:
                timeframe = int(time_matches[0])
                if "year" in content_lower:
                    timeframe *= 12
                analysis_data["timeframe"] = f"{timeframe} months"
            except:
                pass

        # Extract focus areas
        focus_keywords = {
            "product": ["product", "item", "goods"],
            "service": ["service", "support", "maintenance"],
            "volume": ["volume", "quantity", "scale"],
            "geography": ["location", "region", "geography", "area"],
            "department": ["department", "division", "team"],
        }

        for area, keywords in focus_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                analysis_data["focus_areas"].append(area)

        # Extract growth goals
        goal_keywords = {
            "revenue": ["revenue", "sales", "income"],
            "efficiency": ["efficiency", "productivity", "streamline"],
            "expansion": ["expand", "growth", "scale"],
            "optimization": ["optimize", "improve", "enhance"],
            "diversification": ["diversify", "variety", "range"],
        }

        for goal, keywords in goal_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                analysis_data["growth_goals"].append(goal)

        return analysis_data

    async def _analyze_customer_for_opportunities(
        self, analysis_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze customer for upsell opportunities"""
        customer_id = analysis_data.get("customer_id")
        analysis_type = analysis_data.get("analysis_type", "comprehensive")

        if not customer_id:
            return {"error": "Customer ID required for opportunity analysis"}

        # Get customer data
        customer = await self.customer_repo.get_customer(customer_id)
        if not customer:
            return {"error": "Customer not found"}

        # Get purchase history
        purchase_history = await self.sales_repo.get_customer_purchase_history(
            customer_id, limit=12
        )

        # Get customer segment
        segment = await self._segment_customers(customer)

        # Analyze opportunities based on type
        if analysis_type == "quick":
            opportunities = self._perform_quick_analysis(
                customer, purchase_history, segment
            )
        elif analysis_type == "detailed":
            opportunities = await self._perform_detailed_analysis(
                customer, purchase_history, segment, analysis_data
            )
        else:  # targeted
            opportunities = self._perform_targeted_analysis(
                customer, purchase_history, segment, analysis_data
            )

        # Calculate total estimated value
        total_value = sum(opp.get("estimated_value", 0) for opp in opportunities)

        # Determine priority levels
        prioritized_opportunities = self._prioritize_opportunities(
            opportunities, customer, segment
        )

        return {
            "customer_id": customer_id,
            "customer_name": customer.get("name", "Unknown"),
            "segment": segment.get("segment_name"),
            "analysis_type": analysis_type,
            "opportunities": prioritized_opportunities,
            "opportunity_count": len(prioritized_opportunities),
            "total_estimated_value": total_value,
            "highest_priority": (
                prioritized_opportunities[0].get("priority", "medium")
                if prioritized_opportunities
                else "none"
            ),
            "recommended_approach": self._determine_recommended_approach(
                prioritized_opportunities, segment
            ),
            "timeline_recommendations": self._create_timeline_recommendations(
                prioritized_opportunities
            ),
        }

    def _perform_quick_analysis(
        self,
        customer: Dict[str, Any],
        purchase_history: List[Dict[str, Any]],
        segment: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Perform quick opportunity analysis"""
        opportunities = []

        # Analyze purchase patterns
        if purchase_history:
            # Find most purchased category
            category_counts = {}
            for purchase in purchase_history:
                category = purchase.get("product_category", "unknown")
                category_counts[category] = category_counts.get(category, 0) + 1

            if category_counts:
                top_category = max(category_counts.items(), key=lambda x: x[1])[0]

                # Recommend upgrade from top category
                opportunities.append(
                    {
                        "type": "upgrade",
                        "category": top_category,
                        "description": f"Upgrade from current {top_category} to premium version",
                        "estimated_value": 1000,
                        "confidence": "medium",
                        "rationale": f"Most purchased category with {category_counts[top_category]} orders",
                    }
                )

        # Segment-based opportunities
        segment_name = segment.get("segment_name", "")
        if segment_name == "high_value_corporate":
            opportunities.append(
                {
                    "type": "expansion",
                    "category": "services",
                    "description": "Add managed inventory services",
                    "estimated_value": 5000,
                    "confidence": "high",
                    "rationale": "High-value corporate customers benefit from service upgrades",
                }
            )
        elif segment_name == "growth_business":
            opportunities.append(
                {
                    "type": "volume",
                    "category": "office_paper",
                    "description": "Increase order volume with volume discount",
                    "estimated_value": 2500,
                    "confidence": "medium",
                    "rationale": "Growing businesses have increasing supply needs",
                }
            )

        return opportunities[:3]  # Return top 3

    async def _perform_detailed_analysis(
        self,
        customer: Dict[str, Any],
        purchase_history: List[Dict[str, Any]],
        segment: Dict[str, Any],
        analysis_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Perform detailed opportunity analysis"""
        opportunities = []

        # 1. Product gap analysis
        product_gaps = await self._analyze_product_gaps(customer, purchase_history)
        opportunities.extend(product_gaps)

        # 2. Service opportunity analysis
        service_opportunities = await self._analyze_service_opportunities(
            customer, segment
        )
        opportunities.extend(service_opportunities)

        # 3. Volume optimization analysis
        volume_opportunities = self._analyze_volume_opportunities(
            purchase_history, customer
        )
        opportunities.extend(volume_opportunities)

        # 4. Geographic/department expansion
        expansion_opportunities = self._analyze_expansion_opportunities(
            customer, analysis_data
        )
        opportunities.extend(expansion_opportunities)

        return opportunities[:10]  # Return top 10

    async def _analyze_product_gaps(
        self, customer: Dict[str, Any], purchase_history: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Analyze product gaps in customer's purchases"""
        opportunities = []

        if not purchase_history:
            return opportunities

        # Get purchased categories
        purchased_categories = set()
        for purchase in purchase_history:
            category = purchase.get("product_category")
            if category:
                purchased_categories.add(category)

        # Find compatible categories not purchased
        for purchased_category in purchased_categories:
            compatible_categories = self.compatibility_matrix.get(
                purchased_category, []
            )
            for compatible_category in compatible_categories:
                if compatible_category not in purchased_categories:
                    # Check if we have products in this category
                    products = await self.product_repo.get_products_by_category(
                        compatible_category, limit=1
                    )
                    if products:
                        opportunities.append(
                            {
                                "type": "cross_sell",
                                "category": compatible_category,
                                "description": f"Add {compatible_category.replace('_', ' ')} to complement {purchased_category.replace('_', ' ')}",
                                "estimated_value": 500,
                                "confidence": "high",
                                "rationale": f"Natural complement to frequently purchased {purchased_category}",
                            }
                        )

        return opportunities[:3]

    async def _analyze_service_opportunities(
        self, customer: Dict[str, Any], segment: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Analyze service upgrade opportunities"""
        opportunities = []
        customer_type = customer.get("customer_type", "")
        segment_name = segment.get("segment_name", "")

        service_opportunities = {
            "corporate": [
                {
                    "type": "service",
                    "category": "managed_inventory",
                    "description": "Vendor-managed inventory service",
                    "estimated_value": 3000,
                    "confidence": "high",
                    "rationale": "Reduces administrative burden for corporate clients",
                },
                {
                    "type": "service",
                    "category": "priority_support",
                    "description": "Priority customer support package",
                    "estimated_value": 1500,
                    "confidence": "medium",
                    "rationale": "Ensures quick resolution for critical needs",
                },
            ],
            "high_value": [
                {
                    "type": "service",
                    "category": "dedicated_account",
                    "description": "Dedicated account manager",
                    "estimated_value": 5000,
                    "confidence": "high",
                    "rationale": "Personalized service for high-value relationships",
                }
            ],
        }

        # Add segment-based opportunities
        if segment_name == "high_value_corporate":
            opportunities.extend(service_opportunities.get("high_value", []))

        if customer_type == "corporate":
            opportunities.extend(service_opportunities.get("corporate", []))

        return opportunities

    def _analyze_volume_opportunities(
        self, purchase_history: List[Dict[str, Any]], customer: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Analyze volume optimization opportunities"""
        opportunities = []

        if not purchase_history:
            return opportunities

        # Analyze order patterns
        total_volume = sum(p.get("quantity", 0) for p in purchase_history)
        avg_order_value = sum(p.get("total_amount", 0) for p in purchase_history) / len(
            purchase_history
        )

        # Volume discount opportunity
        if total_volume > 100 and avg_order_value < 1000:
            opportunities.append(
                {
                    "type": "volume",
                    "category": "bulk_purchasing",
                    "description": "Consolidate orders for volume discounts",
                    "estimated_value": avg_order_value * 0.15,  # 15% savings
                    "confidence": "medium",
                    "rationale": f"Current volume ({total_volume}) qualifies for bulk discounts",
                }
            )

        # Regular delivery schedule opportunity
        order_dates = [
            p.get("order_date") for p in purchase_history if p.get("order_date")
        ]
        if len(order_dates) > 3:
            # Check if orders are irregular
            date_variance = self._calculate_date_variance(order_dates)
            if date_variance > 10:  # High variance in order timing
                opportunities.append(
                    {
                        "type": "service",
                        "category": "scheduled_delivery",
                        "description": "Regular scheduled delivery program",
                        "estimated_value": 800,
                        "confidence": "medium",
                        "rationale": "Regular schedule improves planning and may qualify for discounts",
                    }
                )

        return opportunities

    def _calculate_date_variance(self, order_dates: List[str]) -> float:
        """Calculate variance in days between orders"""
        if len(order_dates) < 2:
            return 0

        # Convert to datetime and calculate differences
        try:
            dates = [datetime.fromisoformat(d) for d in order_dates if d]
            dates.sort()

            differences = []
            for i in range(1, len(dates)):
                diff = (dates[i] - dates[i - 1]).days
                differences.append(diff)

            if differences:
                mean = sum(differences) / len(differences)
                variance = sum((d - mean) ** 2 for d in differences) / len(differences)
                return variance
        except:
            pass

        return 0

    def _analyze_expansion_opportunities(
        self, customer: Dict[str, Any], analysis_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Analyze geographic or departmental expansion opportunities"""
        opportunities = []
        focus_areas = analysis_data.get("focus_areas", [])

        # Geographic expansion
        if "geography" in focus_areas:
            current_locations = customer.get("locations", 1)
            if current_locations == 1:
                opportunities.append(
                    {
                        "type": "expansion",
                        "category": "multi_location",
                        "description": "Expand to additional locations",
                        "estimated_value": 2000
                        * (
                            current_locations * 0.5
                        ),  # 50% of current value per new location
                        "confidence": "low",
                        "rationale": "Single location presents multi-location expansion opportunity",
                    }
                )

        # Departmental expansion
        if "department" in focus_areas:
            opportunities.append(
                {
                    "type": "expansion",
                    "category": "cross_department",
                    "description": "Expand usage to additional departments",
                    "estimated_value": 1500,
                    "confidence": "medium",
                    "rationale": "Current usage likely limited to specific departments",
                }
            )

        return opportunities

    def _perform_targeted_analysis(
        self,
        customer: Dict[str, Any],
        purchase_history: List[Dict[str, Any]],
        segment: Dict[str, Any],
        analysis_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Perform targeted opportunity analysis"""
        opportunities = []
        focus_areas = analysis_data.get("focus_areas", [])
        growth_goals = analysis_data.get("growth_goals", [])

        # Target based on focus areas
        if "product" in focus_areas:
            # Product-focused opportunities
            if purchase_history:
                top_product = max(purchase_history, key=lambda x: x.get("quantity", 0))
                opportunities.append(
                    {
                        "type": "upgrade",
                        "category": top_product.get("product_category", "general"),
                        "description": "Upgrade top product to premium version",
                        "estimated_value": top_product.get("total_amount", 0) * 0.2,
                        "confidence": "medium",
                        "rationale": "Premium version of most-used product",
                    }
                )

        if "service" in focus_areas:
            # Service-focused opportunities
            opportunities.append(
                {
                    "type": "service",
                    "category": "value_added_services",
                    "description": "Add value-added services",
                    "estimated_value": 1000,
                    "confidence": "medium",
                    "rationale": "Service expansion for comprehensive solution",
                }
            )

        if "volume" in focus_areas:
            # Volume-focused opportunities
            total_volume = sum(p.get("quantity", 0) for p in purchase_history)
            opportunities.append(
                {
                    "type": "volume",
                    "category": "bulk_pricing",
                    "description": "Volume-based pricing optimization",
                    "estimated_value": total_volume * 0.5,  # $0.50 per unit savings
                    "confidence": "high" if total_volume > 500 else "medium",
                    "rationale": f"Current volume of {total_volume} units qualifies for better pricing",
                }
            )

        return opportunities

    def _prioritize_opportunities(
        self,
        opportunities: List[Dict[str, Any]],
        customer: Dict[str, Any],
        segment: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Prioritize opportunities"""
        if not opportunities:
            return []

        prioritized = []
        for opportunity in opportunities:
            priority_score = 0

            # Value-based scoring
            estimated_value = opportunity.get("estimated_value", 0)
            if estimated_value > 5000:
                priority_score += 30
            elif estimated_value > 2000:
                priority_score += 20
            elif estimated_value > 500:
                priority_score += 10

            # Confidence-based scoring
            confidence = opportunity.get("confidence", "medium")
            if confidence == "high":
                priority_score += 25
            elif confidence == "medium":
                priority_score += 15
            else:
                priority_score += 5

            # Customer alignment scoring
            customer_type = customer.get("customer_type", "")
            opportunity_type = opportunity.get("type", "")

            # Corporate customers prioritize service opportunities
            if customer_type == "corporate" and opportunity_type == "service":
                priority_score += 20

            # Growth businesses prioritize volume opportunities
            if (
                segment.get("segment_name") == "growth_business"
                and opportunity_type == "volume"
            ):
                priority_score += 15

            # High-value customers prioritize premium opportunities
            if (
                segment.get("segment_name") == "high_value_corporate"
                and "premium" in opportunity.get("description", "").lower()
            ):
                priority_score += 10

            # Determine priority level
            if priority_score >= 60:
                priority_level = "high"
            elif priority_score >= 40:
                priority_level = "medium"
            else:
                priority_level = "low"

            prioritized.append(
                {
                    **opportunity,
                    "priority_score": priority_score,
                    "priority": priority_level,
                }
            )

        # Sort by priority score
        prioritized.sort(key=lambda x: x.get("priority_score", 0), reverse=True)

        return prioritized

    def _determine_recommended_approach(
        self, opportunities: List[Dict[str, Any]], segment: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Determine recommended approach for opportunities"""
        if not opportunities:
            return {
                "approach": "wait",
                "rationale": "No immediate opportunities identified",
            }

        high_priority_count = sum(
            1 for opp in opportunities if opp.get("priority") == "high"
        )
        segment_name = segment.get("segment_name", "")

        if high_priority_count >= 2:
            return {
                "approach": "aggressive",
                "rationale": "Multiple high-priority opportunities identified",
                "timing": "immediate",
                "method": "Direct outreach with comprehensive proposal",
            }
        elif high_priority_count >= 1:
            return {
                "approach": "proactive",
                "rationale": "At least one high-priority opportunity",
                "timing": "within 30 days",
                "method": "Targeted outreach focusing on top opportunity",
            }
        elif segment_name == "high_value_corporate":
            return {
                "approach": "relationship_building",
                "rationale": "High-value customer with medium-priority opportunities",
                "timing": "next business review",
                "method": "Incorporate into regular account review",
            }
        else:
            return {
                "approach": "opportunistic",
                "rationale": "Lower-priority opportunities best addressed opportunistically",
                "timing": "next natural contact",
                "method": "Mention during routine interactions",
            }

    def _create_timeline_recommendations(
        self, opportunities: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Create timeline recommendations for opportunities"""
        timeline = []

        # Immediate opportunities (high priority)
        high_priority = [opp for opp in opportunities if opp.get("priority") == "high"]
        if high_priority:
            timeline.append(
                {
                    "timeframe": "immediate",
                    "opportunities": high_priority[:2],
                    "actions": [
                        "Direct outreach",
                        "Create proposal",
                        "Schedule meeting",
                    ],
                }
            )

        # Short-term opportunities (medium priority)
        medium_priority = [
            opp for opp in opportunities if opp.get("priority") == "medium"
        ]
        if medium_priority:
            timeline.append(
                {
                    "timeframe": "30-60 days",
                    "opportunities": medium_priority[:3],
                    "actions": [
                        "Research specific needs",
                        "Develop value proposition",
                        "Plan outreach",
                    ],
                }
            )

        # Long-term opportunities (all remaining)
        remaining = [
            opp for opp in opportunities if opp not in high_priority + medium_priority
        ]
        if remaining:
            timeline.append(
                {
                    "timeframe": "3-6 months",
                    "opportunities": remaining[:5],
                    "actions": [
                        "Monitor customer changes",
                        "Gather more data",
                        "Prepare for future",
                    ],
                }
            )

        return timeline

    def _format_opportunity_response(
        self, opportunities: Dict[str, Any], analysis_data: Dict[str, Any]
    ) -> str:
        """Format opportunity analysis response"""
        if "error" in opportunities:
            return f"I apologize, but I encountered an error analyzing opportunities: {opportunities['error']}"

        opp_list = opportunities.get("opportunities", [])

        if not opp_list:
            return f"No specific opportunities identified for customer {opportunities.get('customer_name', 'Unknown')}. Consider gathering more data or exploring different focus areas."

        response = f"""OPPORTUNITY ANALYSIS: {opportunities.get('customer_name', 'Customer')}

Customer Segment: {opportunities.get('segment', 'General').replace('_', ' ').title()}
Analysis Type: {opportunities.get('analysis_type', 'Comprehensive').title()}
Total Estimated Value: ${opportunities.get('total_estimated_value', 0):,.2f}
Highest Priority: {opportunities.get('highest_priority', 'Medium').title()}

RECOMMENDED APPROACH: {opportunities.get('recommended_approach', {}).get('approach', 'Proactive').title()}
Rationale: {opportunities.get('recommended_approach', {}).get('rationale', '')}

TOP OPPORTUNITIES:
"""

        for i, opp in enumerate(opp_list[:5], 1):
            response += f"""
{i}. {opp.get('description', 'Opportunity')}
   Type: {opp.get('type', 'General').replace('_', ' ').title()}
   Estimated Value: ${opp.get('estimated_value', 0):,.2f}
   Priority: {opp.get('priority', 'Medium').title()} ({opp.get('priority_score', 0)}/100)
   Confidence: {opp.get('confidence', 'Medium').title()}
   Rationale: {opp.get('rationale', '')}
"""

        response += "\nTIMELINE RECOMMENDATIONS:\n"

        for timeline in opportunities.get("timeline_recommendations", []):
            response += f"\n{timeline.get('timeframe', 'Timeline').title()}:\n"
            for action in timeline.get("actions", []):
                response += f"• {action}\n"

        response += "\nWould you like to develop a specific proposal for any of these opportunities?"

        return response

    async def _handle_proactive_recommendation(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle proactive recommendation based on customer data"""
        customer_info = context.get("customer_info", {})

        if not customer_info:
            return await self._handle_general_upsell(message, context)

        # Analyze customer for opportunities
        opportunities = await self._analyze_customer_for_opportunities(
            {"customer_id": customer_info.get("customer_id"), "analysis_type": "quick"}
        )

        # Generate proactive recommendation
        recommendation = await self._generate_proactive_recommendation(
            opportunities, customer_info
        )

        # Format response
        response = self._format_proactive_response(recommendation, customer_info)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "recommendation_type": "proactive",
                "based_on_history": True,
                "customer_segment": customer_info.get("customer_type", "unknown"),
                "estimated_value": recommendation.get("estimated_value", 0),
            },
        )

    async def _generate_proactive_recommendation(
        self, opportunities: Dict[str, Any], customer_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate proactive recommendation"""
        opp_list = opportunities.get("opportunities", [])

        if not opp_list:
            # Default recommendation based on customer type
            customer_type = customer_info.get("customer_type", "individual")

            if customer_type == "corporate":
                default_opp = {
                    "type": "service",
                    "description": "Consider our managed inventory service for automated replenishment",
                    "estimated_value": 2000,
                    "rationale": "Corporate clients benefit from reduced administrative overhead",
                    "confidence": "medium",
                }
            elif customer_type == "government":
                default_opp = {
                    "type": "compliance",
                    "description": "Explore our certified eco-friendly paper options",
                    "estimated_value": 1500,
                    "rationale": "Government organizations often have sustainability requirements",
                    "confidence": "high",
                }
            else:
                default_opp = {
                    "type": "bundle",
                    "description": "Check out our office supply bundles for better value",
                    "estimated_value": 500,
                    "rationale": "Individual customers appreciate cost-saving bundles",
                    "confidence": "medium",
                }

            opp_list = [default_opp]

        # Select top opportunity
        top_opportunity = opp_list[0]

        # Create specific recommendation
        recommendation = {
            "customer_name": customer_info.get("name", "Valued Customer"),
            "opportunity": top_opportunity,
            "personalized_message": self._create_personalized_message(
                customer_info, top_opportunity
            ),
            "estimated_value": top_opportunity.get("estimated_value", 0),
            "next_step": "Would you like me to provide more details or prepare a proposal?",
            "timing_reason": self._determine_timing_reason(customer_info),
        }

        return recommendation

    def _create_personalized_message(
        self, customer_info: Dict[str, Any], opportunity: Dict[str, Any]
    ) -> str:
        """Create personalized message for recommendation"""
        customer_name = customer_info.get("name", "Valued Customer")
        customer_type = customer_info.get("customer_type", "customer")
        relationship_length = customer_info.get("relationship_months", 0)

        base_messages = {
            "corporate": f"As a valued corporate partner, I noticed an opportunity that could enhance your operations.",
            "government": f"In our partnership with your organization, I've identified an option that aligns with typical requirements.",
            "individual": f"Based on your history with us, I wanted to share an opportunity that might interest you.",
        }

        base_message = base_messages.get(
            customer_type, "I wanted to share an opportunity with you."
        )

        if relationship_length > 12:
            base_message += f" Having worked together for over a year, I believe this could be particularly valuable."

        return base_message

    def _determine_timing_reason(self, customer_info: Dict[str, Any]) -> str:
        """Determine timing reason for proactive recommendation"""
        relationship_length = customer_info.get("relationship_months", 0)
        last_order_days = customer_info.get("days_since_last_order", 0)

        if relationship_length < 3:
            return "As a new customer, I wanted to ensure you're aware of all our offerings."
        elif last_order_days < 30:
            return "Following your recent order, this seemed like a natural next step."
        elif relationship_length > 12:
            return "Given our long-standing relationship, I'm periodically reviewing opportunities for you."
        else:
            return "I periodically review customer accounts for optimization opportunities."

    def _format_proactive_response(
        self, recommendation: Dict[str, Any], customer_info: Dict[str, Any]
    ) -> str:
        """Format proactive recommendation response"""
        opportunity = recommendation.get("opportunity", {})

        response = f"""PROACTIVE RECOMMENDATION for {recommendation.get('customer_name', 'Valued Customer')}

{recommendation.get('personalized_message', 'I have a recommendation for you:')}

OPPORTUNITY: {opportunity.get('description', 'Recommended offering')}

Type: {opportunity.get('type', 'Recommendation').replace('_', ' ').title()}
Estimated Value: ${opportunity.get('estimated_value', 0):,.2f}
Confidence: {opportunity.get('confidence', 'Medium').title()}
Rationale: {opportunity.get('rationale', '')}

Timing: {recommendation.get('timing_reason', 'Periodic account review')}

{recommendation.get('next_step', 'Would you like more details?')}"""

        return response

    async def _handle_general_upsell(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle general upsell inquiry"""
        response = """I'm the Upsell & Cross-Sell Specialist for Beaver's Choice Paper Company. I can help you:

1. **Personalized Recommendations** - Products that complement your current purchases
2. **Upgrade Options** - Higher-quality or enhanced versions of products you use
3. **Custom Bundles** - Package deals for better value
4. **Add-On Suggestions** - Supplementary products that add value
5. **Opportunity Analysis** - Identify growth opportunities for your organization

To provide the most relevant recommendations, could you share:
• What products are you currently using?
• What are your main goals (cost savings, quality improvement, efficiency)?
• Do you have any budget considerations?

Alternatively, if you have a customer account, I can analyze your history for personalized opportunities."""

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "upsell_services": [
                    "recommendations",
                    "upgrades",
                    "bundles",
                    "add_ons",
                    "opportunity_analysis",
                ],
                "information_needed": ["current_products", "goals", "budget"],
            },
        )

    async def _calculate_upsell_roi(
        self, opportunity_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Calculate ROI for upsell opportunity"""
        try:
            investment = opportunity_data.get("investment", 0)
            estimated_value = opportunity_data.get("estimated_value", 0)
            implementation_cost = opportunity_data.get("implementation_cost", 0)
            timeframe_months = opportunity_data.get("timeframe_months", 12)

            if investment <= 0:
                return {"error": "Investment amount required"}

            # Calculate ROI
            total_cost = investment + implementation_cost
            net_benefit = estimated_value - total_cost

            if total_cost > 0:
                roi_percentage = (net_benefit / total_cost) * 100
                payback_months = (
                    total_cost / (estimated_value / timeframe_months)
                    if estimated_value > 0
                    else 0
                )
            else:
                roi_percentage = 0
                payback_months = 0

            # Determine ROI category
            if roi_percentage >= 100:
                roi_category = "excellent"
            elif roi_percentage >= 50:
                roi_category = "good"
            elif roi_percentage >= 20:
                roi_category = "acceptable"
            elif roi_percentage > 0:
                roi_category = "marginal"
            else:
                roi_category = "negative"

            return {
                "investment": investment,
                "estimated_value": estimated_value,
                "implementation_cost": implementation_cost,
                "total_cost": total_cost,
                "net_benefit": net_benefit,
                "roi_percentage": round(roi_percentage, 1),
                "roi_category": roi_category,
                "payback_months": round(payback_months, 1),
                "breakeven_date": (
                    (datetime.now() + timedelta(days=payback_months * 30)).strftime(
                        "%Y-%m-%d"
                    )
                    if payback_months > 0
                    else "N/A"
                ),
                "recommendation": (
                    "Proceed"
                    if roi_category in ["excellent", "good"]
                    else "Consider" if roi_category == "acceptable" else "Reconsider"
                ),
            }

        except Exception as e:
            logger.error(f"Upsell ROI calculation failed: {e}")
            return {"error": str(e)}

    async def _identify_best_timing(
        self, customer_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Identify best timing for upsell approach"""
        try:
            customer_id = customer_data.get("customer_id")
            opportunity_type = customer_data.get("opportunity_type", "general")

            if not customer_id:
                return {"error": "Customer ID required for timing analysis"}

            # Get customer data
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {"error": "Customer not found"}

            # Get recent activity
            recent_orders = await self.sales_repo.get_recent_orders(
                customer_id, days=90
            )
            recent_interactions = await self.customer_repo.get_recent_interactions(
                customer_id, days=30
            )

            # Analyze timing factors
            timing_factors = self._analyze_timing_factors(
                customer, recent_orders, recent_interactions, opportunity_type
            )

            # Determine optimal timing
            optimal_timing = self._determine_optimal_timing(
                timing_factors, opportunity_type
            )

            return {
                "customer_id": customer_id,
                "customer_name": customer.get("name", "Unknown"),
                "opportunity_type": opportunity_type,
                "timing_factors": timing_factors,
                "optimal_timing": optimal_timing,
                "recommended_approach": self._determine_timing_approach(
                    optimal_timing, opportunity_type
                ),
                "risks": self._identify_timing_risks(timing_factors),
                "contingencies": self._create_timing_contingencies(
                    optimal_timing, timing_factors
                ),
            }

        except Exception as e:
            logger.error(f"Timing analysis failed: {e}")
            return {"error": str(e)}

    def _analyze_timing_factors(
        self,
        customer: Dict[str, Any],
        recent_orders: List[Dict[str, Any]],
        recent_interactions: List[Dict[str, Any]],
        opportunity_type: str,
    ) -> Dict[str, Any]:
        """Analyze timing factors for upsell"""
        factors = {
            "recent_activity": len(recent_orders) > 0,
            "days_since_last_order": self._calculate_days_since_last_order(
                recent_orders
            ),
            "order_frequency": self._calculate_order_frequency(recent_orders),
            "recent_interaction_count": len(recent_interactions),
            "customer_mood": self._assess_customer_mood(recent_interactions),
            "business_cycle": self._determine_business_cycle(),
            "seasonal_factors": self._assess_seasonal_factors(customer),
            "budget_cycle": self._estimate_budget_cycle(customer),
        }

        # Score each factor
        scores = {}
        total_score = 0

        # Recent activity score
        scores["recent_activity"] = 20 if factors["recent_activity"] else 0

        # Days since last order score (sooner is better for some opportunities)
        days_since = factors["days_since_last_order"]
        if opportunity_type == "add_on":
            # Add-ons are best soon after purchase
            if days_since <= 7:
                scores["days_since_last_order"] = 25
            elif days_since <= 30:
                scores["days_since_last_order"] = 15
            else:
                scores["days_since_last_order"] = 5
        else:
            # Other opportunities need some time between
            if 30 <= days_since <= 90:
                scores["days_since_last_order"] = 20
            elif days_since < 30:
                scores["days_since_last_order"] = 10
            else:
                scores["days_since_last_order"] = 5

        # Order frequency score
        frequency = factors["order_frequency"]
        if frequency == "weekly":
            scores["order_frequency"] = 15
        elif frequency == "monthly":
            scores["order_frequency"] = 20  # Monthly is optimal for upsells
        elif frequency == "quarterly":
            scores["order_frequency"] = 10
        else:
            scores["order_frequency"] = 5

        # Recent interactions score
        interaction_count = factors["recent_interaction_count"]
        scores["recent_interaction_count"] = min(interaction_count * 5, 15)

        # Customer mood score
        mood = factors["customer_mood"]
        scores["customer_mood"] = (
            15 if mood == "positive" else 10 if mood == "neutral" else 0
        )

        # Business cycle score
        cycle = factors["business_cycle"]
        scores["business_cycle"] = (
            10 if cycle in ["growth", "stable"] else 5 if cycle == "transition" else 0
        )

        total_score = sum(scores.values())

        return {
            "factors": factors,
            "scores": scores,
            "total_score": total_score,
            "max_possible_score": 100,
            "timing_quality": (
                "excellent"
                if total_score >= 70
                else (
                    "good"
                    if total_score >= 50
                    else "fair" if total_score >= 30 else "poor"
                )
            ),
        }

    def _calculate_days_since_last_order(
        self, recent_orders: List[Dict[str, Any]]
    ) -> int:
        """Calculate days since last order"""
        if not recent_orders:
            return 365  # Default to 1 year if no orders

        try:
            latest_order = max(recent_orders, key=lambda x: x.get("order_date", ""))
            order_date = datetime.fromisoformat(
                latest_order.get("order_date", datetime.now().isoformat())
            )
            days_since = (datetime.now() - order_date).days
            return days_since
        except:
            return 365

    def _calculate_order_frequency(self, recent_orders: List[Dict[str, Any]]) -> str:
        """Calculate order frequency"""
        if len(recent_orders) < 2:
            return "irregular"

        try:
            dates = [
                datetime.fromisoformat(o.get("order_date", datetime.now().isoformat()))
                for o in recent_orders
            ]
            dates.sort()

            differences = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
            avg_difference = sum(differences) / len(differences)

            if avg_difference <= 14:
                return "weekly"
            elif avg_difference <= 45:
                return "monthly"
            elif avg_difference <= 100:
                return "quarterly"
            else:
                return "irregular"
        except:
            return "irregular"

    def _assess_customer_mood(self, recent_interactions: List[Dict[str, Any]]) -> str:
        """Assess customer mood from recent interactions"""
        if not recent_interactions:
            return "neutral"

        # Simplified assessment
        positive_indicators = ["satisfied", "happy", "thank", "appreciate", "excellent"]
        negative_indicators = [
            "complaint",
            "issue",
            "problem",
            "disappointed",
            "unsatisfied",
        ]

        positive_count = 0
        negative_count = 0

        for interaction in recent_interactions:
            notes = interaction.get("notes", "").lower()
            if any(indicator in notes for indicator in positive_indicators):
                positive_count += 1
            if any(indicator in notes for indicator in negative_indicators):
                negative_count += 1

        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"

    def _determine_business_cycle(self) -> str:
        """Determine current business cycle"""
        month = datetime.now().month

        # Simplified business cycle
        if month in [1, 2, 3]:
            return "planning"  # Q1 - planning phase
        elif month in [4, 5, 6]:
            return "growth"  # Q2 - execution/growth
        elif month in [7, 8, 9]:
            return "review"  # Q3 - mid-year review
        else:
            return "closing"  # Q4 - year-end closing

    def _assess_seasonal_factors(self, customer: Dict[str, Any]) -> List[str]:
        """Assess seasonal factors for customer"""
        factors = []
        month = datetime.now().month
        industry = customer.get("industry", "").lower()

        # Industry-specific seasonal factors
        if "education" in industry and month in [7, 8]:
            factors.append("back_to_school")
        elif "retail" in industry and month in [10, 11, 12]:
            factors.append("holiday_season")
        elif "accounting" in industry and month in [1, 2, 3, 4]:
            factors.append("tax_season")
        elif "construction" in industry and month in [4, 5, 6, 7, 8, 9]:
            factors.append("construction_season")

        # General seasonal factors
        if month in [12, 1]:
            factors.append("year_end_budget")
        elif month in [3, 4]:
            factors.append("new_fiscal_year")
        elif month in [6, 7]:
            factors.append("mid_year_review")

        return factors

    def _estimate_budget_cycle(self, customer: Dict[str, Any]) -> str:
        """Estimate customer's budget cycle"""
        customer_type = customer.get("customer_type", "")

        if customer_type == "corporate":
            return "quarterly"
        elif customer_type == "government":
            return "annual"
        elif customer_type == "nonprofit":
            return "annual"
        else:
            return "monthly"

    def _determine_optimal_timing(
        self, timing_factors: Dict[str, Any], opportunity_type: str
    ) -> Dict[str, Any]:
        """Determine optimal timing for upsell"""
        total_score = timing_factors.get("total_score", 0)
        timing_quality = timing_factors.get("timing_quality", "fair")
        factors = timing_factors.get("factors", {})

        # Base recommendation
        if timing_quality == "excellent":
            base_timing = "immediate"
            confidence = "high"
        elif timing_quality == "good":
            base_timing = "within_7_days"
            confidence = "medium"
        elif timing_quality == "fair":
            base_timing = "within_30_days"
            confidence = "medium"
        else:
            base_timing = "wait_for_better_time"
            confidence = "low"

        # Adjust for opportunity type
        adjustments = {
            "add_on": {"immediate": "within_3_days", "within_7_days": "within_3_days"},
            "upgrade": {"within_7_days": "within_14_days"},
            "bundle": {"immediate": "within_7_days"},
            "service": {
                "within_7_days": "within_14_days",
                "within_30_days": "within_60_days",
            },
        }

        adjusted_timing = adjustments.get(opportunity_type, {}).get(
            base_timing, base_timing
        )

        # Consider seasonal factors
        seasonal_factors = factors.get("seasonal_factors", [])
        if seasonal_factors:
            if "back_to_school" in seasonal_factors:
                adjusted_timing = (
                    "immediate"
                    if adjusted_timing != "wait_for_better_time"
                    else adjusted_timing
                )
                confidence = "high"
            elif "year_end_budget" in seasonal_factors and opportunity_type in [
                "upgrade",
                "service",
            ]:
                adjusted_timing = "immediate"
                confidence = "high"

        return {
            "recommended_timing": adjusted_timing,
            "confidence": confidence,
            "specific_date_recommendation": self._calculate_specific_date(
                adjusted_timing, factors
            ),
            "rationale": self._generate_timing_rationale(
                adjusted_timing, timing_factors, opportunity_type
            ),
            "alternative_timing": self._determine_alternative_timing(
                adjusted_timing, timing_factors
            ),
        }

    def _calculate_specific_date(self, timing: str, factors: Dict[str, Any]) -> str:
        """Calculate specific date recommendation"""
        base_date = datetime.now()

        if timing == "immediate":
            return base_date.strftime("%Y-%m-%d")
        elif timing == "within_3_days":
            return (base_date + timedelta(days=2)).strftime("%Y-%m-%d")
        elif timing == "within_7_days":
            return (base_date + timedelta(days=5)).strftime("%Y-%m-%d")
        elif timing == "within_14_days":
            return (base_date + timedelta(days=12)).strftime("%Y-%m-%d")
        elif timing == "within_30_days":
            return (base_date + timedelta(days=25)).strftime("%Y-%m-%d")
        elif timing == "within_60_days":
            return (base_date + timedelta(days=50)).strftime("%Y-%m-%d")
        else:
            return "TBD based on monitoring"

    def _generate_timing_rationale(
        self, timing: str, timing_factors: Dict[str, Any], opportunity_type: str
    ) -> str:
        """Generate rationale for timing recommendation"""
        factors = timing_factors.get("factors", {})
        scores = timing_factors.get("scores", {})

        rationales = []

        # Add key factors
        if scores.get("recent_activity", 0) > 10:
            rationales.append("recent customer activity")

        if scores.get("customer_mood", 0) > 10:
            rationales.append("positive customer sentiment")

        if scores.get("business_cycle", 0) > 5:
            rationales.append("favorable business cycle timing")

        # Add opportunity-specific rationale
        if opportunity_type == "add_on":
            rationales.append("optimal timing for complementary products")
        elif opportunity_type == "upgrade":
            rationales.append("appropriate interval since last purchase")

        # Add seasonal factors
        seasonal_factors = factors.get("seasonal_factors", [])
        if seasonal_factors:
            rationales.append(f"seasonal factors: {', '.join(seasonal_factors[:2])}")

        if rationales:
            return f"Recommended timing based on: {', '.join(rationales)}"
        else:
            return "Standard timing recommendation based on general best practices"

    def _determine_alternative_timing(
        self, primary_timing: str, timing_factors: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Determine alternative timing options"""
        factors = timing_factors.get("factors", {})
        seasonal_factors = factors.get("seasonal_factors", [])

        alternatives = []

        # Next best alternative
        if primary_timing != "immediate":
            alternatives.append(
                {
                    "timing": "immediate",
                    "rationale": "Could capitalize on current momentum",
                    "risk": "higher risk of poor reception",
                }
            )

        # Seasonal alternative
        if seasonal_factors and "back_to_school" not in seasonal_factors:
            if "holiday_season" in seasonal_factors:
                alternatives.append(
                    {
                        "timing": "within_30_days",
                        "rationale": "Align with holiday preparation period",
                        "risk": "medium - competing with other priorities",
                    }
                )
            elif "new_fiscal_year" in seasonal_factors:
                alternatives.append(
                    {
                        "timing": "within_60_days",
                        "rationale": "Coordinate with new budget cycle",
                        "risk": "low - aligns with planning phase",
                    }
                )

        # Quarterly review alternative
        alternatives.append(
            {
                "timing": "next_quarter",
                "rationale": "Incorporate into regular business review",
                "risk": "low - expected timing for strategic discussions",
            }
        )

        return {
            "alternatives": alternatives[:2],  # Top 2 alternatives
            "consideration": "Use if primary timing is not feasible",
        }

    def _determine_timing_approach(
        self, optimal_timing: Dict[str, Any], opportunity_type: str
    ) -> Dict[str, Any]:
        """Determine approach for timing"""
        timing = optimal_timing.get("recommended_timing", "within_30_days")
        confidence = optimal_timing.get("confidence", "medium")

        approaches = {
            "immediate": {
                "method": "Direct phone call or in-person meeting",
                "preparation": "Have proposal ready, know key value points",
                "follow_up": "Immediate follow-up if no response within 24 hours",
            },
            "within_3_days": {
                "method": "Personalized email with calendar invitation",
                "preparation": "Customized proposal draft",
                "follow_up": "Follow up in 3 days if no response",
            },
            "within_7_days": {
                "method": "Personalized email with value proposition",
                "preparation": "Research specific needs, prepare talking points",
                "follow_up": "Follow up in 7 days",
            },
            "within_14_days": {
                "method": "Scheduled call or meeting",
                "preparation": "Comprehensive proposal, ROI analysis",
                "follow_up": "Confirm meeting 2 days prior",
            },
            "within_30_days": {
                "method": "Part of regular account review",
                "preparation": "Include in quarterly business review materials",
                "follow_up": "Schedule as agenda item for next review",
            },
        }

        approach = approaches.get(timing, approaches["within_30_days"])

        return {
            **approach,
            "confidence_level": confidence,
            "key_message": self._create_timing_key_message(timing, opportunity_type),
            "risk_mitigation": self._create_timing_risk_mitigation(timing, confidence),
        }

    def _create_timing_key_message(self, timing: str, opportunity_type: str) -> str:
        """Create key message for timing approach"""
        messages = {
            "immediate": "Time-sensitive opportunity that addresses current needs",
            "within_3_days": "Follow-up to recent activity with complementary offering",
            "within_7_days": "Strategic enhancement to current setup",
            "within_14_days": "Value-adding opportunity identified during review",
            "within_30_days": "Strategic initiative for upcoming planning cycle",
        }

        base_message = messages.get(
            timing, "Value-adding opportunity for consideration"
        )

        type_specific = {
            "add_on": "that complements your recent purchase",
            "upgrade": "to enhance your current capabilities",
            "bundle": "for improved value and convenience",
            "service": "to optimize your operations",
        }

        addition = type_specific.get(opportunity_type, "for your consideration")

        return f"{base_message} {addition}."

    def _create_timing_risk_mitigation(self, timing: str, confidence: str) -> List[str]:
        """Create risk mitigation for timing approach"""
        mitigations = []

        if confidence == "low":
            mitigations.append("Start with low-pressure inquiry before full proposal")
            mitigations.append("Have fallback position ready")
            mitigations.append("Monitor for signs of receptiveness")

        if timing == "immediate":
            mitigations.append(
                "Be prepared to defer if customer seems busy or stressed"
            )
            mitigations.append("Have concise value proposition ready")
            mitigations.append("Respect time constraints")

        if timing in ["within_3_days", "within_7_days"]:
            mitigations.append("Reference recent positive interaction or purchase")
            mitigations.append("Make easy to respond or defer")
            mitigations.append("Provide clear next steps")

        if not mitigations:
            mitigations.append("Standard professional approach with clear value focus")

        return mitigations

    def _identify_timing_risks(
        self, timing_factors: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Identify timing risks"""
        risks = []
        factors = timing_factors.get("factors", {})

        # Customer mood risk
        mood = factors.get("customer_mood", "neutral")
        if mood == "negative":
            risks.append(
                {
                    "risk": "Poor customer receptiveness due to negative sentiment",
                    "severity": "high",
                    "mitigation": "Delay approach until sentiment improves or address concerns first",
                }
            )

        # Recent activity risk
        if not factors.get("recent_activity"):
            risks.append(
                {
                    "risk": "Customer may be inactive or disengaged",
                    "severity": "medium",
                    "mitigation": "Start with re-engagement before upsell attempt",
                }
            )

        # Business cycle risk
        cycle = factors.get("business_cycle", "")
        if cycle in ["closing", "review"]:
            risks.append(
                {
                    "risk": "Customer focused on year-end or review activities",
                    "severity": "medium",
                    "mitigation": "Frame as supporting year-end goals or defer to new cycle",
                }
            )

        # Seasonal factor risk
        seasonal_factors = factors.get("seasonal_factors", [])
        if "holiday_season" in seasonal_factors:
            risks.append(
                {
                    "risk": "Competing with holiday priorities and budget constraints",
                    "severity": "medium",
                    "mitigation": "Position as holiday preparation or defer to January",
                }
            )

        return risks

    def _create_timing_contingencies(
        self, optimal_timing: Dict[str, Any], timing_factors: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Create timing contingencies"""
        contingencies = []
        factors = timing_factors.get("factors", {})

        # Customer unresponsive contingency
        contingencies.append(
            {
                "scenario": "Customer doesn't respond to initial approach",
                "action": "Wait 7-10 days, then send gentle follow-up with additional value information",
                "next_step": "If still no response, schedule for next regular contact cycle",
            }
        )

        # Customer busy contingency
        contingencies.append(
            {
                "scenario": "Customer indicates they're too busy",
                "action": "Acknowledge and offer to schedule for later date",
                "next_step": "Propose specific future date 2-4 weeks out",
            }
        )

        # Budget constraint contingency
        if factors.get("budget_cycle") == "annual":
            contingencies.append(
                {
                    "scenario": "Customer indicates budget constraints",
                    "action": "Discuss timing for next budget cycle",
                    "next_step": "Schedule follow-up 1 month before new budget cycle begins",
                }
            )

        # Competitive situation contingency
        contingencies.append(
            {
                "scenario": "Customer mentions competitor offers",
                "action": "Focus on unique value and relationship advantages",
                "next_step": "Provide competitive comparison if appropriate",
            }
        )

        return contingencies

    async def _develop_upsell_proposal(
        self, opportunity_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Develop comprehensive upsell proposal"""
        try:
            customer_id = opportunity_data.get("customer_id")
            opportunity_type = opportunity_data.get("opportunity_type", "general")
            products = opportunity_data.get("products", [])
            services = opportunity_data.get("services", [])

            if not customer_id:
                return {"error": "Customer ID required for proposal development"}

            # Get customer data
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {"error": "Customer not found"}

            # Generate proposal ID
            proposal_id = f"UPS{datetime.now().strftime('%Y%m%d%H%M%S')}"

            # Calculate pricing
            pricing = await self._calculate_upsell_pricing(products, services, customer)

            # Develop value proposition
            value_proposition = self._develop_value_proposition(
                opportunity_type, products, services, customer
            )

            # Create implementation plan
            implementation_plan = self._create_implementation_plan(
                opportunity_type, products, services
            )

            # Calculate ROI
            roi_analysis = await self._calculate_upsell_roi(
                {
                    "investment": pricing.get("total_price", 0),
                    "estimated_value": value_proposition.get(
                        "estimated_annual_value", 0
                    ),
                    "implementation_cost": implementation_plan.get(
                        "estimated_implementation_cost", 0
                    ),
                    "timeframe_months": 12,
                }
            )

            # Create proposal document
            proposal = {
                "proposal_id": proposal_id,
                "customer_id": customer_id,
                "customer_name": customer.get("name", "Unknown"),
                "opportunity_type": opportunity_type,
                "generated_date": datetime.now().isoformat(),
                "valid_until": (datetime.now() + timedelta(days=30)).isoformat(),
                "executive_summary": self._create_executive_summary(
                    opportunity_type, customer, value_proposition
                ),
                "current_situation": self._analyze_current_situation(customer),
                "proposed_solution": {
                    "products": products,
                    "services": services,
                    "key_features": self._extract_key_features(products, services),
                },
                "value_proposition": value_proposition,
                "pricing": pricing,
                "roi_analysis": roi_analysis,
                "implementation_plan": implementation_plan,
                "terms_and_conditions": self._get_upsell_terms(opportunity_type),
                "next_steps": self._determine_proposal_next_steps(
                    opportunity_type, customer
                ),
            }

            # Save proposal
            await self.sales_repo.save_proposal(proposal)

            return proposal

        except Exception as e:
            logger.error(f"Upsell proposal development failed: {e}")
            return {"error": str(e)}

    async def _calculate_upsell_pricing(
        self,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
        customer: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Calculate pricing for upsell proposal"""
        # Calculate product pricing
        product_total = sum(p.get("price", 0) for p in products)

        # Calculate service pricing
        service_total = sum(s.get("price", 0) for s in services)

        # Apply customer discounts
        customer_type = customer.get("customer_type", "individual")
        relationship_months = customer.get("relationship_months", 0)

        discount = 0
        if customer_type == "corporate":
            discount = 0.10  # 10% corporate discount
        elif relationship_months > 24:
            discount = 0.05  # 5% loyalty discount

        # Calculate totals
        subtotal = product_total + service_total
        discount_amount = subtotal * discount
        discounted_subtotal = subtotal - discount_amount

        # Add shipping and taxes
        shipping = self._calculate_shipping_cost(discounted_subtotal, "standard")
        tax_rate = 0.08  # 8% tax
        tax_amount = discounted_subtotal * tax_rate

        total = discounted_subtotal + shipping + tax_amount

        return {
            "product_total": round(product_total, 2),
            "service_total": round(service_total, 2),
            "subtotal": round(subtotal, 2),
            "discount_percentage": round(discount * 100, 1),
            "discount_amount": round(discount_amount, 2),
            "discounted_subtotal": round(discounted_subtotal, 2),
            "shipping": round(shipping, 2),
            "tax_rate": round(tax_rate * 100, 1),
            "tax_amount": round(tax_amount, 2),
            "total_price": round(total, 2),
            "payment_terms": self._determine_payment_terms(customer_type, total),
        }

    def _calculate_shipping_cost(self, subtotal: float, delivery_type: str) -> float:
        """Calculate shipping cost"""
        # Simplified shipping calculation
        if subtotal > 1000:
            return 0  # Free shipping for large orders
        elif subtotal > 500:
            return 25.00
        elif subtotal > 100:
            return 15.00
        else:
            return 10.00

    def _determine_payment_terms(self, customer_type: str, total: float) -> str:
        """Determine payment terms"""
        if customer_type == "corporate":
            return "Net 45 days"
        elif customer_type == "government":
            return "Net 60 days"
        elif total > 5000:
            return "50% deposit, 50% on completion"
        else:
            return "Net 30 days"

    def _develop_value_proposition(
        self,
        opportunity_type: str,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
        customer: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Develop value proposition"""
        customer_type = customer.get("customer_type", "individual")

        # Calculate benefits
        benefits = []
        estimated_savings = 0
        estimated_efficiency_gains = 0

        for product in products:
            product_benefits = product.get("benefits", [])
            benefits.extend(product_benefits[:2])

            # Estimate savings
            if "cost" in product.get("name", "").lower():
                estimated_savings += product.get("price", 0) * 0.2

        for service in services:
            service_benefits = service.get("benefits", [])
            benefits.extend(service_benefits[:2])

            # Estimate efficiency gains
            if "efficiency" in service.get("description", "").lower():
                estimated_efficiency_gains += 5  # 5 hours per week

        # Calculate total estimated value
        estimated_annual_value = estimated_savings * 12 + (
            estimated_efficiency_gains * 50 * 52
        )  # $50/hour * 52 weeks

        # Create value proposition statement
        value_statements = {
            "corporate": "Enhances operational efficiency while reducing total cost of ownership",
            "government": "Provides compliant, sustainable solutions with transparent costing",
            "individual": "Delivers superior quality and convenience at competitive pricing",
            "general": "Creates measurable value through improved outcomes and cost optimization",
        }

        value_statement = value_statements.get(
            customer_type, value_statements["general"]
        )

        return {
            "benefits": list(set(benefits))[:5],  # Unique benefits, top 5
            "estimated_annual_savings": round(estimated_savings * 12, 2),
            "estimated_efficiency_gains_hours": estimated_efficiency_gains,
            "estimated_efficiency_value": round(
                estimated_efficiency_gains * 50 * 52, 2
            ),
            "estimated_annual_value": round(estimated_annual_value, 2),
            "value_statement": value_statement,
            "key_differentiators": self._identify_differentiators(
                products, services, customer_type
            ),
            "success_metrics": self._define_success_metrics(
                opportunity_type, customer_type
            ),
        }

    def _identify_differentiators(
        self,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
        customer_type: str,
    ) -> List[str]:
        """Identify key differentiators"""
        differentiators = []

        # Product differentiators
        for product in products:
            if product.get("premium", False):
                differentiators.append("Premium quality materials and manufacturing")
            if product.get("sustainable", False):
                differentiators.append("Eco-friendly and sustainable sourcing")
            if product.get("customizable", False):
                differentiators.append("Customizable to specific requirements")

        # Service differentiators
        for service in services:
            if "24/7" in service.get("description", ""):
                differentiators.append("24/7 support and service availability")
            if "dedicated" in service.get("description", "").lower():
                differentiators.append("Dedicated account management")

        # Customer-type specific differentiators
        if customer_type == "corporate":
            differentiators.append("Enterprise-grade reliability and scalability")
        elif customer_type == "government":
            differentiators.append("Full compliance with government regulations")

        return list(set(differentiators))[:3]  # Top 3 unique differentiators

    def _define_success_metrics(
        self, opportunity_type: str, customer_type: str
    ) -> List[Dict[str, Any]]:
        """Define success metrics"""
        metrics = []

        base_metrics = [
            {"metric": "Cost reduction", "target": "15-25%", "timeframe": "12 months"},
            {
                "metric": "Process efficiency",
                "target": "20% improvement",
                "timeframe": "6 months",
            },
            {
                "metric": "Quality improvement",
                "target": "Reduced defects/rework",
                "timeframe": "3 months",
            },
        ]

        metrics.extend(base_metrics)

        # Add opportunity-specific metrics
        if opportunity_type == "service":
            metrics.append(
                {"metric": "Service uptime", "target": "99.9%", "timeframe": "ongoing"}
            )
        elif opportunity_type == "upgrade":
            metrics.append(
                {
                    "metric": "User adoption rate",
                    "target": "90% within 3 months",
                    "timeframe": "3 months",
                }
            )
        return metrics

    async def _track_upsell_performance(
        self, campaign_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Track and analyze upsell campaign performance"""
        try:
            campaign_id = campaign_data.get("campaign_id")
            timeframe = campaign_data.get("timeframe", "30_days")

            if not campaign_id:
                return {"error": "Campaign ID required for performance tracking"}

            # Get campaign details
            campaign = await self.sales_repo.get_campaign(campaign_id)
            if not campaign:
                return {"error": "Campaign not found"}

            # Get campaign metrics
            metrics = await self.sales_repo.get_campaign_metrics(campaign_id, timeframe)

            # Calculate performance indicators
            performance = self._calculate_campaign_performance(metrics, campaign)

            # Identify trends
            trends = self._analyze_performance_trends(metrics)

            # Generate recommendations
            recommendations = self._generate_performance_recommendations(
                performance, trends, campaign
            )

            return {
                "campaign_id": campaign_id,
                "campaign_name": campaign.get("name", "Unknown"),
                "timeframe": timeframe,
                "metrics": metrics,
                "performance": performance,
                "trends": trends,
                "recommendations": recommendations,
                "comparison_to_baseline": self._compare_to_baseline(
                    performance, campaign.get("category")
                ),
                "next_review_date": (datetime.now() + timedelta(days=7)).isoformat(),
            }

        except Exception as e:
            logger.error(f"Upsell performance tracking failed: {e}")
            return {"error": str(e)}

    def _calculate_campaign_performance(
        self, metrics: Dict[str, Any], campaign: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate campaign performance indicators"""
        contacted = metrics.get("contacted_count", 0)
        responded = metrics.get("responded_count", 0)
        converted = metrics.get("converted_count", 0)
        revenue = metrics.get("total_revenue", 0)
        cost = campaign.get("cost", 0)

        # Calculate rates
        response_rate = (responded / contacted * 100) if contacted > 0 else 0
        conversion_rate = (converted / contacted * 100) if contacted > 0 else 0
        close_rate = (converted / responded * 100) if responded > 0 else 0

        # Calculate financial metrics
        avg_deal_size = revenue / converted if converted > 0 else 0
        roi = ((revenue - cost) / cost * 100) if cost > 0 else 0
        cac = cost / converted if converted > 0 else 0

        return {
            "contacted_count": contacted,
            "responded_count": responded,
            "converted_count": converted,
            "response_rate": round(response_rate, 1),
            "conversion_rate": round(conversion_rate, 1),
            "close_rate": round(close_rate, 1),
            "total_revenue": round(revenue, 2),
            "avg_deal_size": round(avg_deal_size, 2),
            "roi": round(roi, 1),
            "customer_acquisition_cost": round(cac, 2),
            "performance_grade": self._grade_performance(
                response_rate, conversion_rate, roi
            ),
        }

    def _grade_performance(
        self, response_rate: float, conversion_rate: float, roi: float
    ) -> str:
        """Grade campaign performance"""
        score = 0

        # Response rate scoring
        if response_rate >= 40:
            score += 35
        elif response_rate >= 30:
            score += 25
        elif response_rate >= 20:
            score += 15
        else:
            score += 5

        # Conversion rate scoring
        if conversion_rate >= 20:
            score += 35
        elif conversion_rate >= 15:
            score += 25
        elif conversion_rate >= 10:
            score += 15
        else:
            score += 5

        # ROI scoring
        if roi >= 200:
            score += 30
        elif roi >= 100:
            score += 20
        elif roi >= 50:
            score += 10
        else:
            score += 0

        # Grade based on score
        if score >= 85:
            return "A"
        elif score >= 70:
            return "B"
        elif score >= 55:
            return "C"
        elif score >= 40:
            return "D"
        else:
            return "F"

    def _analyze_performance_trends(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze performance trends"""
        historical_data = metrics.get("historical_data", [])

        if len(historical_data) < 2:
            return {"trend": "insufficient_data", "direction": "unknown"}

        # Calculate trends
        recent_conversion = historical_data[-1].get("conversion_rate", 0)
        previous_conversion = historical_data[-2].get("conversion_rate", 0)

        conversion_trend = (
            "improving"
            if recent_conversion > previous_conversion
            else "declining" if recent_conversion < previous_conversion else "stable"
        )

        recent_revenue = historical_data[-1].get("revenue", 0)
        previous_revenue = historical_data[-2].get("revenue", 0)

        revenue_trend = (
            "growing"
            if recent_revenue > previous_revenue
            else "declining" if recent_revenue < previous_revenue else "stable"
        )

        return {
            "conversion_trend": conversion_trend,
            "revenue_trend": revenue_trend,
            "momentum": (
                "positive"
                if conversion_trend == "improving" and revenue_trend == "growing"
                else (
                    "negative"
                    if conversion_trend == "declining" and revenue_trend == "declining"
                    else "mixed"
                )
            ),
            "trend_strength": abs(recent_conversion - previous_conversion),
        }

    def _generate_performance_recommendations(
        self,
        performance: Dict[str, Any],
        trends: Dict[str, Any],
        campaign: Dict[str, Any],
    ) -> List[str]:
        """Generate performance improvement recommendations"""
        recommendations = []

        grade = performance.get("performance_grade", "C")
        response_rate = performance.get("response_rate", 0)
        conversion_rate = performance.get("conversion_rate", 0)
        roi = performance.get("roi", 0)

        # Response rate recommendations
        if response_rate < 20:
            recommendations.append(
                "Improve targeting and personalization to increase response rate"
            )
            recommendations.append("Review messaging and value proposition for clarity")

        # Conversion rate recommendations
        if conversion_rate < 10:
            recommendations.append("Strengthen value proposition and ROI demonstration")
            recommendations.append("Provide more flexible pricing or trial options")

        # ROI recommendations
        if roi < 50:
            recommendations.append(
                "Reduce campaign costs or increase average deal size"
            )
            recommendations.append("Focus on higher-value opportunities")

        # Trend-based recommendations
        if trends.get("momentum") == "negative":
            recommendations.append(
                "Urgent: Investigate root causes of declining performance"
            )
            recommendations.append("Consider pausing campaign to refine approach")
        elif trends.get("momentum") == "positive":
            recommendations.append("Scale successful tactics and messaging")
            recommendations.append("Expand to similar customer segments")

        # Grade-based recommendations
        if grade in ["A", "B"]:
            recommendations.append("Document successful strategies for replication")
        elif grade in ["D", "F"]:
            recommendations.append("Major campaign revision needed")

        return recommendations[:5]  # Top 5 recommendations

    def _compare_to_baseline(
        self, performance: Dict[str, Any], category: str
    ) -> Dict[str, Any]:
        """Compare performance to baseline/industry standards"""
        # Industry baseline averages
        baselines = {
            "upsell": {"response_rate": 25, "conversion_rate": 12, "roi": 150},
            "cross_sell": {"response_rate": 30, "conversion_rate": 15, "roi": 180},
            "upgrade": {"response_rate": 20, "conversion_rate": 10, "roi": 120},
            "general": {"response_rate": 25, "conversion_rate": 12, "roi": 150},
        }

        baseline = baselines.get(category, baselines["general"])

        response_diff = performance.get("response_rate", 0) - baseline["response_rate"]
        conversion_diff = (
            performance.get("conversion_rate", 0) - baseline["conversion_rate"]
        )
        roi_diff = performance.get("roi", 0) - baseline["roi"]

        return {
            "baseline_response_rate": baseline["response_rate"],
            "baseline_conversion_rate": baseline["conversion_rate"],
            "baseline_roi": baseline["roi"],
            "response_rate_variance": round(response_diff, 1),
            "conversion_rate_variance": round(conversion_diff, 1),
            "roi_variance": round(roi_diff, 1),
            "overall_vs_baseline": (
                "above"
                if response_diff > 0 and conversion_diff > 0
                else "below" if response_diff < 0 and conversion_diff < 0 else "mixed"
            ),
        }

    async def _handle_upsell_objections(
        self, objection_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Handle common objections to upsell offers"""
        try:
            objection_type = objection_data.get("objection_type", "general")
            customer_context = objection_data.get("customer_context", {})
            opportunity_details = objection_data.get("opportunity_details", {})

            # Get appropriate response strategy
            response_strategy = self._get_objection_response_strategy(objection_type)

            # Generate specific responses
            responses = self._generate_objection_responses(
                objection_type, customer_context, opportunity_details, response_strategy
            )

            # Provide alternative approaches
            alternatives = self._suggest_objection_alternatives(
                objection_type, opportunity_details
            )

            # Determine next steps
            next_steps = self._determine_objection_next_steps(objection_type, responses)

            return {
                "objection_type": objection_type,
                "response_strategy": response_strategy,
                "primary_response": responses.get("primary"),
                "supporting_points": responses.get("supporting_points", []),
                "proof_points": responses.get("proof_points", []),
                "alternatives": alternatives,
                "next_steps": next_steps,
                "follow_up_timing": self._recommend_follow_up_timing(objection_type),
            }

        except Exception as e:
            logger.error(f"Objection handling failed: {e}")
            return {"error": str(e)}

    def _get_objection_response_strategy(self, objection_type: str) -> Dict[str, Any]:
        """Get response strategy for objection type"""
        strategies = {
            "price": {
                "approach": "value_focus",
                "key_tactic": "Demonstrate ROI and total cost of ownership",
                "tone": "understanding and consultative",
            },
            "timing": {
                "approach": "flexibility",
                "key_tactic": "Explore optimal timing and phased implementation",
                "tone": "accommodating and solution-oriented",
            },
            "need": {
                "approach": "education",
                "key_tactic": "Clarify benefits and address misconceptions",
                "tone": "informative and collaborative",
            },
            "satisfaction": {
                "approach": "enhancement",
                "key_tactic": "Position as complementary improvement, not replacement",
                "tone": "respectful and additive",
            },
            "authority": {
                "approach": "stakeholder_engagement",
                "key_tactic": "Provide materials for decision-maker presentation",
                "tone": "professional and supportive",
            },
            "competitor": {
                "approach": "differentiation",
                "key_tactic": "Highlight unique value and relationship advantages",
                "tone": "confident and fact-based",
            },
        }

        return strategies.get(
            objection_type,
            {
                "approach": "clarification",
                "key_tactic": "Understand specific concerns and address directly",
                "tone": "open and responsive",
            },
        )

    def _generate_objection_responses(
        self,
        objection_type: str,
        customer_context: Dict[str, Any],
        opportunity_details: Dict[str, Any],
        strategy: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate specific responses to objections"""
        responses = {
            "price": {
                "primary": "I understand cost is a consideration. Let's look at the total value and ROI rather than just the upfront price.",
                "supporting_points": [
                    f"Based on your current usage, the estimated annual savings are ${opportunity_details.get('estimated_savings', 1000):,.2f}",
                    f"The payback period is approximately {opportunity_details.get('payback_months', 6)} months",
                    "We can discuss flexible payment terms to ease cash flow impact",
                ],
                "proof_points": [
                    "Similar customers have seen 20-30% reduction in total costs",
                    "Includes premium support that prevents costly downtime",
                ],
            },
            "timing": {
                "primary": "I appreciate timing is important. Let's find the right window that works for your business.",
                "supporting_points": [
                    "We can phase the implementation to minimize disruption",
                    "Starting with a pilot program is an option",
                    f"Your optimal timing appears to be {opportunity_details.get('optimal_timing', 'within 30-60 days')}",
                ],
                "proof_points": [
                    "Flexible implementation schedule available",
                    "Can align with your budget or planning cycles",
                ],
            },
            "need": {
                "primary": "That's a fair point. Let me clarify how this specifically addresses challenges you may not have fully considered.",
                "supporting_points": [
                    f"This addresses {opportunity_details.get('pain_point', 'efficiency gaps')} in your current setup",
                    "Many customers didn't realize the impact until they tried it",
                    "Low-risk trial period available to validate the value",
                ],
                "proof_points": [
                    "92% of adopters report unexpected additional benefits",
                    "Common use cases you may not have considered",
                ],
            },
            "satisfaction": {
                "primary": "I'm glad you're satisfied with your current setup. This isn't about replacing what works—it's about enhancing it.",
                "supporting_points": [
                    "Complements your existing products/services",
                    "Designed to work seamlessly with what you already have",
                    "Think of it as an upgrade path, not a change",
                ],
                "proof_points": [
                    "Satisfied customers often find additional value in complementary offerings",
                    "Maintains continuity while adding capability",
                ],
            },
            "authority": {
                "primary": "I completely understand. Let me provide materials that will help you present this to your decision-maker.",
                "supporting_points": [
                    "Executive summary with key financial metrics",
                    "ROI calculator customized to your situation",
                    "Happy to join a call with stakeholders if helpful",
                ],
                "proof_points": [
                    "Case studies from similar organizations",
                    "Reference contacts available if needed",
                ],
            },
            "competitor": {
                "primary": "It's good you're doing due diligence. Let me highlight what makes our offering uniquely valuable.",
                "supporting_points": [
                    "Our relationship history and understanding of your needs",
                    "Proven track record with your account",
                    f"Specific advantages: {', '.join(opportunity_details.get('differentiators', ['quality', 'service']))}",
                ],
                "proof_points": [
                    "Total cost of ownership comparison available",
                    "Integration with existing relationship and systems",
                ],
            },
        }

        return responses.get(
            objection_type,
            {
                "primary": "I appreciate you sharing your concerns. Let's discuss them in detail.",
                "supporting_points": ["Open to addressing any specific questions"],
                "proof_points": ["Customer success is our priority"],
            },
        )

    def _suggest_objection_alternatives(
        self, objection_type: str, opportunity_details: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Suggest alternative approaches based on objection"""
        alternatives = {
            "price": [
                {
                    "alternative": "Phased implementation",
                    "description": "Start with core features, expand over time",
                    "benefit": "Lower initial investment, prove value incrementally",
                },
                {
                    "alternative": "Bundle discount",
                    "description": "Combine with other products for better pricing",
                    "benefit": "Improved value per dollar spent",
                },
                {
                    "alternative": "Extended payment terms",
                    "description": "Spread payments over longer period",
                    "benefit": "Better cash flow management",
                },
            ],
            "timing": [
                {
                    "alternative": "Pilot program",
                    "description": "Small-scale trial before full commitment",
                    "benefit": "Validate value with minimal disruption",
                },
                {
                    "alternative": "Scheduled rollout",
                    "description": "Plan implementation for optimal business window",
                    "benefit": "Aligns with business cycles and availability",
                },
                {
                    "alternative": "Reservation option",
                    "description": "Lock in pricing for future purchase",
                    "benefit": "Plan ahead without immediate commitment",
                },
            ],
            "need": [
                {
                    "alternative": "Free assessment",
                    "description": "Detailed analysis of potential impact",
                    "benefit": "Concrete data on applicability to your situation",
                },
                {
                    "alternative": "Trial period",
                    "description": "Risk-free evaluation period",
                    "benefit": "Experience benefits firsthand before commitment",
                },
                {
                    "alternative": "Peer references",
                    "description": "Connect with similar customers using solution",
                    "benefit": "Real-world validation from trusted sources",
                },
            ],
        }

        return alternatives.get(
            objection_type,
            [
                {
                    "alternative": "Custom solution",
                    "description": "Tailored approach to your specific situation",
                    "benefit": "Addresses your unique requirements and constraints",
                }
            ],
        )

    def _determine_objection_next_steps(
        self, objection_type: str, responses: Dict[str, Any]
    ) -> List[str]:
        """Determine next steps after handling objection"""
        next_steps = {
            "price": [
                "Provide detailed ROI analysis and cost-benefit breakdown",
                "Schedule call to review payment options and terms",
                "Send case studies showing similar cost concerns resolved",
            ],
            "timing": [
                "Collaboratively identify optimal implementation window",
                "Create phased rollout plan with key milestones",
                "Set calendar reminder for proposed future date",
            ],
            "need": [
                "Offer complimentary needs assessment or consultation",
                "Provide trial access to demonstrate specific value",
                "Share targeted use cases and success stories",
            ],
            "satisfaction": [
                "Position as enhancement to current satisfaction, not change",
                "Offer side-by-side comparison demonstration",
                "Schedule low-pressure exploratory conversation",
            ],
            "authority": [
                "Prepare executive presentation materials",
                "Schedule meeting with all stakeholders",
                "Provide references and validation materials",
            ],
            "competitor": [
                "Provide detailed competitive comparison",
                "Highlight relationship value and integration benefits",
                "Offer to match or beat competitor terms where appropriate",
            ],
        }

        return next_steps.get(
            objection_type,
            [
                "Clarify specific concerns in detail",
                "Address questions openly and thoroughly",
                "Agree on next communication point",
            ],
        )

    def _recommend_follow_up_timing(self, objection_type: str) -> Dict[str, Any]:
        """Recommend follow-up timing after objection"""
        timing = {
            "price": {
                "initial_follow_up": "2-3 days",
                "rationale": "Give time to review materials, but maintain momentum",
                "approach": "Check if ROI analysis was helpful",
            },
            "timing": {
                "initial_follow_up": "1 week",
                "rationale": "Respect their timeline while staying engaged",
                "approach": "Confirm proposed future date still works",
            },
            "need": {
                "initial_follow_up": "3-5 days",
                "rationale": "Allow time for consideration and questions",
                "approach": "Offer to address any new questions",
            },
            "satisfaction": {
                "initial_follow_up": "1-2 weeks",
                "rationale": "Low-pressure approach, respect current satisfaction",
                "approach": "Soft check-in, no hard sell",
            },
            "authority": {
                "initial_follow_up": "3-5 days",
                "rationale": "Support presentation to decision-maker",
                "approach": "Check if materials were helpful",
            },
            "competitor": {
                "initial_follow_up": "2-3 days",
                "rationale": "Stay competitive, address concerns promptly",
                "approach": "Answer comparison questions",
            },
        }

        return timing.get(
            objection_type,
            {
                "initial_follow_up": "5-7 days",
                "rationale": "Standard professional follow-up window",
                "approach": "Check in on thoughts and questions",
            },
        )

    def _create_implementation_plan(
        self,
        opportunity_type: str,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Create implementation plan for upsell"""
        # Determine implementation complexity
        complexity = self._assess_implementation_complexity(products, services)

        # Create timeline
        timeline = self._create_implementation_timeline(complexity, products, services)

        # Identify requirements
        requirements = self._identify_implementation_requirements(products, services)

        # Determine resources needed
        resources = self._determine_implementation_resources(
            complexity, products, services
        )

        # Identify risks
        risks = self._identify_implementation_risks(complexity, opportunity_type)

        # Calculate costs
        estimated_cost = self._estimate_implementation_cost(complexity, resources)

        return {
            "complexity": complexity,
            "timeline": timeline,
            "total_duration": timeline[-1].get("end_date") if timeline else "TBD",
            "requirements": requirements,
            "resources": resources,
            "risks": risks,
            "estimated_implementation_cost": estimated_cost,
            "success_criteria": self._define_implementation_success_criteria(
                opportunity_type
            ),
            "support_plan": self._create_support_plan(complexity),
        }

    def _assess_implementation_complexity(
        self, products: List[Dict[str, Any]], services: List[Dict[str, Any]]
    ) -> str:
        """Assess implementation complexity"""
        score = 0

        # Product complexity
        for product in products:
            if product.get("requires_integration", False):
                score += 2
            if product.get("requires_training", False):
                score += 1
            if product.get("customizable", False):
                score += 1

        # Service complexity
        for service in services:
            if "implementation" in service.get("name", "").lower():
                score += 3
            if "migration" in service.get("name", "").lower():
                score += 2

        # Determine complexity level
        if score >= 8:
            return "high"
        elif score >= 4:
            return "medium"
        else:
            return "low"

    def _create_implementation_timeline(
        self,
        complexity: str,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Create implementation timeline"""
        base_date = datetime.now()
        phases = []

        # Phase 1: Planning and preparation
        phases.append(
            {
                "phase": "Planning & Preparation",
                "duration_days": (
                    7 if complexity == "low" else 14 if complexity == "medium" else 21
                ),
                "start_date": base_date.strftime("%Y-%m-%d"),
                "end_date": (
                    base_date
                    + timedelta(
                        days=(
                            7
                            if complexity == "low"
                            else 14 if complexity == "medium" else 21
                        )
                    )
                ).strftime("%Y-%m-%d"),
                "key_activities": [
                    "Finalize requirements and specifications",
                    "Assign resources and responsibilities",
                    "Prepare implementation environment",
                ],
            }
        )

        # Phase 2: Deployment
        deployment_start = base_date + timedelta(days=phases[0]["duration_days"])
        deployment_duration = (
            3 if complexity == "low" else 7 if complexity == "medium" else 14
        )

        phases.append(
            {
                "phase": "Deployment",
                "duration_days": deployment_duration,
                "start_date": deployment_start.strftime("%Y-%m-%d"),
                "end_date": (
                    deployment_start + timedelta(days=deployment_duration)
                ).strftime("%Y-%m-%d"),
                "key_activities": [
                    "Install and configure products/services",
                    "Conduct initial testing and validation",
                    "Begin user training",
                ],
            }
        )

        # Phase 3: Training and adoption
        training_start = deployment_start + timedelta(days=deployment_duration)
        training_duration = (
            5 if complexity == "low" else 10 if complexity == "medium" else 20
        )

        phases.append(
            {
                "phase": "Training & Adoption",
                "duration_days": training_duration,
                "start_date": training_start.strftime("%Y-%m-%d"),
                "end_date": (
                    training_start + timedelta(days=training_duration)
                ).strftime("%Y-%m-%d"),
                "key_activities": [
                    "Complete user training sessions",
                    "Support initial adoption",
                    "Address questions and issues",
                ],
            }
        )

        # Phase 4: Optimization and handoff
        optimization_start = training_start + timedelta(days=training_duration)
        optimization_duration = (
            7 if complexity == "low" else 14 if complexity == "medium" else 21
        )

        phases.append(
            {
                "phase": "Optimization & Handoff",
                "duration_days": optimization_duration,
                "start_date": optimization_start.strftime("%Y-%m-%d"),
                "end_date": (
                    optimization_start + timedelta(days=optimization_duration)
                ).strftime("%Y-%m-%d"),
                "key_activities": [
                    "Fine-tune configuration based on usage",
                    "Complete knowledge transfer",
                    "Transition to ongoing support",
                ],
            }
        )

        return phases

    def _identify_implementation_requirements(
        self, products: List[Dict[str, Any]], services: List[Dict[str, Any]]
    ) -> Dict[str, List[str]]:
        """Identify implementation requirements"""
        requirements = {"technical": [], "organizational": [], "resource": []}

        # Technical requirements
        for product in products:
            if product.get("requires_integration"):
                requirements["technical"].append(
                    f"Integration setup for {product.get('name')}"
                )
            if product.get("system_requirements"):
                requirements["technical"].append("System compatibility verification")

        # Organizational requirements
        if len(products) + len(services) > 3:
            requirements["organizational"].append("Cross-functional coordination")
        requirements["organizational"].append("Change management process")
        requirements["organizational"].append("Stakeholder communication plan")

        # Resource requirements
        requirements["resource"].append("Dedicated project coordinator")
        if any(p.get("requires_training") for p in products):
            requirements["resource"].append("Training facilitator")
        if any(s.get("requires_specialist") for s in services):
            requirements["resource"].append("Technical specialist support")

        return requirements

    def _determine_implementation_resources(
        self,
        complexity: str,
        products: List[Dict[str, Any]],
        services: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Determine resources needed for implementation"""
        resources = {"internal": [], "vendor": [], "estimated_hours": 0}

        # Internal resources
        resources["internal"].append("Project sponsor/executive champion")
        resources["internal"].append("End users for training and feedback")

        if complexity in ["medium", "high"]:
            resources["internal"].append("IT liaison")
            resources["internal"].append("Department representatives")

        # Vendor resources
        resources["vendor"].append("Account manager")
        resources["vendor"].append("Implementation specialist")

        if complexity == "high":
            resources["vendor"].append("Technical architect")
            resources["vendor"].append("Training specialist")

        # Estimated hours
        base_hours = (
            20 if complexity == "low" else 50 if complexity == "medium" else 100
        )
        resources["estimated_hours"] = (
            base_hours + (len(products) * 5) + (len(services) * 10)
        )

        return resources

    def _identify_implementation_risks(
        self, complexity: str, opportunity_type: str
    ) -> List[Dict[str, Any]]:
        """Identify implementation risks"""
        risks = []

        # Common risks
        risks.append(
            {
                "risk": "User adoption challenges",
                "severity": "medium",
                "mitigation": "Comprehensive training and ongoing support",
                "probability": "medium",
            }
        )

        if complexity in ["medium", "high"]:
            risks.append(
                {
                    "risk": "Integration issues with existing systems",
                    "severity": "high",
                    "mitigation": "Thorough pre-implementation testing and technical review",
                    "probability": "low" if complexity == "medium" else "medium",
                }
            )

            risks.append(
                {
                    "risk": "Timeline delays",
                    "severity": "medium",
                    "mitigation": "Buffer time in schedule, clear milestone tracking",
                    "probability": "medium",
                }
            )

        if opportunity_type == "service":
            risks.append(
                {
                    "risk": "Service disruption during transition",
                    "severity": "high",
                    "mitigation": "Phased rollout with parallel systems during transition",
                    "probability": "low",
                }
            )

        risks.append(
            {
                "risk": "Scope creep",
                "severity": "medium",
                "mitigation": "Clear requirements documentation and change control process",
                "probability": "medium",
            }
        )

        return risks

    def _estimate_implementation_cost(
        self, complexity: str, resources: Dict[str, Any]
    ) -> float:
        """Estimate implementation cost"""
        base_cost = (
            500 if complexity == "low" else 1500 if complexity == "medium" else 3000
        )

        # Add resource costs
        vendor_resource_count = len(resources.get("vendor", []))
        resource_cost = vendor_resource_count * 200

        # Add hours-based cost
        estimated_hours = resources.get("estimated_hours", 0)
        hourly_rate = 100
        hours_cost = estimated_hours * hourly_rate

        total_cost = base_cost + resource_cost + hours_cost

        return round(total_cost, 2)

    def _define_implementation_success_criteria(
        self, opportunity_type: str
    ) -> List[Dict[str, str]]:
        """Define success criteria for implementation"""
        criteria = [
            {
                "criterion": "On-time completion",
                "target": "Within planned timeline",
                "measurement": "Actual completion date vs. planned",
            },
            {
                "criterion": "User adoption rate",
                "target": "80% of intended users actively using within 30 days",
                "measurement": "Usage analytics and user surveys",
            },
            {
                "criterion": "Technical performance",
                "target": "99% uptime, no critical issues",
                "measurement": "System monitoring and incident tracking",
            },
        ]

        # Add opportunity-specific criteria
        if opportunity_type == "upgrade":
            criteria.append(
                {
                    "criterion": "Performance improvement",
                    "target": "Measurable improvement in key metrics",
                    "measurement": "Before/after comparison of relevant KPIs",
                }
            )
        elif opportunity_type == "service":
            criteria.append(
                {
                    "criterion": "Service level achievement",
                    "target": "Meet or exceed agreed SLAs",
                    "measurement": "SLA tracking and reporting",
                }
            )

        return criteria

    def _create_support_plan(self, complexity: str) -> Dict[str, Any]:
        """Create support plan for implementation"""
        return {
            "support_channels": [
                "Dedicated implementation hotline",
                "Email support with 4-hour response time",
                "Online knowledge base and documentation",
            ],
            "support_duration": (
                "90 days post-implementation"
                if complexity == "high"
                else "60 days" if complexity == "medium" else "30 days"
            ),
            "escalation_path": [
                "Level 1: Account Manager",
                "Level 2: Implementation Specialist",
                "Level 3: Technical Director",
            ],
            "training_resources": [
                "User guides and quick reference cards",
                "Video tutorials and recorded webinars",
                "Live Q&A sessions (weekly for first month)",
            ],
            "review_schedule": (
                "Weekly check-ins for first month, then bi-weekly"
                if complexity == "high"
                else (
                    "Bi-weekly check-ins for first month"
                    if complexity == "medium"
                    else "Monthly check-ins"
                )
            ),
        }

    def _create_executive_summary(
        self,
        opportunity_type: str,
        customer: Dict[str, Any],
        value_proposition: Dict[str, Any],
    ) -> str:
        """Create executive summary for proposal"""
        customer_name = customer.get("name", "Valued Customer")
        customer_type = customer.get("customer_type", "organization")
        estimated_value = value_proposition.get("estimated_annual_value", 0)

        summary = f"""EXECUTIVE SUMMARY

Beaver's Choice Paper Company is pleased to present this {opportunity_type.replace('_', ' ')} opportunity for {customer_name}.

BUSINESS CASE:
{value_proposition.get('value_statement', 'Enhances operational capabilities and delivers measurable value')}

KEY BENEFITS:
"""

        for i, benefit in enumerate(value_proposition.get("benefits", [])[:3], 1):
            summary += f"{i}. {benefit}\n"

        summary += f"""
FINANCIAL IMPACT:
• Estimated Annual Value: ${estimated_value:,.2f}
• Annual Savings: ${value_proposition.get('estimated_annual_savings', 0):,.2f}
• Efficiency Value: ${value_proposition.get('estimated_efficiency_value', 0):,.2f}

RECOMMENDATION:
We recommend proceeding with this {opportunity_type.replace('_', ' ')} to capitalize on identified opportunities and strengthen our partnership. The combination of financial benefits, operational improvements, and strategic value make this a compelling investment for {customer_name}.

This proposal is valid for 30 days and can be customized to meet your specific requirements and timeline."""

        return summary

    def _analyze_current_situation(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze customer's current situation"""
        customer_type = customer.get("customer_type", "unknown")
        annual_spend = customer.get("annual_spend", 0)
        relationship_months = customer.get("relationship_months", 0)

        return {
            "customer_profile": {
                "name": customer.get("name", "Unknown"),
                "type": customer_type.title(),
                "industry": customer.get("industry", "Not specified"),
                "relationship_duration": f"{relationship_months} months",
            },
            "current_engagement": {
                "annual_spend": f"${annual_spend:,.2f}",
                "order_frequency": customer.get("order_frequency", "Unknown"),
                "average_order_value": f"${customer.get('avg_order_value', 0):,.2f}",
                "product_categories": customer.get("product_categories", []),
            },
            "identified_needs": self._identify_customer_needs(customer),
            "growth_indicators": self._assess_growth_indicators(customer),
            "relationship_strength": self._assess_relationship_strength(customer),
        }

    def _identify_customer_needs(self, customer: Dict[str, Any]) -> List[str]:
        """Identify customer needs based on profile"""
        needs = []
        customer_type = customer.get("customer_type", "")

        if customer_type == "corporate":
            needs.append("Streamlined procurement and inventory management")
            needs.append("Consistent quality and supply reliability")
            needs.append("Cost optimization and budget predictability")
        elif customer_type == "government":
            needs.append("Compliance with procurement regulations")
            needs.append("Sustainable and certified products")
            needs.append("Transparent pricing and reporting")
        else:
            needs.append("Quality products at competitive prices")
            needs.append("Reliable delivery and service")
            needs.append("Simple ordering and account management")

        return needs

    def _assess_growth_indicators(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        """Assess customer growth indicators"""
        growth_rate = customer.get("growth_rate", 0)
        employee_trend = customer.get("employee_trend", "stable")

        indicators = {
            "revenue_growth": f"{growth_rate}%" if growth_rate else "Unknown",
            "employee_trend": employee_trend.title(),
            "market_position": customer.get("market_position", "Unknown"),
            "expansion_plans": "Yes" if customer.get("expansion_plans") else "No",
        }

        # Overall assessment
        if growth_rate > 15 or employee_trend == "growing":
            indicators["assessment"] = "strong_growth"
        elif growth_rate > 5:
            indicators["assessment"] = "moderate_growth"
        elif growth_rate > 0:
            indicators["assessment"] = "stable"
        else:
            indicators["assessment"] = "declining"

        return indicators

    def _assess_relationship_strength(self, customer: Dict[str, Any]) -> str:
        """Assess relationship strength"""
        relationship_months = customer.get("relationship_months", 0)
        satisfaction_score = customer.get("satisfaction_score", 3)
        issue_count = customer.get("issue_count", 0)

        score = 0

        # Tenure score
        if relationship_months > 24:
            score += 3
        elif relationship_months > 12:
            score += 2
        elif relationship_months > 6:
            score += 1

        # Satisfaction score
        if satisfaction_score >= 4:
            score += 3
        elif satisfaction_score >= 3:
            score += 2
        else:
            score += 1

        # Issue resolution
        if issue_count == 0:
            score += 2
        elif issue_count <= 2:
            score += 1

        # Overall assessment
        if score >= 7:
            return "strong"
        elif score >= 5:
            return "good"
        elif score >= 3:
            return "fair"
        else:
            return "needs_improvement"

    def _extract_key_features(
        self, products: List[Dict[str, Any]], services: List[Dict[str, Any]]
    ) -> List[str]:
        """Extract key features from products and services"""
        features = []

        # Product features
        for product in products:
            product_features = product.get("features", [])
            features.extend(product_features[:2])  # Top 2 features per product

        # Service features
        for service in services:
            service_features = service.get("features", [])
            features.extend(service_features[:2])  # Top 2 features per service

        # Remove duplicates and return top features
        unique_features = list(set(features))
        return unique_features[:8]  # Top 8 overall

    def _get_upsell_terms(self, opportunity_type: str) -> Dict[str, Any]:
        """Get terms and conditions for upsell"""
        base_terms = {
            "validity_period": "30 days from proposal date",
            "payment_terms": "Net 30 days unless otherwise specified",
            "delivery": "Standard delivery within 5-7 business days",
            "warranty": "Standard manufacturer warranty applies",
            "cancellation": "Order cancellation accepted up to 24 hours after placement",
            "returns": "30-day return policy for unused items in original packaging",
        }

        # Add opportunity-specific terms
        if opportunity_type == "service":
            base_terms["service_level"] = "As defined in Service Level Agreement (SLA)"
            base_terms["renewal"] = "Annual renewal with 30-day notice for changes"
        elif opportunity_type == "upgrade":
            base_terms["migration_support"] = "Included for duration of implementation"
            base_terms["training"] = "Complimentary training sessions included"
        elif opportunity_type == "bundle":
            base_terms["bundle_validity"] = (
                "Bundle pricing valid for purchases within proposal period"
            )
            base_terms["substitutions"] = "Product substitutions subject to approval"

        # Standard additional terms
        base_terms["price_protection"] = (
            "Prices guaranteed for 60 days from proposal date"
        )
        base_terms["confidentiality"] = "Proposal information is confidential"

        return base_terms

    def _determine_proposal_next_steps(
        self, opportunity_type: str, customer: Dict[str, Any]
    ) -> List[Dict[str, str]]:
        """Determine next steps for proposal"""
        customer_type = customer.get("customer_type", "individual")

        steps = [
            {
                "step": "Review Proposal",
                "description": "Review this proposal in detail and identify any questions",
                "timeframe": "Within 3-5 business days",
                "owner": "Customer",
            },
            {
                "step": "Discussion Meeting",
                "description": "Schedule call or meeting to discuss proposal and address questions",
                "timeframe": "Within 1 week",
                "owner": "Both parties",
            },
        ]

        # Add customer-type specific steps
        if customer_type in ["corporate", "government"]:
            steps.append(
                {
                    "step": "Stakeholder Review",
                    "description": "Present to relevant stakeholders and decision-makers",
                    "timeframe": "1-2 weeks",
                    "owner": "Customer",
                }
            )

            steps.append(
                {
                    "step": "Contract Negotiation",
                    "description": "Finalize terms, pricing, and contractual details",
                    "timeframe": "1-2 weeks",
                    "owner": "Both parties",
                }
            )

        # Add opportunity-specific steps
        if opportunity_type in ["upgrade", "service"]:
            steps.append(
                {
                    "step": "Implementation Planning",
                    "description": "Develop detailed implementation plan and timeline",
                    "timeframe": "Prior to contract execution",
                    "owner": "Both parties",
                }
            )

        # Final steps
        steps.append(
            {
                "step": "Decision",
                "description": "Make final decision and provide approval",
                "timeframe": "Within 30 days of proposal date",
                "owner": "Customer",
            }
        )

        steps.append(
            {
                "step": "Order Execution",
                "description": "Process order and initiate implementation",
                "timeframe": "Upon approval",
                "owner": "Beaver's Choice Paper Company",
            }
        )

        return steps
