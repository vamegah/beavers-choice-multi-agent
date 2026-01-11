# tests/conftest.py
import asyncio
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, Generator
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from src.config.settings import Settings
from src.core.domain.agent import AgentRole
from src.core.schemas import AgentState, Message, Task


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def settings():
    """Test settings fixture"""
    test_settings = Settings(
        DEBUG=True,
        OPENAI_API_KEY="test-key",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_URL="redis://localhost:6379/1",
        AGENT_TIMEOUT=5,
        MAX_RETRIES=2,
    )
    return test_settings


@pytest.fixture
def sample_message():
    """Create a sample message"""
    return Message(
        content="I need a quote for 1000 sheets of A4 paper",
        message_type="user_input",
        sender_role=AgentRole.GENERAL,
        metadata={"customer_id": "cust_123", "urgency": "normal", "source": "web_chat"},
    )


@pytest.fixture
def sample_agent_state():
    """Create a sample agent state"""
    from src.core.constants import AgentStatus

    return AgentState(
        agent_id="agent_123",
        role=AgentRole.SALES,
        status=AgentStatus.IDLE,
        context={"last_customer": "cust_123", "active_conversations": 1},
    )


@pytest.fixture
def sample_task():
    """Create a sample task"""
    from src.core.constants import Priority, TaskStatus

    return Task(
        description="Generate quote for A4 paper",
        priority=Priority.HIGH,
        assigned_to=AgentRole.SALES,
        status=TaskStatus.PENDING,
    )


@pytest.fixture
def mock_llm_client():
    """Mock LLM client with comprehensive responses"""
    from src.utils.llm.client import LLMResponse

    mock = AsyncMock()

    # Mock generate method with proper LLMResponse
    async def mock_generate(
        prompt, system_prompt=None, temperature=None, max_tokens=None, **kwargs
    ):
        return LLMResponse(
            content="This is a mock response to: " + prompt[:50],
            model="mock-gpt-4",
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            finish_reason="stop",
            latency_ms=50.0,
        )

    # Mock generate_response for intent classification (returns JSON string)
    # This mock can be customized per test by setting mock.generate_response_data
    async def mock_generate_response(
        prompt, max_tokens=None, temperature=None, **kwargs
    ):
        """Return properly formatted JSON response for intent classification"""
        import json

        # Check if test has set custom response data
        if hasattr(mock, "generate_response_data"):
            response_data = mock.generate_response_data
        else:
            # Default response for quote requests
            response_data = {
                "intent": "quote_request",
                "confidence": 0.92,
                "urgency": "medium",
                "required_agents": ["sales", "pricing"],
                "reasoning": "Customer is requesting a price quote for paper products",
            }
        return json.dumps(response_data)

    mock.generate = mock_generate
    mock.generate_response = mock_generate_response
    mock.analyze_content.return_value = {
        "intent": "quote_request",
        "entities": {"product": "A4 paper", "quantity": "1000"},
        "sentiment": "neutral",
    }
    mock.analyze_intent = AsyncMock(
        return_value={
            "intent": "product_inquiry",
            "confidence": 0.95,
            "entities": {"product": "paper"},
        }
    )
    return mock


@pytest.fixture
def mock_redis():
    """Mock Redis client with comprehensive methods"""
    try:
        import fakeredis.aioredis

        # Use fakeredis for more realistic Redis behavior
        mock = fakeredis.aioredis.FakeRedis(decode_responses=True)
        return mock
    except ImportError:
        # Fallback to AsyncMock if fakeredis not available
        mock = AsyncMock()
        mock.get.return_value = None
        mock.set.return_value = True
        mock.setex.return_value = True
        mock.delete.return_value = True
        mock.exists.return_value = False
        mock.expire.return_value = True
        mock.ttl.return_value = -1
        mock.keys.return_value = []
        mock.ping.return_value = True
        return mock


@pytest.fixture
def mock_vector_store():
    """Mock Qdrant vector store with comprehensive methods"""
    from unittest.mock import MagicMock

    mock = AsyncMock()

    # Mock search with proper return structure
    mock.search.return_value = [
        {
            "content": "A4 paper specifications",
            "score": 0.95,
            "metadata": {"type": "product"},
        },
        {
            "content": "Pricing information",
            "score": 0.87,
            "metadata": {"type": "pricing"},
        },
    ]

    # Mock upsert for adding documents
    mock.upsert.return_value = {"status": "success"}

    # Mock delete
    mock.delete.return_value = {"status": "success"}

    # Mock collection operations
    mock.get_collection.return_value = {"name": "test_collection", "vectors_count": 100}
    mock.create_collection.return_value = {"status": "created"}

    return mock


