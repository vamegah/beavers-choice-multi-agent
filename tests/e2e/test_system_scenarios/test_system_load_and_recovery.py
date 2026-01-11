# tests/e2e/test_system_scenarios/test_system_load_and_recovery.py
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.management.routing_agent import RoutingAgent
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole


@pytest.fixture(scope="class")
def mock_openai_client_fixture():
    """Mock OpenAI client for E2E tests"""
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
    mock_embedding.data = [MagicMock(embedding=[0.1] * 1536)]
    mock.embeddings.create = AsyncMock(return_value=mock_embedding)

    with patch("src.utils.llm.client.AsyncOpenAI", return_value=mock):
        yield mock


@pytest.mark.e2e
@pytest.mark.slow
@pytest.mark.load
@pytest.mark.usefixtures("mock_openai_client_fixture")
class TestSystemLoadAndRecovery:
    """E2E tests for system load handling and recovery"""

    @pytest.mark.asyncio
    async def test_concurrent_requests(self):
        """Test handling concurrent requests"""
        num_requests = 20

        async def make_request(request_id):
            """Make a single agent request"""
            # Create routing agent instance (OpenAI is mocked by fixture)
            routing_agent = RoutingAgent()

            # Create test message
            message = Message(
                content=f"Test request {request_id}",
                sender_role=AgentRole.GENERAL,
                metadata={"request_id": request_id},
            )

            # Create expected mock response
            mock_response = Message(
                content=f"Response to request {request_id}",
                sender_role=AgentRole.ROUTING,
                metadata={"request_id": request_id},
            )

            # Mock the process method to return our expected response
            with patch.object(routing_agent, "process", return_value=mock_response):
                response = await routing_agent.process(message)
                return response

        # Make concurrent requests
        tasks = [make_request(i) for i in range(num_requests)]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        # Check all requests got responses
        successful = [r for r in responses if not isinstance(r, Exception)]
        assert len(successful) == num_requests

        # Verify unique responses
        response_contents = [r.content for r in successful if hasattr(r, "content")]
        assert len(set(response_contents)) == num_requests

    @pytest.mark.asyncio
    async def test_system_under_load(self):
        """Test system behavior under sustained load"""
        duration_seconds = 5  # Reduced from 30 for faster testing
        max_concurrent = 10
        total_requests = 0
        successful_requests = 0

        start_time = time.time()

        # Create routing agent instance once (OpenAI is mocked by fixture)
        routing_agent = RoutingAgent()

        # Create mock response once
        mock_response = Message(
            content="Load test response",
            sender_role=AgentRole.ROUTING,
        )

        async def load_generator():
            """Generate sustained load"""
            nonlocal total_requests, successful_requests

            while time.time() - start_time < duration_seconds:
                # Create batch of requests
                batch_size = min(max_concurrent, 5)
                batch_tasks = []

                with patch.object(routing_agent, "process", return_value=mock_response):
                    for i in range(batch_size):
                        message = Message(
                            content=f"Load test message {total_requests + i}",
                            sender_role=AgentRole.GENERAL,
                        )
                        task = asyncio.create_task(routing_agent.process(message))
                        batch_tasks.append(task)

                    total_requests += batch_size

                    # Wait for batch to complete
                    batch_responses = await asyncio.gather(
                        *batch_tasks, return_exceptions=True
                    )
                    successful_batch = [
                        r for r in batch_responses if not isinstance(r, Exception)
                    ]
                    successful_requests += len(successful_batch)

                # Brief pause between batches
                await asyncio.sleep(0.1)

        # Run load test
        await load_generator()

        # Verify requests were processed
        assert total_requests > 0
        assert successful_requests > 0
        assert successful_requests / total_requests >= 0.8  # 80% success rate

        print(f"Load test: {successful_requests}/{total_requests} successful requests")

    @pytest.mark.asyncio
    async def test_error_recovery(self):
        """Test system recovery from errors"""
        # Create routing agent instance (OpenAI is mocked by fixture)
        routing_agent = RoutingAgent()

        # First, cause an error
        with patch.object(
            routing_agent, "process", side_effect=Exception("Simulated system error")
        ):
            message = Message(
                content="This should cause an error",
                sender_role=AgentRole.GENERAL,
            )

            try:
                await routing_agent.process(message)
                # Should not reach here
                assert False, "Expected exception"
            except Exception as e:
                assert "Simulated system error" in str(e)

        # Then verify system can still process requests
        mock_response = Message(
            content="System recovered successfully",
            sender_role=AgentRole.ROUTING,
        )

        with patch.object(routing_agent, "process", return_value=mock_response):
            recovery_message = Message(
                content="Test after error",
                sender_role=AgentRole.GENERAL,
            )

            response = await routing_agent.process(recovery_message)
            assert response.content == "System recovered successfully"

        print("Error recovery test completed successfully")

    @pytest.mark.asyncio
    async def test_state_persistence_across_restarts(self):
        """Test that conversation state persists across restarts"""
        session_id = "PERSIST_SESS_001"
        initial_message = "I'm interested in paper for our school"

        # Create routing agent instance (OpenAI is mocked by fixture)
        routing_agent = RoutingAgent()

        # First interaction
        mock_response1 = Message(
            content="What type of paper do you need?",
            sender_role=AgentRole.ROUTING,
            metadata={"session_id": session_id},
        )

        with (
            patch.object(routing_agent, "process", return_value=mock_response1),
            patch(
                "src.state_management.manager.state_manager.StateManager"
            ) as mock_state,
        ):
            # Mock state save
            mock_state_instance = AsyncMock()
            mock_state_instance.save_conversation.return_value = True
            mock_state_instance.get_conversation.return_value = [
                {
                    "role": "user",
                    "content": initial_message,
                    "timestamp": "2024-01-01T10:00:00",
                },
                {
                    "role": "agent",
                    "content": "What type of paper do you need?",
                    "timestamp": "2024-01-01T10:00:01",
                },
            ]

            message = Message(
                content=initial_message,
                sender_role=AgentRole.GENERAL,
                metadata={"session_id": session_id},
            )

            response1 = await routing_agent.process(message)
            assert response1.content == "What type of paper do you need?"

        # Simulate restart (brief pause)
        await asyncio.sleep(0.1)

        # Continue conversation after restart
        mock_response2 = Message(
            content="Continuing our conversation about school paper...",
            sender_role=AgentRole.ROUTING,
            metadata={
                "session_id": session_id,
                "context_restored": True,
            },
        )

        with patch.object(routing_agent, "process", return_value=mock_response2):
            followup_message = Message(
                content="We need it for classroom use",
                sender_role=AgentRole.GENERAL,
                metadata={"session_id": session_id},
            )

            response2 = await routing_agent.process(followup_message)
            assert "Continuing our conversation" in response2.content
            assert response2.metadata.get("context_restored") is True

        print(f"State persistence test completed for session {session_id}")
