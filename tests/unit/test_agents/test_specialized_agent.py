import asyncio
import json
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from src.agents.base.specialized_agent import SpecializedAgent
from src.core.constants import AgentStatus
from src.core.exceptions import AgentError
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole

# src/agents/base/test_specialized_agent.py


@pytest.fixture
def mock_llm_client():
    """Mock LLM client for testing"""
    client = AsyncMock()
    client.generate = AsyncMock(return_value="Mock LLM response")
    return client


@pytest.fixture
def specialized_agent(mock_llm_client):
    """Create a specialized agent instance for testing"""
    agent = SpecializedAgent(
        role=AgentRole.SALES,
        name="TestSalesAgent",
        description="Test sales agent",
        capabilities=["product_recommendation", "quote_generation"],
        llm_client=mock_llm_client,
    )
    return agent


@pytest.fixture
def sample_message():
    """Create a sample message for testing"""
    return Message(
        content="I need a quote for 1000 reams of A4 paper",
        message_type="user_input",
        sender_role=AgentRole.GENERAL,
        metadata={"customer_id": "cust_123"},
    )


class TestSpecializedAgentInitialization:
    """Test SpecializedAgent initialization"""

    def test_initialization_with_defaults(self, mock_llm_client):
        """Test agent initialization with default values"""
        agent = SpecializedAgent(
            role=AgentRole.SALES,
            llm_client=mock_llm_client,
        )

        assert agent.role == AgentRole.SALES
        assert agent.llm_client is not None
        assert agent.system_prompt is not None
        assert len(agent.prompt_templates) > 0
        assert agent.max_memory_items == 20
        assert len(agent.conversation_memory) == 0

    def test_initialization_with_custom_values(self, mock_llm_client):
        """Test agent initialization with custom values"""
        custom_prompt = "Custom system prompt"
        custom_capabilities = ["capability1", "capability2"]

        agent = SpecializedAgent(
            role=AgentRole.SALES,
            name="CustomAgent",
            description="Custom description",
            capabilities=custom_capabilities,
            llm_client=mock_llm_client,
            system_prompt=custom_prompt,
        )

        assert agent.name == "CustomAgent"
        assert agent.description == "Custom description"
        assert agent.capabilities == custom_capabilities
        assert agent.system_prompt == custom_prompt

    def test_default_system_prompt_generation(self, mock_llm_client):
        """Test default system prompt is generated correctly"""
        agent = SpecializedAgent(
            role=AgentRole.SALES,
            name="SalesAgent",
            capabilities=["quotes", "orders"],
            llm_client=mock_llm_client,
        )

        assert "SalesAgent" in agent.system_prompt
        assert "sales" in agent.system_prompt.lower()
        assert "quotes" in agent.system_prompt
        assert "orders" in agent.system_prompt

    def test_prompt_templates_initialized(self, mock_llm_client):
        """Test that prompt templates are properly initialized"""
        agent = SpecializedAgent(
            role=AgentRole.SALES,
            llm_client=mock_llm_client,
        )

        assert "response" in agent.prompt_templates
        assert "tool_selection" in agent.prompt_templates
        assert agent.prompt_templates["response"].name == "response_generation"
        assert agent.prompt_templates["tool_selection"].name == "tool_selection"


class TestMessageProcessing:
    """Test message processing functionality"""

    @pytest.mark.asyncio
    async def test_process_message_without_tool(
        self, specialized_agent, sample_message
    ):
        """Test processing a message that doesn't require a tool"""
        specialized_agent.llm_client.generate = AsyncMock(
            side_effect=["NO_TOOL_NEEDED", "This is a helpful response"]
        )

        context = {"session_id": "session_123"}
        response = await specialized_agent.process(sample_message, context)

        assert isinstance(response, Message)
        assert response.content == "This is a helpful response"
        assert response.metadata["agent_id"] == specialized_agent.agent_id
        assert response.metadata.get("tool_used") is None

    @pytest.mark.asyncio
    async def test_process_message_with_tool(self, specialized_agent, sample_message):
        """Test processing a message that requires a tool"""
        # Mock tool decision to use a tool
        specialized_agent.llm_client.generate = AsyncMock(
            side_effect=[
                "check_inventory|product=A4_paper|quantity=1000",
                "Based on the inventory check, we have sufficient stock available.",
            ]
        )

        # Add a mock tool
        mock_tool = AsyncMock(return_value={"available": True, "quantity": 1500})
        specialized_agent.add_tool(
            "check_inventory", mock_tool, "Check product inventory"
        )

        context = {"session_id": "session_123"}
        response = await specialized_agent.process(sample_message, context)

        assert isinstance(response, Message)
        assert (
            "inventory" in response.content.lower()
            or "stock" in response.content.lower()
        )
        assert response.metadata["tool_used"] == "check_inventory"
        mock_tool.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_message_updates_memory(
        self, specialized_agent, sample_message
    ):
        """Test that processing updates conversation memory"""
        specialized_agent.llm_client.generate = AsyncMock(
            side_effect=["NO_TOOL_NEEDED", "Response to message"]
        )

        initial_memory_count = len(specialized_agent.conversation_memory)
        await specialized_agent.process(sample_message, {})

        # Should add both user message and agent response
        assert len(specialized_agent.conversation_memory) == initial_memory_count + 2

    @pytest.mark.asyncio
    async def test_process_message_error_handling(
        self, specialized_agent, sample_message
    ):
        """Test error handling during message processing"""
        specialized_agent.llm_client.generate = AsyncMock(
            side_effect=Exception("LLM error")
        )

        response = await specialized_agent.process(sample_message, {})

        assert isinstance(response, Message)
        assert "error" in response.content.lower()
        assert "error" in response.metadata


