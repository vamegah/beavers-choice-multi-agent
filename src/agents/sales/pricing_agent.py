# src/agents/sales/pricing_agent.py
import json
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.calculator_tools import CalculatorTools
from src.config.logging import get_logger
from src.core.schemas import Message
from src.database.repositories.pricing_repository import PricingRepository
from src.database.repositories.product_repository import ProductRepository
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class PricingAgent(SpecializedAgent):
    """Specialized agent for pricing strategy, quotes, and cost analysis"""

    def __init__(
        self,
        product_repo: ProductRepository = None,
        pricing_repo: PricingRepository = None,
    ):
        super().__init__(
            role=AgentRole.PRICING,
            name="Pricing Strategy Specialist",
            description="Handles pricing strategies, quote generation, cost analysis, and competitive pricing",
            capabilities=[
                "dynamic_pricing",
                "quote_generation",
                "cost_analysis",
                "competitive_benchmarking",
                "discount_calculation",
                "profit_margin_analysis",
                "volume_pricing",
                "contract_pricing",
                "price_optimization",
            ],
        )

        self.product_repo = product_repo or ProductRepository()
        self.pricing_repo = pricing_repo or PricingRepository()
        self.calc_tools = CalculatorTools()

        # Pricing strategies
        self.pricing_strategies = self._load_pricing_strategies()

        # Cost structure
        self.cost_components = self._load_cost_components()

        # Initialize pricing tools
        self._initialize_pricing_tools()

        # Enhanced system prompt
        self.system_prompt = self._pricing_system_prompt()

    def _pricing_system_prompt(self) -> str:
        """Pricing-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are a Pricing Strategy Specialist for Beaver's Choice Paper Company.

PRICING EXPERTISE:
1. Cost-Plus Pricing: Base cost + margin
2. Value-Based Pricing: Based on customer perceived value
3. Competitive Pricing: Market-aligned pricing
4. Dynamic Pricing: Adjust based on demand, volume, customer type
5. Tiered Pricing: Different prices for different volume tiers

COST COMPONENTS:
- Raw materials (pulp, chemicals)
- Manufacturing (energy, labor, equipment)
- Logistics (shipping, warehousing)
- Overhead (R&D, marketing, administration)
- Profit margin

PRICING RULES:
1. Minimum 15% gross margin on all products
2. Volume discounts: 5% (>100 units), 10% (>500 units), 15% (>1000 units)
3. Corporate discount: Additional 5-10% based on relationship
4. Seasonal adjustments: ±5% based on demand
5. Urgent order premium: +15% for expedited delivery

Always provide transparent pricing breakdowns and justify pricing decisions.
        """

    def _load_pricing_strategies(self) -> Dict[str, Dict[str, Any]]:
        """Load pricing strategies"""
        return {
            "cost_plus": {
                "description": "Base cost + fixed margin",
                "margin_range": (0.15, 0.40),  # 15-40% margin
                "applicability": ["standard_products", "custom_orders"],
            },
            "value_based": {
                "description": "Price based on perceived value to customer",
                "value_multiplier": (1.5, 3.0),  # 1.5x to 3x cost
                "applicability": ["premium_products", "specialty_items"],
            },
            "competitive": {
                "description": "Market-aligned pricing",
                "positioning": ["market_leader", "market_follower", "low_cost"],
                "applicability": ["commodity_products", "high_competition"],
            },
            "dynamic": {
                "description": "Adjust based on demand, inventory, customer",
                "factors": ["demand_level", "inventory_status", "customer_history"],
                "applicability": ["high_demand_items", "seasonal_products"],
            },
            "tiered": {
                "description": "Different prices for different volume tiers",
                "tiers": [
                    {"min_quantity": 1, "max_quantity": 99, "discount": 0.0},
                    {"min_quantity": 100, "max_quantity": 499, "discount": 0.05},
                    {"min_quantity": 500, "max_quantity": 999, "discount": 0.10},
                    {"min_quantity": 1000, "max_quantity": None, "discount": 0.15},
                ],
                "applicability": ["volume_orders", "corporate_accounts"],
            },
        }

    def _load_cost_components(self) -> Dict[str, Dict[str, float]]:
        """Load cost component structure"""
        return {
            "office_paper": {
                "raw_materials": 0.35,  # 35% of cost
                "manufacturing": 0.25,  # 25%
                "logistics": 0.20,  # 20%
                "overhead": 0.15,  # 15%
                "profit_margin": 0.05,  # 5% minimum
            },
            "specialty_paper": {
                "raw_materials": 0.40,
                "manufacturing": 0.30,
                "logistics": 0.15,
                "overhead": 0.10,
                "profit_margin": 0.05,
            },
            "eco_paper": {
                "raw_materials": 0.45,
                "manufacturing": 0.25,
                "logistics": 0.15,
                "overhead": 0.10,
                "profit_margin": 0.05,
            },
            "custom_paper": {
                "raw_materials": 0.30,
                "manufacturing": 0.35,
                "logistics": 0.20,
                "overhead": 0.10,
                "profit_margin": 0.05,
            },
        }

    def _initialize_pricing_tools(self):
        """Initialize pricing-specific tools"""
        self.add_tool(
            name="calculate_base_price",
            tool_func=self._calculate_base_price,
            description="Calculate base price based on cost structure and target margin",
        )

        self.add_tool(
            name="generate_detailed_quote",
            tool_func=self._generate_detailed_quote,
            description="Generate detailed quote with itemized pricing and terms",
        )

        self.add_tool(
            name="analyze_profit_margin",
            tool_func=self._analyze_profit_margin,
            description="Analyze profit margin for given pricing scenario",
        )

        self.add_tool(
            name="calculate_volume_discount",
            tool_func=self._calculate_volume_discount,
            description="Calculate volume discounts based on quantity tiers",
        )

        self.add_tool(
            name="compare_competitive_pricing",
            tool_func=self._compare_competitive_pricing,
            description="Compare pricing with competitors and suggest positioning",
        )

        self.add_tool(
            name="optimize_pricing_strategy",
            tool_func=self._optimize_pricing_strategy,
            description="Optimize pricing strategy based on market conditions and goals",
        )

        self.add_tool(
            name="calculate_total_cost_ownership",
            tool_func=self._calculate_total_cost_ownership,
            description="Calculate total cost of ownership including hidden costs",
        )

        self.add_tool(
            name="apply_promotional_pricing",
            tool_func=self._apply_promotional_pricing,
            description="Apply promotional pricing and limited-time offers",
        )

        self.add_tool(
            name="validate_pricing_compliance",
            tool_func=self._validate_pricing_compliance,
            description="Validate pricing against company policies and regulations",
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process pricing-related inquiries"""
        try:
            self._update_state("processing")

            # Add pricing context
            pricing_context = {
                **(context or {}),
                "agent_type": "pricing",
                "current_date": datetime.now().isoformat(),
            }

            # Determine pricing request type
            request_type = await self._classify_pricing_request(message.content)
            pricing_context["request_type"] = request_type

            # Process based on request type
            response = await self._process_pricing_request(
                request_type, message, pricing_context
            )

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Pricing agent error: {e}")
            self._update_state("error")
            return Message(
                sender_role=self.role,
                content="I apologize, but I encountered an error processing your pricing request. Please try again with more specific details.",
                metadata={"error": str(e)},
            )

    async def _classify_pricing_request(self, content: str) -> str:
        """Classify pricing request type"""
        content_lower = content.lower()

        if any(
            word in content_lower for word in ["quote", "price for", "how much for"]
        ):
            return "quote_request"
        elif any(
            word in content_lower
            for word in ["discount", "better price", "lower price"]
        ):
            return "discount_request"
        elif any(
            word in content_lower
            for word in ["compare", "vs", "competitor", "competition"]
        ):
            return "competitive_analysis"
        elif any(
            word in content_lower
            for word in ["bulk", "volume", "large order", "corporate"]
        ):
            return "volume_pricing"
        elif any(
            word in content_lower
            for word in ["cost breakdown", "pricing details", "itemized"]
        ):
            return "detailed_pricing"
        elif any(
            word in content_lower for word in ["promotion", "sale", "special offer"]
        ):
            return "promotional_pricing"
        elif any(
            word in content_lower for word in ["strategy", "optimize", "pricing model"]
        ):
            return "pricing_strategy"
        else:
            return "general_pricing"

    async def _process_pricing_request(
        self, request_type: str, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Process specific pricing request type"""
        if request_type == "quote_request":
            return await self._handle_quote_request(message, context)
        elif request_type == "discount_request":
            return await self._handle_discount_request(message, context)
        elif request_type == "competitive_analysis":
            return await self._handle_competitive_analysis(message, context)
        elif request_type == "volume_pricing":
            return await self._handle_volume_pricing(message, context)
        elif request_type == "detailed_pricing":
            return await self._handle_detailed_pricing(message, context)
        elif request_type == "promotional_pricing":
            return await self._handle_promotional_pricing(message, context)
        elif request_type == "pricing_strategy":
            return await self._handle_pricing_strategy(message, context)
        else:
            return await self._handle_general_pricing(message, context)

    async def _handle_quote_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle quote request"""
        # Extract product and quantity information
        quote_data = await self._extract_quote_data(message.content)

        if not quote_data.get("items"):
            return Message(
                sender_role=self.role,
                content="I'd be happy to provide a quote. Could you specify which products and quantities you're interested in?",
                metadata={"action_needed": "product_details"},
            )

        # Generate detailed quote
        quote = await self._generate_detailed_quote(
            items=quote_data["items"],
            customer_type=quote_data.get("customer_type", "individual"),
            delivery_preference=quote_data.get("delivery", "standard"),
        )

        # Format response
        response = self._format_quote_response(quote)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "quote_id": quote.get("quote_id"),
                "quote_amount": quote.get("total_amount"),
                "valid_until": quote.get("valid_until"),
                "item_count": len(quote.get("items", [])),
                "discount_applied": quote.get("discount_amount", 0) > 0,
            },
        )

    async def _extract_quote_data(self, content: str) -> Dict[str, Any]:
        """Extract quote data from message"""
        # This would use NLP in production
        # Simplified version for demonstration

        items = []

        # Look for product mentions
        product_keywords = {
            "office paper": "OFF-001",
            "premium paper": "PREM-002",
            "cardstock": "CARD-003",
            "recycled paper": "ECO-004",
            "certificate paper": "CERT-005",
        }

        content_lower = content.lower()

        for product_name, product_code in product_keywords.items():
            if product_name in content_lower:
                # Try to extract quantity
                quantity = self._extract_quantity_near(content_lower, product_name)

                items.append(
                    {
                        "product_code": product_code,
                        "product_name": product_name.title(),
                        "quantity": quantity or 1,
                        "unit": "ream",  # Standard paper unit
                    }
                )

        # Determine customer type
        customer_type = "individual"
        if any(
            word in content_lower
            for word in ["company", "corporate", "business", "organization"]
        ):
            customer_type = "corporate"

        # Check delivery preference
        delivery = "standard"
        if any(word in content_lower for word in ["express", "urgent", "fast", "rush"]):
            delivery = "express"

        return {"items": items, "customer_type": customer_type, "delivery": delivery}

    def _extract_quantity_near(self, content: str, product_name: str) -> Optional[int]:
        """Extract quantity mentioned near product name"""
        import re

        # Look for numbers near the product mention
        # First try to find the product_name (which might be multi-word)
        product_index = content.lower().find(product_name.lower())

        if product_index == -1:
            return None

        # Get the text before the product mention and search for numbers
        prefix_text = content[:product_index]

        # Look for numbers in the prefix (last few words)
        numbers = re.findall(r"\d+", prefix_text)
        if numbers:
            # Return the last number found before the product
            return int(numbers[-1])

        return None

    async def _generate_detailed_quote(
        self,
        items: List[Dict[str, Any]],
        customer_type: str = "individual",
        delivery_preference: str = "standard",
        **kwargs,
    ) -> Dict[str, Any]:
        """Generate detailed quote with itemized pricing"""
        try:
            quote_id = f"QT{datetime.now().strftime('%Y%m%d%H%M%S')}"

            # Calculate pricing for each item
            quote_items = []
            subtotal = 0

            for item in items:
                product_code = item.get("product_code")
                quantity = item.get("quantity", 1)

                # Get product details
                product = await self.product_repo.get_product_by_code(product_code)
                if not product:
                    continue

                # Calculate base price
                base_price = await self._calculate_base_price(
                    product_category=product.get("category"),
                    cost_components=self.cost_components.get(
                        product.get("category", "office_paper")
                    ),
                )

                # Apply quantity-based adjustments
                adjusted_price = await self._apply_quantity_adjustments(
                    base_price, quantity
                )

                # Calculate item total
                item_total = adjusted_price * quantity
                subtotal += item_total

                quote_items.append(
                    {
                        "product_code": product_code,
                        "product_name": product.get("name", item.get("product_name")),
                        "description": product.get("description", ""),
                        "quantity": quantity,
                        "unit": item.get("unit", "ream"),
                        "unit_price": round(adjusted_price, 2),
                        "item_total": round(item_total, 2),
                        "category": product.get("category"),
                    }
                )

            # Apply customer-type discount
            customer_discount = self._get_customer_discount(customer_type, subtotal)

            # Calculate shipping
            shipping_cost = self._calculate_shipping_cost(subtotal, delivery_preference)

            # Calculate taxes (simplified)
            tax_rate = 0.08  # 8% tax
            tax_amount = (subtotal - customer_discount) * tax_rate

            # Calculate total
            total = subtotal - customer_discount + shipping_cost + tax_amount

            quote = {
                "quote_id": quote_id,
                "generated_date": datetime.now().isoformat(),
                "valid_until": (datetime.now() + timedelta(days=30)).isoformat(),
                "customer_type": customer_type,
                "delivery_preference": delivery_preference,
                "items": quote_items,
                "pricing_summary": {
                    "subtotal": round(subtotal, 2),
                    "customer_discount": round(customer_discount, 2),
                    "discount_percentage": (
                        (customer_discount / subtotal * 100) if subtotal > 0 else 0
                    ),
                    "shipping_cost": round(shipping_cost, 2),
                    "tax_rate": tax_rate * 100,
                    "tax_amount": round(tax_amount, 2),
                    "total_amount": round(total, 2),
                },
                "terms_and_conditions": self._get_pricing_terms(),
                "notes": "Prices subject to change based on market conditions",
            }

            # Save quote
            await self.pricing_repo.save_quote(quote)

            return quote

        except Exception as e:
            logger.error(f"Failed to generate quote: {e}")
            raise

    async def _calculate_base_price(
        self,
        product_category: str,
        cost_components: Dict[str, float],
        target_margin: float = 0.20,
        **kwargs,
    ) -> float:
        """Calculate base price based on cost structure"""
        try:
            # Get base cost for product category
            base_cost_data = await self.pricing_repo.get_base_cost(product_category)
            if not base_cost_data:
                # Use default if not found
                base_cost = {
                    "office_paper": 25.00,
                    "specialty_paper": 45.00,
                    "eco_paper": 35.00,
                    "custom_paper": 60.00,
                }.get(product_category, 30.00)
            elif isinstance(base_cost_data, dict):
                base_cost = base_cost_data.get("cost", 30.00)
            else:
                # base_cost_data is already a float
                base_cost = base_cost_data

            # Apply cost components
            total_cost = base_cost

            # Calculate price using cost-plus method
            price = total_cost * (1 + target_margin)

            # Round to nearest 0.05
            price = round(price * 20) / 20

            return round(price, 2)

        except Exception as e:
            logger.error(f"Base price calculation failed: {e}")
            return 0.0

    async def _apply_quantity_adjustments(
        self, base_price: float, quantity: int
    ) -> float:
        """Apply quantity-based price adjustments"""
        # Get tiered pricing
        tiered_strategy = self.pricing_strategies.get("tiered", {})
        tiers = tiered_strategy.get("tiers", [])

        # Find applicable tier
        applicable_discount = 0.0
        for tier in tiers:
            min_qty = tier.get("min_quantity", 0)
            max_qty = tier.get("max_quantity")

            if quantity >= min_qty and (max_qty is None or quantity <= max_qty):
                applicable_discount = tier.get("discount", 0.0)
                break

        # Apply discount
        adjusted_price = base_price * (1 - applicable_discount)

        return round(adjusted_price, 2)

    def _get_customer_discount(self, customer_type: str, subtotal: float) -> float:
        """Get customer-specific discount"""
        discounts = {
            "individual": 0.00,
            "corporate": 0.10,  # 10% corporate discount
            "government": 0.15,  # 15% government discount
            "nonprofit": 0.20,  # 20% nonprofit discount
        }

        discount_rate = discounts.get(customer_type, 0.00)

        # Additional volume bonus
        if subtotal > 1000:
            discount_rate += 0.05  # Additional 5% for large orders

        return subtotal * discount_rate

    def _calculate_shipping_cost(self, subtotal: float, delivery_type: str) -> float:
        """Calculate shipping cost"""
        base_shipping = 0.0

        if subtotal < 100:
            base_shipping = 15.00
        elif subtotal < 500:
            base_shipping = 10.00
        elif subtotal < 1000:
            base_shipping = 5.00
        else:
            base_shipping = 0.00  # Free shipping for large orders

        # Adjust for delivery type
        multipliers = {"standard": 1.0, "express": 2.0, "overnight": 3.0}

        multiplier = multipliers.get(delivery_type, 1.0)

        return round(base_shipping * multiplier, 2)

    def _get_pricing_terms(self) -> List[str]:
        """Get standard pricing terms"""
        return [
            "Prices valid for 30 days from quote date",
            "Minimum order: 1 carton/ream",
            "Payment terms: Net 30 for approved accounts",
            "Delivery: 5-7 business days standard, 2-3 days expedited",
            "Returns: Unopened products within 30 days, 15% restocking fee",
        ]

    def _format_quote_response(self, quote: Dict[str, Any]) -> str:
        """Format quote as readable response"""
        summary = quote.get("pricing_summary", {})
        items = quote.get("items", [])

        response = f"""QUOTE: {quote.get('quote_id')}
Valid Until: {quote.get('valid_until', '30 days')}

ITEMIZED PRICING:
"""

        for i, item in enumerate(items, 1):
            response += f"{i}. {item['product_name']}: {item['quantity']} {item['unit']} @ ${item['unit_price']:.2f} = ${item['item_total']:.2f}\n"

        response += f"""
PRICING SUMMARY:
Subtotal: ${summary.get('subtotal', 0):,.2f}
Discount: -${summary.get('customer_discount', 0):,.2f}
Shipping: ${summary.get('shipping_cost', 0):,.2f}
Tax: ${summary.get('tax_amount', 0):,.2f}
TOTAL: ${summary.get('total_amount', 0):,.2f}

Delivery: {quote.get('delivery_preference', 'standard').title()}
Customer Type: {quote.get('customer_type', 'individual').title()}

This quote is valid for 30 days. Please let me know if you'd like to proceed with this order."""

        return response

    async def _handle_discount_request(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle discount request"""
        # Extract discount request details
        discount_data = await self._analyze_discount_request(message.content, context)

        # Calculate possible discount
        discount_analysis = await self._calculate_possible_discount(discount_data)

        # Format response
        if discount_analysis.get("discount_approved"):
            response = f"""I can offer you a {discount_analysis.get('discount_percentage', 0)}% discount.

Original Price: ${discount_analysis.get('original_price', 0):,.2f}
Discount Amount: ${discount_analysis.get('discount_amount', 0):,.2f}
New Price: ${discount_analysis.get('discounted_price', 0):,.2f}

This discount is based on: {discount_analysis.get('discount_reason', 'your request')}."""
        else:
            response = f"""I understand you're looking for a better price. 

Based on our analysis, the current pricing at ${discount_analysis.get('original_price', 0):,.2f} already represents excellent value considering:

• {discount_analysis.get('value_proposition', 'Premium quality materials')}
• {discount_analysis.get('competitive_positioning', 'Competitive market pricing')}
• {discount_analysis.get('additional_value', 'Reliable delivery and support')}

Would you like me to explore other options or discuss volume-based pricing?"""

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "discount_analysis": discount_analysis,
                "discount_approved": discount_analysis.get("discount_approved", False),
            },
        )

    async def _analyze_discount_request(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze discount request"""
        # Extract key information
        discount_data = {
            "request_intensity": self._assess_discount_intensity(content),
            "customer_history": context.get("customer_info", {}),
            "order_size": self._extract_order_size(content),
            "competitor_mention": self._check_competitor_mention(content),
            "urgency_indicator": self._check_urgency(content),
        }

        return discount_data

    def _assess_discount_intensity(self, content: str) -> str:
        """Assess how strongly discount is requested"""
        content_lower = content.lower()

        strong_indicators = [
            "must have",
            "need discount",
            "won't buy without",
            "deal breaker",
        ]
        medium_indicators = ["looking for discount", "better price", "more competitive"]
        weak_indicators = ["discount", "lower price", "price reduction"]

        if any(indicator in content_lower for indicator in strong_indicators):
            return "strong"
        elif any(indicator in content_lower for indicator in medium_indicators):
            return "medium"
        elif any(indicator in content_lower for indicator in weak_indicators):
            return "weak"
        else:
            return "neutral"

    def _extract_order_size(self, content: str) -> Dict[str, Any]:
        """Extract order size information"""
        import re

        # Look for quantity mentions
        quantity_matches = re.findall(
            r"\b(\d+)\s*(?:reams?|cartons?|boxes?|units?)\b", content.lower()
        )

        if quantity_matches:
            total_quantity = sum(int(q) for q in quantity_matches)
            return {"quantity": total_quantity, "unit": "mixed"}

        # Look for dollar amounts
        dollar_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if dollar_matches:
            # Convert to float
            amounts = []
            for match in dollar_matches:
                try:
                    amount = float(match.replace(",", ""))
                    amounts.append(amount)
                except:
                    pass

            if amounts:
                return {"value": max(amounts), "currency": "USD"}

        return {"unknown": True}

    def _check_competitor_mention(self, content: str) -> bool:
        """Check if competitor is mentioned"""
        competitor_keywords = [
            "competitor",
            "competition",
            "other company",
            "another supplier",
            "vs ",
        ]
        content_lower = content.lower()
        return any(keyword in content_lower for keyword in competitor_keywords)

    def _check_urgency(self, content: str) -> bool:
        """Check for urgency indicators"""
        urgency_keywords = ["urgent", "immediate", "asap", "soon", "quick", "fast"]
        content_lower = content.lower()
        return any(keyword in content_lower for keyword in urgency_keywords)

    async def _calculate_possible_discount(
        self, discount_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate possible discount"""
        # Base discount based on request intensity
        intensity_discounts = {
            "strong": 0.10,  # 10%
            "medium": 0.05,  # 5%
            "weak": 0.02,  # 2%
            "neutral": 0.00,  # 0%
        }

        base_discount = intensity_discounts.get(
            discount_data.get("request_intensity", "neutral"), 0.0
        )

        # Add customer history bonus
        customer_history = discount_data.get("customer_history", {})
        if customer_history.get("loyalty_level") == "gold":
            base_discount += 0.05
        elif customer_history.get("loyalty_level") == "silver":
            base_discount += 0.03

        # Add volume bonus
        order_size = discount_data.get("order_size", {})
        if order_size.get("quantity", 0) > 500:
            base_discount += 0.05
        elif order_size.get("quantity", 0) > 100:
            base_discount += 0.02

        # Competitor match bonus
        if discount_data.get("competitor_mention"):
            base_discount += 0.03

        # Cap discount at 25%
        final_discount = min(base_discount, 0.25)

        # Calculate example pricing
        example_price = 1000.00  # Example base price
        discount_amount = example_price * final_discount
        discounted_price = example_price - discount_amount

        return {
            "discount_approved": final_discount > 0,
            "discount_percentage": round(final_discount * 100, 1),
            "original_price": example_price,
            "discount_amount": round(discount_amount, 2),
            "discounted_price": round(discounted_price, 2),
            "discount_reason": self._generate_discount_reason(
                discount_data, final_discount
            ),
            "minimum_order_for_discount": self._get_minimum_order(final_discount),
            "validity_period": "30 days",
        }

    def _generate_discount_reason(
        self, discount_data: Dict[str, Any], discount: float
    ) -> str:
        """Generate reason for discount"""
        reasons = []

        intensity = discount_data.get("request_intensity")
        if intensity in ["strong", "medium"]:
            reasons.append("your specific request")

        if discount_data.get("customer_history"):
            reasons.append("your customer history")

        if discount_data.get("order_size", {}).get("quantity", 0) > 100:
            reasons.append("order volume")

        if discount_data.get("competitor_mention"):
            reasons.append("competitive positioning")

        if not reasons:
            reasons.append("our commitment to customer satisfaction")

        return f"Based on {', '.join(reasons)}"

    def _get_minimum_order(self, discount: float) -> float:
        """Get minimum order for discount"""
        if discount >= 0.15:
            return 1000.00
        elif discount >= 0.10:
            return 500.00
        elif discount >= 0.05:
            return 250.00
        else:
            return 100.00

    async def _handle_competitive_analysis(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle competitive analysis request"""
        # Extract competitor and product information
        analysis_data = await self._extract_competitive_data(message.content)

        # Perform competitive analysis
        analysis = await self._compare_competitive_pricing(
            product_category=analysis_data.get("product_category"),
            competitor_name=analysis_data.get("competitor"),
        )

        # Format response
        response = self._format_competitive_analysis(analysis)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "competitive_analysis": analysis,
                "product_category": analysis_data.get("product_category"),
                "competitors_analyzed": len(analysis.get("competitors", [])),
            },
        )

    async def _extract_competitive_data(self, content: str) -> Dict[str, Any]:
        """Extract competitive analysis data"""
        # This would use NLP in production
        # Simplified version

        product_category = "office_paper"
        competitor = None

        # Check for product category mentions
        if "premium" in content.lower() or "specialty" in content.lower():
            product_category = "specialty_paper"
        elif "eco" in content.lower() or "recycled" in content.lower():
            product_category = "eco_paper"

        # Check for competitor mentions
        competitor_keywords = {
            "competitor a": "Competitor A",
            "competitor b": "Competitor B",
            "competitor c": "Competitor C",
            "company x": "Company X",
            "supplier y": "Supplier Y",
        }

        for keyword, comp_name in competitor_keywords.items():
            if keyword in content.lower():
                competitor = comp_name
                break

        return {"product_category": product_category, "competitor": competitor}

    async def _compare_competitive_pricing(
        self, product_category: str, competitor_name: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Compare pricing with competitors"""
        try:
            # Get our pricing
            our_products = await self.product_repo.get_products_by_category(
                product_category, limit=3
            )

            # Get competitor pricing (from database or external API)
            competitors = await self.pricing_repo.get_competitor_pricing(
                product_category
            )

            # Analyze positioning
            analysis = {
                "product_category": product_category,
                "our_products": our_products,
                "competitors": competitors,
                "pricing_analysis": self._analyze_pricing_position(
                    our_products, competitors
                ),
                "value_proposition": self._generate_value_proposition(product_category),
                "recommendations": self._generate_competitive_recommendations(
                    our_products, competitors
                ),
            }

            # If specific competitor requested, add detailed comparison
            if competitor_name:
                specific_competitor = next(
                    (c for c in competitors if c.get("name") == competitor_name), None
                )
                if specific_competitor:
                    analysis["specific_comparison"] = self._compare_specific_competitor(
                        our_products, specific_competitor
                    )

            return analysis

        except Exception as e:
            logger.error(f"Competitive analysis failed: {e}")
            return {"error": str(e)}

    def _analyze_pricing_position(
        self, our_products: List[Dict[str, Any]], competitors: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Analyze our pricing position vs competitors"""
        if not our_products or not competitors:
            return {"status": "insufficient_data"}

        # Calculate average prices
        our_avg_price = sum(p.get("price", 0) for p in our_products) / len(our_products)

        competitor_prices = []
        for competitor in competitors:
            if competitor.get("products"):
                comp_avg = sum(p.get("price", 0) for p in competitor["products"]) / len(
                    competitor["products"]
                )
                competitor_prices.append(comp_avg)

        if not competitor_prices:
            return {"status": "no_competitor_pricing"}

        market_avg = sum(competitor_prices) / len(competitor_prices)

        # Determine positioning
        price_difference = our_avg_price - market_avg
        price_difference_pct = (
            (price_difference / market_avg * 100) if market_avg > 0 else 0
        )

        if price_difference_pct < -10:
            positioning = "low_cost_leader"
        elif price_difference_pct < 0:
            positioning = "value_leader"
        elif price_difference_pct < 10:
            positioning = "market_aligned"
        elif price_difference_pct < 25:
            positioning = "premium"
        else:
            positioning = "luxury"

        return {
            "our_average_price": round(our_avg_price, 2),
            "market_average_price": round(market_avg, 2),
            "price_difference": round(price_difference, 2),
            "price_difference_percentage": round(price_difference_pct, 2),
            "positioning": positioning,
            "recommended_action": self._get_positioning_action(
                positioning, price_difference_pct
            ),
        }

    def _get_positioning_action(self, positioning: str, difference_pct: float) -> str:
        """Get recommended action based on positioning"""
        actions = {
            "low_cost_leader": "Maintain price advantage while highlighting quality",
            "value_leader": "Emphasize value proposition and quality-price ratio",
            "market_aligned": "Focus on differentiators beyond price",
            "premium": "Justify premium with superior features and benefits",
            "luxury": "Reinforce exclusivity and superior quality",
        }

        base_action = actions.get(positioning, "Monitor market and adjust as needed")

        # Add specific recommendations
        if difference_pct > 15:
            return f"{base_action}. Consider value-add services to justify premium."
        elif difference_pct < -5:
            return (
                f"{base_action}. Consider slight price increase if quality justifies."
            )
        else:
            return base_action

    def _generate_value_proposition(self, product_category: str) -> List[str]:
        """Generate value proposition for product category"""
        propositions = {
            "office_paper": [
                "30% better opacity than standard options",
                "Consistent quality batch-to-batch",
                "Jam-free performance guaranteed",
                "Bright white for professional documents",
            ],
            "specialty_paper": [
                "Premium finish for important documents",
                "Exceptional ink holdout and color vibrancy",
                "Archival quality for long-term storage",
                "Professional-grade thickness and weight",
            ],
            "eco_paper": [
                "100% post-consumer recycled content",
                "FSC-certified sustainable sourcing",
                "Chlorine-free bleaching process",
                "Carbon-neutral manufacturing",
            ],
        }

        return propositions.get(
            product_category,
            ["Reliable quality", "Competitive pricing", "Excellent customer support"],
        )

    def _generate_competitive_recommendations(
        self, our_products: List[Dict[str, Any]], competitors: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate competitive recommendations"""
        recommendations = []

        # Feature comparison
        our_features = set()
        for product in our_products:
            our_features.update(product.get("features", []))

        competitor_features = set()
        for competitor in competitors:
            for product in competitor.get("products", []):
                competitor_features.update(product.get("features", []))

        # Identify unique features
        our_unique = our_features - competitor_features
        their_unique = competitor_features - our_features

        if our_unique:
            recommendations.append(
                f"Highlight our unique features: {', '.join(list(our_unique)[:3])}"
            )

        if their_unique:
            recommendations.append(
                f"Monitor competitor features: {', '.join(list(their_unique)[:3])}"
            )

        # Pricing recommendations
        our_avg = sum(p.get("price", 0) for p in our_products) / len(our_products)
        comp_avgs = []
        for competitor in competitors:
            if competitor.get("products"):
                comp_avg = sum(p.get("price", 0) for p in competitor["products"]) / len(
                    competitor["products"]
                )
                comp_avgs.append(comp_avg)

        if comp_avgs:
            market_avg = sum(comp_avgs) / len(comp_avgs)
            if our_avg > market_avg * 1.15:
                recommendations.append(
                    "Consider price adjustment or enhanced value proposition"
                )
            elif our_avg < market_avg * 0.85:
                recommendations.append(
                    "Maintain price advantage while ensuring profitability"
                )

        # General recommendations
        recommendations.append(
            "Monitor competitor promotions and respond strategically"
        )
        recommendations.append("Collect customer feedback on price sensitivity")
        recommendations.append("Review pricing quarterly based on market conditions")

        return recommendations[:5]  # Return top 5 recommendations

    def _compare_specific_competitor(
        self, our_products: List[Dict[str, Any]], competitor: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Compare with specific competitor"""
        comparison = {
            "competitor_name": competitor.get("name"),
            "product_count": len(competitor.get("products", [])),
            "feature_comparison": {},
            "price_comparison": {},
            "strengths": [],
            "weaknesses": [],
        }

        # Feature comparison
        our_feature_set = set()
        for product in our_products:
            our_feature_set.update(product.get("features", []))

        comp_feature_set = set()
        for product in competitor.get("products", []):
            comp_feature_set.update(product.get("features", []))

        comparison["feature_comparison"] = {
            "our_unique_features": list(our_feature_set - comp_feature_set),
            "their_unique_features": list(comp_feature_set - our_feature_set),
            "shared_features": list(our_feature_set & comp_feature_set),
        }

        # Price comparison (simplified)
        if our_products and competitor.get("products"):
            our_avg = sum(p.get("price", 0) for p in our_products) / len(our_products)
            comp_avg = sum(p.get("price", 0) for p in competitor["products"]) / len(
                competitor["products"]
            )

            comparison["price_comparison"] = {
                "our_average_price": round(our_avg, 2),
                "competitor_average_price": round(comp_avg, 2),
                "price_difference": round(our_avg - comp_avg, 2),
                "price_difference_percentage": (
                    round(((our_avg - comp_avg) / comp_avg * 100), 2)
                    if comp_avg > 0
                    else 0
                ),
            }

        # SWOT analysis (simplified)
        comparison["strengths"] = [
            "Quality consistency",
            "Customer service",
            "Reliable delivery",
        ]
        comparison["weaknesses"] = competitor.get(
            "weaknesses", ["Limited product range", "Higher pricing"]
        )

        return comparison

    def _format_competitive_analysis(self, analysis: Dict[str, Any]) -> str:
        """Format competitive analysis as readable response"""
        if "error" in analysis:
            return f"I apologize, but I encountered an error analyzing competitive pricing: {analysis['error']}"

        pricing_analysis = analysis.get("pricing_analysis", {})
        recommendations = analysis.get("recommendations", [])

        response = f"""COMPETITIVE ANALYSIS: {analysis.get('product_category', 'Paper Products').replace('_', ' ').title()}

OUR POSITIONING: {pricing_analysis.get('positioning', 'Market Aligned').replace('_', ' ').title()}
• Our Average Price: ${pricing_analysis.get('our_average_price', 0):,.2f}
• Market Average: ${pricing_analysis.get('market_average_price', 0):,.2f}
• Difference: {pricing_analysis.get('price_difference_percentage', 0):+.1f}%

VALUE PROPOSITION:
"""

        for prop in analysis.get("value_proposition", []):
            response += f"• {prop}\n"

        response += "\nRECOMMENDATIONS:\n"
        for i, rec in enumerate(recommendations, 1):
            response += f"{i}. {rec}\n"

        # Add specific competitor comparison if available
        if "specific_comparison" in analysis:
            comp = analysis["specific_comparison"]
            response += f"\nVS {comp.get('competitor_name', 'Competitor')}:\n"

            price_comp = comp.get("price_comparison", {})
            if price_comp:
                response += f"Price Difference: {price_comp.get('price_difference_percentage', 0):+.1f}%\n"

            if comp.get("strengths"):
                response += f"Our Strengths: {', '.join(comp['strengths'][:3])}\n"

        response += "\nThis analysis is based on current market data and should be reviewed regularly."

        return response

    async def _handle_volume_pricing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle volume pricing request"""
        # Extract volume requirements
        volume_data = await self._extract_volume_data(message.content)

        # Calculate volume pricing
        volume_pricing = await self._calculate_volume_discount(
            quantity=volume_data.get("quantity", 1),
            product_category=volume_data.get("product_category"),
            customer_type=volume_data.get("customer_type", "corporate"),
        )

        # Format response
        response = self._format_volume_pricing_response(volume_pricing)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "volume_pricing": volume_pricing,
                "quantity_tier": volume_pricing.get("tier", "standard"),
                "discount_percentage": volume_pricing.get("discount_percentage", 0),
            },
        )

    async def _extract_volume_data(self, content: str) -> Dict[str, Any]:
        """Extract volume data from message"""
        # Simplified extraction
        import re

        volume_data = {
            "quantity": 1,
            "product_category": "office_paper",
            "customer_type": "corporate",
        }

        # Extract quantity
        quantity_matches = re.findall(
            r"\b(\d+)\s*(?:reams?|cartons?|cases?|units?)\b", content.lower()
        )
        if quantity_matches:
            total = sum(int(q) for q in quantity_matches)
            volume_data["quantity"] = total

        # Extract product category
        if "specialty" in content.lower() or "premium" in content.lower():
            volume_data["product_category"] = "specialty_paper"
        elif "eco" in content.lower() or "recycled" in content.lower():
            volume_data["product_category"] = "eco_paper"

        # Extract customer type
        if "government" in content.lower():
            volume_data["customer_type"] = "government"
        elif "nonprofit" in content.lower() or "non-profit" in content.lower():
            volume_data["customer_type"] = "nonprofit"

        return volume_data

    async def _calculate_volume_discount(
        self, quantity: int, product_category: str, customer_type: str, **kwargs
    ) -> Dict[str, Any]:
        """Calculate volume discount"""
        # Get base price
        base_price = await self._calculate_base_price(
            product_category, self.cost_components.get(product_category)
        )

        # Determine tier
        tier = "standard"
        discount = 0.0

        if quantity >= 1000:
            tier = "platinum"
            discount = 0.15  # 15%
        elif quantity >= 500:
            tier = "gold"
            discount = 0.10  # 10%
        elif quantity >= 100:
            tier = "silver"
            discount = 0.05  # 5%
        else:
            tier = "standard"
            discount = 0.0  # 0%

        # Add customer type bonus
        customer_bonus = {"corporate": 0.05, "government": 0.10, "nonprofit": 0.15}.get(
            customer_type, 0.0
        )

        total_discount = min(discount + customer_bonus, 0.25)  # Cap at 25%

        # Calculate pricing
        unit_price = base_price * (1 - total_discount)
        total_price = unit_price * quantity

        # Calculate savings
        original_total = base_price * quantity
        savings = original_total - total_price

        return {
            "quantity": quantity,
            "product_category": product_category,
            "customer_type": customer_type,
            "tier": tier,
            "base_price": round(base_price, 2),
            "discount_percentage": round(total_discount * 100, 1),
            "unit_price": round(unit_price, 2),
            "total_price": round(total_price, 2),
            "original_total": round(original_total, 2),
            "savings_amount": round(savings, 2),
            "savings_percentage": (
                round((savings / original_total * 100), 1) if original_total > 0 else 0
            ),
            "minimum_order": self._get_tier_minimum(tier),
            "additional_benefits": self._get_tier_benefits(tier),
        }

    def _get_tier_minimum(self, tier: str) -> int:
        """Get minimum order for tier"""
        minima = {"standard": 1, "silver": 100, "gold": 500, "platinum": 1000}
        return minima.get(tier, 1)

    def _get_tier_benefits(self, tier: str) -> List[str]:
        """Get benefits for tier"""
        benefits = {
            "standard": ["Standard delivery", "Email support"],
            "silver": ["Priority processing", "Dedicated support rep", "5% discount"],
            "gold": [
                "Expedited delivery",
                "Account manager",
                "10% discount",
                "Volume bonus",
            ],
            "platinum": [
                "White-glove service",
                "Strategic account manager",
                "15%+ discount",
                "Custom solutions",
            ],
        }
        return benefits.get(tier, benefits["standard"])

    def _format_volume_pricing_response(self, volume_pricing: Dict[str, Any]) -> str:
        """Format volume pricing response"""
        response = f"""VOLUME PRICING: {volume_pricing.get('product_category', 'Paper').replace('_', ' ').title()}

TIER: {volume_pricing.get('tier', 'Standard').title()}
Quantity: {volume_pricing.get('quantity', 0):,} units
Customer Type: {volume_pricing.get('customer_type', 'Corporate').title()}

PRICING:
Base Price per Unit: ${volume_pricing.get('base_price', 0):.2f}
Volume Discount: {volume_pricing.get('discount_percentage', 0):.1f}%
Discounted Price per Unit: ${volume_pricing.get('unit_price', 0):.2f}

TOTAL:
Original Price: ${volume_pricing.get('original_total', 0):,.2f}
Discounted Price: ${volume_pricing.get('total_price', 0):,.2f}
You Save: ${volume_pricing.get('savings_amount', 0):,.2f} ({volume_pricing.get('savings_percentage', 0):.1f}%)

TIER BENEFITS:
"""

        for benefit in volume_pricing.get("additional_benefits", []):
            response += f"• {benefit}\n"

        response += f"\nMinimum Order for This Tier: {volume_pricing.get('minimum_order', 1):,} units"

        return response

    async def _handle_detailed_pricing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle request for detailed pricing breakdown"""
        # Extract product information
        product_data = await self._extract_product_for_analysis(message.content)

        # Generate detailed cost analysis
        cost_analysis = await self._analyze_profit_margin(
            product_category=product_data.get("product_category"),
            target_price=product_data.get("target_price"),
        )

        # Format response
        response = self._format_cost_analysis_response(cost_analysis)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "cost_analysis": cost_analysis,
                "product_category": product_data.get("product_category"),
                "profit_margin": cost_analysis.get("profit_margin", 0),
            },
        )

    async def _extract_product_for_analysis(self, content: str) -> Dict[str, Any]:
        """Extract product information for cost analysis"""
        # Simplified extraction
        product_data = {"product_category": "office_paper", "target_price": None}

        # Check for product category
        if "premium" in content.lower():
            product_data["product_category"] = "specialty_paper"
        elif "eco" in content.lower():
            product_data["product_category"] = "eco_paper"
        elif "custom" in content.lower():
            product_data["product_category"] = "custom_paper"

        # Try to extract target price
        import re

        price_matches = re.findall(r"\$(\d+(?:\.\d+)?)", content)
        if price_matches:
            try:
                product_data["target_price"] = float(price_matches[0])
            except:
                pass

        return product_data

    async def _analyze_profit_margin(
        self, product_category: str, target_price: float = None, **kwargs
    ) -> Dict[str, Any]:
        """Analyze profit margin for product"""
        try:
            # Get cost components
            components = self.cost_components.get(
                product_category, self.cost_components["office_paper"]
            )

            # Get base cost
            base_cost_data = await self.pricing_repo.get_base_cost(product_category)
            base_cost = base_cost_data.get("cost", 30.00) if base_cost_data else 30.00

            # Calculate component costs
            cost_breakdown = {}
            total_cost = 0

            for component, percentage in components.items():
                if component != "profit_margin":
                    component_cost = base_cost * percentage
                    cost_breakdown[component] = {
                        "percentage": percentage * 100,
                        "cost": round(component_cost, 2),
                    }
                    total_cost += component_cost

            # Calculate current price
            current_price = await self._calculate_base_price(
                product_category, components
            )

            # Use target price if provided, otherwise use current price
            analysis_price = target_price if target_price else current_price

            # Calculate profit margin
            profit = analysis_price - total_cost
            profit_margin = (profit / analysis_price * 100) if analysis_price > 0 else 0

            # Analyze margin health
            margin_health = (
                "healthy"
                if profit_margin >= 20
                else (
                    "adequate"
                    if profit_margin >= 10
                    else "low" if profit_margin >= 5 else "critical"
                )
            )

            # Generate recommendations
            recommendations = self._generate_margin_recommendations(
                profit_margin, cost_breakdown
            )

            return {
                "product_category": product_category,
                "base_cost": round(base_cost, 2),
                "total_cost": round(total_cost, 2),
                "analysis_price": round(analysis_price, 2),
                "profit_amount": round(profit, 2),
                "profit_margin": round(profit_margin, 2),
                "margin_health": margin_health,
                "cost_breakdown": cost_breakdown,
                "recommendations": recommendations,
                "target_price_achievable": profit_margin >= 5,  # Minimum 5% margin
            }

        except Exception as e:
            logger.error(f"Profit margin analysis failed: {e}")
            return {"error": str(e)}

    def _generate_margin_recommendations(
        self, profit_margin: float, cost_breakdown: Dict[str, Any]
    ) -> List[str]:
        """Generate recommendations based on profit margin"""
        recommendations = []

        if profit_margin < 5:
            recommendations.append(
                "URGENT: Margin below minimum threshold (5%). Consider price increase or cost reduction."
            )
            recommendations.append(
                "Review raw material costs for savings opportunities"
            )
            recommendations.append("Evaluate manufacturing efficiency")
        elif profit_margin < 10:
            recommendations.append(
                "Margin is low. Consider optimizing costs or adding value to justify higher price."
            )
            recommendations.append("Review logistics and overhead costs")
        elif profit_margin < 20:
            recommendations.append(
                "Margin is adequate. Maintain current pricing strategy."
            )
            recommendations.append("Monitor cost components for increases")
        else:
            recommendations.append(
                "Margin is healthy. Consider investing in quality improvements or marketing."
            )
            recommendations.append("Evaluate competitive positioning")

        # Cost-specific recommendations
        high_cost_components = []
        for component, data in cost_breakdown.items():
            if data.get("percentage", 0) > 40:  # Component > 40% of cost
                high_cost_components.append(component)

        if high_cost_components:
            recommendations.append(
                f"High cost components: {', '.join(high_cost_components)}. Consider optimization."
            )

        return recommendations[:5]

    def _format_cost_analysis_response(self, cost_analysis: Dict[str, Any]) -> str:
        """Format cost analysis as readable response"""
        if "error" in cost_analysis:
            return f"I apologize, but I encountered an error analyzing costs: {cost_analysis['error']}"

        response = f"""COST ANALYSIS: {cost_analysis.get('product_category', 'Product').replace('_', ' ').title()}

MARGIN HEALTH: {cost_analysis.get('margin_health', 'Unknown').upper()}
Profit Margin: {cost_analysis.get('profit_margin', 0):.1f}%

COST BREAKDOWN:
"""

        breakdown = cost_analysis.get("cost_breakdown", {})
        for component, data in breakdown.items():
            response += f"• {component.replace('_', ' ').title()}: {data.get('percentage', 0):.1f}% (${data.get('cost', 0):.2f})\n"

        response += f"""
PRICING SUMMARY:
Total Cost: ${cost_analysis.get('total_cost', 0):.2f}
Analysis Price: ${cost_analysis.get('analysis_price', 0):.2f}
Profit Amount: ${cost_analysis.get('profit_amount', 0):.2f}

RECOMMENDATIONS:
"""

        for i, rec in enumerate(cost_analysis.get("recommendations", []), 1):
            response += f"{i}. {rec}\n"

        target_achievable = cost_analysis.get("target_price_achievable", False)
        response += f"\nTarget Price Achievable: {'Yes' if target_achievable else 'No'}"

        return response

    async def _handle_promotional_pricing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle promotional pricing request"""
        # Extract promotion details
        promotion_data = await self._extract_promotion_details(message.content)

        # Generate promotional pricing
        promotion = await self._apply_promotional_pricing(
            product_category=promotion_data.get("product_category"),
            promotion_type=promotion_data.get("promotion_type"),
            duration=promotion_data.get("duration"),
        )

        # Format response
        response = self._format_promotion_response(promotion)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "promotion_details": promotion,
                "promotion_type": promotion_data.get("promotion_type"),
                "discount_percentage": promotion.get("discount_percentage", 0),
            },
        )

    async def _extract_promotion_details(self, content: str) -> Dict[str, Any]:
        """Extract promotion details"""
        # Simplified extraction
        promotion_data = {
            "product_category": "office_paper",
            "promotion_type": "seasonal",
            "duration": 30,  # days
        }

        # Determine promotion type
        content_lower = content.lower()

        if "clearance" in content_lower or "closeout" in content_lower:
            promotion_data["promotion_type"] = "clearance"
        elif "introductory" in content_lower or "new" in content_lower:
            promotion_data["promotion_type"] = "introductory"
        elif "bundle" in content_lower or "package" in content_lower:
            promotion_data["promotion_type"] = "bundle"
        elif "flash" in content_lower or "limited" in content_lower:
            promotion_data["promotion_type"] = "flash_sale"

        # Extract duration
        import re

        duration_matches = re.findall(
            r"\b(\d+)\s*(?:day|week|month)s?\b", content_lower
        )
        if duration_matches:
            duration = int(duration_matches[0])
            if "week" in content_lower:
                duration *= 7
            elif "month" in content_lower:
                duration *= 30
            promotion_data["duration"] = min(duration, 90)  # Cap at 90 days

        return promotion_data

    async def _apply_promotional_pricing(
        self, product_category: str, promotion_type: str, duration: int, **kwargs
    ) -> Dict[str, Any]:
        """Apply promotional pricing"""
        # Get base price
        base_price = await self._calculate_base_price(
            product_category, self.cost_components.get(product_category)
        )

        # Determine discount based on promotion type
        promotion_discounts = {
            "seasonal": 0.15,  # 15%
            "clearance": 0.25,  # 25%
            "introductory": 0.20,  # 20%
            "bundle": 0.30,  # 30%
            "flash_sale": 0.40,  # 40%
            "loyalty": 0.10,  # 10%
        }

        discount = promotion_discounts.get(promotion_type, 0.10)

        # Calculate promotional price
        promotional_price = base_price * (1 - discount)

        # Ensure minimum margin
        min_margin = 0.05  # 5% minimum margin
        cost = base_price * 0.7  # Assume 70% cost (simplified)

        if (promotional_price - cost) / promotional_price < min_margin:
            # Adjust discount to maintain minimum margin
            max_discount = 1 - (cost / promotional_price * (1 + min_margin))
            discount = min(discount, max_discount)
            promotional_price = base_price * (1 - discount)

        # Calculate impact
        impact_per_unit = base_price - promotional_price

        return {
            "product_category": product_category,
            "promotion_type": promotion_type,
            "duration_days": duration,
            "base_price": round(base_price, 2),
            "discount_percentage": round(discount * 100, 1),
            "promotional_price": round(promotional_price, 2),
            "discount_amount": round(base_price - promotional_price, 2),
            "minimum_margin_maintained": True,
            "impact_analysis": {
                "per_unit_discount": round(impact_per_unit, 2),
                "estimated_increase_sales": self._estimate_sales_increase(discount),
                "breakeven_volume": self._calculate_breakeven_volume(
                    impact_per_unit, discount
                ),
            },
            "terms": self._get_promotion_terms(promotion_type, duration),
            "valid_from": datetime.now().isoformat(),
            "valid_until": (datetime.now() + timedelta(days=duration)).isoformat(),
        }

    def _estimate_sales_increase(self, discount: float) -> str:
        """Estimate sales increase from discount"""
        # Simplified estimation
        if discount >= 0.30:
            return "50-75% increase expected"
        elif discount >= 0.20:
            return "30-50% increase expected"
        elif discount >= 0.10:
            return "15-30% increase expected"
        else:
            return "5-15% increase expected"

    def _calculate_breakeven_volume(
        self, discount_per_unit: float, discount_percentage: float
    ) -> Dict[str, Any]:
        """Calculate breakeven volume for promotion"""
        # Simplified calculation
        base_volume = 100  # Assume 100 units baseline

        # Estimate required volume increase to maintain revenue
        # Revenue = Price * Volume
        # For same revenue: P1*V1 = P2*V2
        # V2 = (P1/P2) * V1

        required_volume = base_volume / (1 - discount_percentage)
        volume_increase = required_volume - base_volume
        increase_percentage = (volume_increase / base_volume) * 100

        return {
            "base_volume": base_volume,
            "required_volume": round(required_volume, 1),
            "volume_increase": round(volume_increase, 1),
            "increase_percentage": round(increase_percentage, 1),
            "breakeven_achievable": increase_percentage
            <= 100,  # Assume doubling volume is achievable
        }

    def _get_promotion_terms(self, promotion_type: str, duration: int) -> List[str]:
        """Get promotion terms and conditions"""
        base_terms = [
            f"Promotion valid for {duration} days",
            "Limited to stock on hand",
            "Cannot be combined with other offers",
            "Minimum purchase may apply",
        ]

        type_specific = {
            "clearance": ["Final sale, no returns", "While supplies last"],
            "introductory": ["For new customers only", "One per customer"],
            "bundle": [
                "Specific product combinations only",
                "Limited time bundle pricing",
            ],
            "flash_sale": ["24-48 hour duration", "Limited quantities"],
        }

        additional = type_specific.get(promotion_type, [])
        return base_terms + additional

    def _format_promotion_response(self, promotion: Dict[str, Any]) -> str:
        """Format promotion response"""
        response = f"""PROMOTIONAL PRICING: {promotion.get('product_category', 'Product').replace('_', ' ').title()}

PROMOTION TYPE: {promotion.get('promotion_type', 'Seasonal').replace('_', ' ').title()}
Valid: {promotion.get('duration_days', 30)} days

PRICING:
Regular Price: ${promotion.get('base_price', 0):.2f}
Discount: {promotion.get('discount_percentage', 0):.1f}%
Promotional Price: ${promotion.get('promotional_price', 0):.2f}
You Save: ${promotion.get('discount_amount', 0):.2f} per unit

IMPACT ANALYSIS:
• {promotion.get('impact_analysis', {}).get('estimated_increase_sales', 'Moderate sales increase')}
• Breakeven: {promotion.get('impact_analysis', {}).get('breakeven_volume', {}).get('increase_percentage', 0):.1f}% volume increase required

TERMS & CONDITIONS:
"""

        for term in promotion.get("terms", []):
            response += f"• {term}\n"

        response += (
            f"\nPromotion valid until: {promotion.get('valid_until', '30 days')}"
        )

        return response

    async def _handle_pricing_strategy(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle pricing strategy request"""
        # Extract strategy requirements
        strategy_data = await self._extract_strategy_requirements(message.content)

        # Generate optimized pricing strategy
        strategy = await self._optimize_pricing_strategy(
            product_category=strategy_data.get("product_category"),
            business_goal=strategy_data.get("business_goal"),
            market_conditions=strategy_data.get("market_conditions"),
        )

        # Format response
        response = self._format_strategy_response(strategy)

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "pricing_strategy": strategy,
                "strategy_type": strategy.get("recommended_strategy"),
                "expected_impact": strategy.get("expected_impact", {}),
            },
        )

    async def _extract_strategy_requirements(self, content: str) -> Dict[str, Any]:
        """Extract strategy requirements"""
        # Simplified extraction
        strategy_data = {
            "product_category": "office_paper",
            "business_goal": "profit_maximization",
            "market_conditions": "stable",
        }

        content_lower = content.lower()

        # Determine business goal
        if "market share" in content_lower or "grow" in content_lower:
            strategy_data["business_goal"] = "market_share_growth"
        elif "profit" in content_lower or "margin" in content_lower:
            strategy_data["business_goal"] = "profit_maximization"
        elif "clear" in content_lower or "inventory" in content_lower:
            strategy_data["business_goal"] = "inventory_reduction"

        # Determine market conditions
        if "competitive" in content_lower or "intense" in content_lower:
            strategy_data["market_conditions"] = "competitive"
        elif "slow" in content_lower or "weak" in content_lower:
            strategy_data["market_conditions"] = "slow"
        elif "growing" in content_lower or "strong" in content_lower:
            strategy_data["market_conditions"] = "growing"

        return strategy_data

    async def _optimize_pricing_strategy(
        self,
        product_category: str,
        business_goal: str,
        market_conditions: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """Optimize pricing strategy"""
        # Analyze current position
        current_analysis = await self._analyze_profit_margin(product_category)

        # Get competitive analysis
        competitive = await self._compare_competitive_pricing(product_category)

        # Determine optimal strategy
        strategy_matrix = {
            ("profit_maximization", "stable"): "value_based",
            ("profit_maximization", "competitive"): "differentiated",
            ("profit_maximization", "slow"): "premium_niche",
            ("profit_maximization", "growing"): "value_based",
            ("market_share_growth", "stable"): "penetration",
            ("market_share_growth", "competitive"): "aggressive_penetration",
            ("market_share_growth", "slow"): "selective_discounting",
            ("market_share_growth", "growing"): "growth_aligned",
            ("inventory_reduction", "stable"): "promotional",
            ("inventory_reduction", "competitive"): "clearance",
            ("inventory_reduction", "slow"): "aggressive_clearance",
            ("inventory_reduction", "growing"): "selective_promotion",
        }

        recommended_strategy = strategy_matrix.get(
            (business_goal, market_conditions), "value_based"
        )

        # Generate strategy details
        strategy_details = self._get_strategy_details(recommended_strategy)

        # Calculate expected impact
        expected_impact = self._calculate_expected_impact(
            current_analysis.get("profit_margin", 0),
            recommended_strategy,
            market_conditions,
        )

        # Generate implementation plan
        implementation = self._generate_implementation_plan(
            recommended_strategy, product_category
        )

        return {
            "product_category": product_category,
            "business_goal": business_goal,
            "market_conditions": market_conditions,
            "current_margin": current_analysis.get("profit_margin", 0),
            "competitive_position": competitive.get("pricing_analysis", {}).get(
                "positioning"
            ),
            "recommended_strategy": recommended_strategy,
            "strategy_details": strategy_details,
            "expected_impact": expected_impact,
            "implementation_plan": implementation,
            "monitoring_metrics": self._get_strategy_metrics(recommended_strategy),
            "risk_assessment": self._assess_strategy_risks(
                recommended_strategy, market_conditions
            ),
        }

    def _get_strategy_details(self, strategy: str) -> Dict[str, Any]:
        """Get details for pricing strategy"""
        strategies = {
            "value_based": {
                "description": "Price based on perceived customer value",
                "key_principle": "Charge what customers are willing to pay based on benefits",
                "pricing_range": "Premium to market average",
                "best_for": "Differentiated products with clear value proposition",
            },
            "penetration": {
                "description": "Set low initial price to gain market share",
                "key_principle": "Sacrifice margin for volume and market position",
                "pricing_range": "Below market average",
                "best_for": "New market entry or competitive markets",
            },
            "premium_niche": {
                "description": "High price targeting specific customer segments",
                "key_principle": "Focus on quality and exclusivity over volume",
                "pricing_range": "Significantly above market average",
                "best_for": "Specialty products with loyal customer base",
            },
            "aggressive_penetration": {
                "description": "Very low prices to quickly capture market share",
                "key_principle": "Maximum volume at minimum sustainable margin",
                "pricing_range": "Well below market average",
                "best_for": "Highly competitive markets with price-sensitive customers",
            },
        }

        return strategies.get(strategy, strategies["value_based"])

    def _calculate_expected_impact(
        self, current_margin: float, strategy: str, market_conditions: str
    ) -> Dict[str, Any]:
        """Calculate expected impact of strategy"""
        # Simplified impact modeling
        impact_models = {
            "value_based": {
                "margin_change": +2.0,  # +2% margin
                "volume_change": -5.0,  # -5% volume
                "revenue_change": +10.0,  # +10% revenue
            },
            "penetration": {
                "margin_change": -5.0,
                "volume_change": +25.0,
                "revenue_change": +15.0,
            },
            "premium_niche": {
                "margin_change": +5.0,
                "volume_change": -15.0,
                "revenue_change": +5.0,
            },
            "aggressive_penetration": {
                "margin_change": -8.0,
                "volume_change": +40.0,
                "revenue_change": +20.0,
            },
        }

        model = impact_models.get(strategy, impact_models["value_based"])

        # Adjust based on market conditions
        condition_multipliers = {
            "growing": 1.2,
            "stable": 1.0,
            "slow": 0.8,
            "competitive": 0.9,
        }

        multiplier = condition_multipliers.get(market_conditions, 1.0)

        return {
            "expected_margin": round(
                current_margin + model["margin_change"] * multiplier, 1
            ),
            "expected_volume_change": round(model["volume_change"] * multiplier, 1),
            "expected_revenue_change": round(model["revenue_change"] * multiplier, 1),
            "time_to_impact": "3-6 months",
            "key_drivers": self._get_impact_drivers(strategy),
        }

    def _get_impact_drivers(self, strategy: str) -> List[str]:
        """Get key impact drivers for strategy"""
        drivers = {
            "value_based": [
                "Customer perceived value",
                "Quality differentiation",
                "Brand strength",
            ],
            "penetration": ["Price sensitivity", "Market size", "Competitor response"],
            "premium_niche": [
                "Target segment size",
                "Exclusivity perception",
                "Quality delivery",
            ],
            "aggressive_penetration": [
                "Cost structure",
                "Volume capacity",
                "Market saturation",
            ],
        }
        return drivers.get(
            strategy, ["Market conditions", "Competitive response", "Execution quality"]
        )

    def _generate_implementation_plan(
        self, strategy: str, product_category: str
    ) -> List[Dict[str, Any]]:
        """Generate implementation plan for strategy"""
        plans = {
            "value_based": [
                {
                    "phase": 1,
                    "task": "Conduct customer value research",
                    "duration": "2 weeks",
                },
                {
                    "phase": 1,
                    "task": "Identify key value drivers",
                    "duration": "1 week",
                },
                {
                    "phase": 2,
                    "task": "Develop value communication materials",
                    "duration": "3 weeks",
                },
                {
                    "phase": 2,
                    "task": "Train sales team on value proposition",
                    "duration": "1 week",
                },
                {"phase": 3, "task": "Implement new pricing", "duration": "2 weeks"},
                {
                    "phase": 4,
                    "task": "Monitor customer response and adjust",
                    "duration": "Ongoing",
                },
            ],
            "penetration": [
                {
                    "phase": 1,
                    "task": "Analyze competitor pricing",
                    "duration": "1 week",
                },
                {
                    "phase": 1,
                    "task": "Determine penetration price point",
                    "duration": "1 week",
                },
                {"phase": 2, "task": "Prepare volume capacity", "duration": "2 weeks"},
                {"phase": 2, "task": "Develop launch marketing", "duration": "2 weeks"},
                {"phase": 3, "task": "Execute market entry", "duration": "1 week"},
                {
                    "phase": 4,
                    "task": "Monitor market share growth",
                    "duration": "Ongoing",
                },
            ],
        }

        return plans.get(
            strategy,
            [
                {"phase": 1, "task": "Develop strategy details", "duration": "2 weeks"},
                {"phase": 2, "task": "Prepare implementation", "duration": "2 weeks"},
                {"phase": 3, "task": "Execute strategy", "duration": "1 week"},
                {"phase": 4, "task": "Monitor and adjust", "duration": "Ongoing"},
            ],
        )

    def _get_strategy_metrics(self, strategy: str) -> List[str]:
        """Get monitoring metrics for strategy"""
        metrics = {
            "value_based": [
                "Customer perceived value score",
                "Price premium achieved",
                "Customer retention rate",
            ],
            "penetration": [
                "Market share growth",
                "New customer acquisition",
                "Volume growth rate",
            ],
            "premium_niche": [
                "Target segment penetration",
                "Premium price acceptance",
                "Customer satisfaction",
            ],
            "aggressive_penetration": [
                "Market share change",
                "Volume growth",
                "Competitor response intensity",
            ],
        }
        return metrics.get(
            strategy, ["Revenue growth", "Profit margin", "Market share"]
        )

    def _assess_strategy_risks(
        self, strategy: str, market_conditions: str
    ) -> Dict[str, Any]:
        """Assess risks for pricing strategy"""
        base_risks = {
            "value_based": {
                "risk_level": "medium",
                "key_risks": [
                    "Value perception gap",
                    "Competitor value matching",
                    "Economic downturn",
                ],
                "mitigations": [
                    "Continuous value research",
                    "Differentiation reinforcement",
                    "Flexible pricing",
                ],
            },
            "penetration": {
                "risk_level": "high",
                "key_risks": ["Price wars", "Margin erosion", "Brand devaluation"],
                "mitigations": [
                    "Clear exit strategy",
                    "Cost control",
                    "Value communication",
                ],
            },
            "premium_niche": {
                "risk_level": "medium",
                "key_risks": [
                    "Segment size limitations",
                    "Competitor niche entry",
                    "Economic sensitivity",
                ],
                "mitigations": [
                    "Segment expansion",
                    "Continuous innovation",
                    "Loyalty programs",
                ],
            },
            "aggressive_penetration": {
                "risk_level": "very_high",
                "key_risks": [
                    "Severe price wars",
                    "Unsustainable margins",
                    "Brand damage",
                ],
                "mitigations": [
                    "Strict cost control",
                    "Volume guarantees",
                    "Exit contingency",
                ],
            },
        }

        risk_assessment = base_risks.get(strategy, base_risks["value_based"])

        # Adjust for market conditions
        condition_risk_adjustments = {
            "growing": -0.5,  # Lower risk
            "stable": 0.0,  # No change
            "slow": +0.5,  # Higher risk
            "competitive": +1.0,  # Much higher risk
        }

        adjustment = condition_risk_adjustments.get(market_conditions, 0.0)

        # Translate risk level
        risk_levels = {"very_low": 1, "low": 2, "medium": 3, "high": 4, "very_high": 5}
        current_level = risk_levels.get(risk_assessment["risk_level"], 3)
        adjusted_level = min(max(current_level + adjustment, 1), 5)

        # Convert back to text
        level_text = {v: k for k, v in risk_levels.items()}[adjusted_level]

        risk_assessment["adjusted_risk_level"] = level_text
        risk_assessment["market_condition_impact"] = market_conditions

        return risk_assessment

    def _format_strategy_response(self, strategy: Dict[str, Any]) -> str:
        """Format strategy response"""
        details = strategy.get("strategy_details", {})
        impact = strategy.get("expected_impact", {})
        risks = strategy.get("risk_assessment", {})

        response = f"""PRICING STRATEGY RECOMMENDATION

PRODUCT: {strategy.get('product_category', 'Product').replace('_', ' ').title()}
BUSINESS GOAL: {strategy.get('business_goal', 'Goal').replace('_', ' ').title()}
MARKET CONDITIONS: {strategy.get('market_conditions', 'Stable').title()}

RECOMMENDED STRATEGY: {strategy.get('recommended_strategy', 'Value Based').replace('_', ' ').title()}

STRATEGY DETAILS:
Description: {details.get('description', 'No description')}
Key Principle: {details.get('key_principle', 'N/A')}
Pricing Range: {details.get('pricing_range', 'N/A')}
Best For: {details.get('best_for', 'N/A')}

EXPECTED IMPACT:
Expected Margin: {impact.get('expected_margin', 0):.1f}%
Volume Change: {impact.get('expected_volume_change', 0):+.1f}%
Revenue Change: {impact.get('expected_revenue_change', 0):+.1f}%
Time to Impact: {impact.get('time_to_impact', 'Unknown')}

Key Drivers: {', '.join(impact.get('key_drivers', []))}

RISK ASSESSMENT:
Risk Level: {risks.get('adjusted_risk_level', 'Medium').replace('_', ' ').title()}
Key Risks: {', '.join(risks.get('key_risks', ['Unknown']))}

IMPLEMENTATION PLAN:
"""

        for step in strategy.get("implementation_plan", []):
            response += f"Phase {step.get('phase')}: {step.get('task')} ({step.get('duration')})\n"

        response += (
            f"\nMONITORING METRICS: {', '.join(strategy.get('monitoring_metrics', []))}"
        )

        return response

    async def _handle_general_pricing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle general pricing inquiry"""
        # Generate informative response about pricing
        response = """I'm the Pricing Strategy Specialist for Beaver's Choice Paper Company. I can help you with:

1. **Custom Quotes** - Get detailed pricing for specific products and quantities
2. **Volume Discounts** - Pricing for bulk orders and corporate accounts
3. **Competitive Analysis** - Compare our pricing with competitors
4. **Pricing Strategy** - Recommendations for optimal pricing approach
5. **Cost Analysis** - Detailed breakdown of pricing components
6. **Promotional Pricing** - Special offers and limited-time discounts

What specific pricing information would you like to discuss?"""

        return Message(
            sender_role=self.role,
            content=response,
            metadata={
                "pricing_services_offered": [
                    "quotes",
                    "volume_pricing",
                    "competitive_analysis",
                    "strategy",
                    "cost_analysis",
                    "promotions",
                ]
            },
        )

    async def _calculate_total_cost_ownership(
        self, product_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Calculate total cost of ownership"""
        try:
            # Extract product information
            product_category = product_data.get("product_category", "office_paper")
            quantity = product_data.get("quantity", 1)
            usage_period = product_data.get("usage_period", 12)  # months

            # Get base price
            base_price = await self._calculate_base_price(
                product_category, self.cost_components.get(product_category)
            )

            # Calculate direct costs
            direct_costs = {
                "purchase_price": base_price * quantity,
                "shipping_cost": self._calculate_shipping_cost(
                    base_price * quantity, "standard"
                ),
                "taxes": (base_price * quantity) * 0.08,  # 8% tax
            }

            # Calculate indirect costs (simplified)
            indirect_costs = {
                "storage_cost": (base_price * quantity) * 0.02,  # 2% storage
                "handling_cost": (base_price * quantity) * 0.01,  # 1% handling
                "waste_cost": (base_price * quantity) * 0.03,  # 3% waste
                "downtime_cost": (base_price * quantity) * 0.05,  # 5% downtime
            }

            # Calculate value benefits
            value_benefits = {
                "quality_benefit": (base_price * quantity)
                * 0.10,  # 10% quality benefit
                # 8% reliability
                "reliability_benefit": (base_price * quantity) * 0.08,
                # 5% support
                "support_benefit": (base_price * quantity) * 0.05,
            }

            # Calculate totals
            total_direct = sum(direct_costs.values())
            total_indirect = sum(indirect_costs.values())
            total_benefits = sum(value_benefits.values())

            total_cost = total_direct + total_indirect
            net_cost = total_cost - total_benefits
            cost_per_month = net_cost / usage_period

            return {
                "product_category": product_category,
                "quantity": quantity,
                "usage_period_months": usage_period,
                "cost_breakdown": {
                    "direct_costs": {k: round(v, 2) for k, v in direct_costs.items()},
                    "indirect_costs": {
                        k: round(v, 2) for k, v in indirect_costs.items()
                    },
                    "value_benefits": {
                        k: round(v, 2) for k, v in value_benefits.items()
                    },
                },
                "totals": {
                    "total_direct_cost": round(total_direct, 2),
                    "total_indirect_cost": round(total_indirect, 2),
                    "total_benefits": round(total_benefits, 2),
                    "total_cost_of_ownership": round(total_cost, 2),
                    "net_cost_of_ownership": round(net_cost, 2),
                    "monthly_cost": round(cost_per_month, 2),
                },
                "analysis": {
                    "benefit_cost_ratio": (
                        round(total_benefits / total_cost, 2) if total_cost > 0 else 0
                    ),
                    "indirect_cost_percentage": (
                        round((total_indirect / total_cost * 100), 1)
                        if total_cost > 0
                        else 0
                    ),
                    "recommendation": self._generate_tco_recommendation(
                        net_cost, base_price * quantity
                    ),
                },
            }

        except Exception as e:
            logger.error(f"TCO calculation failed: {e}")
            return {"error": str(e)}

    def _generate_tco_recommendation(
        self, net_cost: float, purchase_price: float
    ) -> str:
        """Generate TCO recommendation"""
        tco_ratio = net_cost / purchase_price if purchase_price > 0 else 1

        if tco_ratio < 1.2:
            return "Excellent TCO. Purchase price represents good value considering total costs."
        elif tco_ratio < 1.5:
            return "Good TCO. Consider optimizing indirect costs for better value."
        elif tco_ratio < 2.0:
            return "Moderate TCO. Review cost components and consider alternatives."
        else:
            return "High TCO. Significant hidden costs. Consider alternative suppliers or products."

    async def _validate_pricing_compliance(
        self, pricing_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Validate pricing against policies and regulations"""
        try:
            violations = []
            warnings = []
            passed_checks = []

            # Check minimum margin
            cost = pricing_data.get("cost", 0)
            price = pricing_data.get("price", 0)

            if cost > 0:
                margin = (price - cost) / price
                if margin < 0.05:  # Below 5% minimum
                    violations.append(
                        f"Margin below minimum: {margin:.1%} (minimum 5%)"
                    )
                elif margin < 0.10:  # Below 10% target
                    warnings.append(f"Margin below target: {margin:.1%} (target 10%)")
                else:
                    passed_checks.append(f"Margin acceptable: {margin:.1%}")

            # Check volume discount consistency
            quantity = pricing_data.get("quantity", 1)
            discount = pricing_data.get("discount", 0)

            expected_discount = await self._calculate_volume_discount(
                quantity, pricing_data.get("product_category", "office_paper")
            )
            expected_rate = expected_discount.get("discount_percentage", 0) / 100

            if discount > expected_rate + 0.05:  # More than 5% above expected
                violations.append(
                    f"Discount excessive: {discount:.1%} (expected: {expected_rate:.1%})"
                )
            elif discount > expected_rate:
                warnings.append(
                    f"Discount above guidelines: {discount:.1%} (guideline: {expected_rate:.1%})"
                )
            else:
                passed_checks.append(f"Discount within guidelines: {discount:.1%}")

            # Check customer type restrictions
            customer_type = pricing_data.get("customer_type", "individual")
            if customer_type == "government" and discount > 0.15:
                violations.append(
                    f"Government discount exceeds limit: {discount:.1%} (max 15%)"
                )

            # Check promotional restrictions
            if pricing_data.get("promotional") and discount > 0.40:
                violations.append(
                    f"Promotional discount exceeds limit: {discount:.1%} (max 40%)"
                )

            # Overall compliance status
            is_compliant = len(violations) == 0

            return {
                "is_compliant": is_compliant,
                "violations": violations,
                "warnings": warnings,
                "passed_checks": passed_checks,
                "recommended_actions": self._generate_compliance_actions(
                    violations, warnings
                ),
                "approval_required": not is_compliant,
                "approval_level": (
                    "manager" if warnings else "director" if violations else "none"
                ),
            }

        except Exception as e:
            logger.error(f"Pricing compliance check failed: {e}")
            return {"error": str(e)}

    def _generate_compliance_actions(
        self, violations: List[str], warnings: List[str]
    ) -> List[str]:
        """Generate compliance actions"""
        actions = []

        if violations:
            actions.append("Immediate pricing adjustment required")
            actions.append("Management approval needed before proceeding")

        if warnings:
            actions.append("Review pricing against guidelines")
            actions.append("Document justification for deviations")

        if not violations and not warnings:
            actions.append("Pricing compliant - proceed with quote")

        return actions

    def get_pricing_performance(self) -> Dict[str, Any]:
        """Get pricing performance metrics"""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.name,
            "quotes_generated": self.metrics.get("quotes_generated", 0),
            "average_discount": self.metrics.get("average_discount", 0),
            "compliance_rate": self.metrics.get("compliance_rate", 100),
            "competitive_analyses": self.metrics.get("competitive_analyses", 0),
            "strategy_recommendations": self.metrics.get("strategy_recommendations", 0),
        }
