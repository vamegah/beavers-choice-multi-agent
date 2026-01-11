# src/agents/sales/sales_agent.py
import asyncio
import json
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.calculator_tools import CalculatorTools
from src.agents.tools.database_tools import DatabaseTools
from src.agents.tools.validation_tools import ValidationTools
from src.config.logging import get_logger
from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.product_repository import ProductRepository
from src.database.repositories.sales_repository import SalesRepository
from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.utils.llm.prompt_templates import AgentRole

# Configure logger for this module
logger = get_logger(__name__)


class SalesStage(str, Enum):
    PROSPECTING = "prospecting"
    QUALIFICATION = "qualification"
    NEEDS_ANALYSIS = "needs_analysis"
    SOLUTION_PRESENTATION = "solution_presentation"
    NEGOTIATION = "negotiation"
    CLOSING = "closing"
    POST_SALE = "post_sale"


class SalesAgent(SpecializedAgent):
    """Advanced sales agent with full sales pipeline management capabilities"""

    def __init__(
        self,
        sales_repo: SalesRepository = None,
        customer_repo: CustomerRepository = None,
        product_repo: ProductRepository = None,
        rag_system=None,
    ):
        super().__init__(
            role=AgentRole.SALES,
            name="Sales Specialist Agent",
            description="Manages complete sales pipeline from lead generation to closing, specializing in paper products",
            capabilities=[
                "lead_generation",
                "lead_qualification",
                "needs_assessment",
                "solution_recommendation",
                "quote_generation",
                "sales_pipeline_management",
                "customer_relationship_management",
                "sales_forecasting",
                "competitor_analysis",
            ],
        )

        self.sales_repo = sales_repo or SalesRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.product_repo = product_repo or ProductRepository()
        self.rag_system = rag_system  # Optional RAG system for product information

        # Sales pipeline tracking
        self.active_leads: Dict[str, Dict[str, Any]] = {}
        self.sales_pipeline: Dict[str, List[Dict[str, Any]]] = {}

        # Sales targets and metrics
        self.monthly_target = 100000  # $100K monthly target
        self.quarterly_target = 300000  # $300K quarterly target
        self.current_month_sales = 0
        self.current_quarter_sales = 0

        # Initialize sales-specific tools
        self._initialize_sales_tools()

        # Enhanced system prompt
        self.system_prompt = self._advanced_sales_system_prompt()

        # Load sales scripts and templates
        self._load_sales_resources()

    def _advanced_sales_system_prompt(self) -> str:
        """Advanced sales-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are an expert Sales Specialist for Beaver's Choice Paper Company with 10+ years experience.

CORE COMPETENCIES:
1. Lead Qualification & Needs Analysis
2. Product Knowledge & Solution Design
3. Value Proposition Development
4. Sales Pipeline Management
5. Customer Relationship Building

SALES METHODOLOGY: SPIN Selling (Situation, Problem, Implication, Need-payoff)

PRODUCT PORTFOLIO:
1. Office Paper Series: Standard copier paper, premium laser paper, inkjet paper
2. Specialty Paper: Certificate paper, resume paper, cardstock
3. Eco-Friendly Line: Recycled paper, FSC-certified paper, tree-free alternatives
4. Custom Solutions: Branded paper, special sizes, unique finishes

SALES PROCESS STAGES:
1. Prospecting → 2. Qualification → 3. Needs Analysis → 4. Solution Presentation
5. Negotiation → 6. Closing → 7. Post-Sale Support

ALWAYS:
- Ask probing questions to understand real needs
- Focus on value, not just price
- Provide data-driven recommendations
- Follow up systematically
- Document all interactions
        """

    def _load_sales_resources(self):
        """Load sales scripts, templates, and objection handlers"""
        self.sales_scripts = {
            "initial_contact": {
                "template": """Hello {customer_name}, this is {agent_name} from Beaver's Choice Paper Company. 
I noticed {observation_about_customer} and wanted to connect about how we might help with your paper needs.""",
                "variables": ["customer_name", "observation_about_customer"],
            },
            "needs_discovery": {
                "questions": [
                    "What types of paper products are you currently using?",
                    "What challenges are you experiencing with your current paper supply?",
                    "How important are factors like quality, consistency, and sustainability to your organization?",
                    "What volume of paper do you typically use monthly?",
                    "What's your current procurement process for paper products?",
                ]
            },
            "value_proposition": {
                "premium": """Our premium paper line offers 30% better opacity and 25% brighter whiteness than standard options, 
resulting in more professional-looking documents and enhanced brand perception.""",
                "eco_friendly": """Our eco-friendly papers are 100% recycled with FSC certification, 
helping you meet sustainability goals while maintaining premium quality.""",
                "cost_saving": """By consolidating your paper purchases with us, we can typically save customers 15-25% 
through volume discounts and optimized logistics.""",
            },
            "objection_handlers": {
                "price": """I understand price is important. Let me show you the total cost of ownership 
including factors like reduced jams, better print quality, and our guaranteed delivery.""",
                "competitor": """That's a good option. What I'd highlight about our difference is {unique_value_proposition}. 
Many of our customers switched because of {specific_benefit}.""",
                "satisfied_current": """That's great to hear you're happy with your current supplier. 
Many of our clients initially felt the same way, but found additional value in {key_differentiator}. 
Would you be open to a brief comparison?""",
            },
        }

    def _initialize_sales_tools(self):
        """Initialize advanced sales tools"""
        # Core sales tools
        self.add_tool(
            name="create_lead",
            tool_func=self._create_lead_record,
            description="Create a new lead record in CRM with contact information and source",
        )

        self.add_tool(
            name="qualify_lead",
            tool_func=self._qualify_lead,
            description="Qualify lead using BANT criteria (Budget, Authority, Need, Timeline)",
        )

        self.add_tool(
            name="analyze_customer_needs",
            tool_func=self._analyze_customer_needs,
            description="Analyze customer needs and pain points to recommend solutions",
        )

        self.add_tool(
            name="generate_sales_proposal",
            tool_func=self._generate_sales_proposal,
            description="Generate comprehensive sales proposal with solution, pricing, and ROI analysis",
        )

        self.add_tool(
            name="update_sales_pipeline",
            tool_func=self._update_sales_pipeline,
            description="Update lead status in sales pipeline and track progress",
        )

        self.add_tool(
            name="calculate_roi",
            tool_func=self._calculate_roi,
            description="Calculate Return on Investment for proposed solution",
        )

        self.add_tool(
            name="forecast_sales",
            tool_func=self._forecast_sales,
            description="Generate sales forecast based on pipeline and historical data",
        )

        self.add_tool(
            name="check_competitor_pricing",
            tool_func=self._check_competitor_pricing,
            description="Check competitor pricing and positioning for comparison",
        )

        self.add_tool(
            name="schedule_follow_up",
            tool_func=self._schedule_follow_up,
            description="Schedule follow-up activities and set reminders",
        )

        # Database tools
        self.db_tools = DatabaseTools()
        self.calc_tools = CalculatorTools()
        self.validation_tools = ValidationTools()

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process sales inquiries with advanced pipeline management"""
        try:
            self._update_state("processing")

            # Add sales context
            sales_context = {
                **(context or {}),
                "sales_stage": await self._determine_sales_stage(message.content),
                "agent_name": self.name,
                "company": "Beaver's Choice Paper Company",
            }

            # Check if this is a new lead or existing customer
            customer_info = await self._identify_customer(message, context)
            if customer_info:
                sales_context["customer_info"] = customer_info

            # Process based on sales stage
            response = await self._process_by_sales_stage(message, sales_context)

            # Update sales metrics
            await self._update_sales_metrics(response, sales_context)

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Sales agent processing error: {e}")
            self._update_state("error")
            return Message(
                sender_role=AgentRole.SALES,
                content="I apologize, but I encountered an error processing your sales inquiry. Let me connect you with a human representative.",
                metadata={"error": str(e), "escalation_needed": True},
            )

    async def _determine_sales_stage(self, content: str) -> SalesStage:
        """Determine the sales stage from message content"""
        content_lower = content.lower()

        if any(
            word in content_lower
            for word in ["new", "interested", "contact", "information", "brochure"]
        ):
            return SalesStage.PROSPECTING
        elif any(
            word in content_lower for word in ["quote", "price", "cost", "how much"]
        ):
            return SalesStage.QUALIFICATION
        elif any(
            word in content_lower
            for word in ["problem", "issue", "challenge", "need", "requirement"]
        ):
            return SalesStage.NEEDS_ANALYSIS
        elif any(
            word in content_lower
            for word in ["solution", "recommend", "suggest", "proposal"]
        ):
            return SalesStage.SOLUTION_PRESENTATION
        elif any(
            word in content_lower
            for word in ["discount", "deal", "negotiate", "better price"]
        ):
            return SalesStage.NEGOTIATION
        elif any(
            word in content_lower
            for word in ["order", "buy", "purchase", "close", "agreement"]
        ):
            return SalesStage.CLOSING
        elif any(
            word in content_lower
            for word in ["support", "follow up", "delivery", "invoice"]
        ):
            return SalesStage.POST_SALE
        else:
            return SalesStage.PROSPECTING

    async def _identify_customer(
        self, message: Message, context: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Identify if customer exists in database"""
        try:
            # Extract potential identifiers from message
            identifiers = self._extract_customer_identifiers(message.content)

            if identifiers.get("email"):
                customer = await self.customer_repo.get_customer_by_email(
                    identifiers["email"]
                )
                if customer:
                    return customer

            if identifiers.get("company"):
                customer = await self.customer_repo.get_customer_by_company(
                    identifiers["company"]
                )
                if customer:
                    return customer

            # Check context for customer ID
            if context and context.get("customer_id"):
                customer = await self.customer_repo.get_customer(context["customer_id"])
                if customer:
                    return customer

            return None

        except Exception as e:
            logger.error(f"Customer identification failed: {e}")
            return None

    def _extract_customer_identifiers(self, content: str) -> Dict[str, str]:
        """Extract customer identifiers from text"""
        identifiers = {}

        # Simple email extraction
        import re

        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
        emails = re.findall(email_pattern, content)
        if emails:
            identifiers["email"] = emails[0]

        # Company name patterns
        company_keywords = ["company", "firm", "corporation", "inc", "llc", "ltd"]
        words = content.split()
        for i, word in enumerate(words):
            if word.lower() in company_keywords and i > 0:
                identifiers["company"] = words[i - 1]
                break

        return identifiers

    async def _process_by_sales_stage(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Process message based on sales stage"""
        sales_stage = context.get("sales_stage", SalesStage.PROSPECTING)

        if sales_stage == SalesStage.PROSPECTING:
            return await self._handle_prospecting(message, context)
        elif sales_stage == SalesStage.QUALIFICATION:
            return await self._handle_qualification(message, context)
        elif sales_stage == SalesStage.NEEDS_ANALYSIS:
            return await self._handle_needs_analysis(message, context)
        elif sales_stage == SalesStage.SOLUTION_PRESENTATION:
            return await self._handle_solution_presentation(message, context)
        elif sales_stage == SalesStage.NEGOTIATION:
            return await self._handle_negotiation(message, context)
        elif sales_stage == SalesStage.CLOSING:
            return await self._handle_closing(message, context)
        elif sales_stage == SalesStage.POST_SALE:
            return await self._handle_post_sale(message, context)
        else:
            return await self._handle_prospecting(message, context)

    async def _handle_prospecting(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle initial prospecting stage"""
        # Create lead record
        lead_data = await self._extract_lead_data(message.content)
        lead_id = await self._create_lead_record(lead_data)

        # Generate prospecting response
        script = self.sales_scripts["initial_contact"]
        response_text = script["template"].format(
            customer_name=lead_data.get("contact_name", "there"),
            agent_name=self.name,
            observation_about_customer="you're interested in paper products",
        )

        # Add qualification questions
        questions = "\n".join(
            [
                f"{i+1}. {q}"
                for i, q in enumerate(
                    self.sales_scripts["needs_discovery"]["questions"][:3]
                )
            ]
        )

        full_response = f"""{response_text}

To better understand how we can help, could you share:
{questions}"""

        return Message(
            sender_role=AgentRole.SALES,
            content=full_response,
            metadata={
                "lead_id": lead_id,
                "sales_stage": SalesStage.PROSPECTING.value,
                "next_step": "qualification",
                "follow_up_days": 3,
            },
        )

    async def _handle_qualification(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle lead qualification"""
        customer_info = context.get("customer_info", {})

        # Apply BANT qualification
        bant_score = await self._qualify_lead(message.content, customer_info)

        if bant_score >= 0.7:  # Highly qualified
            response = """Excellent! Based on what you've shared, you appear to be a great fit for our solutions. 

Let me gather a bit more detail about your specific needs so I can prepare the most relevant recommendations."""

            next_stage = SalesStage.NEEDS_ANALYSIS

        elif bant_score >= 0.4:  # Moderately qualified
            response = """Thank you for that information. I'd like to understand a bit more about your requirements and timeline to ensure we're aligned."""

            next_stage = SalesStage.QUALIFICATION

        else:  # Poorly qualified
            response = """I appreciate your interest. Let me provide some general information about our paper products, and we can revisit when your needs become more specific."""

            next_stage = SalesStage.PROSPECTING

        # Add product catalog snippet
        catalog_snippet = await self._get_product_catalog_snippet()

        return Message(
            sender_role=AgentRole.SALES,
            content=f"{response}\n\n{catalog_snippet}",
            metadata={
                "bant_score": bant_score,
                "qualification_level": (
                    "high"
                    if bant_score >= 0.7
                    else "medium"
                    if bant_score >= 0.4
                    else "low"
                ),
                "sales_stage": SalesStage.QUALIFICATION.value,
                "next_stage": next_stage.value,
            },
        )

    async def _handle_needs_analysis(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle needs analysis stage"""
        # Analyze needs using SPIN methodology
        needs_analysis = await self._analyze_customer_needs(message.content, context)

        # Generate tailored response
        response = f"""Based on your needs analysis, I understand you're looking for:

{needs_analysis.get('summary', 'Paper solutions that meet your requirements')}

Key Requirements Identified:
{chr(10).join([f'• {req}' for req in needs_analysis.get('key_requirements', [])])}

Let me prepare some specific recommendations that address these points."""

        return Message(
            sender_role=AgentRole.SALES,
            content=response,
            metadata={
                "needs_analysis": needs_analysis,
                "sales_stage": SalesStage.NEEDS_ANALYSIS.value,
                "next_step": "solution_presentation",
                "recommendation_count": len(
                    needs_analysis.get("suggested_solutions", [])
                ),
            },
        )

    async def _handle_solution_presentation(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle solution presentation"""
        needs_analysis = context.get("metadata", {}).get("needs_analysis", {})

        # Generate proposal
        proposal = await self._generate_sales_proposal(
            requirements=needs_analysis.get("key_requirements", []),
            budget_constraints=needs_analysis.get("budget", {}),
            timeline=needs_analysis.get("timeline", "standard"),
        )

        # Format proposal response
        response = f"""I've prepared a tailored solution for you:

SOLUTION OVERVIEW:
{proposal.get('solution_summary', 'Customized paper solution')}

KEY BENEFITS:
{chr(10).join([f'• {benefit}' for benefit in proposal.get('key_benefits', [])])}

ESTIMATED INVESTMENT: ${proposal.get('total_price', 0):,.2f}
PROJECTED ROI: {proposal.get('roi_percentage', 0)}%

Would you like me to prepare a formal quote with exact pricing?"""

        return Message(
            sender_role=AgentRole.SALES,
            content=response,
            metadata={
                "proposal_id": proposal.get("proposal_id"),
                "estimated_value": proposal.get("total_price", 0),
                "sales_stage": SalesStage.SOLUTION_PRESENTATION.value,
                "next_step": "quote_preparation",
            },
        )

    async def _handle_negotiation(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle negotiation stage"""
        # Extract negotiation points
        negotiation_points = self._extract_negotiation_points(message.content)

        # Generate negotiation response
        response = await self._generate_negotiation_response(
            negotiation_points, context
        )

        return Message(
            sender_role=AgentRole.SALES,
            content=response,
            metadata={
                "negotiation_points": negotiation_points,
                "sales_stage": SalesStage.NEGOTIATION.value,
                "counter_offers_made": len(negotiation_points.get("requests", [])),
            },
        )

    async def _handle_closing(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle closing stage"""
        # Process closing request
        closing_result = await self._process_closing_request(message.content, context)

        if closing_result.get("success"):
            response = f"""Excellent! Your order has been confirmed.

ORDER DETAILS:
Order ID: {closing_result.get('order_id')}
Total Amount: ${closing_result.get('total_amount', 0):,.2f}
Estimated Delivery: {closing_result.get('delivery_date', '5-7 business days')}

Next Steps:
1. You'll receive an order confirmation email
2. Our logistics team will schedule delivery
3. Your account manager will follow up in 3 days

Thank you for choosing Beaver's Choice Paper Company!"""
        else:
            response = f"""I understand you're ready to proceed. Let me quickly confirm the details and prepare the final agreement.

{closing_result.get('message', 'Please review the terms and let me know if you have any questions.')}"""

        return Message(
            sender_role=AgentRole.SALES,
            content=response,
            metadata={
                "order_created": closing_result.get("success", False),
                "order_id": closing_result.get("order_id"),
                "sales_stage": SalesStage.CLOSING.value,
                "deal_value": closing_result.get("total_amount", 0),
            },
        )

    async def _handle_post_sale(
        self, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle post-sale support"""
        # Process post-sale inquiry
        support_response = await self._handle_post_sale_inquiry(
            message.content, context
        )

        return Message(
            sender_role=AgentRole.SALES,
            content=support_response,
            metadata={
                "sales_stage": SalesStage.POST_SALE.value,
                "support_type": "post_sale_followup",
            },
        )

    # Tool Implementations

    async def _create_lead_record(self, lead_data: Dict[str, Any]) -> str:
        """Create a new lead record"""
        try:
            # Generate lead ID
            lead_id = f"LEAD{datetime.now().strftime('%Y%m%d%H%M%S')}"

            lead_record = {
                "lead_id": lead_id,
                "contact_name": lead_data.get("contact_name", "Unknown"),
                "company": lead_data.get("company", "Unknown"),
                "email": lead_data.get("email"),
                "phone": lead_data.get("phone"),
                "source": lead_data.get("source", "web_inquiry"),
                "initial_interest": lead_data.get("interest", "general"),
                "created_at": datetime.now().isoformat(),
                "status": "new",
                "assigned_to": self.agent_id,
                "score": 0,
            }

            # Save to database
            await self.sales_repo.save_lead(lead_record)

            # Add to active leads
            self.active_leads[lead_id] = {
                "record": lead_record,
                "last_contact": datetime.now(),
                "next_follow_up": datetime.now() + timedelta(days=3),
            }

            logger.info(f"Created new lead: {lead_id}")
            return lead_id

        except Exception as e:
            logger.error(f"Failed to create lead record: {e}")
            return f"ERROR_{datetime.now().timestamp()}"

    async def _extract_lead_data(self, content: str) -> Dict[str, Any]:
        """Extract lead data from message"""
        # This would use NLP in production
        # Simplified version for demonstration
        lead_data = {
            "contact_name": self._extract_name(content),
            "company": self._extract_company(content),
            "email": self._extract_email(content),
            "phone": self._extract_phone(content),
            "interest": self._categorize_interest(content),
            "source": "chat_inquiry",
        }

        return lead_data

    def _extract_name(self, content: str) -> str:
        """Extract name from content"""
        # Simplified - in production would use NER
        if "my name is" in content.lower():
            parts = content.lower().split("my name is")
            if len(parts) > 1:
                return parts[1].strip().split()[0].title()
        return "Unknown"

    def _extract_company(self, content: str) -> str:
        """Extract company name"""
        import re

        company_patterns = [
            r"(?:company|firm|business|org)\s+(?:named|called|is)\s+([A-Z][a-zA-Z\s]+)",
            r"(?:I work at|I'm from|at)\s+([A-Z][a-zA-Z\s]+)",
        ]

        for pattern in company_patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                return match.group(1).strip()

        return "Unknown"

    def _extract_email(self, content: str) -> Optional[str]:
        """Extract email address"""
        import re

        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
        emails = re.findall(email_pattern, content)
        return emails[0] if emails else None

    def _extract_phone(self, content: str) -> Optional[str]:
        """Extract phone number"""
        import re

        phone_pattern = r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"
        phones = re.findall(phone_pattern, content)
        return phones[0] if phones else None

    def _categorize_interest(self, content: str) -> str:
        """Categorize lead interest"""
        content_lower = content.lower()

        if any(word in content_lower for word in ["quote", "price", "cost"]):
            return "pricing"
        elif any(word in content_lower for word in ["product", "spec", "feature"]):
            return "product_info"
        elif any(word in content_lower for word in ["bulk", "volume", "corporate"]):
            return "corporate"
        elif any(word in content_lower for word in ["eco", "green", "sustainable"]):
            return "sustainability"
        else:
            return "general"

    async def _qualify_lead(
        self, content: str, customer_info: Dict[str, Any] = None
    ) -> float:
        """Qualify lead using BANT methodology"""
        score = 0.0
        factors = []

        # Budget (25% of score)
        budget_indicators = ["budget", "price range", "cost", "allocation", "funding"]
        if any(indicator in content.lower() for indicator in budget_indicators):
            score += 0.25
            factors.append("budget_discussed")

        # Authority (25% of score)
        if customer_info and customer_info.get("decision_maker"):
            score += 0.25
            factors.append("decision_maker_identified")
        elif any(
            word in content.lower() for word in ["i decide", "i approve", "my decision"]
        ):
            score += 0.25
            factors.append("decision_authority_indicated")

        # Need (30% of score)
        need_indicators = [
            "need",
            "require",
            "problem",
            "challenge",
            "issue",
            "looking for",
        ]
        need_count = sum(
            1 for indicator in need_indicators if indicator in content.lower()
        )
        score += min(0.30, need_count * 0.10)
        if need_count > 0:
            factors.append(f"needs_identified_{need_count}")

        # Timeline (20% of score)
        timeline_indicators = [
            "soon",
            "immediate",
            "urgent",
            "this month",
            "next week",
            "deadline",
        ]
        if any(indicator in content.lower() for indicator in timeline_indicators):
            score += 0.20
            factors.append("timeline_specified")

        # Company size bonus (if corporate)
        if customer_info and customer_info.get("company_size") in [
            "large",
            "enterprise",
        ]:
            score += 0.10
            factors.append("enterprise_account")

        return min(score, 1.0)

    async def _analyze_customer_needs(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze customer needs using SPIN methodology"""
        # Situation questions
        situation = self._extract_situation(content)

        # Problem questions
        problems = self._extract_problems(content)

        # Implication questions
        implications = await self._derive_implications(problems)

        # Need-payoff questions
        needs = await self._identify_needs(problems, implications)

        # Suggest solutions
        suggested_solutions = await self._suggest_solutions(needs, context)

        return {
            "situation": situation,
            "problems": problems,
            "implications": implications,
            "needs": needs,
            "suggested_solutions": suggested_solutions,
            "summary": self._generate_needs_summary(situation, problems, needs),
        }

    def _extract_situation(self, content: str) -> List[str]:
        """Extract situation information"""
        situation_keywords = [
            "currently",
            "currently using",
            "right now",
            "presently",
            "existing",
        ]
        sentences = content.split(".")

        situations = []
        for sentence in sentences:
            if any(keyword in sentence.lower() for keyword in situation_keywords):
                situations.append(sentence.strip())

        return situations[:3]  # Return top 3

    def _extract_problems(self, content: str) -> List[Dict[str, Any]]:
        """Extract problems and pain points"""
        problem_keywords = [
            "problem",
            "issue",
            "challenge",
            "difficulty",
            "struggle",
            "pain",
        ]
        sentiment_indicators = [
            "not happy",
            "unsatisfied",
            "disappointed",
            "frustrated",
        ]

        problems = []
        sentences = content.split(".")

        for sentence in sentences:
            sentence_lower = sentence.lower()

            # Check for problem indicators
            if any(
                keyword in sentence_lower
                for keyword in problem_keywords + sentiment_indicators
            ):
                problem = {
                    "description": sentence.strip(),
                    "severity": self._assess_problem_severity(sentence),
                    "category": self._categorize_problem(sentence),
                }
                problems.append(problem)

        return problems

    def _assess_problem_severity(self, sentence: str) -> str:
        """Assess problem severity"""
        severity_indicators = {
            "high": ["critical", "urgent", "emergency", "must", "essential", "vital"],
            "medium": ["important", "significant", "major", "serious"],
            "low": ["minor", "slight", "small", "occasional"],
        }

        sentence_lower = sentence.lower()
        for severity, indicators in severity_indicators.items():
            if any(indicator in sentence_lower for indicator in indicators):
                return severity

        return "medium"

    def _categorize_problem(self, sentence: str) -> str:
        """Categorize problem type"""
        categories = {
            "cost": ["expensive", "costly", "price", "budget", "afford"],
            "quality": ["quality", "poor", "bad", "inferior", "subpar"],
            "reliability": ["unreliable", "inconsistent", "variable", "unpredictable"],
            "delivery": ["delivery", "shipping", "late", "delay", "timing"],
            "sustainability": [
                "eco",
                "environment",
                "sustainable",
                "green",
                "recycled",
            ],
        }

        sentence_lower = sentence.lower()
        for category, keywords in categories.items():
            if any(keyword in sentence_lower for keyword in keywords):
                return category

        return "general"

    async def _derive_implications(self, problems: List[Dict[str, Any]]) -> List[str]:
        """Derive implications of problems"""
        implications = []

        for problem in problems:
            category = problem.get("category")
            severity = problem.get("severity")

            implication_templates = {
                "cost": [
                    f"Higher operational expenses impacting profitability",
                    f"Reduced budget for other important initiatives",
                    f"Negative impact on competitive pricing",
                ],
                "quality": [
                    f"Poor quality output affecting professional image",
                    f"Customer dissatisfaction and potential loss of business",
                    f"Waste due to rework and rejects",
                ],
                "reliability": [
                    f"Production delays and missed deadlines",
                    f"Strained relationships with clients/partners",
                    f"Emergency procurement at premium prices",
                ],
                "delivery": [
                    f"Disrupted production schedules",
                    f"Emergency workarounds increasing costs",
                    f"Missed market opportunities",
                ],
                "sustainability": [
                    f"Failure to meet environmental targets",
                    f"Negative brand perception among eco-conscious customers",
                    f"Potential regulatory compliance issues",
                ],
            }

            templates = implication_templates.get(category, [])
            if templates:
                # Select template based on severity
                if severity == "high":
                    implications.append(templates[0])
                elif severity == "medium":
                    implications.append(
                        templates[1] if len(templates) > 1 else templates[0]
                    )
                else:
                    implications.append(templates[-1])

        return implications[:3]  # Return top 3 implications

    async def _identify_needs(
        self, problems: List[Dict[str, Any]], implications: List[str]
    ) -> List[str]:
        """Identify needs based on problems and implications"""
        needs = []

        problem_categories = set(p.get("category") for p in problems)

        need_mapping = {
            "cost": [
                "Cost-effective solutions",
                "Volume discounts",
                "Predictable pricing",
            ],
            "quality": [
                "Consistent high-quality paper",
                "Reliable performance",
                "Premium options",
            ],
            "reliability": [
                "Guanteed supply",
                "Backup inventory",
                "Multiple suppliers",
            ],
            "delivery": [
                "On-time delivery guarantees",
                "Real-time tracking",
                "Flexible scheduling",
            ],
            "sustainability": [
                "Eco-friendly options",
                "Certifications",
                "Carbon-neutral delivery",
            ],
        }

        for category in problem_categories:
            if category in need_mapping:
                # Add top 2 needs per category
                needs.extend(need_mapping[category][:2])

        # Add general needs
        if not needs:
            needs = [
                "Reliable paper supply",
                "Competitive pricing",
                "Quality assurance",
            ]

        return list(set(needs))[:5]  # Return unique needs, max 5

    async def _suggest_solutions(
        self, needs: List[str], context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Suggest solutions based on identified needs"""
        solutions = []

        # Map needs to product categories
        need_to_category = {
            "cost": "budget_series",
            "quality": "premium_series",
            "reliability": "standard_series",
            "delivery": "express_delivery",
            "sustainability": "eco_series",
        }

        for need in needs:
            category = None
            for keyword, cat in need_to_category.items():
                if keyword in need.lower():
                    category = cat
                    break

            if category:
                # Get products for this category
                products = await self.product_repo.get_products_by_category(category)
                if products:
                    solution = {
                        "need": need,
                        "category": category,
                        "products": products[:2],  # Top 2 products
                        "key_benefits": self._get_category_benefits(category),
                    }
                    solutions.append(solution)

        # If no specific solutions found, provide general recommendations
        if not solutions:
            general_products = await self.product_repo.get_featured_products()
            solutions.append(
                {
                    "need": "General paper requirements",
                    "category": "general",
                    "products": general_products[:3],
                    "key_benefits": [
                        "Versatile applications",
                        "Competitive pricing",
                        "Reliable quality",
                    ],
                }
            )

        return solutions

    def _get_category_benefits(self, category: str) -> List[str]:
        """Get benefits for product category"""
        benefits_map = {
            "budget_series": ["Cost-effective", "Good value", "Essential quality"],
            "premium_series": [
                "Superior quality",
                "Enhanced features",
                "Professional finish",
            ],
            "standard_series": [
                "Reliable performance",
                "Consistent quality",
                "Widely compatible",
            ],
            "express_delivery": [
                "Fast shipping",
                "Guaranteed delivery",
                "Real-time tracking",
            ],
            "eco_series": [
                "Environmentally friendly",
                "Sustainable sourcing",
                "Eco-certifications",
            ],
        }
        return benefits_map.get(
            category, ["Reliable", "Cost-effective", "Quality assured"]
        )

    def _generate_needs_summary(
        self, situation: List[str], problems: List[Dict[str, Any]], needs: List[str]
    ) -> str:
        """Generate needs analysis summary"""
        if not problems:
            return "Customer seeking general information about paper products."

        problem_categories = set(p.get("category") for p in problems)
        categories_text = ", ".join(problem_categories)

        return f"Customer experiencing {categories_text} challenges requiring {len(needs)} specific solutions."

    async def _generate_sales_proposal(
        self, requirements: List[str], budget_constraints: Dict[str, Any], timeline: str
    ) -> Dict[str, Any]:
        """Generate comprehensive sales proposal"""
        proposal_id = f"PROP{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # Map requirements to solutions
        solutions = []
        total_price = 0

        for requirement in requirements:
            solution = await self._map_requirement_to_solution(
                requirement, budget_constraints
            )
            if solution:
                solutions.append(solution)
                total_price += solution.get("estimated_price", 0)

        # Calculate ROI
        roi_analysis = await self._calculate_roi_analysis(solutions, total_price)

        # Generate proposal
        proposal = {
            "proposal_id": proposal_id,
            "generated_date": datetime.now().isoformat(),
            "requirements_addressed": requirements,
            "proposed_solutions": solutions,
            "total_price": total_price,
            "pricing_breakdown": {
                "product_cost": total_price * 0.7,
                "shipping": total_price * 0.1,
                "value_added_services": total_price * 0.2,
            },
            "timeline": self._get_timeline_details(timeline),
            "key_benefits": self._extract_key_benefits(solutions),
            "roi_analysis": roi_analysis,
            "terms_and_conditions": self._get_standard_terms(),
            "valid_until": (datetime.now() + timedelta(days=30)).isoformat(),
        }

        # Save proposal
        await self.sales_repo.save_proposal(proposal)

        return proposal

    async def _map_requirement_to_solution(
        self, requirement: str, budget: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Map requirement to specific solution"""
        # This would involve complex product matching logic
        # Simplified version for demonstration

        requirement_lower = requirement.lower()

        if any(
            word in requirement_lower
            for word in ["cost", "price", "budget", "affordable"]
        ):
            return {
                "solution_type": "budget_optimization",
                "products": ["Economy Bond Paper", "Value Copier Paper"],
                "estimated_price": 500,
                "savings_potential": 150,
                "implementation_timeline": "immediate",
            }
        elif any(
            word in requirement_lower for word in ["quality", "premium", "professional"]
        ):
            return {
                "solution_type": "premium_upgrade",
                "products": ["Premium Laser Paper", "Professional Cardstock"],
                "estimated_price": 1200,
                "quality_improvement": "40% better opacity",
                "implementation_timeline": "1-2 weeks",
            }
        elif any(word in requirement_lower for word in ["eco", "sustainable", "green"]):
            return {
                "solution_type": "sustainability_package",
                "products": ["100% Recycled Paper", "FSC Certified Stock"],
                "estimated_price": 800,
                "environmental_impact": "75% lower carbon footprint",
                "implementation_timeline": "2-3 weeks",
            }

        return None

    async def _calculate_roi_analysis(
        self, solutions: List[Dict[str, Any]], total_price: float
    ) -> Dict[str, Any]:
        """Calculate ROI analysis"""
        if not solutions:
            return {"roi_percentage": 0, "payback_period": "N/A"}

        # Calculate benefits
        total_benefits = 0
        for solution in solutions:
            if "savings_potential" in solution:
                total_benefits += solution["savings_potential"]
            elif solution.get("solution_type") == "premium_upgrade":
                total_benefits += 300  # Estimated value of quality improvement
            elif solution.get("solution_type") == "sustainability_package":
                total_benefits += 200  # Estimated value of environmental benefits

        # Calculate ROI
        roi_percentage = (
            ((total_benefits - total_price) / total_price * 100)
            if total_price > 0
            else 0
        )
        payback_months = (
            total_price / (total_benefits / 12) if total_benefits > 0 else 12
        )

        return {
            "total_investment": total_price,
            "estimated_benefits": total_benefits,
            "net_benefit": total_benefits - total_price,
            "roi_percentage": roi_percentage,
            "payback_period_months": payback_months,
            "break_even_months": payback_months,
        }

    def _get_timeline_details(self, timeline: str) -> Dict[str, str]:
        """Get timeline details"""
        timelines = {
            "standard": {
                "implementation": "2-3 weeks",
                "delivery": "5-7 business days",
            },
            "expedited": {"implementation": "1 week", "delivery": "2-3 business days"},
            "urgent": {"implementation": "48 hours", "delivery": "Next day"},
        }
        return timelines.get(timeline, timelines["standard"])

    def _extract_key_benefits(self, solutions: List[Dict[str, Any]]) -> List[str]:
        """Extract key benefits from solutions"""
        benefits = []
        benefit_categories = set()

        for solution in solutions:
            solution_type = solution.get("solution_type")

            if solution_type == "budget_optimization":
                benefits.append(
                    f"Cost savings: ${solution.get('savings_potential', 0):,.0f} annually"
                )
                benefit_categories.add("cost_savings")
            elif solution_type == "premium_upgrade":
                benefits.append(
                    f"Quality improvement: {solution.get('quality_improvement', 'Significant')}"
                )
                benefit_categories.add("quality")
            elif solution_type == "sustainability_package":
                benefits.append(
                    f"Environmental impact: {solution.get('environmental_impact', 'Reduced')}"
                )
                benefit_categories.add("sustainability")

        # Add general benefits if needed
        if not benefits:
            benefits = [
                "Reliable supply chain",
                "Quality assurance",
                "Competitive pricing",
            ]

        return benefits[:5]  # Return top 5 benefits

    def _get_standard_terms(self) -> List[str]:
        """Get standard terms and conditions"""
        return [
            "Prices valid for 30 days from proposal date",
            "Minimum order quantity may apply",
            "Delivery times are estimates and subject to availability",
            "Payment terms: Net 30 days",
            "Quality guarantee: 100% satisfaction or replacement",
        ]

    async def _update_sales_pipeline(
        self, lead_id: str, stage: str, notes: str = ""
    ) -> bool:
        """Update sales pipeline"""
        try:
            if lead_id in self.active_leads:
                self.active_leads[lead_id]["stage"] = stage
                self.active_leads[lead_id]["last_updated"] = datetime.now()
                self.active_leads[lead_id]["notes"] = notes

                # Update in database
                await self.sales_repo.update_lead_stage(lead_id, stage, notes)

                logger.info(f"Updated pipeline for lead {lead_id}: {stage}")
                return True
            else:
                logger.warning(f"Lead {lead_id} not found in active leads")
                return False

        except Exception as e:
            logger.error(f"Failed to update pipeline: {e}")
            return False

    async def _calculate_roi(
        self, investment: float, benefits: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculate ROI for investment"""
        try:
            # Calculate total benefits
            total_annual_benefits = sum(b.get("annual_value", 0) for b in benefits)

            # Calculate ROI
            if investment > 0:
                roi_percentage = (
                    (total_annual_benefits - investment) / investment
                ) * 100
                payback_months = (
                    (investment / (total_annual_benefits / 12))
                    if total_annual_benefits > 0
                    else 0
                )
            else:
                roi_percentage = 0
                payback_months = 0

            return {
                "investment": investment,
                "annual_benefits": total_annual_benefits,
                "net_benefit": total_annual_benefits - investment,
                "roi_percentage": roi_percentage,
                "payback_months": payback_months,
                "break_even_date": (
                    (datetime.now() + timedelta(days=payback_months * 30)).strftime(
                        "%Y-%m-%d"
                    )
                    if payback_months > 0
                    else "N/A"
                ),
            }

        except Exception as e:
            logger.error(f"ROI calculation failed: {e}")
            return {"error": str(e)}

    async def _forecast_sales(self, period: str = "monthly") -> Dict[str, Any]:
        """Generate sales forecast"""
        try:
            # Get pipeline data
            pipeline_value = await self._calculate_pipeline_value()

            # Get historical conversion rates
            conversion_rate = await self.sales_repo.get_conversion_rate(period)

            # Calculate forecast
            forecast_value = pipeline_value * conversion_rate

            # Adjust for seasonality
            seasonality_factor = self._get_seasonality_factor()
            adjusted_forecast = forecast_value * seasonality_factor

            return {
                "period": period,
                "pipeline_value": pipeline_value,
                "conversion_rate": conversion_rate,
                "base_forecast": forecast_value,
                "seasonality_factor": seasonality_factor,
                "adjusted_forecast": adjusted_forecast,
                "confidence_level": self._calculate_confidence_level(pipeline_value),
                "generated_date": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Sales forecast failed: {e}")
            return {"error": str(e)}

    async def _calculate_pipeline_value(self) -> float:
        """Calculate total pipeline value"""
        total_value = 0

        for lead_id, lead_info in self.active_leads.items():
            stage = lead_info.get("stage", "prospecting")
            estimated_value = lead_info.get("estimated_value", 0)

            # Apply stage weighting
            stage_weights = {
                "prospecting": 0.1,
                "qualification": 0.3,
                "needs_analysis": 0.5,
                "solution_presentation": 0.7,
                "negotiation": 0.9,
                "closing": 1.0,
            }

            weighted_value = estimated_value * stage_weights.get(stage, 0.5)
            total_value += weighted_value

        return total_value

    def _get_seasonality_factor(self) -> float:
        """Get seasonality adjustment factor"""
        month = datetime.now().month

        # Paper sales are typically higher in Q4 (holiday season, year-end)
        seasonality_factors = {
            1: 0.9,  # January - post-holiday slowdown
            2: 0.95,  # February
            3: 1.0,  # March
            4: 1.05,  # April - spring projects
            5: 1.0,  # May
            6: 0.95,  # June - summer slowdown
            7: 0.9,  # July
            8: 1.0,  # August - back to school
            9: 1.1,  # September
            10: 1.15,  # October - budget spending
            11: 1.2,  # November - holiday prep
            12: 1.3,  # December - year-end spending
        }

        return seasonality_factors.get(month, 1.0)

    def _calculate_confidence_level(self, pipeline_value: float) -> str:
        """Calculate forecast confidence level"""
        if pipeline_value >= self.monthly_target * 3:
            return "High"
        elif pipeline_value >= self.monthly_target * 2:
            return "Medium-High"
        elif pipeline_value >= self.monthly_target:
            return "Medium"
        else:
            return "Low"

    async def _check_competitor_pricing(self, product_category: str) -> Dict[str, Any]:
        """Check competitor pricing"""
        # This would integrate with competitive intelligence database
        # Mock data for demonstration

        competitors = {
            "office_paper": [
                {"name": "Competitor A", "price": 45.99, "rating": 4.2},
                {"name": "Competitor B", "price": 42.50, "rating": 4.0},
                {"name": "Competitor C", "price": 48.75, "rating": 4.5},
            ],
            "specialty_paper": [
                {"name": "Competitor A", "price": 89.99, "rating": 4.4},
                {"name": "Competitor B", "price": 92.50, "rating": 4.3},
                {"name": "Competitor C", "price": 85.00, "rating": 4.1},
            ],
            "eco_paper": [
                {"name": "Competitor A", "price": 65.50, "rating": 4.6},
                {"name": "Competitor B", "price": 68.25, "rating": 4.5},
                {"name": "Competitor C", "price": 62.99, "rating": 4.4},
            ],
        }

        category_competitors = competitors.get(
            product_category, competitors["office_paper"]
        )

        # Calculate average and our position
        competitor_prices = [c["price"] for c in category_competitors]
        avg_price = sum(competitor_prices) / len(competitor_prices)

        # Our pricing (mock)
        our_price = avg_price * 0.95  # 5% below average

        return {
            "product_category": product_category,
            "competitor_count": len(category_competitors),
            "average_competitor_price": avg_price,
            "our_price": our_price,
            "price_position": "competitive" if our_price <= avg_price else "premium",
            "price_difference_percentage": ((our_price - avg_price) / avg_price) * 100,
            "competitors": category_competitors,
        }

    async def _schedule_follow_up(
        self, lead_id: str, follow_up_type: str, days_out: int = 3
    ) -> Dict[str, Any]:
        """Schedule follow-up activity"""
        try:
            if lead_id not in self.active_leads:
                return {"success": False, "message": f"Lead {lead_id} not found"}

            follow_up_date = datetime.now() + timedelta(days=days_out)

            follow_up = {
                "lead_id": lead_id,
                "type": follow_up_type,
                "scheduled_date": follow_up_date.isoformat(),
                "created_date": datetime.now().isoformat(),
                "assigned_to": self.agent_id,
                "status": "scheduled",
                "notes": f"Auto-scheduled {follow_up_type} follow-up",
            }

            # Save follow-up
            await self.sales_repo.save_follow_up(follow_up)

            # Update lead record
            self.active_leads[lead_id]["next_follow_up"] = follow_up_date

            return {
                "success": True,
                "follow_up_id": follow_up.get("follow_up_id", "auto_generated"),
                "scheduled_date": follow_up_date.strftime("%Y-%m-%d"),
                "message": f"Follow-up scheduled for {follow_up_date.strftime('%Y-%m-%d')}",
            }

        except Exception as e:
            logger.error(f"Failed to schedule follow-up: {e}")
            return {"success": False, "message": str(e)}

    async def _get_product_catalog_snippet(self) -> str:
        """Get product catalog snippet for responses"""
        try:
            # Get featured products
            featured = await self.product_repo.get_featured_products(limit=3)

            if not featured:
                return "Our product range includes office paper, specialty paper, and eco-friendly options."

            snippet = "Our featured products include:\n"
            for i, product in enumerate(featured, 1):
                snippet += f"{i}. {product.get('name')} - {product.get('description', '')[:50]}...\n"

            return snippet

        except Exception as e:
            logger.error(f"Failed to get catalog snippet: {e}")
            return "We offer a wide range of paper products for all your needs."

    def _extract_negotiation_points(self, content: str) -> Dict[str, Any]:
        """Extract negotiation points from message"""
        negotiation_points = {"requests": [], "concerns": [], "deal_breakers": []}

        # Look for negotiation language
        if "discount" in content.lower():
            negotiation_points["requests"].append(
                {"type": "discount", "mentioned": True}
            )

        if "better price" in content.lower() or "lower price" in content.lower():
            negotiation_points["requests"].append(
                {"type": "price_reduction", "mentioned": True}
            )

        if "free" in content.lower() and (
            "shipping" in content.lower() or "delivery" in content.lower()
        ):
            negotiation_points["requests"].append(
                {"type": "free_shipping", "mentioned": True}
            )

        if "terms" in content.lower() or "payment" in content.lower():
            negotiation_points["concerns"].append(
                {"type": "payment_terms", "mentioned": True}
            )

        if "or else" in content.lower() or "won't buy" in content.lower():
            negotiation_points["deal_breakers"].append(
                {"type": "ultimatum", "mentioned": True}
            )

        return negotiation_points

    async def _generate_negotiation_response(
        self, negotiation_points: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Generate negotiation response"""
        if not negotiation_points["requests"]:
            return "I understand you'd like to discuss terms. What specific aspects would you like to negotiate?"

        # Build response based on requests
        response_parts = [
            "I understand you're looking for better terms. Let me address your points:"
        ]

        for request in negotiation_points["requests"]:
            request_type = request.get("type")

            if request_type == "discount":
                response_parts.append(
                    "• Regarding discounts: We offer volume-based pricing and loyalty discounts for repeat customers."
                )

            elif request_type == "price_reduction":
                response_parts.append(
                    "• On pricing: Our prices are already competitive, but I can review your volume for potential adjustments."
                )

            elif request_type == "free_shipping":
                response_parts.append(
                    "• For shipping: Free shipping is available on orders over $500."
                )

        response_parts.append(
            "\nWhat specific terms would work best for your situation?"
        )

        return "\n".join(response_parts)

    async def _process_closing_request(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process closing request"""
        try:
            # Extract order details
            order_details = self._extract_order_details(content)

            # Create order
            order_id = f"ORD{datetime.now().strftime('%Y%m%d%H%M%S')}"

            order = {
                "order_id": order_id,
                "customer_id": context.get("customer_info", {}).get("customer_id"),
                "items": order_details.get("items", []),
                "total_amount": order_details.get("total", 0),
                "status": "pending",
                "created_at": datetime.now().isoformat(),
                "estimated_delivery": (datetime.now() + timedelta(days=7)).isoformat(),
            }

            # Save order
            await self.sales_repo.save_order(order)

            # Update sales metrics
            self.current_month_sales += order_details.get("total", 0)
            self.current_quarter_sales += order_details.get("total", 0)

            return {
                "success": True,
                "order_id": order_id,
                "total_amount": order_details.get("total", 0),
                "delivery_date": order["estimated_delivery"],
                "message": "Order created successfully",
            }

        except Exception as e:
            logger.error(f"Order processing failed: {e}")
            return {"success": False, "message": f"Unable to process order: {str(e)}"}

    def _extract_order_details(self, content: str) -> Dict[str, Any]:
        """Extract order details from message"""
        # Simplified extraction - in production would use NLP
        return {
            "items": [{"product": "Standard Paper", "quantity": 1, "price": 49.99}],
            "total": 49.99,
            "shipping_address": "To be confirmed",
            "payment_method": "To be specified",
        }

    async def _handle_post_sale_inquiry(
        self, content: str, context: Dict[str, Any]
    ) -> str:
        """Handle post-sale inquiry"""
        inquiry_type = self._categorize_post_sale_inquiry(content)

        responses = {
            "delivery": "I'll check on your delivery status and get back to you within 2 hours.",
            "invoice": "Your invoice is being processed. You'll receive it via email within 24 hours.",
            "quality": "I'm sorry to hear about the quality issue. Our quality team will contact you to resolve this.",
            "general": "Thank you for your inquiry. I'll look into this and provide an update shortly.",
        }

        return responses.get(inquiry_type, responses["general"])

    def _categorize_post_sale_inquiry(self, content: str) -> str:
        """Categorize post-sale inquiry"""
        content_lower = content.lower()

        if any(
            word in content_lower for word in ["deliver", "ship", "arrive", "when will"]
        ):
            return "delivery"
        elif any(
            word in content_lower for word in ["invoice", "bill", "payment", "charge"]
        ):
            return "invoice"
        elif any(
            word in content_lower
            for word in ["quality", "defect", "problem", "issue", "broken"]
        ):
            return "quality"
        else:
            return "general"

    async def _update_sales_metrics(self, response: Message, context: Dict[str, Any]):
        """Update sales metrics"""
        try:
            metadata = response.metadata

            # Track deal value if closing stage
            if metadata.get("sales_stage") == SalesStage.CLOSING.value:
                deal_value = metadata.get("deal_value", 0)
                if deal_value > 0:
                    await self.sales_repo.record_sale(
                        agent_id=self.agent_id,
                        amount=deal_value,
                        lead_id=metadata.get("lead_id"),
                        order_id=metadata.get("order_id"),
                    )

            # Update conversion metrics
            if metadata.get("sales_stage"):
                await self.sales_repo.track_stage_conversion(
                    agent_id=self.agent_id,
                    from_stage=context.get("sales_stage"),
                    to_stage=metadata.get("sales_stage"),
                )

        except Exception as e:
            logger.error(f"Failed to update sales metrics: {e}")

    def get_sales_performance(self) -> Dict[str, Any]:
        """Get sales performance metrics"""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.name,
            "current_month_sales": self.current_month_sales,
            "current_quarter_sales": self.current_quarter_sales,
            "monthly_target": self.monthly_target,
            "quarterly_target": self.quarterly_target,
            "monthly_progress": (
                (self.current_month_sales / self.monthly_target * 100)
                if self.monthly_target > 0
                else 0
            ),
            "quarterly_progress": (
                (self.current_quarter_sales / self.quarterly_target * 100)
                if self.quarterly_target > 0
                else 0
            ),
            "active_leads": len(self.active_leads),
            "leads_by_stage": self._get_leads_by_stage(),
            "pipeline_value": self._calculate_pipeline_value(),
            "average_deal_size": self._calculate_average_deal_size(),
            "conversion_rate": self._calculate_conversion_rate(),
        }

    def _get_leads_by_stage(self) -> Dict[str, int]:
        """Get count of leads by stage"""
        stages = {}
        for lead_info in self.active_leads.values():
            stage = lead_info.get("stage", "unknown")
            stages[stage] = stages.get(stage, 0) + 1
        return stages

    async def _calculate_average_deal_size(self) -> float:
        """Calculate average deal size"""
        try:
            recent_sales = await self.sales_repo.get_agent_sales(self.agent_id, days=30)
            if not recent_sales:
                return 0

            total = sum(sale.get("amount", 0) for sale in recent_sales)
            return total / len(recent_sales)

        except Exception as e:
            logger.error(f"Failed to calculate average deal size: {e}")
            return 0

    async def _calculate_conversion_rate(self) -> float:
        """Calculate conversion rate"""
        try:
            leads = len(self.active_leads)
            if leads == 0:
                return 0

            won_deals = await self.sales_repo.get_won_deals(self.agent_id, days=90)
            return len(won_deals) / leads if leads > 0 else 0

        except Exception as e:
            logger.error(f"Failed to calculate conversion rate: {e}")
            return 0

    # ========================================
    # RAG-Enhanced Methods for Test Support
    # ========================================

    async def _classify_intent(self, content: str) -> str:
        """Classify user intent from message content

        Args:
            content: The message content to classify

        Returns:
            Intent category: pricing_inquiry, quote_request, product_inquiry, or general_inquiry
        """
        content_lower = content.lower()

        # Pricing intent
        if any(
            word in content_lower
            for word in ["price", "cost", "how much", "pricing", "rate", "charge"]
        ):
            return "pricing_inquiry"

        # Quote intent
        if any(
            word in content_lower
            for word in ["quote", "quotation", "estimate", "proposal"]
        ):
            return "quote_request"

        # Product intent
        if any(
            word in content_lower
            for word in [
                "product",
                "paper",
                "quality",
                "specification",
                "specs",
                "tell me about",
            ]
        ):
            return "product_inquiry"

        # Default to general
        return "general_inquiry"

    async def _handle_product_inquiry(
        self, content: str, context: Dict[str, Any]
    ) -> Message:
        """Handle product-related inquiries with RAG support

        Args:
            content: The inquiry content
            context: Additional context (customer tier, history, etc.)

        Returns:
            Message with product information
        """
        try:
            # Extract product information from content
            product_info = await self._extract_product_info(content)

            # Use RAG system if available
            if self.rag_system:
                rag_results = await self.rag_system.retrieve_product_info(
                    product_info.get("product_name", content),
                    product_info.get("product_type", "general"),
                )
                response_content = await self._format_product_response(
                    rag_results, context
                )
            else:
                # Fallback to database query
                product_name = product_info.get("product_name", "A4 paper")
                products = await self.product_repo.search_products(product_name)

                if products:
                    product = products[0]
                    response_content = f"""I'd be happy to tell you about our {product.name}!

**Product Details:**
- Name: {product.name}
- Category: {product.category}
- Description: {product.description}
- Price: ${product.price} per unit
- In Stock: {'Yes' if product.stock_quantity > 0 else 'No'}

{self._get_customer_tier_message(context.get('customer_tier', 'standard'))}

Would you like me to prepare a quote, or do you have questions about specifications?"""
                else:
                    response_content = f"I'd be happy to help you with {product_name}. Could you provide more details about your specific requirements?"

            return Message(
                sender_role=AgentRole.SALES,
                content=response_content,
                metadata={
                    "intent": "product_inquiry",
                    "product_info": product_info,
                    "rag_enhanced": self.rag_system is not None,
                },
            )

        except Exception as e:
            logger.error(f"Error handling product inquiry: {e}")
            return Message(
                sender_role=AgentRole.SALES,
                content="I apologize, but I encountered an issue retrieving product information. Could you please rephrase your question?",
                metadata={"error": str(e)},
            )

    async def _extract_product_info(self, content: str) -> Dict[str, Any]:
        """Extract product information from inquiry text"""
        # Simple keyword extraction
        info = {}
        content_lower = content.lower()

        # Extract product name
        if "a4" in content_lower:
            info["product_name"] = "A4 paper"
        elif "a3" in content_lower:
            info["product_name"] = "A3 paper"
        elif "letter" in content_lower:
            info["product_name"] = "Letter paper"
        elif "legal" in content_lower:
            info["product_name"] = "Legal paper"
        else:
            info["product_name"] = "paper"

        # Extract product type
        if "premium" in content_lower or "high quality" in content_lower:
            info["product_type"] = "premium"
        elif "recycled" in content_lower or "eco" in content_lower:
            info["product_type"] = "eco-friendly"
        elif "standard" in content_lower or "basic" in content_lower:
            info["product_type"] = "standard"
        else:
            info["product_type"] = "general"

        return info

    async def _format_product_response(
        self, rag_results: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Format product response from RAG results"""
        if not rag_results:
            return "I'm having trouble finding that product information right now."

        product_name = rag_results.get("name", "Product")
        response = f"I'd be happy to tell you about our {product_name}!\n\n"

        if "specifications" in rag_results:
            response += "**Specifications:**\n"
            for spec in rag_results["specifications"]:
                response += f"- {spec}\n"
            response += "\n"

        if "pricing" in rag_results:
            pricing = rag_results["pricing"]
            response += f"**Pricing:** ${pricing.get('per_sheet', 0.05)} per sheet\n"
            if pricing.get("volume_discount"):
                response += "- Volume discounts available!\n"
            response += "\n"

        if "delivery" in rag_results:
            delivery = rag_results["delivery"]
            response += f"**Delivery Options:**\n"
            response += f"- Standard: {delivery.get('standard', '3-5 days')}\n"
            response += f"- Express: {delivery.get('express', '1-2 days')}\n"

        return response

    def _get_customer_tier_message(self, tier: str) -> str:
        """Get tier-specific messaging"""
        tier_messages = {
            "platinum": "**As a Platinum customer, you get 20% off and free express shipping!**",
            "gold": "**As a Gold customer, you get 15% off and priority support!**",
            "silver": "**As a Silver customer, you get 10% off!**",
            "standard": "Ask about our volume discounts and loyalty program!",
        }
        return tier_messages.get(tier.lower(), tier_messages["standard"])

    async def _handle_quote_request(
        self, content: str, context: Dict[str, Any]
    ) -> Message:
        """Handle quote generation requests

        Args:
            content: The quote request content
            context: Additional context

        Returns:
            Message with quote information
        """
        try:
            # Extract quote parameters
            params = await self._extract_quote_parameters(content, context)

            # Check inventory availability
            inventory_check = await self._check_inventory(params)

            if not inventory_check.get("available", False):
                return Message(
                    sender_role=AgentRole.SALES,
                    content=f"I apologize, but {params['product']} is currently out of stock. Would you like to see alternative options?",
                    metadata={
                        "intent": "quote_request",
                        "inventory_status": "unavailable",
                    },
                )

            # Generate quote
            quote = await self._generate_quote(params, inventory_check)

            # Format response
            response_content = f"""Here's your quote for {params.get('quantity', 'N/A')} units of {params.get('product', 'product')}:

**Quote Summary:**
- Product: {params.get('product')}
- Quantity: {params.get('quantity')}
- Unit Price: ${quote.get('unit_price', 0):.2f}
- Subtotal: ${quote.get('subtotal', 0):.2f}
- Tax: ${quote.get('tax', 0):.2f}
- **Total: ${quote.get('total', 0):.2f}**

This quote is valid for 30 days. Would you like to proceed with this order?"""

            return Message(
                sender_role=AgentRole.SALES,
                content=response_content,
                metadata={
                    "intent": "quote_request",
                    "quote": quote,
                    "quote_id": quote.get(
                        "quote_id", f"Q-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                    ),
                },
            )

        except Exception as e:
            logger.error(f"Error handling quote request: {e}")
            return Message(
                sender_role=AgentRole.SALES,
                content="I apologize, but I encountered an issue generating your quote. Could you provide: product type, quantity, and delivery location?",
                metadata={"error": str(e)},
            )

    async def _extract_quote_parameters(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract parameters needed for quote generation"""
        import re

        params = {
            "product": "A4 paper",
            "quantity": 1000,
            "customer_id": context.get("customer_id", "unknown"),
        }

        # Extract quantity
        quantity_match = re.search(
            r"(\d+)\s*(?:sheets?|reams?|units?)", content, re.IGNORECASE
        )
        if quantity_match:
            params["quantity"] = int(quantity_match.group(1))

        # Extract product type
        if "a4" in content.lower():
            params["product"] = "A4 paper"
        elif "a3" in content.lower():
            params["product"] = "A3 paper"

        return params

    async def _check_inventory(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Check inventory availability for quote"""
        try:
            products = await self.product_repo.search_products(
                params.get("product", "")
            )

            if products:
                product = products[0]
                return {
                    "available": product.stock_quantity >= params.get("quantity", 0),
                    "product_name": product.name,
                    "product_id": product.id,
                    "stock_quantity": product.stock_quantity,
                    "unit_price": product.price,
                }
        except Exception as e:
            logger.error(f"Inventory check failed: {e}")

        # Default fallback
        return {
            "available": True,
            "product_name": params.get("product", "Paper"),
            "unit_price": 0.05,
        }

    async def _generate_quote(
        self, params: Dict[str, Any], inventory: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate quote with pricing calculations"""
        quantity = params.get("quantity", 1000)
        unit_price = inventory.get("unit_price", 0.05)

        subtotal = quantity * unit_price

        # Apply volume discounts
        if quantity >= 10000:
            discount_rate = 0.15
        elif quantity >= 5000:
            discount_rate = 0.10
        elif quantity >= 1000:
            discount_rate = 0.05
        else:
            discount_rate = 0.0

        discount = subtotal * discount_rate
        subtotal_after_discount = subtotal - discount

        tax = subtotal_after_discount * 0.08  # 8% tax
        total = subtotal_after_discount + tax

        return {
            "quote_id": f"Q-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "product": params.get("product"),
            "quantity": quantity,
            "unit_price": unit_price,
            "subtotal": subtotal,
            "discount_rate": discount_rate,
            "discount": discount,
            "subtotal_after_discount": subtotal_after_discount,
            "tax": tax,
            "total": total,
            "breakdown": [
                {
                    "item": params.get("product"),
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "price": subtotal,
                }
            ],
        }