@pytest.fixture
def agent_registry():
    """Mock agent registry with comprehensive agent mocks"""
    from src.core.schemas import Message

    # Create mock agents with proper response structure
    def create_mock_agent(role):
        agent = AsyncMock()
        agent.agent_id = f"{role.value}_agent_mock"
        agent.role = role

        async def mock_process(message, context=None):
            return Message(
                content=f"Mock response from {role.value} agent",
                message_type="agent_response",
                sender_role=role,
                metadata={"processed": True},
            )

        agent.process = mock_process
        agent.execute_task = AsyncMock(return_value={"status": "completed"})
        return agent

    registry = {
        AgentRole.SALES: create_mock_agent(AgentRole.SALES),
        AgentRole.INVENTORY: create_mock_agent(AgentRole.INVENTORY),
        AgentRole.PRICING: create_mock_agent(AgentRole.PRICING),
        AgentRole.ROUTING: create_mock_agent(AgentRole.ROUTING),
    }
    return registry


@pytest.fixture
def mock_openai_client():
    """Mock OpenAI client to prevent real API calls"""
    mock = AsyncMock()

    # Mock chat completions
    mock_completion = MagicMock()
    mock_completion.choices = [MagicMock(message=MagicMock(content="Mock AI response"))]
    mock_completion.usage = MagicMock(
        prompt_tokens=10, completion_tokens=20, total_tokens=30
    )
    mock_completion.model = "gpt-4"

    mock.chat.completions.create = AsyncMock(return_value=mock_completion)

    # Mock embeddings
    mock_embedding = MagicMock()
    mock_embedding.data = [
        MagicMock(embedding=[0.1] * 1536)
    ]  # Standard OpenAI embedding size
    mock.embeddings.create = AsyncMock(return_value=mock_embedding)

    return mock


@pytest.fixture
def mock_qdrant_client():
    """Mock Qdrant client for vector store operations"""
    from unittest.mock import MagicMock

    mock = AsyncMock()

    # Mock search results with proper structure
    class MockScoredPoint:
        def __init__(self, id, score, payload):
            self.id = id
            self.score = score
            self.payload = payload

    mock.search = AsyncMock(
        return_value=[
            MockScoredPoint(
                id="1", score=0.95, payload={"content": "Document 1", "metadata": {}}
            ),
            MockScoredPoint(
                id="2", score=0.87, payload={"content": "Document 2", "metadata": {}}
            ),
        ]
    )

    mock.upsert = AsyncMock(return_value={"status": "acknowledged"})
    mock.delete = AsyncMock(return_value={"status": "acknowledged"})
    mock.get_collection = AsyncMock(return_value={"status": "ok"})
    mock.create_collection = AsyncMock(return_value=True)

    return mock


@pytest.fixture
def mock_workflow_patterns():
    """Mock workflow pattern execution results"""
    from src.core.constants import TaskStatus
    from src.core.schemas import Task

    # Mock sequential pattern results
    sequential_results = {
        "tasks": [
            {
                "task_id": "task_1",
                "status": "completed",
                "result": {"data": "result_1"},
            },
            {
                "task_id": "task_2",
                "status": "completed",
                "result": {"data": "result_2"},
            },
            {
                "task_id": "task_3",
                "status": "completed",
                "result": {"data": "result_3"},
            },
        ],
        "status": "completed",
        "workflow_id": "wf_sequential",
    }

    # Mock parallel pattern results
    parallel_results = {
        "tasks": [
            {
                "task_id": "task_1",
                "status": "completed",
                "result": {"data": "result_1"},
            },
            {
                "task_id": "task_2",
                "status": "completed",
                "result": {"data": "result_2"},
            },
        ],
        "status": "completed",
        "workflow_id": "wf_parallel",
    }

    # Mock conditional pattern results
    conditional_results = {
        "tasks": [
            {
                "task_id": "task_1",
                "status": "completed",
                "result": {"data": "result_1"},
            },
        ],
        "status": "completed",
        "workflow_id": "wf_conditional",
        "branch_taken": "true_branch",
    }

    return {
        "sequential": sequential_results,
        "parallel": parallel_results,
        "conditional": conditional_results,
    }
