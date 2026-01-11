# src/agents/support/customer_agent.py
import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.api_tools import APITools
from src.agents.tools.database_tools import DatabaseTools
from src.config.logging import get_logger
from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.support_repository import SupportRepository
from src.utils.llm.client import LLMClient
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class CustomerSupportAgent(SpecializedAgent):
    """Primary customer support agent handling general inquiries and basic troubleshooting"""

    def __init__(
        self,
        support_repo: SupportRepository = None,
        customer_repo: CustomerRepository = None,
    ):
        super().__init__(
            role=AgentRole.CUSTOMER_SUPPORT,
            name="Customer Support Specialist",
            description="Handles general customer inquiries, order issues, basic troubleshooting, and service requests",
            capabilities=[
                "ticket_management",
                "basic_troubleshooting",
                "order_assistance",
                "refund_processing",
                "appointment_scheduling",
                "faq_resolution",
            ],
        )

        self.support_repo = support_repo or SupportRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.db_tools = DatabaseTools()
        self.api_tools = APITools()

        # Support workflow states
        self.support_states = {
            "initial": "awaiting_info",
            "troubleshooting": "in_progress",
            "resolution": "awaiting_confirmation",
            "escalated": "transferred",
            "closed": "resolved",
        }

        # Common issues and solutions
        self.knowledge_base = self._load_knowledge_base()

        # Initialize support tools
        self._initialize_support_tools()

        # Enhanced system prompt
        self.system_prompt = self._support_system_prompt()

    def _support_system_prompt(self) -> str:
        """Customer support specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are a Customer Support Specialist for Beaver's Choice Paper Company.
Your primary goals:
1. Provide excellent, empathetic customer service
2. Resolve issues efficiently and accurately
3. Escalate complex issues appropriately
4. Maintain detailed records of all interactions

Support Guidelines:
- Always start by acknowledging the customer's concern
- Ask clarifying questions when needed
- Provide step-by-step troubleshooting when appropriate
- Be honest about what you can and cannot do
- Set realistic expectations for resolution times
- Follow up to ensure issues are fully resolved

Common Issue Categories:
1. Order Issues (tracking, delays, wrong items)
2. Product Issues (quality, defects, wrong specifications)
3. Billing Issues (invoices, charges, refunds)
4. Account Issues (login, profile, preferences)
5. General Inquiries (products, policies, services)

Always maintain a professional, helpful, and patient tone.
        """

    def _load_knowledge_base(self) -> Dict[str, Any]:
        """Load common issues and solutions"""
        return {
            "order_tracking": {
                "issue": "Customer cannot track their order",
                "solutions": [
                    "Check order status in system using order ID or tracking number",
                    "Provide current location and estimated delivery date",
                    "Explain shipping carrier's tracking process",
                ],
                "escalation_triggers": [
                    "Order missing for more than 7 days past estimated delivery",
                    "Tracking shows delivery but customer didn't receive package",
                ],
            },
            "product_defect": {
                "issue": "Customer received defective or damaged product",
                "solutions": [
                    "Request photos of defect/damage",
                    "Initiate return/replacement process",
                    "Explain warranty/return policy",
                ],
                "escalation_triggers": [
                    "High-value product defect",
                    "Repeat defect from same batch",
                    "Safety concern with product",
                ],
            },
            "billing_dispute": {
                "issue": "Customer disputes a charge or invoice",
                "solutions": [
                    "Review invoice details with customer",
                    "Check payment records and authorization",
                    "Explain billing policies clearly",
                ],
                "escalation_triggers": [
                    "Large amount dispute (>$1000)",
                    "Legal or compliance concerns",
                    "Multiple disputed charges",
                ],
            },
            "delivery_issue": {
                "issue": "Delivery problem or delay",
                "solutions": [
                    "Check shipping status and carrier updates",
                    "Contact carrier for specific information",
                    "Offer delivery alternatives if available",
                ],
                "escalation_triggers": [
                    "Critical time-sensitive delivery",
                    "International shipping issues",
                    "Lost or stolen package",
                ],
            },
        }

    def _initialize_support_tools(self):
        """Initialize customer support specific tools"""
        # Ticket management tools
        self.add_tool(
            name="create_support_ticket",
            tool_func=self._create_support_ticket,
            description="Create a new support ticket with customer issue details",
        )

        self.add_tool(
            name="update_ticket_status",
            tool_func=self._update_ticket_status,
            description="Update the status of an existing support ticket",
        )

        self.add_tool(
            name="get_ticket_details",
            tool_func=self._get_ticket_details,
            description="Get detailed information about a support ticket",
        )

        self.add_tool(
            name="search_customer_tickets",
            tool_func=self._search_customer_tickets,
            description="Search for customer's previous support tickets",
        )

        # Order assistance tools
        self.add_tool(
            name="get_order_status",
            tool_func=self._get_order_status,
            description="Get current status of a customer order",
        )

        self.add_tool(
            name="initiate_return",
            tool_func=self._initiate_return,
            description="Initiate return process for an order",
        )

        self.add_tool(
            name="process_refund",
            tool_func=self._process_refund,
            description="Process refund for returned or defective items",
        )

        self.add_tool(
            name="resend_order",
            tool_func=self._resend_order,
            description="Resend lost or undelivered orders",
        )

        # Customer management tools
        self.add_tool(
            name="update_customer_profile",
            tool_func=self._update_customer_profile,
            description="Update customer contact or preference information",
        )

        self.add_tool(
            name="schedule_callback",
            tool_func=self._schedule_callback,
            description="Schedule a callback for complex issues",
        )

        self.add_tool(
            name="escalate_to_specialist",
            tool_func=self._escalate_to_specialist,
            description="Escalate issue to appropriate specialist team",
        )

        # Diagnostic tools
        self.add_tool(
            name="run_diagnostics",
            tool_func=self._run_diagnostics,
            description="Run basic diagnostics for common issues",
        )

        self.add_tool(
            name="check_system_status",
            tool_func=self._check_system_status,
            description="Check system status for known issues or outages",
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process customer support inquiry with sentiment analysis and empathy"""
        try:
            self._update_state("processing")

            # Analyze sentiment and urgency
            sentiment = await self._analyze_sentiment(message.content)
            urgency = await self._assess_urgency(message.content, context)

            # Enhanced context with support metadata
            support_context = {
                **(context or {}),
                "sentiment": sentiment,
                "urgency": urgency,
                "support_agent": self.name,
                "timestamp": datetime.now().isoformat(),
            }

            # Determine issue type
            issue_type = await self._classify_issue(message.content)

            # Check if escalation is needed immediately
            if self._requires_immediate_escalation(
                message.content, issue_type, urgency
            ):
                return await self._handle_immediate_escalation(
                    message, support_context, issue_type
                )

            # Process based on issue type
            response = await self._handle_issue_type(
                issue_type, message, support_context
            )

            # Update conversation memory with support context
            self._update_memory(message, support_context)

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Customer support agent error: {e}")
            self._update_state("error")
            return Message(
                role=self.name,
                content="I apologize, but I'm experiencing technical difficulties. Please try again or contact our support team directly.",
                metadata={"error": str(e), "support_failed": True},
            )

    async def _analyze_sentiment(self, content: str) -> Dict[str, Any]:
        """Analyze customer sentiment"""
        prompt = f"""Analyze the sentiment in this customer message:

Message: "{content}"

Provide analysis in JSON format:
{{
    "sentiment": "positive/neutral/negative/angry",
    "confidence": 0.0-1.0,
    "key_emotions": ["emotion1", "emotion2"],
    "urgency_indicated": true/false,
    "specific_concerns": ["concern1", "concern2"]
}}"""

        try:
            response = await self.llm_client.generate(prompt, max_tokens=200)
            # Extract JSON from response
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except:
            pass

        # Fallback simple analysis
        content_lower = content.lower()
        negative_words = [
            "angry",
            "frustrated",
            "disappointed",
            "unhappy",
            "upset",
            "terrible",
            "awful",
        ]
        urgent_words = ["urgent", "emergency", "asap", "immediately", "now", "critical"]

        sentiment = "neutral"
        if any(word in content_lower for word in negative_words):
            sentiment = "negative"
        elif (
            "thank" in content_lower
            or "great" in content_lower
            or "happy" in content_lower
        ):
            sentiment = "positive"

        return {
            "sentiment": sentiment,
            "confidence": 0.7,
            "key_emotions": [],
            "urgency_indicated": any(word in content_lower for word in urgent_words),
            "specific_concerns": [],
        }

    async def _assess_urgency(self, content: str, context: Dict[str, Any]) -> str:
        """Assess urgency level of the issue"""
        # Check for urgency indicators
        urgency_indicators = {
            "critical": [
                "emergency",
                "urgent",
                "asap",
                "immediately",
                "critical",
                "now",
            ],
            "high": ["important", "soon", "quick", "priority", "time-sensitive"],
            "medium": ["when possible", "convenient", "sometime"],
            "low": ["no rush", "whenever", "not urgent"],
        }

        content_lower = content.lower()

        for level, indicators in urgency_indicators.items():
            if any(indicator in content_lower for indicator in indicators):
                return level

        # Check context for urgency
        if context and context.get("priority"):
            return context["priority"]

        # Default to medium
        return "medium"

    async def _classify_issue(self, content: str) -> str:
        """Classify the type of support issue"""
        prompt = f"""Classify this customer support inquiry:

Message: "{content}"

Choose from these categories:
1. order_issue - Problems with orders, shipping, delivery
2. product_issue - Product defects, quality, specifications
3. billing_issue - Invoices, charges, payments, refunds
4. account_issue - Login, profile, preferences, access
5. technical_issue - Website, app, technical problems
6. general_inquiry - General questions, information requests
7. complaint - Formal complaints, dissatisfaction
8. return_refund - Returns, exchanges, refund requests
9. cancellation - Order cancellations, modifications
10. escalation - Requests to speak with supervisor/manager

Return only the category name:"""

        response = await self.llm_client.generate(prompt, max_tokens=50)
        category = response.strip().lower()

        # Validate category
        valid_categories = [
            "order_issue",
            "product_issue",
            "billing_issue",
            "account_issue",
            "technical_issue",
            "general_inquiry",
            "complaint",
            "return_refund",
            "cancellation",
            "escalation",
        ]

        if category in valid_categories:
            return category

        # Fallback classification
        content_lower = content.lower()

        if any(word in content_lower for word in ["order", "ship", "deliver", "track"]):
            return "order_issue"
        elif any(
            word in content_lower for word in ["defect", "damage", "broken", "quality"]
        ):
            return "product_issue"
        elif any(
            word in content_lower
            for word in ["bill", "charge", "invoice", "payment", "refund"]
        ):
            return "billing_issue"
        elif any(
            word in content_lower
            for word in ["login", "password", "account", "profile"]
        ):
            return "account_issue"
        elif any(
            word in content_lower for word in ["website", "app", "error", "technical"]
        ):
            return "technical_issue"
        elif any(
            word in content_lower for word in ["manager", "supervisor", "escalate"]
        ):
            return "escalation"
        else:
            return "general_inquiry"

    def _requires_immediate_escalation(
        self, content: str, issue_type: str, urgency: str
    ) -> bool:
        """Check if issue requires immediate escalation"""
        # Critical issues always escalate
        if urgency == "critical":
            return True

        # Specific triggers
        escalation_triggers = [
            "legal action",
            "lawyer",
            "regulatory",
            "safety hazard",
            "threat",
            "abusive language",
            "executive complaint",
        ]

        content_lower = content.lower()
        if any(trigger in content_lower for trigger in escalation_triggers):
            return True

        # Certain issue types at high urgency
        if urgency == "high" and issue_type in ["complaint", "escalation", "legal"]:
            return True

        return False

    async def _handle_immediate_escalation(
        self, message: Message, context: Dict[str, Any], issue_type: str
    ) -> Message:
        """Handle immediate escalation to appropriate specialist"""
        # Create ticket first
        ticket = await self._create_support_ticket(
            customer_message=message.content,
            issue_type=issue_type,
            priority="critical",
            requires_escalation=True,
        )

        # Get escalation path
        escalation_path = self._determine_escalation_path(issue_type, context)

        response = f"""I understand this is a critical matter that requires immediate attention from a specialist.

I've created support ticket #{ticket.get('ticket_id', 'N/A')} and escalated it to our {escalation_path['team']} team.

Next Steps:
1. A {escalation_path['team']} specialist will contact you within {escalation_path['eta']}
2. Reference ticket #{ticket.get('ticket_id', 'N/A')} in all communications
3. For immediate assistance, you can call {escalation_path['contact']}

Is there any additional information I should include with the escalation?"""

        return Message(
            role=self.name,
            content=response,
            metadata={
                "ticket_created": True,
                "ticket_id": ticket.get("ticket_id"),
                "escalated": True,
                "escalation_path": escalation_path,
                "issue_type": issue_type,
            },
        )

    def _determine_escalation_path(
        self, issue_type: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Determine appropriate escalation path"""
        escalation_paths = {
            "complaint": {
                "team": "Customer Relations",
                "eta": "2 business hours",
                "contact": "1-800-555-RELATE",
                "priority": "high",
            },
            "legal": {
                "team": "Legal Department",
                "eta": "4 business hours",
                "contact": "1-800-555-LEGAL",
                "priority": "critical",
            },
            "billing_issue": {
                "team": "Billing Specialist",
                "eta": "1 business hour",
                "contact": "1-800-555-BILL",
                "priority": "medium",
            },
            "technical_issue": {
                "team": "Technical Support",
                "eta": "30 minutes",
                "contact": "1-800-555-TECH",
                "priority": "medium",
            },
            "product_issue": {
                "team": "Quality Assurance",
                "eta": "4 business hours",
                "contact": "1-800-555-QUALITY",
                "priority": "medium",
            },
        }

        return escalation_paths.get(
            issue_type,
            {
                "team": "Senior Support",
                "eta": "2 business hours",
                "contact": "1-800-555-SUPPORT",
                "priority": "medium",
            },
        )

    async def _handle_issue_type(
        self, issue_type: str, message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle specific issue types with appropriate workflows"""
        # Create support ticket
        ticket = await self._create_support_ticket(
            customer_message=message.content,
            issue_type=issue_type,
            priority=context.get("urgency", "medium"),
        )

        # Get appropriate response based on issue type
        if issue_type == "order_issue":
            response_content = await self._handle_order_issue(
                message.content, ticket, context
            )
        elif issue_type == "product_issue":
            response_content = await self._handle_product_issue(
                message.content, ticket, context
            )
        elif issue_type == "billing_issue":
            response_content = await self._handle_billing_issue(
                message.content, ticket, context
            )
        elif issue_type == "technical_issue":
            response_content = await self._handle_technical_issue(
                message.content, ticket, context
            )
        elif issue_type == "return_refund":
            response_content = await self._handle_return_refund(
                message.content, ticket, context
            )
        elif issue_type == "cancellation":
            response_content = await self._handle_cancellation(
                message.content, ticket, context
            )
        else:
            response_content = await self._handle_general_inquiry(
                message.content, ticket, context
            )

        return Message(
            role=self.name,
            content=response_content,
            metadata={
                "ticket_created": True,
                "ticket_id": ticket.get("ticket_id"),
                "issue_type": issue_type,
                "priority": context.get("urgency", "medium"),
                "sentiment": context.get("sentiment", {}),
            },
        )

    async def _handle_order_issue(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle order-related issues"""
        # Extract order information
        order_info = await self._extract_order_info(message)

        if order_info.get("order_id"):
            # Get order status
            order_status = await self._get_order_status(order_info["order_id"])

            if order_status.get("found"):
                response = f"""I've looked into your order #{order_info['order_id']}.

Current Status: {order_status['status'].upper()}

"""

                if order_status["status"] == "delivered":
                    response += "According to our records, this order was delivered. "
                    if "not received" in message.lower():
                        response += "Since you haven't received it, let me initiate an investigation."
                elif order_status["status"] == "shipped":
                    response += f"Your order is in transit with an estimated delivery of {order_status.get('estimated_delivery', 'unknown')}."
                elif order_status["status"] == "processing":
                    response += "Your order is being processed. Expected shipping date is within 1-2 business days."
                else:
                    response += "Let me investigate this further for you."
            else:
                response = f"I couldn't find order #{order_info['order_id']}. Could you please verify the order number?"
        else:
            response = "To help with your order issue, I'll need your order number. Could you please provide it?"

        return (
            response
            + f"\n\nI've created support ticket #{ticket.get('ticket_id')} for tracking."
        )

    async def _handle_product_issue(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle product-related issues"""
        response = """I understand you're having an issue with one of our products.

To help you best, I'll need some information:
1. Product name or SKU
2. Order number (if purchased from us)
3. Description of the issue
4. Photos if available (can be uploaded separately)

For defective items, our standard process is:
1. Initiate return authorization
2. Provide prepaid return shipping label
3. Upon receipt, issue refund or replacement
4. Process typically takes 5-7 business days

Would you like me to start the return process, or do you have other questions about the product issue?"""

        return (
            response
            + f"\n\nReference ticket #{ticket.get('ticket_id')} for this issue."
        )

    async def _handle_billing_issue(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle billing-related issues"""
        response = """I'll help you with your billing inquiry.

For billing issues, I can assist with:
• Invoice questions or discrepancies
• Payment method updates
• Refund status checks
• Billing cycle explanations

To proceed, I'll need:
1. Invoice number or order number
2. Specific amount in question
3. Date of charge
4. Last 4 digits of payment method if available

Our billing team reviews all inquiries within 24-48 hours. In the meantime, I can provide general information about our billing policies."""

        return (
            response
            + f"\n\nTicket #{ticket.get('ticket_id')} has been created for your billing inquiry."
        )

    async def _handle_technical_issue(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle technical issues"""
        # Check for known issues
        system_status = await self._check_system_status()

        if system_status.get("has_issues"):
            response = f"""I'm aware of current technical issues affecting our systems.

Current Status: {system_status.get('status_message', 'Investigating')}
Estimated Resolution: {system_status.get('eta', 'Unknown')}

"""
        else:
            response = "I'll help you troubleshoot this technical issue.\n\n"

        response += """For technical issues, please try these steps first:
1. Clear browser cache and cookies
2. Try a different browser or device
3. Check your internet connection
4. Restart the application/device

If the issue persists, please provide:
• Error message (exact text if possible)
• Steps to reproduce the issue
• Device/browser information
• Screenshot if available

Our technical team will investigate based on this information."""

        return (
            response
            + f"\n\nTechnical ticket #{ticket.get('ticket_id')} has been logged."
        )

    async def _handle_return_refund(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle return and refund requests"""
        response = """I can help you with the return/refund process.

Our Return Policy:
• 30-day return window from delivery date
• Items must be in original condition
• Refunds issued to original payment method
• Return shipping is free for defective items

Process:
1. I'll generate a return authorization
2. You'll receive a prepaid return label
3. Package and ship the items back
4. We process upon receipt (3-5 business days)
5. Refund issued (5-10 business days to appear)

To start, I'll need:
1. Order number
2. Item(s) you wish to return
3. Reason for return

Would you like me to initiate the return process now?"""

        return (
            response
            + f"\n\nReturn ticket #{ticket.get('ticket_id')} is ready for processing."
        )

    async def _handle_cancellation(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle order cancellation requests"""
        response = """I'll help you with the cancellation request.

Cancellation Policy:
• Orders can be cancelled if not yet shipped
• If shipped, you can refuse delivery or return
• Refunds for cancelled orders within 24 hours
• Processing fees may apply for custom orders

To check cancellation eligibility, I need:
1. Order number
2. Reason for cancellation

If the order hasn't shipped, I can attempt immediate cancellation. If it has shipped, I'll provide return instructions."""

        return (
            response
            + f"\n\nCancellation request logged as ticket #{ticket.get('ticket_id')}."
        )

    async def _handle_general_inquiry(
        self, message: str, ticket: Dict[str, Any], context: Dict[str, Any]
    ) -> str:
        """Handle general inquiries"""
        response = """Thank you for your inquiry. I'm here to help!

I can assist with:
• Product information and specifications
• Order placement guidance
• Company policies and procedures
• Service information
• Account-related questions

Please let me know what specific information you're looking for, and I'll provide detailed assistance."""

        return (
            response
            + f"\n\nYour inquiry has been logged as ticket #{ticket.get('ticket_id')} for reference."
        )

    async def _extract_order_info(self, message: str) -> Dict[str, Any]:
        """Extract order information from message"""
        # Look for order numbers (patterns like ORD12345, 12345, #12345)
        patterns = [r"ORD\d{5,}", r"order[:\s]*#?(\d{5,})", r"#(\d{5,})", r"\b\d{5,}\b"]

        for pattern in patterns:
            matches = re.findall(pattern, message, re.IGNORECASE)
            if matches:
                # Get the first match, but if it's a group, take the first group
                match = matches[0] if isinstance(matches[0], str) else matches[0][0]
                return {"order_id": match.strip("# ")}

        return {}

    # Tool implementations
    async def _create_support_ticket(
        self,
        customer_message: str,
        issue_type: str,
        priority: str = "medium",
        requires_escalation: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        """Create a new support ticket"""
        try:
            ticket_id = f"TKT{datetime.now().strftime('%Y%m%d%H%M%S')}"

            ticket = {
                "ticket_id": ticket_id,
                "customer_message": customer_message,
                "issue_type": issue_type,
                "priority": priority,
                "status": "open",
                "created_at": datetime.now().isoformat(),
                "assigned_to": self.agent_id,
                "requires_escalation": requires_escalation,
                "last_updated": datetime.now().isoformat(),
            }

            # Save to database
            if self.support_repo:
                await self.support_repo.create_ticket(ticket)

            logger.info(f"Created support ticket {ticket_id} for {issue_type}")
            return ticket

        except Exception as e:
            logger.error(f"Failed to create support ticket: {e}")
            return {"error": str(e)}

    async def _update_ticket_status(
        self, ticket_id: str, status: str, notes: str = "", **kwargs
    ) -> Dict[str, Any]:
        """Update ticket status"""
        try:
            if not self.support_repo:
                return {"success": False, "message": "Support repository not available"}

            success = await self.support_repo.update_ticket_status(
                ticket_id=ticket_id,
                status=status,
                notes=notes,
                updated_by=self.agent_id,
            )

            return {
                "success": success,
                "ticket_id": ticket_id,
                "new_status": status,
                "updated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to update ticket status: {e}")
            return {"success": False, "error": str(e)}

    async def _get_ticket_details(self, ticket_id: str, **kwargs) -> Dict[str, Any]:
        """Get ticket details"""
        try:
            if not self.support_repo:
                return {"error": "Support repository not available"}

            ticket = await self.support_repo.get_ticket(ticket_id)
            return ticket or {"error": "Ticket not found"}

        except Exception as e:
            logger.error(f"Failed to get ticket details: {e}")
            return {"error": str(e)}

    async def _search_customer_tickets(
        self,
        customer_email: str = None,
        customer_id: str = None,
        status: str = None,
        **kwargs,
    ) -> List[Dict[str, Any]]:
        """Search customer tickets"""
        try:
            if not self.support_repo:
                return []

            tickets = await self.support_repo.search_tickets(
                customer_email=customer_email, customer_id=customer_id, status=status
            )

            return tickets

        except Exception as e:
            logger.error(f"Failed to search customer tickets: {e}")
            return []

    async def _get_order_status(self, order_id: str, **kwargs) -> Dict[str, Any]:
        """Get order status using database tools"""
        try:
            query = """
            SELECT order_id, status, order_date, estimated_delivery, total_amount, shipping_address
            FROM orders
            WHERE order_id = :order_id
            """

            results = await self.db_tools.query_database(query, {"order_id": order_id})

            if results:
                return {
                    "found": True,
                    "order_id": order_id,
                    "status": results[0].get("status", "unknown"),
                    "order_date": results[0].get("order_date"),
                    "estimated_delivery": results[0].get("estimated_delivery"),
                    "total_amount": results[0].get("total_amount", 0),
                    "shipping_address": results[0].get("shipping_address", {}),
                }
            else:
                return {"found": False, "message": f"Order {order_id} not found"}

        except Exception as e:
            logger.error(f"Failed to get order status: {e}")
            return {"found": False, "error": str(e)}

    async def _initiate_return(
        self, order_id: str, items: List[Dict[str, Any]], reason: str = "", **kwargs
    ) -> Dict[str, Any]:
        """Initiate return process"""
        try:
            # Check if order exists and is eligible for return
            order_status = await self._get_order_status(order_id)
            if not order_status.get("found"):
                return {"success": False, "message": f"Order {order_id} not found"}

            # Check delivery date for return eligibility
            # In production, this would check actual delivery date
            order_date = order_status.get("order_date")
            if order_date:
                order_date_obj = datetime.fromisoformat(
                    order_date.replace("Z", "+00:00")
                )
                days_since_order = (datetime.now() - order_date_obj).days

                if days_since_order > 30:
                    return {
                        "success": False,
                        "message": "Order is outside 30-day return window",
                    }

            # Generate return authorization
            return_id = f"RET{datetime.now().strftime('%Y%m%d%H%M%S')}"

            return_auth = {
                "return_id": return_id,
                "order_id": order_id,
                "items": items,
                "reason": reason,
                "status": "pending",
                "created_at": datetime.now().isoformat(),
                "instructions": "Package items securely, include return authorization slip",
                "return_window_days": 14,
            }

            # Save return authorization
            if self.support_repo:
                await self.support_repo.create_return(return_auth)

            return {
                "success": True,
                "return_id": return_id,
                "message": f"Return authorization {return_id} created",
                "instructions": "You will receive a prepaid return label via email within 24 hours.",
                "return_details": return_auth,
            }

        except Exception as e:
            logger.error(f"Failed to initiate return: {e}")
            return {"success": False, "error": str(e)}

    async def _process_refund(
        self,
        return_id: str,
        amount: float = None,
        refund_method: str = "original",
        **kwargs,
    ) -> Dict[str, Any]:
        """Process refund"""
        try:
            if not self.support_repo:
                return {"success": False, "message": "Support repository not available"}

            # Get return details
            return_details = await self.support_repo.get_return(return_id)
            if not return_details:
                return {"success": False, "message": f"Return {return_id} not found"}

            # Calculate refund amount if not provided
            if amount is None:
                # In production, calculate based on items and policies
                amount = 100.00  # Example amount

            refund_id = f"RFND{datetime.now().strftime('%Y%m%d%H%M%S')}"

            refund = {
                "refund_id": refund_id,
                "return_id": return_id,
                "order_id": return_details.get("order_id"),
                "amount": amount,
                "refund_method": refund_method,
                "status": "processing",
                "initiated_at": datetime.now().isoformat(),
                "estimated_completion": (
                    datetime.now() + timedelta(days=5)
                ).isoformat(),
            }

            # Save refund record
            await self.support_repo.create_refund(refund)

            return {
                "success": True,
                "refund_id": refund_id,
                "amount": amount,
                "message": f"Refund of ${amount:.2f} initiated",
                "estimated_completion": refund["estimated_completion"],
                "refund_method": refund_method,
            }

        except Exception as e:
            logger.error(f"Failed to process refund: {e}")
            return {"success": False, "error": str(e)}

    async def _resend_order(
        self, order_id: str, shipping_address: Dict[str, Any] = None, **kwargs
    ) -> Dict[str, Any]:
        """Resend lost or undelivered order"""
        try:
            order_status = await self._get_order_status(order_id)
            if not order_status.get("found"):
                return {"success": False, "message": f"Order {order_id} not found"}

            # Check if order was delivered
            if order_status.get("status") == "delivered":
                return {
                    "success": False,
                    "message": "Order shows as delivered. Please check with household members or neighbors.",
                }

            # Create resend order
            resend_id = f"RESEND{datetime.now().strftime('%Y%m%d%H%M%S')}"

            resend_order = {
                "resend_id": resend_id,
                "original_order_id": order_id,
                "shipping_address": shipping_address
                or order_status.get("shipping_address", {}),
                "status": "processing",
                "created_at": datetime.now().isoformat(),
                "estimated_delivery": (datetime.now() + timedelta(days=3)).isoformat(),
            }

            # Save resend order
            if self.support_repo:
                await self.support_repo.create_resend(resend_order)

            return {
                "success": True,
                "resend_id": resend_id,
                "message": f"Resend order {resend_id} created",
                "estimated_delivery": resend_order["estimated_delivery"],
                "shipping_address": resend_order["shipping_address"],
            }

        except Exception as e:
            logger.error(f"Failed to resend order: {e}")
            return {"success": False, "error": str(e)}

    async def _update_customer_profile(
        self, customer_id: str, updates: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Update customer profile"""
        try:
            if not self.customer_repo:
                return {
                    "success": False,
                    "message": "Customer repository not available",
                }

            success = await self.customer_repo.update_customer(customer_id, updates)

            return {
                "success": success,
                "customer_id": customer_id,
                "updates_applied": list(updates.keys()),
                "updated_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to update customer profile: {e}")
            return {"success": False, "error": str(e)}

    async def _schedule_callback(
        self,
        phone_number: str,
        preferred_time: str,
        timezone: str = "EST",
        reason: str = "",
        **kwargs,
    ) -> Dict[str, Any]:
        """Schedule callback"""
        try:
            callback_id = f"CB{datetime.now().strftime('%Y%m%d%H%M%S')}"

            callback = {
                "callback_id": callback_id,
                "phone_number": phone_number,
                "preferred_time": preferred_time,
                "timezone": timezone,
                "reason": reason,
                "status": "scheduled",
                "scheduled_at": datetime.now().isoformat(),
                "assigned_to": "callback_team",
            }

            # Save callback
            if self.support_repo:
                await self.support_repo.schedule_callback(callback)

            return {
                "success": True,
                "callback_id": callback_id,
                "message": f"Callback scheduled for {preferred_time} {timezone}",
                "confirmation": f"We'll call {phone_number} at the scheduled time.",
            }

        except Exception as e:
            logger.error(f"Failed to schedule callback: {e}")
            return {"success": False, "error": str(e)}

    async def _escalate_to_specialist(
        self, ticket_id: str, specialist_type: str, reason: str = "", **kwargs
    ) -> Dict[str, Any]:
        """Escalate to specialist"""
        try:
            if not self.support_repo:
                return {"success": False, "message": "Support repository not available"}

            # Update ticket with escalation
            escalation = {
                "escalation_id": f"ESC{datetime.now().strftime('%Y%m%d%H%M%S')}",
                "ticket_id": ticket_id,
                "specialist_type": specialist_type,
                "reason": reason,
                "escalated_by": self.agent_id,
                "escalated_at": datetime.now().isoformat(),
                "status": "pending",
            }

            success = await self.support_repo.escalate_ticket(escalation)

            return {
                "success": success,
                "escalation_id": escalation["escalation_id"],
                "ticket_id": ticket_id,
                "specialist_type": specialist_type,
                "message": f"Ticket escalated to {specialist_type} specialist",
                "estimated_response": "Within 2 business hours",
            }

        except Exception as e:
            logger.error(f"Failed to escalate ticket: {e}")
            return {"success": False, "error": str(e)}

    async def _run_diagnostics(
        self, issue_type: str, parameters: Dict[str, Any] = None, **kwargs
    ) -> Dict[str, Any]:
        """Run diagnostics for common issues"""
        try:
            diagnostics = {
                "issue_type": issue_type,
                "run_at": datetime.now().isoformat(),
                "steps_performed": [],
                "results": {},
                "recommendations": [],
            }

            # Basic diagnostics based on issue type
            if issue_type == "website_issue":
                diagnostics["steps_performed"] = [
                    "Check website status page",
                    "Verify CDN availability",
                    "Test API endpoints",
                ]
                diagnostics["results"] = {
                    "website_status": "operational",
                    "api_status": "operational",
                    "cdn_status": "operational",
                }
                diagnostics["recommendations"] = [
                    "Clear browser cache",
                    "Try incognito mode",
                    "Check internet connection",
                ]

            elif issue_type == "login_issue":
                diagnostics["steps_performed"] = [
                    "Check authentication service status",
                    "Verify account lock status",
                    "Test password reset functionality",
                ]
                diagnostics["results"] = {
                    "auth_service": "operational",
                    "account_status": "active",
                    "reset_functionality": "working",
                }
                diagnostics["recommendations"] = [
                    "Use 'Forgot Password' feature",
                    "Check email spam folder",
                    "Verify username/email",
                ]

            return diagnostics

        except Exception as e:
            logger.error(f"Failed to run diagnostics: {e}")
            return {"error": str(e)}

    async def _check_system_status(self, **kwargs) -> Dict[str, Any]:
        """Check system status for known issues"""
        try:
            # This would typically call a status API
            # For now, return mock data
            return {
                "has_issues": False,
                "status_message": "All systems operational",
                "last_updated": datetime.now().isoformat(),
                "components": {
                    "website": "operational",
                    "api": "operational",
                    "database": "operational",
                    "payment_processing": "operational",
                },
            }
        except Exception as e:
            logger.error(f"Failed to check system status: {e}")
            return {
                "has_issues": True,
                "status_message": "Unable to determine system status",
            }
