# src/agents/base/specialized_agent.py
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.core.exceptions import AgentError
from src.core.schemas import Message, Task
from src.utils.llm.client import LLMClient
from src.utils.llm.prompt_templates import AgentRole, PromptTemplate

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class SpecializedAgent(BaseAgent):
    """Base class for specialized domain agents with LLM capabilities"""

    def __init__(
        self,
        role: AgentRole,
        name: str = None,
        description: str = None,
        capabilities: List[str] = None,
        llm_client: LLMClient = None,
        system_prompt: str = None,
        **kwargs,
    ):
        super().__init__(
            role=role,
            name=name,
            description=description,
            capabilities=capabilities,
            **kwargs,
        )

        self.llm_client = llm_client or self._get_default_llm_client()
        self.system_prompt = system_prompt or self._default_system_prompt()
        self.prompt_templates: Dict[str, PromptTemplate] = {}

        # Conversation memory
        self.conversation_memory: List[Dict[str, Any]] = []
        self.max_memory_items = 20

        # Initialize prompt templates
        self._initialize_prompt_templates()

    def _get_default_llm_client(self):
        """Get default LLM client using factory"""
        from src.utils.llm.client import LLMClientFactory

        return LLMClientFactory.create_client(
            provider="mock", model="gpt-4"  # Use mock client for development
        )

    def _default_system_prompt(self) -> str:
        """Default system prompt for specialized agents"""
        return f"""You are {self.name}, a specialized agent for {self.role.value}.
        Your capabilities: {', '.join(self.capabilities)}
        
        Guidelines:
        1. Be professional and helpful
        2. Stay within your domain expertise
        3. Use available tools when needed
        4. Ask clarifying questions if uncertain
        5. Provide accurate and concise information
        """

    def _initialize_prompt_templates(self):
        """Initialize prompt templates for the agent"""
        # Base templates
        self.prompt_templates["response"] = PromptTemplate(
            name="response_generation",
            template="""System: ${system_prompt}

Conversation History:
${history}

User Input: ${input}

Available Tools: ${tools}

Context: ${context}

Generate a helpful response:""",
            variables=["system_prompt", "history", "input", "tools", "context"],
        )

        self.prompt_templates["tool_selection"] = PromptTemplate(
            name="tool_selection",
            template="""Given the user request and available tools, determine if a tool should be used.
            
Request: ${request}
Available Tools: ${tools_description}
Context: ${context}

Should a tool be used? (yes/no)
If yes, which tool and what parameters? Format: TOOL_NAME|PARAM1=VALUE1|PARAM2=VALUE2
If no, respond with "NO_TOOL_NEEDED" """,
            variables=["request", "tools_description", "context"],
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process message using LLM and available tools"""
        try:
            self._update_state("processing")

            # Update conversation memory
            self._update_memory(message, context)

            # Check if tool is needed
            tool_decision = await self._decide_tool_usage(message.content, context)

            if tool_decision.get("use_tool"):
                # Execute tool
                tool_result = await self._execute_tool_chain(
                    tool_decision["tool_name"], tool_decision["parameters"], context
                )
                response_content = await self._format_tool_response(
                    tool_result, message.content
                )
            else:
                # Generate LLM response
                response_content = await self._generate_llm_response(
                    message.content, context
                )

            response = Message(
                sender_role=self.role,
                content=response_content,
                metadata={
                    "agent_id": self.agent_id,
                    "tool_used": tool_decision.get("tool_name"),
                    "timestamp": datetime.now().isoformat(),
                },
            )

            # Update memory with response
            self._update_memory(response, context, is_response=True)

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Agent {self.name} processing error: {e}")
            self._update_state("error")
            return Message(
                sender_role=self.role,
                content="I apologize, but I encountered an error processing your request.",
                metadata={"error": str(e), "agent_id": self.agent_id},
            )

    async def _decide_tool_usage(
        self, request: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Decide whether to use a tool and which one"""
        tools_description = self._format_tools_description()

        prompt = self.prompt_templates["tool_selection"].format(
            request=request,
            tools_description=tools_description,
            context=json.dumps(context or {}),
        )

        response = await self.llm_client.generate(prompt, max_tokens=100)

        if "NO_TOOL_NEEDED" in response:
            return {"use_tool": False}

        # Parse tool decision
        if "|" in response:
            parts = response.strip().split("|")
            tool_name = parts[0].strip()
            parameters = {}

            for param in parts[1:]:
                if "=" in param:
                    key, value = param.split("=", 1)
                    parameters[key.strip()] = value.strip()

            return {"use_tool": True, "tool_name": tool_name, "parameters": parameters}

        return {"use_tool": False}

    async def _execute_tool_chain(
        self, tool_name: str, parameters: Dict[str, Any], context: Dict[str, Any]
    ) -> Any:
        """Execute tool with proper error handling"""
        if tool_name not in self.tools:
            raise AgentError(f"Tool {tool_name} not available")

        try:
            # Merge context with parameters
            full_params = {**parameters, **{"context": context}}
            result = await self.call_tool(tool_name, **full_params)
            return result
        except Exception as e:
            logger.error(f"Tool {tool_name} execution failed: {e}")
            raise

    async def _generate_llm_response(
        self, request: str, context: Dict[str, Any]
    ) -> str:
        """Generate response using LLM"""
        history = self._format_conversation_history()
        tools_list = list(self.tools.keys())

        prompt = self.prompt_templates["response"].format(
            system_prompt=self.system_prompt,
            history=history,
            input=request,
            tools=", ".join(tools_list),
            context=json.dumps(context or {}),
        )

        return await self.llm_client.generate(prompt)

    def _format_tools_description(self) -> str:
        """Format tools for LLM prompt"""
        descriptions = []
        for name, tool_info in self.tools.items():
            desc = tool_info.get("description", "No description")
            descriptions.append(f"{name}: {desc}")
        return "\n".join(descriptions)

    def _format_conversation_history(self) -> str:
        """Format conversation history for LLM"""
        if not self.conversation_memory:
            return "No previous conversation."

        formatted = []
        for item in self.conversation_memory[-5:]:  # Last 5 exchanges
            role = item.get("role", "unknown")
            content = item.get("content", "")
            formatted.append(f"{role}: {content}")

        return "\n".join(formatted)

    def _update_memory(
        self, message: Message, context: Dict[str, Any], is_response: bool = False
    ):
        """Update conversation memory"""
        memory_item = {
            "role": message.sender_role.value if message.sender_role else "user",
            "content": message.content,
            "timestamp": (
                message.created_at.isoformat()
                if hasattr(message, "created_at")
                else datetime.now().isoformat()
            ),
            "is_response": is_response,
            "context": context or {},
        }

        self.conversation_memory.append(memory_item)

        # Trim memory if too long
        if len(self.conversation_memory) > self.max_memory_items:
            self.conversation_memory = self.conversation_memory[
                -self.max_memory_items :
            ]

    async def _format_tool_response(
        self, tool_result: Any, original_request: str
    ) -> str:
        """Format tool execution result into natural language response"""
        prompt = f"""Tool execution completed with result: {tool_result}

Original user request: {original_request}

Based on the tool result and the original request, provide a helpful, concise response explaining the result in natural language:"""

        return await self.llm_client.generate(prompt, max_tokens=200)
