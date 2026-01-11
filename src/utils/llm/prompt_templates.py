# src/utils/llm/prompt_templates.py
"""
Prompt Template Management for Multi-Agent System
"""
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from string import Template
from typing import Any, Callable, Dict, List, Optional


class AgentRole(Enum):
    """Agent roles for prompt specialization"""

    SALES = "sales_agent"
    PRICING = "pricing_agent"
    INVENTORY = "inventory_agent"
    CUSTOMER_SUPPORT = "customer_support_agent"
    LOGISTICS = "logistics_agent"
    ROUTING = "routing_agent"
    SYNTHESIS = "synthesis_agent"
    BILLING = "billing_agent"
    CREDIT = "credit_agent"
    INVOICE = "invoice_agent"
    ORCHESTRATION = "orchestration_agent"
    TECHNICAL_SUPPORT = "technical_support_agent"
    ESCALATION = "escalation_agent"
    GENERAL = "general_agent"
    FINANCE = "finance_agent"
    RAG_PRODUCT = "product_agent"
    RAG_POLICY = "rag_policy_agent"
    SUPERVISOR = "supervisor_agent"
    COMPLIANCE = "compliance_agent"
    FULFILLMENT = "fulfillment_agent"
    MARKET_RESEARCH = "market_research_agent"
    POLICY = "policy_agent"
    PRODUCT_KNOWLEDGE = "product_knowledge_agent"
    SALES_HISTORY = "sales_history_agent"
    NEGOTIATION = "negotiation_agent"
    UPSELL = "upsell_agent"
    CUSTOMER = "customer_agent"
    RAG = "rag_agent"


@dataclass
class PromptTemplate:
    """Prompt template with variables and validation"""

    name: str
    template: str
    variables: List[str] = field(default_factory=list)
    description: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Extract variables from template"""
        self.variables = self._extract_variables()

    def _extract_variables(self) -> List[str]:
        """Extract variable names from template string"""
        pattern = r"\$\{(\w+)\}|\$(\w+)"
        matches = re.findall(pattern, self.template)
        variables = []
        for match in matches:
            var = match[0] or match[1]
            if var not in variables:
                variables.append(var)
        return variables

    def format(self, **kwargs) -> str:
        """Format template with provided values"""
        # Check for missing variables
        missing = [var for var in self.variables if var not in kwargs]
        if missing:
            raise ValueError(f"Missing template variables: {missing}")

        # Format using string.Template
        template_obj = Template(self.template.replace("${", "$"))
        result = template_obj.safe_substitute(kwargs)

        # Check for unsubstituted variables
        unsubstituted = re.findall(r"\$\w+", result)
        if unsubstituted:
            raise ValueError(f"Unsubstituted variables found: {unsubstituted}")

        return result

    def format_partial(self, **kwargs) -> str:
        """Format template with partial values (allows missing)"""
        template_obj = Template(self.template.replace("${", "$"))
        return template_obj.safe_substitute(kwargs)


class PromptManager:
    """Manages prompt templates for the multi-agent system"""

    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self._load_default_templates()

    def _load_default_templates(self):
        """Load default prompt templates"""
        # Sales templates
        self.register_template(
            PromptTemplate(
                name="sales_product_recommendation",
                template="""As a sales agent for Beaver's Choice Paper Company, analyze the customer's needs and recommend appropriate products.

Customer Query: ${customer_query}
Customer Context: ${customer_context}

Available Products:
${available_products}

Your Task:
1. Analyze the customer's specific requirements
2. Match requirements to product specifications
3. Consider price range: ${price_range}
4. Consider delivery requirements: ${delivery_requirements}
5. Provide 2-3 recommended products with justifications
6. Include any special considerations or limitations

Format your response as JSON with:
- recommended_products: array of product objects with name, reason, price
- alternatives: array of alternative products
- next_steps: suggested next actions""",
                description="Generate product recommendations based on customer needs",
            )
        )

        self.register_template(
            PromptTemplate(
                name="pricing_quote_generation",
                template="""Generate a detailed quote for the customer.

Customer Information:
- Name: ${customer_name}
- Company: ${customer_company}
- Customer Type: ${customer_type} (new/existing/enterprise)

Order Details:
${order_details}

Pricing Rules:
${pricing_rules}

Discounts Available:
${available_discounts}

Requirements:
1. Calculate base price for each item
2. Apply appropriate discounts
3. Add taxes (${tax_rate}%)
4. Include shipping costs: ${shipping_cost}
5. Calculate total
6. Provide payment terms
7. Include validity period

