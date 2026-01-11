# tests/test_utils.py
"""Test utilities and helpers"""
import asyncio
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List

import pytest


class TestDataFactory:
    """Factory for creating test data"""

    @staticmethod
    def create_message(
        role: str = "user",
        content: str = "Test message",
        metadata: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """Create a test message"""
        return {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
        }

    @staticmethod
    def create_agent_state(
        agent_id: str = "test_agent_001", role: str = "sales", status: str = "idle"
    ) -> Dict[str, Any]:
        """Create a test agent state"""
        return {
            "agent_id": agent_id,
            "role": role,
            "status": status,
            "context": {},
            "last_activity": datetime.now().isoformat(),
            "conversation_history": [],
        }

    @staticmethod
    def create_workflow(
        name: str = "Test Workflow", tasks: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Create a test workflow"""
        if tasks is None:
            tasks = [
                {
                    "task_id": "task_001",
                    "description": "Test task 1",
                    "priority": 3,
                    "status": "pending",
                }
            ]

        return {
            "workflow_id": "test_wf_001",
            "name": name,
            "tasks": tasks,
            "status": "pending",
            "created_at": datetime.now().isoformat(),
        }


class AsyncTestHelpers:
    """Helpers for async testing"""

    @staticmethod
    async def timeout_after(seconds: float, coro):
        """Run coroutine with timeout"""
        try:
            return await asyncio.wait_for(coro, timeout=seconds)
        except asyncio.TimeoutError:
            pytest.fail(f"Test timed out after {seconds} seconds")

    @staticmethod
    async def run_with_retry(
        coro_func,
        max_retries: int = 3,
        delay: float = 0.1,
        exceptions: tuple = (Exception,),
    ):
        """Run coroutine with retry logic"""
        for attempt in range(max_retries):
            try:
                return await coro_func()
            except exceptions as e:
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(delay * (attempt + 1))

    @staticmethod
    def create_mock_agent_response(
        content: str = "Mock response", metadata: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Create a mock agent response"""
        return {
            "role": "agent",
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
        }


class AssertionHelpers:
    """Custom assertion helpers"""

    @staticmethod
    def assert_agent_response(response: Dict[str, Any], min_length: int = 1):
        """Assert that a response is a valid agent response"""
        assert response is not None
        assert "role" in response
        assert response["role"] in ["agent", "system", "user"]
        assert "content" in response
        assert len(response["content"]) >= min_length
        assert "timestamp" in response

    @staticmethod
    def assert_workflow_progress(workflow: Dict[str, Any], expected_status: str = None):
        """Assert workflow is making progress"""
        assert workflow is not None
        assert "workflow_id" in workflow
        assert "status" in workflow

        if expected_status:
            assert workflow["status"] == expected_status

        if workflow["status"] == "completed":
            assert "output_data" in workflow
            assert "completed_at" in workflow
        elif workflow["status"] == "in_progress":
            assert "current_step" in workflow

    @staticmethod
    def assert_state_consistency(
        state1: Dict[str, Any], state2: Dict[str, Any], ignore_fields: List[str] = None
    ):
        """Assert two states are consistent (ignoring certain fields)"""
        if ignore_fields is None:
            ignore_fields = ["last_activity", "timestamp"]

        for key in state1:
            if key not in ignore_fields and key in state2:
                assert state1[key] == state2[key], f"Mismatch in field: {key}"