class TestToolUsageDecision:
    """Test tool usage decision logic"""

    @pytest.mark.asyncio
    async def test_decide_no_tool_needed(self, specialized_agent):
        """Test decision when no tool is needed"""
        specialized_agent.llm_client.generate = AsyncMock(return_value="NO_TOOL_NEEDED")

        decision = await specialized_agent._decide_tool_usage(
            "What are your business hours?", {}
        )

        assert decision["use_tool"] is False
        assert "tool_name" not in decision

    @pytest.mark.asyncio
    async def test_decide_tool_needed(self, specialized_agent):
        """Test decision when a tool should be used"""
        specialized_agent.llm_client.generate = AsyncMock(
            return_value="check_price|product=paper|quantity=100"
        )

        decision = await specialized_agent._decide_tool_usage(
            "What's the price for 100 units?", {}
        )

        assert decision["use_tool"] is True
        assert decision["tool_name"] == "check_price"
        assert decision["parameters"]["product"] == "paper"
        assert decision["parameters"]["quantity"] == "100"

    @pytest.mark.asyncio
    async def test_decide_tool_with_complex_parameters(self, specialized_agent):
        """Test parsing complex tool parameters"""
        specialized_agent.llm_client.generate = AsyncMock(
            return_value="calculate_shipping|weight=50|destination=NY|express=true"
        )

        decision = await specialized_agent._decide_tool_usage(
            "Calculate express shipping to NY", {}
        )

        assert decision["use_tool"] is True
        assert decision["tool_name"] == "calculate_shipping"
        assert len(decision["parameters"]) == 3
        assert decision["parameters"]["express"] == "true"


class TestToolExecution:
    """Test tool execution functionality"""

    @pytest.mark.asyncio
    async def test_execute_tool_success(self, specialized_agent):
        """Test successful tool execution"""
        mock_tool = AsyncMock(return_value={"result": "success", "value": 42})
        specialized_agent.add_tool("test_tool", mock_tool, "Test tool")

        result = await specialized_agent._execute_tool_chain(
            "test_tool", {"param1": "value1"}, {"context_key": "context_value"}
        )

        assert result["result"] == "success"
        assert result["value"] == 42
        mock_tool.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_nonexistent_tool(self, specialized_agent):
        """Test executing a tool that doesn't exist"""
        with pytest.raises(AgentError) as exc_info:
            await specialized_agent._execute_tool_chain("nonexistent_tool", {}, {})

        assert "not available" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_execute_tool_with_error(self, specialized_agent):
        """Test tool execution that raises an error"""
        mock_tool = AsyncMock(side_effect=ValueError("Tool error"))
        specialized_agent.add_tool("failing_tool", mock_tool, "Failing tool")

        with pytest.raises(ValueError):
            await specialized_agent._execute_tool_chain("failing_tool", {}, {})


class TestLLMResponseGeneration:
    """Test LLM response generation"""

    @pytest.mark.asyncio
    async def test_generate_llm_response(self, specialized_agent):
        """Test LLM response generation"""
        specialized_agent.llm_client.generate = AsyncMock(
            return_value="Generated response"
        )

        response = await specialized_agent._generate_llm_response(
            "User request", {"key": "value"}
        )

        assert response == "Generated response"
        specialized_agent.llm_client.generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_response_includes_context(self, specialized_agent):
        """Test that context is included in LLM prompt"""
        specialized_agent.llm_client.generate = AsyncMock(
            return_value="Response with context"
        )

        context = {"customer_tier": "gold", "order_history": "extensive"}
        await specialized_agent._generate_llm_response("Request", context)

        call_args = specialized_agent.llm_client.generate.call_args[0][0]
        assert "gold" in call_args or json.dumps(context) in call_args


