# src/agents/sales/negotiation_agent.py
import json
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.calculator_tools import CalculatorTools
from src.agents.tools.validation_tools import ValidationTools
from src.config import get_logger
from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.sales_repository import SalesRepository
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class NegotiationPhase(str, Enum):
    PREPARATION = "preparation"
    OPENING = "opening"
    BARGAINING = "bargaining"
    CLOSING = "closing"
    POST_NEGOTIATION = "post_negotiation"


class NegotiationStyle(str, Enum):
    COLLABORATIVE = "collaborative"
    COMPETITIVE = "competitive"
    ACCOMMODATING = "accommodating"
    AVOIDING = "avoiding"
    COMPROMISING = "compromising"


class NegotiationAgent(SpecializedAgent):
    """Specialized agent for sales negotiations and deal structuring"""

    def __init__(
        self,
        sales_repo: SalesRepository = None,
        customer_repo: CustomerRepository = None,
    ):
        super().__init__(
            role=AgentRole.NEGOTIATION,
            name="Negotiation Specialist",
            description="Handles sales negotiations, deal structuring, and conflict resolution",
            capabilities=[
                "negotiation_strategy",
                "deal_structuring",
                "conflict_resolution",
                "concession_planning",
                "batna_analysis",
                "value_creation",
                "relationship_building",
                "persuasion_techniques",
                "contract_negotiation",
            ],
        )

        self.sales_repo = sales_repo or SalesRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.calc_tools = CalculatorTools()
        self.validation_tools = ValidationTools()

        # Active negotiations
        self.active_negotiations: Dict[str, Dict[str, Any]] = {}

        # Negotiation frameworks
        self.negotiation_frameworks = self._load_negotiation_frameworks()

        # Concession strategies
        self.concession_strategies = self._load_concession_strategies()

        # Initialize negotiation tools
        self._initialize_negotiation_tools()

        # Enhanced system prompt
        self.system_prompt = self._negotiation_system_prompt()

    def _negotiation_system_prompt(self) -> str:
        """Negotiation-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are a Negotiation Specialist for Beaver's Choice Paper Company with expertise in win-win deal making.

NEGOTIATION PRINCIPLES:
1. Prepare Thoroughly: Know your BATNA, reservation price, and ZOPA
2. Build Relationships: Focus on long-term partnerships
3. Create Value: Expand the pie before dividing it
4. Communicate Clearly: Active listening and clear articulation
5. Be Creative: Look for trade-offs and package deals

NEGOTIATION FRAMEWORKS:
1. Harvard Principles: Separate people from problem, focus on interests not positions
2. Getting to Yes: Invent options for mutual gain, use objective criteria
3. SPIN Selling: Situation, Problem, Implication, Need-payoff questions
4. Value-Based Selling: Focus on total value, not just price

CONCESSION STRATEGIES:
• Start with small, reversible concessions
• Never make unilateral concessions
• Use "if-then" conditional concessions
• Trade concessions of unequal value
• Maintain walk-away power (BATNA)

Always aim for win-win outcomes that create long-term customer relationships.
        """

    def _load_negotiation_frameworks(self) -> Dict[str, Dict[str, Any]]:
        """Load negotiation frameworks"""
        return {
            "harvard_principles": {
                "description": "Seven Elements of Negotiation from Harvard",
                "elements": [
                    "Interests: Understand underlying needs",
                    "Options: Generate possibilities for mutual gain",
                    "Alternatives: Know your BATNA",
                    "Legitimacy: Use objective criteria",
                    "Communication: Effective dialogue",
                    "Relationship: Build for future",
                    "Commitment: Clear, implementable agreements",
                ],
            },
            "getting_to_yes": {
                "description": "Principled negotiation approach",
                "principles": [
                    "Separate people from the problem",
                    "Focus on interests, not positions",
                    "Invent options for mutual gain",
                    "Insist on using objective criteria",
                ],
            },
            "spin_selling": {
                "description": "Question-based negotiation",
                "question_types": [
                    "Situation: Understand current context",
                    "Problem: Identify pain points",
                    "Implication: Explore consequences",
                    "Need-payoff: Link solution to benefits",
                ],
            },
            "value_based": {
                "description": "Focus on total value creation",
                "components": [
                    "Quantify business impact",
                    "Calculate ROI and payback",
                    "Identify intangible benefits",
                    "Build value throughout negotiation",
                ],
            },
        }

    def _load_concession_strategies(self) -> Dict[str, Dict[str, Any]]:
        """Load concession strategies"""
        return {
            "reciprocal": {
                "description": "Trade concessions of equal value",
                "when_to_use": "When building trust and fairness",
                "example": "If you increase order size, we can improve payment terms",
            },
            "conditional": {
                "description": "Make concessions contingent on specific actions",
                "when_to_use": "When you need something in return",
                "example": "We can offer 5% discount if you sign a 12-month contract",
            },
            "packaged": {
                "description": "Bundle multiple concessions",
                "when_to_use": "When creating value through combinations",
                "example": "Package includes premium paper, expedited delivery, and extended warranty",
            },
            "goodwill": {
                "description": "Small, unilateral concessions to build relationship",
                "when_to_use": "Early in negotiation or for relationship building",
                "example": "We'll include free sample pack with your first order",
            },
            "final_offer": {
                "description": "Take-it-or-leave-it concession",
                "when_to_use": "When at reservation price or final round",
                "example": "This is our best and final offer: 10% discount with 6-month contract",
            },
        }

    def _initialize_negotiation_tools(self):
        """Initialize negotiation-specific tools"""
        self.add_tool(
            name="prepare_negotiation_strategy",
            tool_func=self._prepare_negotiation_strategy,
            description="Prepare comprehensive negotiation strategy with BATNA and ZOPA analysis",
        )

        self.add_tool(
            name="analyze_negotiation_stance",
            tool_func=self._analyze_negotiation_stance,
            description="Analyze counterpart's negotiation style and position",
        )

        self.add_tool(
            name="develop_concession_plan",
            tool_func=self._develop_concession_plan,
            description="Develop strategic concession plan with fallback positions",
        )

        self.add_tool(
            name="calculate_batna",
            tool_func=self._calculate_batna,
            description="Calculate Best Alternative to Negotiated Agreement (BATNA)",
        )

        self.add_tool(
            name="identify_zopa",
            tool_func=self._identify_zopa,
            description="Identify Zone of Possible Agreement (ZOPA)",
        )

        self.add_tool(
            name="structure_creative_deal",
            tool_func=self._structure_creative_deal,
            description="Structure creative deal packages with multiple variables",
        )

        self.add_tool(
            name="handle_objections",
            tool_func=self._handle_objections,
            description="Handle objections and counterarguments effectively",
        )

        self.add_tool(
            name="close_negotiation",
            tool_func=self._close_negotiation,
            description="Close negotiation with clear agreement and next steps",
        )

        self.add_tool(
            name="assess_negotiation_outcome",
            tool_func=self._assess_negotiation_outcome,
            description="Assess negotiation outcome and lessons learned",
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process negotiation requests"""
        try:
            self._update_state("processing")

            # Add negotiation context
            negotiation_context = {
                **(context or {}),
                "agent_type": "negotiation",
                "negotiation_phase": await self._determine_negotiation_phase(
                    message.content
                ),
            }

            # Check if this is part of existing negotiation
            negotiation_id = context.get("negotiation_id") if context else None
            if negotiation_id and negotiation_id in self.active_negotiations:
                negotiation_context["negotiation_data"] = self.active_negotiations[
                    negotiation_id
                ]

            # Process based on negotiation phase
            response = await self._process_by_negotiation_phase(
                message, negotiation_context
            )

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Negotiation agent error: {e}")
            self._update_state("error")
            return Message(
                content="I apologize, but I encountered an error during our negotiation. Let me regroup and get back to you with a clear proposal.",
                message_type="agent_response",
                sender_role=self.role,
                metadata={"error": str(e)},
            )

    async def _determine_negotiation_phase(self, content: str) -> NegotiationPhase:
        """Determine negotiation phase from content"""
        content_lower = content.lower()

        if any(
            word in content_lower
            for word in ["prepare", "research", "plan", "strategy"]
        ):
            return NegotiationPhase.PREPARATION
        elif any(
            word in content_lower for word in ["start", "begin", "opening", "initial"]
        ):
            return NegotiationPhase.OPENING
        elif any(
            word in content_lower
            for word in ["counter", "offer", "concession", "bargain"]
        ):
            return NegotiationPhase.BARGAINING
        elif any(
            word in content_lower
            for word in ["agree", "accept", "deal", "close", "final"]
        ):
            return NegotiationPhase.CLOSING
        elif any(
            word in content_lower
            for word in ["follow up", "implement", "review", "learn"]
        ):
            return NegotiationPhase.POST_NEGOTIATION
        else:
            return NegotiationPhase.PREPARATION

    async def _process_by_negotiation_phase(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Process message based on negotiation phase"""
        phase = context.get("negotiation_phase", NegotiationPhase.PREPARATION)

        if phase == NegotiationPhase.PREPARATION:
            return await self._handle_preparation(message, context)
        elif phase == NegotiationPhase.OPENING:
            return await self._handle_opening(message, context)
        elif phase == NegotiationPhase.BARGAINING:
            return await self._handle_bargaining(message, context)
        elif phase == NegotiationPhase.CLOSING:
            return await self._handle_closing(message, context)
        elif phase == NegotiationPhase.POST_NEGOTIATION:
            return await self._handle_post_negotiation(message, context)
        else:
            return await self._handle_preparation(message, context)

    async def _handle_preparation(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle negotiation preparation phase"""
        # Extract negotiation parameters
        negotiation_params = await self._extract_negotiation_parameters(
            message.content, context
        )

        # Prepare negotiation strategy
        strategy = await self._prepare_negotiation_strategy(negotiation_params)

        # Create negotiation record
        negotiation_id = f"NEG{datetime.now().strftime('%Y%m%d%H%M%S')}"

        self.active_negotiations[negotiation_id] = {
            "negotiation_id": negotiation_id,
            "started_at": datetime.now().isoformat(),
            "phase": NegotiationPhase.PREPARATION.value,
            "strategy": strategy,
            "parameters": negotiation_params,
            "offers_made": [],
            "offers_received": [],
            "concessions_made": [],
            "concessions_received": [],
        }

        # Format response
        response = self._format_preparation_response(strategy, negotiation_id)

        return Message(
            content=response,
            message_type="agent_response",
            sender_role=self.role,
            metadata={
                "negotiation_id": negotiation_id,
                "phase": NegotiationPhase.PREPARATION.value,
                "batna": strategy.get("batna_analysis", {}).get("our_batna"),
                "zopa": strategy.get("zopa_analysis", {}).get("zopa_range"),
                "reservation_price": strategy.get("targets", {}).get(
                    "reservation_price"
                ),
            },
        )

    async def _extract_negotiation_parameters(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract negotiation parameters"""
        # This would use NLP in production
        # Simplified extraction

        params = {
            "product_category": "office_paper",
            "quantity": 100,
            "customer_type": "corporate",
            "timeline": "standard",
            "key_issues": ["price", "delivery", "payment_terms"],
            "stakeholders": [],
        }

        # Extract quantity
        import re

        quantity_matches = re.findall(
            r"\b(\d+)\s*(?:reams?|cartons?|units?)\b", content.lower()
        )
        if quantity_matches:
            params["quantity"] = sum(int(q) for q in quantity_matches)

        # Extract key issues
        issue_keywords = {
            "price": ["price", "cost", "expensive", "budget"],
            "delivery": ["delivery", "shipping", "timeline", "when"],
            "payment_terms": ["payment", "terms", "credit", "net"],
            "quality": ["quality", "specifications", "standards"],
            "warranty": ["warranty", "guarantee", "support"],
        }

        content_lower = content.lower()
        detected_issues = []
        for issue, keywords in issue_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                detected_issues.append(issue)

        if detected_issues:
            params["key_issues"] = detected_issues

        # Add customer info from context
        if context and context.get("customer_info"):
            params["customer_info"] = context["customer_info"]

        return params

    async def _prepare_negotiation_strategy(
        self, negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare comprehensive negotiation strategy"""
        try:
            # Calculate BATNA
            batna_analysis = await self._calculate_batna(negotiation_params)

            # Identify ZOPA
            zopa_analysis = await self._identify_zopa(negotiation_params)

            # Determine negotiation style
            style_analysis = self._determine_negotiation_style(negotiation_params)

            # Set targets
            targets = self._set_negotiation_targets(negotiation_params, zopa_analysis)

            # Develop concession plan
            concession_plan = await self._develop_concession_plan(
                targets, negotiation_params
            )

            # Identify value creation opportunities
            value_creation = self._identify_value_creation_opportunities(
                negotiation_params
            )

            # Prepare opening moves
            opening_moves = self._prepare_opening_moves(
                negotiation_params, style_analysis
            )

            return {
                "preparation_date": datetime.now().isoformat(),
                "negotiation_params": negotiation_params,
                "batna_analysis": batna_analysis,
                "zopa_analysis": zopa_analysis,
                "style_analysis": style_analysis,
                "targets": targets,
                "concession_plan": concession_plan,
                "value_creation_opportunities": value_creation,
                "opening_moves": opening_moves,
                "key_questions": self._prepare_key_questions(negotiation_params),
                "risk_assessment": self._assess_negotiation_risks(
                    negotiation_params, batna_analysis
                ),
            }

        except Exception as e:
            logger.error(f"Strategy preparation failed: {e}")
            raise

    async def _calculate_batna(
        self, negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate Best Alternative to Negotiated Agreement"""
        try:
            product_category = negotiation_params.get(
                "product_category", "office_paper"
            )
            quantity = negotiation_params.get("quantity", 100)

            # Calculate alternative options
            alternatives = []

            # Alternative 1: Other customers
            alt1_value = quantity * 50  # Simplified calculation
            alternatives.append(
                {
                    "description": "Sell to other customers at market price",
                    "estimated_value": alt1_value,
                    "probability": 0.8,
                    "timeframe": "1 month",
                    "risks": ["Market competition", "Customer acquisition cost"],
                }
            )

            # Alternative 2: Different product mix
            alt2_value = quantity * 45  # Lower price for different mix
            alternatives.append(
                {
                    "description": "Adjust product mix for better margin",
                    "estimated_value": alt2_value,
                    "probability": 0.7,
                    "timeframe": "2 weeks",
                    "risks": ["Production adjustments", "Market acceptance"],
                }
            )

            # Alternative 3: Wait for better deal
            alt3_value = quantity * 55  # Higher price later
            alternatives.append(
                {
                    "description": "Wait for market conditions to improve",
                    "estimated_value": alt3_value,
                    "probability": 0.6,
                    "timeframe": "3 months",
                    "risks": ["Opportunity cost", "Market uncertainty"],
                }
            )

            # Determine best alternative
            best_alternative = max(
                alternatives, key=lambda x: x["estimated_value"] * x["probability"]
            )

            # Calculate reservation price
            # 10% buffer
            reservation_price = best_alternative["estimated_value"] * 0.9

            return {
                "alternatives_considered": alternatives,
                "best_alternative": best_alternative,
                "our_batna": best_alternative["estimated_value"],
                "batna_description": best_alternative["description"],
                "reservation_price": reservation_price,
                "walk_away_point": reservation_price * 0.95,  # 5% below reservation
                "confidence_level": (
                    "high" if best_alternative["probability"] >= 0.7 else "medium"
                ),
            }

        except Exception as e:
            logger.error(f"BATNA calculation failed: {e}")
            return {"error": str(e)}

    async def _identify_zopa(
        self, negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Identify Zone of Possible Agreement"""
        try:
            # Estimate our range
            product_category = negotiation_params.get(
                "product_category", "office_paper"
            )
            quantity = negotiation_params.get("quantity", 100)

            # Calculate our range
            our_target = quantity * 75  # Target price
            our_reservation = quantity * 60  # Walk-away price

            # Estimate counterpart's range (simplified)
            # In reality, this would be based on market research
            their_target = quantity * 50  # What they want to pay
            their_reservation = quantity * 70  # Maximum they'll pay

            # Identify ZOPA
            zopa_exists = (
                our_reservation <= their_reservation and our_target <= their_target
            )

            if zopa_exists:
                zopa_range = {
                    "lower_bound": max(our_reservation, their_target),
                    "upper_bound": min(our_target, their_reservation),
                }
                zopa_size = zopa_range["upper_bound"] - zopa_range["lower_bound"]
            else:
                zopa_range = None
                zopa_size = 0

            return {
                "our_range": {
                    "target": our_target,
                    "reservation": our_reservation,
                    "aspiration": our_target * 1.1,  # 10% above target
                },
                "estimated_their_range": {
                    "target": their_target,
                    "reservation": their_reservation,
                    "aspiration": their_target * 0.9,  # 10% below target
                },
                "zopa_exists": zopa_exists,
                "zopa_range": zopa_range,
                "zopa_size": zopa_size,
                "probability_of_agreement": 0.8 if zopa_exists else 0.3,
                "value_creation_required": not zopa_exists,
            }

        except Exception as e:
            logger.error(f"ZOPA identification failed: {e}")
            return {"error": str(e)}

    def _determine_negotiation_style(
        self, negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Determine appropriate negotiation style"""
        customer_type = negotiation_params.get("customer_type", "corporate")
        relationship_history = negotiation_params.get("customer_info", {}).get(
            "relationship_length", 0
        )

        if customer_type == "government" or relationship_history >= 24:  # 2+ years
            style = NegotiationStyle.COLLABORATIVE
            rationale = "Long-term relationship or institutional customer"
        elif customer_type == "corporate" and relationship_history > 12:  # 1+ years
            style = NegotiationStyle.COMPROMISING
            rationale = "Established corporate relationship"
        elif customer_type == "corporate" and any(
            issue in ["price", "budget"]
            for issue in negotiation_params.get("key_issues", [])
        ):
            style = NegotiationStyle.COMPROMISING
            rationale = "Corporate customer with price sensitivity - balance relationship and value"
        elif any(
            issue in ["price", "budget"]
            for issue in negotiation_params.get("key_issues", [])
        ):
            style = NegotiationStyle.COMPETITIVE
            rationale = "Price-sensitive negotiation"
        else:
            style = NegotiationStyle.COLLABORATIVE
            rationale = "Standard collaborative approach"

        return {
            "recommended_style": style.value,
            "rationale": rationale,
            "key_behaviors": self._get_style_behaviors(style),
            "communication_approach": self._get_style_communication(style),
            "concession_approach": self._get_style_concession_approach(style),
        }

    def _get_style_behaviors(self, style: NegotiationStyle) -> List[str]:
        """Get key behaviors for negotiation style"""
        behaviors = {
            NegotiationStyle.COLLABORATIVE: [
                "Focus on mutual gains",
                "Share information openly",
                "Build trust and rapport",
                "Explore creative options",
            ],
            NegotiationStyle.COMPETITIVE: [
                "Maximize own gains",
                "Share limited information",
                "Use persuasion tactics",
                "Make strategic concessions",
            ],
            NegotiationStyle.COMPROMISING: [
                "Find middle ground",
                "Make reciprocal concessions",
                "Focus on fairness",
                "Build moderate rapport",
            ],
            NegotiationStyle.ACCOMMODATING: [
                "Prioritize relationship",
                "Make generous concessions",
                "Focus on their needs",
                "Build strong rapport",
            ],
        }
        return behaviors.get(style, behaviors[NegotiationStyle.COLLABORATIVE])

    def _get_style_communication(self, style: NegotiationStyle) -> str:
        """Get communication approach for style"""
        approaches = {
            NegotiationStyle.COLLABORATIVE: "Open, transparent, problem-solving dialogue",
            NegotiationStyle.COMPETITIVE: "Firm, persuasive, strategic questioning",
            NegotiationStyle.COMPROMISING: "Balanced, fair, give-and-take discussion",
            NegotiationStyle.ACCOMMODATING: "Friendly, accommodating, relationship-focused",
        }
        return approaches.get(style, approaches[NegotiationStyle.COLLABORATIVE])

    def _get_style_concession_approach(self, style: NegotiationStyle) -> str:
        """Get concession approach for style"""
        approaches = {
            NegotiationStyle.COLLABORATIVE: "Trade concessions for mutual value creation",
            NegotiationStyle.COMPETITIVE: "Make minimal concessions, extract maximum value",
            NegotiationStyle.COMPROMISING: "Make proportional, reciprocal concessions",
            NegotiationStyle.ACCOMMODATING: "Make generous concessions to build relationship",
        }
        return approaches.get(style, approaches[NegotiationStyle.COLLABORATIVE])

    def _set_negotiation_targets(
        self, negotiation_params: Dict[str, Any], zopa_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Set negotiation targets"""
        our_range = negotiation_params.get("pricing", {})
        # Handle case where zopa_analysis might be a list or dict
        if isinstance(zopa_analysis, dict):
            zopa_range = zopa_analysis.get("zopa_range", {})
        else:
            zopa_range = {}

        # Convert zopa_range list to dict if needed
        if isinstance(zopa_range, list) and len(zopa_range) >= 2:
            zopa_dict = {"lower_bound": zopa_range[0], "upper_bound": zopa_range[1]}
        elif isinstance(zopa_range, dict):
            zopa_dict = zopa_range
        else:
            zopa_dict = {}

        # Three-point targets
        targets = {
            "aspiration_price": our_range.get("aspiration", 0),
            "target_price": our_range.get("target", 0),
            "reservation_price": our_range.get("reservation", 0),
            "walk_away_price": our_range.get("reservation", 0) * 0.95,
            "optimal_zopa_point": (
                zopa_dict.get("upper_bound", 0)
                if zopa_dict
                else our_range.get("target", 0)
            ),
            "acceptable_zopa_range": zopa_range,
            "time_target": "2 weeks",
            "relationship_target": "Maintain or improve relationship",
        }

        # Non-price targets
        issues = negotiation_params.get("key_issues", [])
        non_price_targets = {}

        for issue in issues:
            if issue != "price":
                non_price_targets[issue] = self._set_issue_target(
                    issue, negotiation_params
                )

        targets["non_price_targets"] = non_price_targets

        return targets

    def _set_issue_target(
        self, issue: str, negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Set target for specific issue"""
        issue_targets = {
            "delivery": {
                "aspiration": "5 business days",
                "target": "7 business days",
                "reservation": "10 business days",
                "concession_value": 100,  # $ value per day improvement
            },
            "payment_terms": {
                "aspiration": "Net 60",
                "target": "Net 45",
                "reservation": "Net 30",
                "concession_value": 50,  # $ value per 15 days
            },
            "quality": {
                "aspiration": "Premium grade with certification",
                "target": "Standard premium grade",
                "reservation": "Standard grade",
                "concession_value": 200,  # $ value per grade
            },
            "warranty": {
                "aspiration": "2-year comprehensive",
                "target": "1-year standard",
                "reservation": "90-day basic",
                "concession_value": 150,  # $ value per extension
            },
        }

        return issue_targets.get(
            issue,
            {
                "aspiration": "Best possible",
                "target": "Reasonable",
                "reservation": "Minimum acceptable",
                "concession_value": 100,
            },
        )

    async def _develop_concession_plan(
        self, targets: Dict[str, Any], negotiation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Develop strategic concession plan"""
        # Determine concession strategy
        style = self._determine_negotiation_style(negotiation_params)
        strategy_type = style["recommended_style"]

        # Select concession strategy
        if strategy_type == NegotiationStyle.COLLABORATIVE.value:
            concession_strategy = self.concession_strategies["reciprocal"]
        elif strategy_type == NegotiationStyle.COMPETITIVE.value:
            concession_strategy = self.concession_strategies["conditional"]
        elif strategy_type == NegotiationStyle.COMPROMISING.value:
            concession_strategy = self.concession_strategies["packaged"]
        else:
            concession_strategy = self.concession_strategies["goodwill"]

        # Create concession ladder
        concession_ladder = self._create_concession_ladder(targets, negotiation_params)

        # Plan concession timing
        timing_plan = self._plan_concession_timing(concession_ladder)

        # Prepare trade-offs
        trade_offs = self._prepare_trade_offs(targets, negotiation_params)

        return {
            "concession_strategy": concession_strategy,
            "concession_ladder": concession_ladder,
            "timing_plan": timing_plan,
            "trade_offs": trade_offs,
            "rules": [
                "Never make unilateral concessions",
                "Always get something in return",
                "Start with small, reversible concessions",
                "Save major concessions for closing",
                "Use objective criteria to justify concessions",
            ],
            "prepared_packages": self._prepare_concession_packages(
                targets, negotiation_params
            ),
        }

    def _create_concession_ladder(
        self, targets: Dict[str, Any], negotiation_params: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Create concession ladder with planned concessions"""
        ladder = []

        # Price concessions
        price_range = targets.get("acceptable_zopa_range", {})
        if price_range:
            # Handle both list and dict formats
            if isinstance(price_range, list) and len(price_range) >= 2:
                lower = price_range[0]
                upper = price_range[1]
            elif isinstance(price_range, dict):
                lower = price_range.get("lower_bound", 0)
                upper = price_range.get("upper_bound", 0)
            else:
                lower = upper = 0

            range_size = upper - lower

            # 4-step concession ladder
            steps = [
                {
                    "step": 1,
                    "concession": "Goodwill gesture",
                    "value": range_size * 0.05,
                    "condition": "Relationship building",
                },
                {
                    "step": 2,
                    "concession": "Standard discount",
                    "value": range_size * 0.10,
                    "condition": "Reciprocal concession",
                },
                {
                    "step": 3,
                    "concession": "Volume bonus",
                    "value": range_size * 0.15,
                    "condition": "Increased quantity",
                },
                {
                    "step": 4,
                    "concession": "Final offer",
                    "value": range_size * 0.20,
                    "condition": "Package deal acceptance",
                },
            ]
            ladder.extend(steps)

        # Non-price concessions
        non_price = targets.get("non_price_targets", {})
        for issue, issue_targets in non_price.items():
            concession_value = issue_targets.get("concession_value", 100)

            steps = [
                {
                    "step": 1,
                    "concession": f"Minor {issue} improvement",
                    "value": concession_value * 0.5,
                    "issue": issue,
                },
                {
                    "step": 2,
                    "concession": f"Standard {issue} improvement",
                    "value": concession_value,
                    "issue": issue,
                },
                {
                    "step": 3,
                    "concession": f"Major {issue} improvement",
                    "value": concession_value * 1.5,
                    "issue": issue,
                },
            ]
            ladder.extend(steps)

        # Sort by step
        ladder.sort(key=lambda x: x["step"])

        return ladder

    def _plan_concession_timing(
        self, concession_ladder: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Plan when to make concessions"""
        total_steps = len([c for c in concession_ladder if c.get("step")])

        return {
            "early_concessions": [
                c for c in concession_ladder if c.get("step", 0) <= 2
            ],
            "mid_negotiation_concessions": [
                c for c in concession_ladder if 3 <= c.get("step", 0) <= 5
            ],
            "late_concessions": [c for c in concession_ladder if c.get("step", 0) >= 6],
            "closing_concessions": [
                c for c in concession_ladder if c.get("step", 0) >= total_steps - 1
            ],
            "timing_rules": [
                "Make first concession after understanding their needs",
                "Space concessions to show value",
                "Use concessions to overcome impasses",
                "Save best concessions for closing",
            ],
        }

    def _prepare_trade_offs(
        self, targets: Dict[str, Any], negotiation_params: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Prepare trade-off options"""
        trade_offs = []

        # Price vs. terms trade-offs
        trade_offs.append(
            {
                "give": "Extended payment terms (Net 60)",
                "get": "5% price increase",
                "value_impact": "+$500 company value",
                "rationale": "Better cash flow for us, reasonable price for them",
            }
        )

        # Volume vs. delivery trade-offs
        trade_offs.append(
            {
                "give": "Increased order quantity (+25%)",
                "get": "Expedited delivery (5 business days)",
                "value_impact": "+$750 company value",
                "rationale": "Volume efficiency allows faster processing",
            }
        )

        # Quality vs. price trade-offs
        trade_offs.append(
            {
                "give": "Premium grade paper",
                "get": "10% price premium",
                "value_impact": "+$600 company value",
                "rationale": "Superior quality justifies higher price",
            }
        )

        return trade_offs

    def _prepare_concession_packages(
        self, targets: Dict[str, Any], negotiation_params: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Prepare pre-packaged concession bundles"""
        packages = []

        # Standard package
        packages.append(
            {
                "package_name": "Standard Corporate Package",
                "includes": [
                    "5% volume discount",
                    "Net 45 payment terms",
                    "7-day delivery",
                    "Standard quality guarantee",
                ],
                "total_value": "$1,000 savings",
                "conditions": "Minimum 100 units, 6-month commitment",
            }
        )

        # Premium package
        packages.append(
            {
                "package_name": "Premium Partnership Package",
                "includes": [
                    "10% partnership discount",
                    "Net 60 payment terms",
                    "5-day expedited delivery",
                    "Premium quality with certification",
                    "Dedicated account manager",
                ],
                "total_value": "$2,500 value",
                "conditions": "Minimum 500 units, 12-month contract",
            }
        )

        # Value package
        packages.append(
            {
                "package_name": "Value Optimization Package",
                "includes": [
                    "7.5% discount",
                    "Net 30 payment terms",
                    "10-day standard delivery",
                    "Quality consistency guarantee",
                    "Monthly usage reports",
                ],
                "total_value": "$1,500 balanced value",
                "conditions": "Minimum 250 units, quarterly commitment",
            }
        )

        return packages

    def _identify_value_creation_opportunities(
        self, negotiation_params: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Identify opportunities to create value beyond price"""
        opportunities = []

        # Process optimization
        opportunities.append(
            {
                "opportunity": "Supply chain integration",
                "description": "Integrate ordering with their procurement system",
                "our_value": "Predictable demand, reduced administrative cost",
                "their_value": "Streamlined ordering, reduced processing time",
                "implementation": "API integration or EDI setup",
            }
        )

        # Inventory management
        opportunities.append(
            {
                "opportunity": "Vendor-managed inventory",
                "description": "We manage their paper inventory levels",
                "our_value": "Better production planning, guaranteed volume",
                "their_value": "Reduced inventory costs, ensured supply",
                "implementation": "Regular stock checks and automatic replenishment",
            }
        )

        # Sustainability benefits
        opportunities.append(
            {
                "opportunity": "Carbon-neutral delivery option",
                "description": "Offset delivery emissions through certified programs",
                "our_value": "Enhanced brand reputation, premium pricing",
                "their_value": "Progress on sustainability goals, marketing benefits",
                "implementation": "Carbon credit purchase and certification",
            }
        )

        # Customization
        opportunities.append(
            {
                "opportunity": "Branded packaging",
                "description": "Custom packaging with their branding",
                "our_value": "Higher margin, differentiation",
                "their_value": "Enhanced brand visibility, professional presentation",
                "implementation": "Custom printing on packaging",
            }
        )

        return opportunities

    def _prepare_opening_moves(
        self, negotiation_params: Dict[str, Any], style_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare opening moves"""
        style = style_analysis.get(
            "recommended_style", NegotiationStyle.COLLABORATIVE.value
        )

        if style == NegotiationStyle.COLLABORATIVE.value:
            opening = {
                "approach": "Collaborative problem-solving",
                "first_move": "Share agenda and desired outcomes",
                "tone": "Professional, open, cooperative",
                "initial_position": "Start with reasonable but favorable terms",
                "information_sharing": "Share relevant information to build trust",
                "questions_to_ask": self._prepare_collaborative_questions(
                    negotiation_params
                ),
            }
        elif style == NegotiationStyle.COMPETITIVE.value:
            opening = {
                "approach": "Firm but fair positioning",
                "first_move": "State strong initial position",
                "tone": "Confident, professional, firm",
                "initial_position": "Start with favorable terms with room to move",
                "information_sharing": "Share only necessary information",
                "questions_to_ask": self._prepare_competitive_questions(
                    negotiation_params
                ),
            }
        else:  # COMPROMISING or ACCOMMODATING
            opening = {
                "approach": "Balanced give-and-take",
                "first_move": "Propose fair starting point",
                "tone": "Reasonable, flexible, relationship-focused",
                "initial_position": "Start near target with clear rationale",
                "information_sharing": "Share sufficient information for fairness",
                "questions_to_ask": self._prepare_standard_questions(
                    negotiation_params
                ),
            }

        return opening

    def _prepare_collaborative_questions(
        self, negotiation_params: Dict[str, Any]
    ) -> List[str]:
        """Prepare questions for collaborative negotiation"""
        return [
            "What are your key objectives for this partnership?",
            "What challenges are you trying to solve with this purchase?",
            "How do you measure success in supplier relationships?",
            "What timeline are you working with?",
            "Are there any constraints or limitations we should be aware of?",
        ]

    def _prepare_competitive_questions(
        self, negotiation_params: Dict[str, Any]
    ) -> List[str]:
        """Prepare questions for competitive negotiation"""
        return [
            "What's your budget range for this purchase?",
            "What alternatives are you considering?",
            "What's your decision-making process and timeline?",
            "What specific features are most important to you?",
            "What would make this an irresistible offer for you?",
        ]

    def _prepare_standard_questions(
        self, negotiation_params: Dict[str, Any]
    ) -> List[str]:
        """Prepare standard negotiation questions"""
        return [
            "What are your priorities for this agreement?",
            "What terms would work best for your organization?",
            "How can we structure this to meet your needs?",
            "What concerns do you have that we should address?",
            "What would a successful outcome look like for you?",
        ]

    def _prepare_key_questions(
        self, negotiation_params: Dict[str, Any]
    ) -> Dict[str, List[str]]:
        """Prepare key questions for negotiation"""
        return {
            "information_gathering": [
                "What's driving this purchase decision?",
                "Who else is involved in the decision process?",
                "What's your experience with current suppliers?",
                "What problems are you trying to solve?",
            ],
            "interest_exploration": [
                "Why is [issue] important to you?",
                "What would happen if we couldn't meet that requirement?",
                "How do you balance price against other factors?",
                "What's the ideal outcome for your organization?",
            ],
            "option_generation": [
                "What if we could offer [alternative]?",
                "How would [package] address your needs?",
                "What trade-offs would be acceptable?",
                "Are there creative solutions we haven't considered?",
            ],
            "objective_criteria": [
                "What market benchmarks are you using?",
                "How do you evaluate value beyond price?",
                "What industry standards apply here?",
                "How do you measure quality or performance?",
            ],
        }

    def _assess_negotiation_risks(
        self, negotiation_params: Dict[str, Any], batna_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Assess negotiation risks"""
        risks = []

        # Market risks
        risks.append(
            {
                "risk": "Market price changes during negotiation",
                "probability": "medium",
                "impact": "high",
                "mitigation": "Include price adjustment clause",
            }
        )

        # Relationship risks
        risks.append(
            {
                "risk": "Damage to customer relationship",
                "probability": "low",
                "impact": "high",
                "mitigation": "Maintain professional tone, focus on interests",
            }
        )

        # Competitive risks
        risks.append(
            {
                "risk": "Competitor intervention",
                "probability": "medium",
                "impact": "medium",
                "mitigation": "Highlight unique value, maintain BATNA awareness",
            }
        )

        # Implementation risks
        risks.append(
            {
                "risk": "Terms cannot be implemented as agreed",
                "probability": "low",
                "impact": "high",
                "mitigation": "Clear documentation, realistic commitments",
            }
        )

        return {
            "identified_risks": risks,
            "overall_risk_level": "medium",
            "risk_management_plan": [
                "Regular risk reassessment during negotiation",
                "Clear communication of limitations",
                "Contingency planning for key risks",
                "Relationship preservation as priority",
            ],
        }

    def _format_preparation_response(
        self, strategy: Dict[str, Any], negotiation_id: str
    ) -> str:
        """Format preparation phase response"""
        targets = strategy.get("targets", {})
        batna = strategy.get("batna_analysis", {})
        zopa = strategy.get("zopa_analysis", {})

        response = f"""NEGOTIATION PREPARATION COMPLETE

Negotiation ID: {negotiation_id}

KEY ANALYSIS:
• BATNA (Best Alternative): ${batna.get('our_batna', 0):,.0f} - {batna.get('batna_description', 'Alternative option')}
• Reservation Price: ${targets.get('reservation_price', 0):,.0f}
• Walk-Away Point: ${targets.get('walk_away_price', 0):,.0f}

ZOPA ANALYSIS:
• Zone of Possible Agreement: {'EXISTS' if zopa.get('zopa_exists') else 'REQUIRES VALUE CREATION'}
• Agreement Probability: {zopa.get('probability_of_agreement', 0)*100:.0f}%

RECOMMENDED STRATEGY: {strategy.get('style_analysis', {}).get('recommended_style', 'Collaborative').replace('_', ' ').title()}

TARGETS:
• Aspiration: ${targets.get('aspiration_price', 0):,.0f}
• Target: ${targets.get('target_price', 0):,.0f}
• Reservation: ${targets.get('reservation_price', 0):,.0f}

NEXT STEPS:
1. Open with collaborative tone
2. Ask key questions to understand their interests
3. Present initial proposal based on target
4. Listen carefully to their response
5. Begin value creation exploration

Ready to begin negotiation. How would you like to proceed?"""

        return response

    async def _handle_opening(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle negotiation opening phase"""
        negotiation_data = context.get("negotiation_data", {})
        strategy = negotiation_data.get("strategy", {})
        opening_moves = strategy.get("opening_moves", {})

        # Extract their opening position
        their_position = await self._analyze_negotiation_stance(
            message.content, context
        )

        # Update negotiation record
        negotiation_id = context.get("negotiation_id")
        if negotiation_id and negotiation_id in self.active_negotiations:
            self.active_negotiations[negotiation_id][
                "phase"
            ] = NegotiationPhase.OPENING.value
            self.active_negotiations[negotiation_id][
                "their_opening_position"
            ] = their_position

        # Generate opening response
        response = self._generate_opening_response(
            opening_moves, their_position, negotiation_data
        )

        return Message(
            role=self.name,
            content=response,
            metadata={
                "negotiation_id": negotiation_id,
                "phase": NegotiationPhase.OPENING.value,
                "their_position_analyzed": True,
                "our_opening_strategy": opening_moves.get("approach"),
            },
        )

    async def _analyze_negotiation_stance(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze counterpart's negotiation stance"""
        # Analyze tone and position
        tone_analysis = self._analyze_tone(content)
        position_analysis = self._analyze_position(content)
        style_analysis = self._analyze_counterpart_style(content)

        # Extract key positions
        positions = self._extract_positions(content)

        # Assess relationship signals
        relationship_signals = self._assess_relationship_signals(content)

        return {
            "tone_analysis": tone_analysis,
            "position_analysis": position_analysis,
            "style_analysis": style_analysis,
            "extracted_positions": positions,
            "relationship_signals": relationship_signals,
            "confidence_level": self._assess_analysis_confidence(content),
            "recommended_response_approach": self._determine_response_approach(
                tone_analysis, style_analysis, positions
            ),
        }

    def _analyze_tone(self, content: str) -> Dict[str, Any]:
        """Analyze tone of message"""
        content_lower = content.lower()

        tone_indicators = {
            "collaborative": [
                "partner",
                "together",
                "mutual",
                "win-win",
                "cooperative",
            ],
            "competitive": ["must", "need", "require", "only", "non-negotiable"],
            "accommodating": ["flexible", "open", "willing", "consider", "understand"],
            "avoiding": ["later", "maybe", "unsure", "need to think", "consult"],
            "aggressive": ["unacceptable", "ridiculous", "absurd", "demand", "insist"],
        }

        tone_scores = {}
        for tone, indicators in tone_indicators.items():
            score = sum(1 for indicator in indicators if indicator in content_lower)
            tone_scores[tone] = score

        # Determine primary tone
        primary_tone = (
            max(tone_scores.items(), key=lambda x: x[1])[0]
            if tone_scores
            else "neutral"
        )

        return {
            "primary_tone": primary_tone,
            "tone_scores": tone_scores,
            "confidence": (
                max(tone_scores.values()) / len(content.split()) if content else 0
            ),
            "emotional_temperature": self._assess_emotional_temperature(content),
        }

    def _assess_emotional_temperature(self, content: str) -> str:
        """Assess emotional temperature of message"""
        hot_indicators = ["!", "urgent", "immediate", "critical", "emergency"]
        cold_indicators = ["formal", "procedural", "routine", "standard"]

        content_lower = content.lower()

        hot_count = sum(1 for indicator in hot_indicators if indicator in content_lower)
        cold_count = sum(
            1 for indicator in cold_indicators if indicator in content_lower
        )

        if hot_count > 2:
            return "hot"
        elif cold_count > 2:
            return "cold"
        else:
            return "warm"

    def _analyze_position(self, content: str) -> Dict[str, Any]:
        """Analyze negotiation position"""
        # Extract key positions
        import re

        positions = {}

        # Look for price positions
        price_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if price_matches:
            try:
                prices = [float(p.replace(",", "")) for p in price_matches]
                positions["price"] = {
                    "mentioned": True,
                    "values": prices,
                    "likely_position": (
                        min(prices) if "discount" in content.lower() else max(prices)
                    ),
                }
            except:
                pass

        # Look for quantity positions
        quantity_matches = re.findall(
            r"\b(\d+)\s*(?:reams?|cartons?|units?)\b", content.lower()
        )
        if quantity_matches:
            quantities = [int(q) for q in quantity_matches]
            positions["quantity"] = {
                "mentioned": True,
                "values": quantities,
                "likely_position": max(quantities),
            }

        # Look for timeline positions
        timeline_keywords = [
            "immediate",
            "urgent",
            "asap",
            "soon",
            "within",
            "days",
            "weeks",
        ]
        for keyword in timeline_keywords:
            if keyword in content.lower():
                positions["timeline"] = {"mentioned": True, "urgency": keyword}
                break

        return {
            "positions_identified": positions,
            "clarity": "clear" if positions else "vague",
            "flexibility_indicators": self._check_flexibility_indicators(content),
            "absolute_positions": self._check_absolute_positions(content),
        }

    def _check_flexibility_indicators(self, content: str) -> List[str]:
        """Check for flexibility indicators"""
        indicators = []
        content_lower = content.lower()

        if any(
            word in content_lower
            for word in ["flexible", "open", "consider", "discuss"]
        ):
            indicators.append("shows flexibility")

        if any(
            word in content_lower for word in ["depending", "subject to", "contingent"]
        ):
            indicators.append("conditional positions")

        if any(word in content_lower for word in ["prefer", "ideally", "hopefully"]):
            indicators.append("preferences vs requirements")

        return indicators if indicators else ["no clear flexibility indicators"]

    def _check_absolute_positions(self, content: str) -> List[str]:
        """Check for absolute positions"""
        absolutes = []
        content_lower = content.lower()

        if any(
            word in content_lower for word in ["must", "require", "need", "essential"]
        ):
            absolutes.append("strong requirements")

        if any(
            word in content_lower for word in ["only", "exclusively", "specifically"]
        ):
            absolutes.append("specific requirements")

        if any(
            word in content_lower for word in ["cannot", "won't", "will not", "never"]
        ):
            absolutes.append("negative absolutes")

        return absolutes

    def _analyze_counterpart_style(self, content: str) -> Dict[str, Any]:
        """Analyze counterpart's negotiation style"""
        content_lower = content.lower()

        style_indicators = {
            "collaborative": ["partner", "together", "mutual", "both", "co-create"],
            "competitive": ["best price", "lowest", "beat", "compare", "competitor"],
            "accommodating": [
                "understand",
                "appreciate",
                "consider",
                "flexible",
                "work with",
            ],
            "avoiding": ["think about", "consider", "maybe", "possibly", "uncertain"],
            "compromising": ["middle", "meet halfway", "compromise", "balance", "fair"],
        }

        style_scores = {}
        for style, indicators in style_indicators.items():
            score = sum(1 for indicator in indicators if indicator in content_lower)
            style_scores[style] = score

        primary_style = (
            max(style_scores.items(), key=lambda x: x[1])[0]
            if style_scores
            else "unknown"
        )

        return {
            "likely_style": primary_style,
            "style_scores": style_scores,
            "communication_pattern": self._analyze_communication_pattern(content),
            "relationship_focus": (
                "high"
                if "relationship" in content_lower
                else "medium" if "partner" in content_lower else "low"
            ),
        }

    def _analyze_communication_pattern(self, content: str) -> str:
        """Analyze communication pattern"""
        sentence_count = len([s for s in content.split(".") if s.strip()])
        word_count = len(content.split())

        if word_count > 100:
            return "detailed"
        elif word_count < 30:
            return "concise"
        elif sentence_count > 5:
            return "structured"
        else:
            return "direct"

    def _extract_positions(self, content: str) -> Dict[str, Any]:
        """Extract specific positions from content"""
        positions = {}

        # Price positions
        import re

        price_patterns = [
            r"(?:price|cost|rate)\s*(?:of|is|at)?\s*\$?(\d+(?:,\d+)*(?:\.\d+)?)",
            r"\$(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:per|for|each)",
        ]

        for pattern in price_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            if matches:
                try:
                    prices = [float(m.replace(",", "")) for m in matches]
                    positions["price"] = {
                        "values": prices,
                        "primary": (
                            min(prices) if "maximum" in content.lower() else max(prices)
                        ),
                    }
                except:
                    pass

        # Quantity positions
        quantity_matches = re.findall(
            r"(\d+)\s*(?:reams?|cartons?|cases?|units?)", content, re.IGNORECASE
        )
        if quantity_matches:
            quantities = [int(q) for q in quantity_matches]
            positions["quantity"] = {"values": quantities, "primary": max(quantities)}

        # Term positions
        term_keywords = {
            "delivery": ["delivery", "shipping", "deliver"],
            "payment": ["payment", "terms", "net", "credit"],
            "quality": ["quality", "spec", "standard", "grade"],
            "warranty": ["warranty", "guarantee", "support"],
        }

        for term, keywords in term_keywords.items():
            if any(keyword in content.lower() for keyword in keywords):
                positions[term] = {"mentioned": True}

        return positions

    def _assess_relationship_signals(self, content: str) -> Dict[str, Any]:
        """Assess relationship signals in message"""
        content_lower = content.lower()

        positive_signals = 0
        negative_signals = 0

        # Positive signals
        positive_indicators = [
            "appreciate",
            "thank",
            "pleasure",
            "look forward",
            "excited",
        ]
        positive_signals = sum(
            1 for indicator in positive_indicators if indicator in content_lower
        )

        # Negative signals
        negative_indicators = [
            "disappoint",
            "concern",
            "issue",
            "problem",
            "unsatisfied",
        ]
        negative_signals = sum(
            1 for indicator in negative_indicators if indicator in content_lower
        )

        # Formality signals
        formal_indicators = ["dear", "sincerely", "regards", "respectfully"]
        formal = any(indicator in content_lower for indicator in formal_indicators)

        return {
            "relationship_tone": (
                "positive"
                if positive_signals > negative_signals
                else "negative" if negative_signals > positive_signals else "neutral"
            ),
            "positive_signals": positive_signals,
            "negative_signals": negative_signals,
            "formality_level": "formal" if formal else "informal",
            "trust_indicators": self._check_trust_indicators(content),
        }

    def _check_trust_indicators(self, content: str) -> List[str]:
        """Check for trust indicators"""
        indicators = []
        content_lower = content.lower()

        if any(
            word in content_lower for word in ["trust", "confidence", "rely", "depend"]
        ):
            indicators.append("explicit trust mention")

        if any(
            word in content_lower
            for word in ["history", "past", "previous", "experience"]
        ):
            indicators.append("references past relationship")

        if any(
            word in content_lower for word in ["recommend", "referral", "introduction"]
        ):
            indicators.append("came through referral")

        return indicators if indicators else ["no explicit trust indicators"]

    def _assess_analysis_confidence(self, content: str) -> str:
        """Assess confidence level of analysis"""
        word_count = len(content.split())

        if word_count < 10:
            return "low"
        elif word_count < 50:
            return "medium"
        else:
            return "high"

    def _determine_response_approach(
        self,
        tone_analysis: Dict[str, Any],
        style_analysis: Dict[str, Any],
        positions: Dict[str, Any],
    ) -> str:
        """Determine appropriate response approach"""
        tone = tone_analysis.get("primary_tone", "neutral")
        style = style_analysis.get("likely_style", "unknown")
        clarity = positions.get("clarity", "vague")

        if tone == "aggressive" or style == "competitive":
            return "firm but professional"
        elif tone == "collaborative" or style == "collaborative":
            return "collaborative problem-solving"
        elif clarity == "clear":
            return "direct response to positions"
        else:
            return "exploratory questioning"

    def _generate_opening_response(
        self,
        opening_moves: Dict[str, Any],
        their_position: Dict[str, Any],
        negotiation_data: Dict[str, Any],
    ) -> str:
        """Generate opening response"""
        response_approach = their_position.get(
            "recommended_response_approach", "collaborative"
        )
        strategy = negotiation_data.get("strategy", {})

        if response_approach == "collaborative problem-solving":
            response = f"""Thank you for sharing your perspective. I appreciate the opportunity to discuss how we can work together.

I'd like to start by understanding your key objectives and concerns. Could you share:

1. What are the most important outcomes you're looking to achieve?
2. Are there any specific challenges or constraints we should consider?
3. How do you envision this partnership working best for your organization?

From our side, we're prepared to be flexible and creative in finding solutions that work for both of us."""

        elif response_approach == "firm but professional":
            response = f"""Thank you for your message. I understand you have specific requirements.

Let me address the points you've raised while also sharing our perspective on creating a mutually beneficial arrangement.

We believe in fair pricing that reflects the quality and service we provide. At the same time, we're committed to finding solutions that meet your needs.

Could you help me understand the reasoning behind your position on [key issue]? This will help me explore options that might work for both parties."""

        elif response_approach == "direct response to positions":
            response = f"""Thank you for the clear position. I appreciate the directness.

Based on what you've shared, I understand your focus is on [key positions]. Let me respond to these points while also sharing our framework for this discussion.

Our goal is to reach an agreement that provides good value while ensuring sustainable quality and service. We have some flexibility, particularly around [areas of flexibility].

Could we explore how these positions align with your broader business objectives?"""

        else:  # exploratory questioning
            response = f"""Thank you for reaching out. I'm looking forward to exploring how we can work together.

To make sure I fully understand your needs, could you elaborate on:

• What specifically are you looking to accomplish with this purchase?
• What factors are most important in your decision-making?
• What timeline are you working with?

This will help me prepare the most relevant options for our discussion."""

        # Add negotiation framework if appropriate
        if response_approach != "firm but professional":
            response += "\n\nAs a framework, I like to use the principles of: separating people from problems, focusing on interests rather than positions, and looking for creative options for mutual gain."

        return response

    async def _handle_bargaining(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle bargaining phase"""
        negotiation_id = context.get("negotiation_id")
        if not negotiation_id or negotiation_id not in self.active_negotiations:
            return await self._handle_preparation(message, context)

        negotiation = self.active_negotiations[negotiation_id]
        strategy = negotiation.get("strategy", {})
        concession_plan = strategy.get("concession_plan", {})

        # Analyze their move
        their_move = await self._analyze_their_move(message.content, negotiation)

        # Update negotiation record
        negotiation["their_last_move"] = their_move
        negotiation["phase"] = NegotiationPhase.BARGAINING.value

        # Determine our response
        our_response = await self._determine_bargaining_response(
            their_move, concession_plan, negotiation
        )

        # Update negotiation history
        negotiation["offers_received"].append(their_move)
        negotiation["offers_made"].append(our_response)

        # Format response
        response = self._format_bargaining_response(our_response, negotiation_id)

        return Message(
            role=self.name,
            content=response,
            metadata={
                "negotiation_id": negotiation_id,
                "phase": NegotiationPhase.BARGAINING.value,
                "round": len(negotiation["offers_made"]),
                "concession_made": our_response.get("concession_made", False),
                "value_created": our_response.get("value_created", False),
            },
        )

    async def _analyze_their_move(
        self, content: str, negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze their bargaining move"""
        # Extract offer details
        offer_details = self._extract_offer_details(content, negotiation)

        # Assess move type
        move_type = self._assess_move_type(content, offer_details)

        # Calculate concession value
        concession_value = self._calculate_concession_value(offer_details, negotiation)

        # Assess relationship impact
        relationship_impact = self._assess_move_relationship_impact(content)

        # Determine next move recommendations
        next_move_recommendations = self._recommend_next_moves(
            move_type, concession_value, negotiation
        )

        return {
            "offer_details": offer_details,
            "move_type": move_type,
            "concession_value": concession_value,
            "relationship_impact": relationship_impact,
            "analysis": self._analyze_move_implications(offer_details, negotiation),
            "next_move_recommendations": next_move_recommendations,
            "timestamp": datetime.now().isoformat(),
        }

    def _extract_offer_details(
        self, content: str, negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract offer details from message"""
        details = {}

        # Extract price changes
        import re

        price_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if price_matches:
            try:
                prices = [float(p.replace(",", "")) for p in price_matches]
                details["price_mentioned"] = True
                details["price_values"] = prices

                # Compare with previous offers
                previous_offers = negotiation.get("offers_received", [])
                if previous_offers:
                    last_offer = (
                        previous_offers[-1]
                        .get("offer_details", {})
                        .get("price_values", [])
                    )
                    if last_offer:
                        price_change = prices[0] - last_offer[0]
                        details["price_change"] = price_change
                        details["price_direction"] = (
                            "lower"
                            if price_change < 0
                            else "higher" if price_change > 0 else "same"
                        )
            except:
                pass

        # Extract other terms
        term_keywords = {
            "delivery": ["delivery", "shipping", "timeline"],
            "payment": ["payment", "terms", "net", "days"],
            "quantity": ["quantity", "units", "reams", "cartons"],
            "quality": ["quality", "grade", "specification"],
            "warranty": ["warranty", "guarantee", "support"],
        }

        for term, keywords in term_keywords.items():
            if any(keyword in content.lower() for keyword in keywords):
                details[f"{term}_mentioned"] = True

        return details

    def _assess_move_type(self, content: str, offer_details: Dict[str, Any]) -> str:
        """Assess type of bargaining move"""
        content_lower = content.lower()

        if any(
            word in content_lower
            for word in ["counter", "counteroffer", "counter-offer"]
        ):
            return "counteroffer"
        elif any(
            word in content_lower
            for word in ["concession", "compromise", "meet halfway"]
        ):
            return "concession"
        elif any(word in content_lower for word in ["final", "last", "best and final"]):
            return "final_offer"
        elif any(
            word in content_lower for word in ["package", "bundle", "combination"]
        ):
            return "package_offer"
        elif any(
            word in content_lower
            for word in ["ultimatum", "take it or leave", "non-negotiable"]
        ):
            return "ultimatum"
        elif any(
            word in content_lower for word in ["clarification", "understand", "explain"]
        ):
            return "clarification"
        else:
            return "standard_offer"

    def _calculate_concession_value(
        self, offer_details: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> float:
        """Calculate value of their concession"""
        value = 0

        # Price concession value
        if "price_change" in offer_details:
            price_change = offer_details["price_change"]
            if price_change < 0:  # Lower price = concession to us
                value += abs(price_change)

        # Other concession values (simplified)
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})
        non_price = targets.get("non_price_targets", {})

        for issue in ["delivery", "payment", "quality", "warranty"]:
            if offer_details.get(f"{issue}_mentioned"):
                issue_value = non_price.get(issue, {}).get("concession_value", 100)
                value += issue_value

        return value

    def _assess_move_relationship_impact(self, content: str) -> str:
        """Assess relationship impact of move"""
        content_lower = content.lower()

        positive_indicators = [
            "appreciate",
            "thank",
            "understand",
            "flexible",
            "partner",
        ]
        negative_indicators = [
            "unacceptable",
            "ridiculous",
            "absurd",
            "demand",
            "insist",
        ]

        positive_count = sum(
            1 for indicator in positive_indicators if indicator in content_lower
        )
        negative_count = sum(
            1 for indicator in negative_indicators if indicator in content_lower
        )

        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"

    def _analyze_move_implications(
        self, offer_details: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze implications of their move"""
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})
        zopa = strategy.get("zopa_analysis", {})

        implications = {
            "within_zopa": False,
            "progress_toward_agreement": "unknown",
            "risk_level": "medium",
            "opportunities": [],
        }

        # Check if within ZOPA
        if "price_values" in offer_details and zopa.get("zopa_range"):
            price = offer_details["price_values"][0]
            zopa_range = zopa["zopa_range"]

            if zopa_range["lower_bound"] <= price <= zopa_range["upper_bound"]:
                implications["within_zopa"] = True
                implications["progress_toward_agreement"] = "good"

        # Identify opportunities
        if offer_details.get("price_mentioned"):
            implications["opportunities"].append("Price negotiation opportunity")

        for issue in ["delivery", "payment", "quality", "warranty"]:
            if offer_details.get(f"{issue}_mentioned"):
                implications["opportunities"].append(
                    f"{issue.capitalize()} trade-off opportunity"
                )

        return implications

    def _recommend_next_moves(
        self, move_type: str, concession_value: float, negotiation: Dict[str, Any]
    ) -> List[str]:
        """Recommend next moves based on their move"""
        recommendations = []

        if move_type == "counteroffer":
            recommendations.append(
                "Acknowledge their counter and respond with reciprocal move"
            )
            recommendations.append("Consider small concession to keep momentum")

        elif move_type == "concession":
            if concession_value > 0:
                recommendations.append("Acknowledge and appreciate their concession")
                recommendations.append("Make proportional reciprocal concession")
            else:
                recommendations.append("Question the value of their 'concession'")

        elif move_type == "final_offer":
            recommendations.append("Assess if this meets our minimum requirements")
            recommendations.append(
                "Consider asking for one small improvement before accepting"
            )
            recommendations.append("Be prepared to walk away if below reservation")

        elif move_type == "ultimatum":
            recommendations.append("Don't respond immediately to pressure")
            recommendations.append(
                "Reaffirm desire to find mutually acceptable solution"
            )
            recommendations.append("Consider calling their bluff if BATNA is strong")

        else:  # standard_offer or clarification
            recommendations.append("Provide clear response to their points")
            recommendations.append("Ask clarifying questions if needed")
            recommendations.append("Make reasonable counter-proposal")

        # Add general recommendations
        recommendations.append("Maintain professional tone regardless of move type")
        recommendations.append("Keep relationship preservation in mind")
        recommendations.append("Document all offers and counteroffers")

        return recommendations

    async def _determine_bargaining_response(
        self,
        their_move: Dict[str, Any],
        concession_plan: Dict[str, Any],
        negotiation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Determine our bargaining response"""
        move_type = their_move.get("move_type", "standard_offer")
        concession_value = their_move.get("concession_value", 0)

        # Get appropriate concession from plan
        concession_ladder = concession_plan.get("concession_ladder", [])
        timing_plan = concession_plan.get("timing_plan", {})

        # Determine which concession to use
        round_number = len(negotiation.get("offers_made", [])) + 1
        appropriate_concessions = []

        if round_number <= 2:
            appropriate_concessions = timing_plan.get("early_concessions", [])
        elif round_number <= 5:
            appropriate_concessions = timing_plan.get("mid_negotiation_concessions", [])
        else:
            appropriate_concessions = timing_plan.get("late_concessions", [])

        # Select concession
        selected_concession = None
        if appropriate_concessions:
            # Match concession value to theirs
            for concession in appropriate_concessions:
                if (
                    abs(concession.get("value", 0) - concession_value)
                    <= concession_value * 0.5
                ):
                    selected_concession = concession
                    break

            # If no match, use smallest appropriate concession
            if not selected_concession and appropriate_concessions:
                selected_concession = min(
                    appropriate_concessions, key=lambda x: x.get("value", 0)
                )

        # Determine response strategy
        if move_type == "final_offer":
            response_strategy = "evaluate_and_respond_finally"
        elif move_type == "ultimatum":
            response_strategy = "defuse_pressure_and_counter"
        elif concession_value > 0:
            response_strategy = "reciprocal_concession"
        else:
            response_strategy = "standard_counter"

        # Prepare response package
        response_package = self._prepare_response_package(
            response_strategy, selected_concession, their_move, negotiation
        )

        return {
            "response_strategy": response_strategy,
            "selected_concession": selected_concession,
            "response_package": response_package,
            "concession_made": selected_concession is not None,
            "value_created": response_package.get("value_created", False),
            "round_number": round_number,
            "timestamp": datetime.now().isoformat(),
        }

    def _prepare_response_package(
        self,
        strategy: str,
        concession: Dict[str, Any],
        their_move: Dict[str, Any],
        negotiation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Prepare response package"""
        if strategy == "reciprocal_concession":
            return self._prepare_reciprocal_concession_package(
                concession, their_move, negotiation
            )
        elif strategy == "evaluate_and_respond_finally":
            return self._prepare_final_response_package(their_move, negotiation)
        elif strategy == "defuse_pressure_and_counter":
            return self._prepare_pressure_response_package(their_move, negotiation)
        else:  # standard_counter
            return self._prepare_standard_counter_package(their_move, negotiation)

    def _prepare_reciprocal_concession_package(
        self,
        concession: Dict[str, Any],
        their_move: Dict[str, Any],
        negotiation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Prepare reciprocal concession package"""
        package = {
            "type": "reciprocal_concession",
            "acknowledgement": "I appreciate the movement in your position",
            "our_concession": concession,
            "condition": "if we can agree on the overall package",
            "value_created": False,
            "next_step": "await their response to our concession",
        }

        # Add value creation if possible
        trade_offs = (
            negotiation.get("strategy", {})
            .get("concession_plan", {})
            .get("trade_offs", [])
        )
        if trade_offs:
            package["value_creation_offer"] = trade_offs[0]
            package["value_created"] = True

        return package

    def _prepare_final_response_package(
        self, their_move: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare final response package"""
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})
        batna = strategy.get("batna_analysis", {})

        # Evaluate their final offer
        offer_value = their_move.get("concession_value", 0)
        reservation = targets.get("reservation_price", 0)

        if offer_value >= reservation * 0.9:  # Within 10% of reservation
            package = {
                "type": "accept_with_minor_improvement",
                "response": "We can work with this, with one small improvement",
                "improvement_request": "Could we adjust [specific term] slightly?",
                "value_created": False,
                "next_step": "final agreement if improvement accepted",
            }
        elif offer_value >= reservation:  # Meets reservation
            package = {
                "type": "accept",
                "response": "We accept your final offer",
                "value_created": False,
                "next_step": "proceed to agreement",
            }
        else:  # Below reservation
            package = {
                "type": "reject_with_batna",
                "response": "Unfortunately, this doesn't meet our minimum requirements",
                "batna_reference": f"Our alternative provides ${batna.get('our_batna', 0):,.0f} in value",
                "value_created": False,
                "next_step": "walk away or restart with new parameters",
            }

        return package

    def _prepare_pressure_response_package(
        self, their_move: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare response to pressure/ultimatum"""
        package = {
            "type": "defuse_and_counter",
            "response": "I understand you feel strongly about this",
            "defusion": "Let's step back and make sure we're both working toward a solution",
            "counter": "Here's what we can offer instead",
            "value_created": True,  # By reframing
            "next_step": "shift from pressure to problem-solving",
        }

        # Add creative option
        opportunities = negotiation.get("strategy", {}).get(
            "value_creation_opportunities", []
        )
        if opportunities:
            package["creative_option"] = opportunities[0]

        return package

    def _prepare_standard_counter_package(
        self, their_move: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare standard counter package"""
        package = {
            "type": "standard_counter",
            "response": "Thank you for your offer",
            "counter_position": "Based on our analysis, here's what we can offer",
            "rationale": "This reflects fair market value and our quality standards",
            "value_created": False,
            "next_step": "continue bargaining",
        }

        # Add prepared package if available
        packages = (
            negotiation.get("strategy", {})
            .get("concession_plan", {})
            .get("prepared_packages", [])
        )
        if packages:
            package["package_offer"] = packages[0]
            package["value_created"] = True

        return package

    def _format_bargaining_response(
        self, our_response: Dict[str, Any], negotiation_id: str
    ) -> str:
        """Format bargaining response"""
        response_package = our_response.get("response_package", {})
        package_type = response_package.get("type", "standard_counter")

        if package_type == "reciprocal_concession":
            concession = our_response.get("selected_concession", {})
            response = f"""I appreciate your movement on this. 

In the spirit of finding mutual agreement, I can offer: {concession.get('concession', 'a concession')} valued at approximately ${concession.get('value', 0):,.0f}.

This is contingent on us reaching agreement on the overall package. Does this move us closer to a deal?"""

        elif package_type == "accept_with_minor_improvement":
            response = f"""Thank you for your final offer. 

We can work with this proposal. Before finalizing, could we make one small adjustment: {response_package.get('improvement_request', 'to specific terms')}?

If this works for you, we have a deal."""

        elif package_type == "accept":
            response = """We accept your final offer. 

Let's proceed to formalize the agreement. I'll prepare the documentation and send it over for review."""

        elif package_type == "reject_with_batna":
            response = f"""I understand this is your final position. 

Unfortunately, it doesn't meet our minimum requirements for a sustainable partnership. Our alternative options provide better value at this time.

I appreciate the discussion and hope we can find opportunities to work together in the future."""

        elif package_type == "defuse_and_counter":
            response = f"""I understand the urgency you're conveying.

Let's take a step back and focus on finding a solution that works for both of us. The pressure might be preventing us from exploring creative options.

Instead of [their position], what if we considered: {response_package.get('creative_option', {}).get('opportunity', 'an alternative approach')}?

This could create value for both parties in different ways."""

        else:  # standard_counter
            if "package_offer" in response_package:
                package = response_package["package_offer"]
                response = f"""Thank you for your offer. 

Instead of focusing on individual points, I'd like to propose a comprehensive package: {package.get('package_name', 'Custom Package')}

This includes:
{chr(10).join([f'• {item}' for item in package.get('includes', [])])}

Total Value: {package.get('total_value', 'Significant savings')}
Conditions: {package.get('conditions', 'Standard terms')}

This package balances all factors and creates better overall value."""
            else:
                response = """Thank you for your offer.

Based on our analysis and market standards, here's what we can propose:

• Price: [Our counter price] 
• Terms: [Our counter terms]
• Delivery: [Our counter delivery]

This represents fair value considering the quality and service we provide. What are your thoughts on this proposal?"""

        # Add negotiation ID reference
        response = f"[Negotiation {negotiation_id}]\n\n{response}"

        return response

    async def _handle_closing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle closing phase"""
        negotiation_id = context.get("negotiation_id")
        if not negotiation_id or negotiation_id not in self.active_negotiations:
            return await self._handle_preparation(message, context)

        negotiation = self.active_negotiations[negotiation_id]

        # Analyze closing move
        closing_analysis = await self._analyze_closing_move(
            message.content, negotiation
        )

        # Determine closing response
        closing_response = await self._close_negotiation(closing_analysis, negotiation)

        # Update negotiation record
        negotiation["phase"] = NegotiationPhase.CLOSING.value
        negotiation["closing_analysis"] = closing_analysis
        negotiation["closing_response"] = closing_response

        # Format response
        response = self._format_closing_response(closing_response, negotiation_id)

        return Message(
            role=self.name,
            content=response,
            metadata={
                "negotiation_id": negotiation_id,
                "phase": NegotiationPhase.CLOSING.value,
                "agreement_reached": closing_response.get("agreement_reached", False),
                "next_actions": closing_response.get("next_actions", []),
            },
        )

    async def _analyze_closing_move(
        self, content: str, negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze closing move"""
        content_lower = content.lower()

        closing_indicators = {
            "acceptance": ["accept", "agree", "deal", "yes", "approved"],
            "conditional_acceptance": ["if", "provided", "contingent", "subject to"],
            "request_clarification": ["clarify", "explain", "understand", "confirm"],
            "final_counter": ["final", "last", "best", "ultimate"],
            "walk_away": ["cannot", "won't", "no deal", "unacceptable"],
        }

        move_type = None
        for move, indicators in closing_indicators.items():
            if any(indicator in content_lower for indicator in indicators):
                move_type = move
                break

        if not move_type:
            move_type = "continuation"

        # Extract specific terms
        terms = self._extract_closing_terms(content, negotiation)

        # Assess agreement completeness
        completeness = self._assess_agreement_completeness(terms, negotiation)

        return {
            "move_type": move_type,
            "extracted_terms": terms,
            "agreement_completeness": completeness,
            "emotional_tone": self._assess_emotional_tone(content),
            "certainty_level": self._assess_certainty_level(content),
            "timestamp": datetime.now().isoformat(),
        }

    def _extract_closing_terms(
        self, content: str, negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract closing terms from message"""
        terms = {}

        # Look for acceptance language
        import re

        # Price terms
        price_matches = re.findall(r"\$(\d+(?:,\d+)*(?:\.\d+)?)", content)
        if price_matches:
            try:
                terms["price"] = float(price_matches[0].replace(",", ""))
            except:
                pass

        # Quantity terms
        quantity_matches = re.findall(
            r"\b(\d+)\s*(?:reams?|cartons?|units?)\b", content.lower()
        )
        if quantity_matches:
            terms["quantity"] = int(quantity_matches[-1])

        # Timeline terms
        timeline_keywords = ["immediate", "asap", "within", "days", "weeks", "months"]
        for keyword in timeline_keywords:
            if keyword in content.lower():
                terms["timeline"] = keyword
                break

        # Other key terms
        key_terms = ["delivery", "payment", "quality", "warranty", "support"]
        for term in key_terms:
            if term in content.lower():
                terms[term] = "mentioned"

        return terms

    def _assess_agreement_completeness(
        self, terms: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> str:
        """Assess completeness of agreement"""
        required_terms = ["price", "quantity"]
        strategy = negotiation.get("strategy", {})
        key_issues = strategy.get("negotiation_params", {}).get("key_issues", [])

        # Check required terms
        missing_required = [term for term in required_terms if term not in terms]

        # Check negotiated issues
        missing_issues = [issue for issue in key_issues if issue not in terms]

        if not missing_required and not missing_issues:
            return "complete"
        elif not missing_required and len(missing_issues) <= 1:
            return "mostly_complete"
        elif len(missing_required) <= 1:
            return "partial"
        else:
            return "incomplete"

    def _assess_emotional_tone(self, content: str) -> str:
        """Assess emotional tone of closing move"""
        content_lower = content.lower()

        positive_words = ["excited", "pleased", "happy", "satisfied", "look forward"]
        negative_words = [
            "disappointed",
            "frustrated",
            "concerned",
            "reluctant",
            "hesitant",
        ]

        positive_count = sum(1 for word in positive_words if word in content_lower)
        negative_count = sum(1 for word in negative_words if word in content_lower)

        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"

    def _assess_certainty_level(self, content: str) -> str:
        """Assess certainty level of closing move"""
        content_lower = content.lower()

        certain_indicators = ["definitely", "certainly", "surely", "absolutely"]
        uncertain_indicators = ["maybe", "perhaps", "possibly", "might", "could"]

        certain_count = sum(
            1 for indicator in certain_indicators if indicator in content_lower
        )
        uncertain_count = sum(
            1 for indicator in uncertain_indicators if indicator in content_lower
        )

        if certain_count > uncertain_count:
            return "high"
        elif uncertain_count > certain_count:
            return "low"
        else:
            return "medium"

    async def _close_negotiation(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Close negotiation with appropriate response"""
        move_type = closing_analysis.get("move_type")
        completeness = closing_analysis.get("agreement_completeness")
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})

        if move_type == "acceptance" and completeness in [
            "complete",
            "mostly_complete",
        ]:
            # Successful close
            return self._prepare_successful_close(closing_analysis, negotiation)

        elif move_type == "conditional_acceptance":
            # Handle conditions
            return self._prepare_conditional_close(closing_analysis, negotiation)

        elif move_type == "final_counter":
            # Evaluate final counter
            return self._prepare_final_counter_close(closing_analysis, negotiation)

        elif move_type == "walk_away":
            # Handle walk away
            return self._prepare_walk_away_close(closing_analysis, negotiation)

        elif move_type == "request_clarification":
            # Provide clarification
            return self._prepare_clarification_close(closing_analysis, negotiation)

        else:
            # Continue or restart
            return self._prepare_continuation_close(closing_analysis, negotiation)

    def _prepare_successful_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare successful close"""
        terms = closing_analysis.get("extracted_terms", {})
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})

        # Calculate outcome
        outcome_analysis = self._analyze_negotiation_outcome(
            terms, targets, negotiation
        )

        return {
            "agreement_reached": True,
            "outcome_analysis": outcome_analysis,
            "response_type": "acceptance_confirmation",
            "next_actions": [
                "Prepare formal agreement document",
                "Schedule implementation kickoff",
                "Document lessons learned",
                "Update CRM with deal details",
            ],
            "celebration_note": "Congratulations on reaching an agreement!",
            "relationship_enhancement": "This agreement strengthens our partnership",
            "timestamp": datetime.now().isoformat(),
        }

    def _analyze_negotiation_outcome(
        self,
        terms: Dict[str, Any],
        targets: Dict[str, Any],
        negotiation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Analyze negotiation outcome"""
        achieved_price = terms.get("price", 0)
        target_price = targets.get("target_price", 0)
        reservation_price = targets.get("reservation_price", 0)

        # Calculate performance
        if target_price > 0:
            target_achievement = (achieved_price / target_price) * 100
        else:
            target_achievement = 100

        if reservation_price > 0:
            reservation_achievement = (achieved_price / reservation_price) * 100
        else:
            reservation_achievement = 100

        # Determine success level
        if target_achievement >= 100:
            success_level = "exceeded_target"
        elif target_achievement >= 95:
            success_level = "met_target"
        elif reservation_achievement >= 100:
            success_level = "above_reservation"
        else:
            success_level = "below_reservation"

        # Calculate value created
        rounds = len(negotiation.get("offers_made", []))
        time_elapsed = datetime.now() - datetime.fromisoformat(
            negotiation.get("started_at", datetime.now().isoformat())
        )

        return {
            "achieved_price": achieved_price,
            "target_price": target_price,
            "reservation_price": reservation_price,
            "target_achievement_percentage": round(target_achievement, 1),
            "reservation_achievement_percentage": round(reservation_achievement, 1),
            "success_level": success_level,
            "negotiation_rounds": rounds,
            "time_elapsed_days": time_elapsed.days,
            "efficiency_rating": self._calculate_efficiency_rating(
                rounds, time_elapsed, success_level
            ),
            "relationship_impact": (
                "positive" if success_level != "below_reservation" else "neutral"
            ),
            "lessons_identified": self._identify_lessons_learned(
                negotiation, success_level
            ),
        }

    def _calculate_efficiency_rating(
        self, rounds: int, time_elapsed: timedelta, success_level: str
    ) -> str:
        """Calculate negotiation efficiency rating"""
        if rounds <= 3 and time_elapsed.days <= 7:
            if success_level in ["exceeded_target", "met_target"]:
                return "excellent"
            else:
                return "efficient_but_suboptimal"
        elif rounds <= 5 and time_elapsed.days <= 14:
            if success_level in ["exceeded_target", "met_target", "above_reservation"]:
                return "good"
            else:
                return "average"
        else:
            if success_level in ["exceeded_target", "met_target"]:
                return "effective_but_slow"
            else:
                return "inefficient"

    def _identify_lessons_learned(
        self, negotiation: Dict[str, Any], success_level: str
    ) -> List[str]:
        """Identify lessons learned from negotiation"""
        lessons = []

        strategy = negotiation.get("strategy", {})
        offers_made = negotiation.get("offers_made", [])
        offers_received = negotiation.get("offers_received", [])

        # Analyze concession pattern
        if len(offers_made) > len(offers_received):
            lessons.append("We made more concessions than received - adjust balance")

        # Timing analysis
        if success_level == "exceeded_target":
            lessons.append("Successful strategy - replicate for similar negotiations")
        elif success_level == "below_reservation":
            lessons.append("Need better BATNA development or reservation price setting")

        # Relationship assessment
        if (
            negotiation.get("their_opening_position", {})
            .get("relationship_signals", {})
            .get("relationship_tone")
            == "positive"
        ):
            lessons.append("Positive relationship start contributed to success")

        return lessons if lessons else ["Standard negotiation process followed"]

    def _prepare_conditional_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare response to conditional acceptance"""
        return {
            "agreement_reached": False,
            "response_type": "address_conditions",
            "conditions": closing_analysis.get("extracted_terms", {}),
            "next_actions": [
                "Review and respond to each condition",
                "Propose modifications if needed",
                "Seek clarification on ambiguous conditions",
                "Prepare conditional acceptance document",
            ],
            "risk_assessment": "Medium - conditions may be deal-breakers",
            "recommended_approach": "Address conditions promptly and professionally",
            "timestamp": datetime.now().isoformat(),
        }

    def _prepare_final_counter_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare response to final counter"""
        terms = closing_analysis.get("extracted_terms", {})
        strategy = negotiation.get("strategy", {})
        targets = strategy.get("targets", {})

        # Evaluate final counter
        price = terms.get("price", 0)
        reservation = targets.get("reservation_price", 0)

        if price >= reservation:
            return {
                "agreement_reached": True,
                "response_type": "accept_final_counter",
                "evaluation": "Meets minimum requirements",
                "next_actions": ["Accept and proceed to agreement"],
                "timestamp": datetime.now().isoformat(),
            }
        else:
            return {
                "agreement_reached": False,
                "response_type": "reject_final_counter",
                "evaluation": "Below reservation price",
                "next_actions": [
                    "Politely decline",
                    "Reference BATNA",
                    "Leave door open for future",
                ],
                "timestamp": datetime.now().isoformat(),
            }

    def _prepare_walk_away_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare response to walk away"""
        return {
            "agreement_reached": False,
            "response_type": "handle_walk_away",
            "next_actions": [
                "Acknowledge their decision respectfully",
                "Express hope for future opportunities",
                "Document reasons for failure",
                "Learn from the experience",
            ],
            "relationship_preservation": "Important - maintain professional relationship",
            "follow_up_timing": "30-60 days for potential restart",
            "timestamp": datetime.now().isoformat(),
        }

    def _prepare_clarification_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare clarification response"""
        return {
            "agreement_reached": False,
            "response_type": "provide_clarification",
            "next_actions": [
                "Address each clarification request",
                "Provide clear, concise explanations",
                "Confirm understanding",
                "Proceed to close once clarified",
            ],
            "importance": "Critical - misunderstandings can derail agreement",
            "approach": "Patient, thorough, documented",
            "timestamp": datetime.now().isoformat(),
        }

    def _prepare_continuation_close(
        self, closing_analysis: Dict[str, Any], negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare continuation response"""
        return {
            "agreement_reached": False,
            "response_type": "continue_negotiation",
            "next_actions": [
                "Acknowledge current position",
                "Propose next steps",
                "Suggest additional options",
                "Maintain momentum",
            ],
            "recommended_direction": "Explore value creation options",
            "timing": "Prompt response to maintain engagement",
            "timestamp": datetime.now().isoformat(),
        }

    def _format_closing_response(
        self, closing_response: Dict[str, Any], negotiation_id: str
    ) -> str:
        """Format closing response"""
        response_type = closing_response.get("response_type")

        if response_type == "acceptance_confirmation":
            outcome = closing_response.get("outcome_analysis", {})
            response = f"""EXCELLENT! We have an agreement. 

Negotiation {negotiation_id} successfully closed.

AGREEMENT SUMMARY:
• Achieved Price: ${outcome.get('achieved_price', 0):,.0f}
• Target Achievement: {outcome.get('target_achievement_percentage', 0):.1f}%
• Success Level: {outcome.get('success_level', '').replace('_', ' ').title()}
• Efficiency Rating: {outcome.get('efficiency_rating', '').replace('_', ' ').title()}

{closing_response.get('celebration_note', 'Congratulations!')}

NEXT STEPS:
1. I'll prepare the formal agreement document
2. We'll schedule an implementation kickoff
3. Your account manager will follow up within 24 hours

Thank you for your partnership throughout this negotiation."""

        elif response_type == "address_conditions":
            response = f"""Thank you for the conditional acceptance. 

I understand there are specific conditions that need to be addressed. Let me review each one and provide clear responses.

Could you prioritize which conditions are most important? This will help me focus my response on the key issues.

Once we align on the conditions, we can finalize the agreement."""

        elif response_type == "accept_final_counter":
            response = f"""Thank you for your final counteroffer. 

After careful consideration, we accept your proposal. It meets our requirements for moving forward.

Let's proceed to formalize the agreement. I'll prepare the documentation and send it for your review."""

        elif response_type == "reject_final_counter":
            response = f"""Thank you for your final offer. 

Unfortunately, after thorough analysis, this proposal doesn't meet our minimum requirements for a sustainable partnership.

I appreciate the time and effort you've invested in these discussions. While we can't proceed at this time, I hope we can explore opportunities in the future."""

        elif response_type == "handle_walk_away":
            response = f"""I understand and respect your decision to discontinue negotiations at this time. 

Thank you for the candid discussion and the opportunity to explore a potential partnership. I've learned valuable insights from our conversations.

The door remains open should circumstances change. I wish you the best with your paper supply needs."""

        elif response_type == "provide_clarification":
            response = f"""Thank you for seeking clarification. 

I want to make sure we have complete understanding before proceeding. Let me address each of your points clearly:

[Provide specific clarifications here]

Does this address your questions? Once we're aligned, we can determine next steps."""

        else:  # continue_negotiation
            response = f"""Thank you for your response. 

I believe we're making good progress. To move forward, I suggest we focus on:

1. [Key issue 1]
2. [Key issue 2]
3. [Value creation opportunity]

Would you be open to exploring these areas in our next exchange? I'm confident we can find mutually acceptable solutions."""

        return response

    async def _handle_post_negotiation(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle post-negotiation phase"""
        negotiation_id = context.get("negotiation_id")

        # Assess negotiation outcome
        outcome = await self._assess_negotiation_outcome(
            message.content, negotiation_id
        )

        # Format response
        response = self._format_post_negotiation_response(outcome, negotiation_id)

        return Message(
            role=self.name,
            content=response,
            metadata={
                "negotiation_id": negotiation_id,
                "phase": NegotiationPhase.POST_NEGOTIATION.value,
                "assessment_complete": outcome.get("assessment_complete", False),
                "lessons_learned": outcome.get("lessons_learned", []),
            },
        )

    async def _assess_negotiation_outcome(
        self, content: str, negotiation_id: str
    ) -> Dict[str, Any]:
        """Assess overall negotiation outcome"""
        if negotiation_id in self.active_negotiations:
            negotiation = self.active_negotiations[negotiation_id]
            closing_response = negotiation.get("closing_response", {})

            if closing_response.get("agreement_reached"):
                outcome_type = "success"
                outcome_details = closing_response.get("outcome_analysis", {})
            else:
                outcome_type = "no_agreement"
                outcome_details = {"reason": "Negotiation ended without agreement"}

            # Extract lessons from content
            content_lessons = self._extract_lessons_from_content(content)

            # Combine with negotiation lessons
            all_lessons = (
                outcome_details.get("lessons_identified", []) + content_lessons
            )

            return {
                "negotiation_id": negotiation_id,
                "outcome_type": outcome_type,
                "outcome_details": outcome_details,
                "lessons_learned": all_lessons[:5],  # Top 5 lessons
                "improvement_opportunities": self._identify_improvements(
                    negotiation, outcome_type
                ),
                "recommended_follow_up": self._recommend_follow_up(
                    outcome_type, negotiation
                ),
                "assessment_complete": True,
            }
        else:
            return {
                "assessment_complete": False,
                "error": "Negotiation record not found",
                "recommendation": "Start new negotiation with thorough preparation",
            }

    def _extract_lessons_from_content(self, content: str) -> List[str]:
        """Extract lessons from post-negotiation content"""
        lessons = []
        content_lower = content.lower()

        if "communication" in content_lower:
            lessons.append("Communication effectiveness impacted outcome")

        if "preparation" in content_lower or "research" in content_lower:
            lessons.append("Preparation level influenced negotiation dynamics")

        if "relationship" in content_lower:
            lessons.append("Relationship factors played key role")

        if "timing" in content_lower or "time" in content_lower:
            lessons.append("Timing considerations affected process")

        if "creative" in content_lower or "options" in content_lower:
            lessons.append("Creative solution exploration was important")

        return lessons if lessons else ["Standard negotiation process followed"]

    def _identify_improvements(
        self, negotiation: Dict[str, Any], outcome_type: str
    ) -> List[str]:
        """Identify improvement opportunities"""
        improvements = []

        strategy = negotiation.get("strategy", {})
        rounds = len(negotiation.get("offers_made", []))

        if rounds > 6:
            improvements.append(
                "Too many rounds - improve efficiency with better opening positions"
            )

        if outcome_type == "no_agreement":
            improvements.append("Develop stronger BATNA before next negotiation")
            improvements.append("Improve reservation price calculation")

        # Check if value creation was explored
        value_creation = strategy.get("value_creation_opportunities", [])
        if not value_creation:
            improvements.append("Include more value creation options in preparation")

        return (
            improvements if improvements else ["Continue current effective practices"]
        )

    def _recommend_follow_up(
        self, outcome_type: str, negotiation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Recommend follow-up actions"""
        if outcome_type == "success":
            return {
                "immediate": [
                    "Document agreement",
                    "Schedule implementation",
                    "Assign account manager",
                ],
                "short_term": [
                    "30-day relationship check",
                    "Delivery confirmation",
                    "Quality verification",
                ],
                "long_term": [
                    "Quarterly business review",
                    "Relationship enhancement opportunities",
                    "Expansion discussions",
                ],
            }
        else:
            return {
                "immediate": [
                    "Document reasons for no agreement",
                    "Update CRM status",
                    "Learn from experience",
                ],
                "short_term": [
                    "30-day follow-up contact",
                    "Market condition monitoring",
                    "Alternative opportunity identification",
                ],
                "long_term": [
                    "Periodic relationship maintenance",
                    "Future opportunity readiness",
                    "Negotiation skill enhancement",
                ],
            }

    def _format_post_negotiation_response(
        self, outcome: Dict[str, Any], negotiation_id: str
    ) -> str:
        """Format post-negotiation response"""
        if not outcome.get("assessment_complete", False):
            return f"""I need more information to assess negotiation {negotiation_id}.

Could you provide details on:
1. Was an agreement reached?
2. What were the key terms?
3. How would you rate the overall process?
4. What lessons did you learn?

This will help me complete the assessment and provide meaningful recommendations."""

        outcome_type = outcome.get("outcome_type", "unknown")
        lessons = outcome.get("lessons_learned", [])
        improvements = outcome.get("improvement_opportunities", [])

        if outcome_type == "success":
            response = f"""NEGOTIATION ASSESSMENT: SUCCESS

Negotiation {negotiation_id} was successfully concluded with an agreement.

KEY LESSONS LEARNED:
"""
        else:
            response = f"""NEGOTIATION ASSESSMENT: NO AGREEMENT

Negotiation {negotiation_id} concluded without an agreement.

KEY LESSONS LEARNED:
"""

        for i, lesson in enumerate(lessons, 1):
            response += f"{i}. {lesson}\n"

        if improvements:
            response += "\nIMPROVEMENT OPPORTUNITIES:\n"
            for i, improvement in enumerate(improvements, 1):
                response += f"{i}. {improvement}\n"

        # Add follow-up recommendations
        follow_up = outcome.get("recommended_follow_up", {})
        if follow_up.get("immediate"):
            response += "\nRECOMMENDED ACTIONS:\n"
            for action in follow_up["immediate"]:
                response += f"• {action}\n"

        response += "\nThank you for the opportunity to support this negotiation. I'm ready to assist with future negotiations whenever needed."

        return response

    async def _structure_creative_deal(self, context: Dict[str, Any] = None) -> str:
        """Structure creative deal packages with multiple variables"""
        try:
            logger.info("Structuring creative deal package", context=context)

            # Get current negotiation state
            negotiation_id = context.get("negotiation_id", "unknown")
            negotiation = self.active_negotiations.get(negotiation_id, {})

            # Extract deal parameters
            price_range = negotiation.get("price_range", {})
            volume_requirements = negotiation.get("volume", 0)
            timeline = negotiation.get("timeline", "standard")
            special_requirements = negotiation.get("special_requirements", [])

            response = "CREATIVE DEAL STRUCTURE PROPOSAL:\n\n"

            # Base package
            response += "BASE PACKAGE:\n"
            response += f"• Volume: {volume_requirements:,} units\n"
            response += f"• Price: ${price_range.get('min', 0):,.2f} - ${price_range.get('max', 0):,.2f} per unit\n"
            response += f"• Delivery: {timeline}\n\n"

            # Alternative structures
            response += "ALTERNATIVE STRUCTURES:\n\n"

            # Volume-based tiers
            if volume_requirements > 1000:
                response += "1. TIERED VOLUME PRICING:\n"
                response += f"   • Tier 1 (1-{volume_requirements//3:,}): ${price_range.get('max', 0):,.2f}/unit\n"
                response += f"   • Tier 2 ({volume_requirements//3+1:,}-{volume_requirements//2:,}): ${price_range.get('max', 0)*0.95:,.2f}/unit\n"
                response += f"   • Tier 3 ({volume_requirements//2+1:,}+): ${price_range.get('min', 0):,.2f}/unit\n\n"

            # Payment terms flexibility
            response += "2. FLEXIBLE PAYMENT TERMS:\n"
            response += "   • Option A: Net 30, 2% discount\n"
            response += "   • Option B: Net 60, standard pricing\n"
            response += "   • Option C: Split payments, 1% premium\n\n"

            # Service add-ons
            response += "3. VALUE-ADDED SERVICES:\n"
            response += "   • Free delivery (orders >$10,000)\n"
            response += "   • Extended warranty (+6 months)\n"
            response += "   • Priority customer support\n"
            response += "   • Inventory management assistance\n\n"

            # Long-term partnership
            response += "4. PARTNERSHIP AGREEMENT:\n"
            response += "   • 12-month contract with locked-in pricing\n"
            response += "   • Quarterly volume commitments\n"
            response += "   • Early renewal bonus (5% discount)\n"
            response += "   • Preferred customer status\n\n"

            response += "This structure provides flexibility while ensuring mutual benefit. Which elements are most appealing to explore further?"

            return response

        except Exception as e:
            logger.error(f"Error structuring creative deal: {e}")
            return "I encountered an issue while structuring the deal package. Let me refocus on the core terms we've discussed."

    async def _handle_objections(
        self, objection: str, context: Dict[str, Any] = None
    ) -> str:
        """Handle objections and counterarguments effectively"""
        try:
            logger.info("Handling objection", objection=objection, context=context)

            # Categorize the objection
            objection_lower = objection.lower()
            objection_type = "general"

            if any(
                word in objection_lower
                for word in ["price", "cost", "expensive", "budget"]
            ):
                objection_type = "price"
            elif any(
                word in objection_lower
                for word in ["time", "delivery", "schedule", "deadline"]
            ):
                objection_type = "timeline"
            elif any(
                word in objection_lower
                for word in ["quality", "specs", "requirements", "standard"]
            ):
                objection_type = "quality"
            elif any(
                word in objection_lower
                for word in ["competitor", "alternative", "other", "comparison"]
            ):
                objection_type = "competition"
            elif any(
                word in objection_lower
                for word in ["authority", "decision", "approve", "boss"]
            ):
                objection_type = "authority"

            response = "I understand your concern. Let me address that directly.\n\n"

            # Handle based on objection type
            if objection_type == "price":
                response += "REGARDING PRICING:\n"
                response += "• I appreciate that budget is a key consideration\n"
                response += (
                    "• Let's explore the total value equation, not just upfront costs\n"
                )
                response += (
                    "• Consider the long-term savings from our quality and service\n"
                )
                response += (
                    "• We have flexible payment options that can help with cash flow\n"
                )
                response += (
                    "• What specific budget parameters are you working within?\n\n"
                )
                response += "VALUE DEMONSTRATION:\n"
                response += (
                    "• Our products last 20% longer than standard alternatives\n"
                )
                response += "• Included support services save you administrative time\n"
                response += "• Bulk pricing provides significant per-unit savings\n"

            elif objection_type == "timeline":
                response += "REGARDING TIMELINE:\n"
                response += "• I understand timing is critical for your operations\n"
                response += "• Let's discuss what timeline would work best for you\n"
                response += "• We have expedited delivery options available\n"
                response += (
                    "• We can structure partial shipments to meet urgent needs\n"
                )
                response += "• What's driving the timeline requirement?\n\n"
                response += "TIMELINE OPTIONS:\n"
                response += "• Standard delivery: 7-10 business days\n"
                response += "• Expedited: 3-5 business days (+10% fee)\n"
                response += "• Emergency: 24-48 hours (subject to availability)\n"

            elif objection_type == "quality":
                response += "REGARDING QUALITY CONCERNS:\n"
                response += "• Quality is indeed fundamental - I'm glad you're asking\n"
                response += "• Our products meet or exceed all industry standards\n"
                response += "• We provide detailed specifications and certifications\n"
                response += "• Sample products available for your evaluation\n"
                response += (
                    "• What specific quality requirements are most important?\n\n"
                )
                response += "QUALITY ASSURANCE:\n"
                response += "• ISO 9001 certified manufacturing\n"
                response += "• 99.5% defect-free rate\n"
                response += "• Comprehensive quality testing\n"
                response += "• Full satisfaction guarantee\n"

            elif objection_type == "competition":
                response += "REGARDING COMPETITIVE OPTIONS:\n"
                response += "• It's smart to evaluate all your options\n"
                response += "• I'd be happy to discuss how we compare\n"
                response += "• Focus on total value, not just initial price\n"
                response += "• Consider service, reliability, and partnership value\n"
                response += "• What criteria are most important in your comparison?\n\n"
                response += "COMPETITIVE ADVANTAGES:\n"
                response += "• Superior customer service and support\n"
                response += "• Faster resolution of issues\n"
                response += "• More flexible terms and customization\n"
                response += "• Proven track record with similar companies\n"

            elif objection_type == "authority":
                response += "REGARDING DECISION AUTHORITY:\n"
                response += "• I completely understand the approval process\n"
                response += (
                    "• What information would help you present this internally?\n"
                )
                response += (
                    "• I can provide supporting materials for your presentation\n"
                )
                response += "• Would it be helpful to include your decision-maker in our next discussion?\n\n"
                response += "DECISION SUPPORT:\n"
                response += "• Executive summary with key benefits\n"
                response += "• ROI analysis and cost justification\n"
                response += "• Implementation timeline and milestones\n"
                response += "• References from similar companies\n"

            else:
                response += "ADDRESSING YOUR CONCERN:\n"
                response += "• Thank you for raising this important point\n"
                response += "• Let me make sure I understand your concern fully\n"
                response += (
                    "• Could you help me understand what's behind this hesitation?\n"
                )
                response += (
                    "• I want to ensure we address all your questions thoroughly\n\n"
                )
                response += "NEXT STEPS:\n"
                response += (
                    "• Let's discuss the specific aspects you'd like to explore\n"
                )
                response += "• I can provide additional information or clarification\n"
                response += "• Would you like to schedule time to dive deeper into this topic?\n"

            response += "\nWhat would help move us forward on this point?"

            return response

        except Exception as e:
            logger.error(f"Error handling objection: {e}")
            return "I appreciate you raising that concern. Let me gather some additional information to address it properly. Could you help me understand the specific aspect that's most important to you?"