Generate quote in the following JSON format:
{
    "quote_id": "generate unique id",
    "customer": {...},
    "items": [...],
    "subtotal": 0.0,
    "discounts": [...],
    "tax": 0.0,
    "shipping": 0.0,
    "total": 0.0,
    "payment_terms": "...",
    "valid_until": "YYYY-MM-DD",
    "notes": "..."
}""",
                description="Generate detailed pricing quotes",
            )
        )

        # Routing templates
        self.register_template(
            PromptTemplate(
                name="routing_intent_classification",
                template="""Classify the user's intent and route to appropriate agent.

User Message: "${user_message}"

Context:
${context}

Available Agents:
${available_agents}

Classify the intent into one of these categories:
1. sales_inquiry - Questions about products, pricing, quotes
2. order_status - Check order status, tracking
3. customer_support - Complaints, returns, technical issues
4. inventory_check - Stock availability, lead times
5. logistics - Shipping, delivery, logistics
6. billing - Invoices, payments, billing issues
7. general - General inquiries not fitting above

Also determine:
- Urgency: low/medium/high/emergency
- Complexity: simple/moderate/complex
- Required expertise: sales/operations/support/finance

Respond with JSON:
{
    "intent": "classified_intent",
    "confidence": 0.95,
    "urgency": "urgency_level",
    "complexity": "complexity_level",
    "required_agents": ["agent1", "agent2"],
    "reasoning": "brief explanation"
}""",
                description="Classify intent for routing",
            )
        )

        # Synthesis templates
        self.register_template(
            PromptTemplate(
                name="synthesis_multi_agent_response",
                template="""Synthesize responses from multiple agents into a coherent response.

Original Query: "${original_query}"

Agent Responses:
${agent_responses}

Agent Roles:
${agent_roles}

Customer Context:
${customer_context}

Requirements:
1. Combine all relevant information
2. Resolve any contradictions between agents
3. Present information in logical order
4. Maintain consistent tone and style
5. Include action items or next steps if needed
6. Format for ${output_format} output

Important: Do not omit important details. If agents disagree, note the disagreement and provide the most likely correct information based on context.

Synthesized Response:""",
                description="Synthesize responses from multiple agents",
            )
        )

    def register_template(self, template: PromptTemplate):
        """Register a new template"""
        self.templates[template.name] = template

    def get_template(self, name: str) -> PromptTemplate:
        """Get template by name"""
        template = self.templates.get(name)
        if not template:
            raise ValueError(f"Template not found: {name}")
        return template

    def format_template(self, name: str, **kwargs) -> str:
        """Format template by name"""
        template = self.get_template(name)
        return template.format(**kwargs)

    def get_templates_for_agent(self, agent_role: AgentRole) -> List[PromptTemplate]:
        """Get templates relevant to a specific agent role"""
        role_templates = []
        for template in self.templates.values():
            if (
                agent_role.value in template.name
                or agent_role.value.split("_")[0] in template.name
            ):
                role_templates.append(template)
        return role_templates


class SalesTemplates:
    """Sales-specific prompt templates"""

    @staticmethod
    def generate_upsell_recommendation(order_history: str, current_order: str) -> str:
        return f"""Based on customer's order history and current order, suggest upsell opportunities.

Order History:
{order_history}

Current Order:
{current_order}

Analyze patterns and suggest:
1. Complementary products
2. Volume discounts
3. Premium alternatives
4. Bulk purchase benefits
5. Subscription options"""

    @staticmethod
    def handle_objection(objection: str, product_info: str) -> str:
        return f"""Address customer objection professionally.

Customer Objection: {objection}

Product Information:
{product_info}

Provide:
1. Empathetic acknowledgment
2. Fact-based counterpoints
3. Alternative solutions
4. Value proposition reinforcement
5. Next steps suggestion"""


class SupportTemplates:
    """Customer support templates"""

    @staticmethod
    def handle_complaint(complaint: str, customer_history: str) -> str:
        return f"""Handle customer complaint effectively.

Complaint: {complaint}

Customer History:
{customer_history}

Response should include:
1. Apology and empathy
2. Understanding of the issue
3. Immediate action items
4. Long-term solutions
5. Compensation/Goodwill if appropriate
6. Follow-up plan"""

    @staticmethod
    def escalation_check(issue: str, severity: str) -> str:
        return f"""Determine if issue requires escalation.

Issue: {issue}
Severity: {severity}

Consider:
1. Business impact
2. Customer importance
3. SLA requirements
4. Technical complexity
5. Available resources

Should this be escalated? Provide reasoning."""