class TestConversationMemory:
    """Test conversation memory management"""

    def test_update_memory_adds_item(self, specialized_agent, sample_message):
        """Test that memory is updated when processing messages"""
        initial_count = len(specialized_agent.conversation_memory)

        specialized_agent._update_memory(sample_message, {"key": "value"})

        assert len(specialized_agent.conversation_memory) == initial_count + 1
        assert (
            specialized_agent.conversation_memory[-1]["content"]
            == sample_message.content
        )

    def test_memory_trimming(self, specialized_agent):
        """Test that memory is trimmed when it exceeds max items"""
        specialized_agent.max_memory_items = 5

        # Add more items than the limit
        for i in range(10):
            message = Message(
                content=f"Message {i}",
                message_type="user_input",
                sender_role=AgentRole.GENERAL,
            )
            specialized_agent._update_memory(message, {})

        assert len(specialized_agent.conversation_memory) == 5
        # Should keep the most recent messages
        assert "Message 9" in specialized_agent.conversation_memory[-1]["content"]

    def test_format_conversation_history(self, specialized_agent, sample_message):
        """Test conversation history formatting"""
        specialized_agent._update_memory(sample_message, {})
        response = Message(
            content="Agent response",
            message_type="agent_response",
            sender_role=AgentRole.SALES,
        )
        specialized_agent._update_memory(response, {}, is_response=True)

        formatted = specialized_agent._format_conversation_history()

        assert (
            sample_message.content in formatted
            or "No previous conversation" in formatted
        )


class TestToolResponseFormatting:
    """Test tool response formatting"""

    @pytest.mark.asyncio
    async def test_format_tool_response(self, specialized_agent):
        """Test formatting tool results into natural language"""
        specialized_agent.llm_client.generate = AsyncMock(
            return_value="Formatted tool response"
        )

        tool_result = {"status": "success", "inventory": 1500}
        original_request = "Check inventory for A4 paper"

        formatted = await specialized_agent._format_tool_response(
            tool_result, original_request
        )

        assert formatted == "Formatted tool response"
        specialized_agent.llm_client.generate.assert_called_once()


class TestToolsDescription:
    """Test tools description formatting"""

    def test_format_tools_description_empty(self, specialized_agent):
        """Test formatting when no tools are available"""
        description = specialized_agent._format_tools_description()
        assert description == ""

    def test_format_tools_description_with_tools(self, specialized_agent):
        """Test formatting with multiple tools"""
        specialized_agent.add_tool("tool1", AsyncMock(), "First tool")
        specialized_agent.add_tool("tool2", AsyncMock(), "Second tool")

        description = specialized_agent._format_tools_description()

        assert "tool1" in description
        assert "tool2" in description
        assert "First tool" in description
        assert "Second tool" in description


class TestIntegration:
    """Integration tests for SpecializedAgent"""

    @pytest.mark.asyncio
    async def test_complete_workflow_with_tool(self, mock_llm_client):
        """Test complete workflow from message to response with tool usage"""
        agent = SpecializedAgent(
            role=AgentRole.SALES,
            name="SalesAgent",
            capabilities=["inventory_check"],
            llm_client=mock_llm_client,
        )

        # Mock responses
        mock_llm_client.generate = AsyncMock(
            side_effect=[
                "check_stock|product=paper|quantity=1000",
                "We have 1500 units available in stock.",
            ]
        )

        # Add tool
        mock_inventory_tool = AsyncMock(return_value={"available": 1500})
        agent.add_tool("check_stock", mock_inventory_tool, "Check inventory")

        message = Message(
            content="Do you have 1000 units of paper in stock?",
            message_type="user_input",
            sender_role=AgentRole.GENERAL,
        )

        response = await agent.process(message, {"customer_id": "123"})

        assert isinstance(response, Message)
        assert response.metadata["tool_used"] == "check_stock"
        assert len(agent.conversation_memory) == 2  # User message + agent response

    @pytest.mark.asyncio
    async def test_complete_workflow_without_tool(self, mock_llm_client):
        """Test complete workflow without tool usage"""
        agent = SpecializedAgent(
            role=AgentRole.SALES,
            llm_client=mock_llm_client,
        )

        mock_llm_client.generate = AsyncMock(
            side_effect=[
                "NO_TOOL_NEEDED",
                "Our business hours are Monday-Friday, 9 AM to 5 PM.",
            ]
        )

        message = Message(
            content="What are your business hours?",
            message_type="user_input",
            sender_role=AgentRole.GENERAL,
        )

        response = await agent.process(message, {})

        assert isinstance(response, Message)
        assert "business hours" in response.content.lower()
        assert response.metadata.get("tool_used") is None
