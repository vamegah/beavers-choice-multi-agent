# Beaver's Choice Paper Company Multi-Agent System

> **📋 See [CODE_REVIEW_SUMMARY.md](../CODE_REVIEW_SUMMARY.md) for comprehensive code review findings and resolved issues**

## Architecture Overview

This is an **enterprise multi-agent system** for automating sales, support, and operations. The system coordinates 15+ specialized AI agents through intelligent routing, orchestration, and shared state management.

### Core Layers (see [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md))
- **Agent Layer**: Specialized agents inherit from `BaseAgent` ([src/agents/base/base_agent.py](../src/agents/base/base_agent.py))
  - Management agents: `RoutingAgent`, `OrchestrationAgent`, `SupervisorAgent`
  - Domain agents: `SalesAgent`, `CustomerSupportAgent`, `InventoryAgent`, `PricingAgent`, etc.
  - RAG agents: `ProductKnowledgeAgent`, `PolicyAgent`, `MarketResearchAgent`, `SynthesisAgent`
- **Orchestration Layer**: Workflow patterns in [docs/architecture/orchestration_patterns.md](../docs/architecture/orchestration_patterns.md)
  - Sequential (linear, conditional)
  - Parallel (fan-out/fan-in, map-reduce)
  - Hybrid (complex multi-step workflows)
- **Routing Layer**: Content-based routing with intent classification ([docs/architecture/routing_strategy.md](../docs/architecture/routing_strategy.md))
- **State Management**: Redis-backed distributed state with session persistence ([docs/architecture/state_management.md](../docs/architecture/state_management.md))
- **RAG Layer**: Multi-agent knowledge retrieval with vector embeddings (Qdrant)

## Agent Development Patterns

### Creating New Agents
All agents **must** inherit from `BaseAgent` or `SpecializedAgent` and implement:
```python
async def process(self, message: Message, context: Dict[str, Any]) -> Message:
    # Agent logic here
    pass
```

### Agent Registration
Agents register with `agent_registry` ([src/config/agent_registry.py](../src/config/agent_registry.py)) using:
- `agent_id`: Unique identifier
- `capabilities`: List from `AgentCapability` enum (e.g., `PRODUCT_RECOMMENDATION`, `PRICING_QUOTE`)
- `priority`: Integer for routing precedence (management agents = 10)

### State Management Pattern
Agents access distributed state via `StateStore`:
```python
from src.state_management.store.state_store import StateStore

state_store = StateStore()
await state_store.set(key, value, ttl=3600)  # 1 hour TTL
value = await state_store.get(key)
```

**Critical**: Always use `conversation_id` or `session_id` as state key prefixes to avoid collisions.

## Development Workflows

### Running Locally
```bash
# Docker (recommended)
make dev  # Starts services: app, postgres, redis, qdrant

# Or native Python
python -m src.main  # Requires services running separately
```

### Running Tests
```bash
make test  # Runs pytest in Docker with coverage report
# Or: pytest tests/ -v --cov=src
```

### Database Migrations
```bash
make migrate  # Runs alembic upgrade head
# Manual: python -m alembic upgrade head
```

### Seeding Dev Data
```bash
make seed  # Loads test customers, products, and knowledge base
```

## Project Conventions

### Import Structure
Absolute imports from `src.*` packages:
```python
from src.config.settings import settings
from src.core.schemas import Message, Task, AgentState
from src.database.core.database import DatabaseManager
from src.state_management.store.state_store import StateStore
```

### Logging Pattern
Use structured logging with `get_logger`:
```python
from src.config.logging import get_logger

logger = get_logger(__name__)
logger.info("Processing request", customer_id=123, intent="sales")
```

### Error Handling
Use domain-specific exceptions from [src/core/exceptions.py](../src/core/exceptions.py):
- `AgentError` - Agent execution failures
- `OrchestrationError` - Workflow coordination issues
- `RoutingError` - Request routing failures
- `StateError` - State management problems
- `RAGError` - Knowledge retrieval errors

### Agent Task Execution
Use `execute_task()` for timeout/retry handling:
```python
task = Task(task_id="t1", agent_id=self.agent_id, ...)
result = await self.execute_task(task)  # Built-in timeout and metrics
```

## Key Integration Points

### External Dependencies
- **OpenAI/Claude**: LLM reasoning via `src.utils.llm.client`
- **Qdrant**: Vector embeddings at `data/embeddings/` (products, customers, documents)
- **Redis**: State store + caching (keys expire after 1 hour default)
- **PostgreSQL**: Persistent data (customers, orders, products, conversations)

### API Endpoints (see [docs/API.md](../docs/API.md))
- `/api/v1/agents` - Agent management
- `/api/v1/sales` - Sales workflows (quotes, orders)
- `/api/v1/support` - Customer support
- `/api/v1/chat` - Interactive agent conversations
- WebSocket at `/ws` for real-time agent communication

### Cross-Component Communication
Agents communicate via:
1. **Direct invocation**: `await other_agent.process(message, context)`
2. **Orchestration**: Submit tasks to `Orchestrator` for complex workflows
3. **Routing**: Send to `RoutingAgent` for intent-based distribution

## Testing Patterns

### Fixtures ([tests/conftest.py](../tests/conftest.py))
Use provided fixtures:
- `settings` - Test configuration
- `sample_message` - Mock message with metadata
- Mock agents with `AsyncMock` for agent dependencies

### Test Organization
- `tests/unit/` - Individual agent/component tests
- `tests/integration/` - Multi-agent workflow tests
- `tests/e2e/` - Full system simulation

## Common Workflows

### Sales Pipeline ([docs/workflows/sales_pipeline.md](../docs/workflows/sales_pipeline.md))
1. Lead qualification
2. Needs analysis (Sales + ProductKnowledge agents)
3. Quote generation (Pricing + Inventory agents)
4. Negotiation (if needed)
5. Order fulfillment (Fulfillment + Logistics agents)

### Customer Support ([docs/workflows/customer_support_flow.md](../docs/workflows/customer_support_flow.md))
1. Issue classification
2. RAG knowledge retrieval (Policy + Product agents)
3. Resolution or escalation
4. Follow-up and satisfaction tracking

## Critical Files
- [src/main.py](../src/main.py) - System initialization and startup
- [src/config/agent_registry.py](../src/config/agent_registry.py) - Agent registration and discovery
- [src/agents/base/base_agent.py](../src/agents/base/base_agent.py) - Agent base class contract
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) - System design decisions and rationale

## Common Pitfalls
- **Don't** create agents without registering in `agent_registry`
- **Don't** bypass `StateStore` for shared state (no in-memory globals)
- **Don't** hardcode timeouts - use `settings.AGENT_TIMEOUT`
- **Don't** use `conversation_history` in `AgentState` initialization (not in schema)
- **Don't** reference `task.task_id` without checking - use `task.id` or ensure `task_id` property exists
- **Do** use `async/await` consistently (entire codebase is async)
- **Do** add capabilities to `AgentCapability` enum when creating specialized agents
- **Do** update [docs/architecture/agent_roles.md](../docs/architecture/agent_roles.md) when adding new agent types
- **Do** import `AgentRole` from `src.utils.llm.prompt_templates` (not from schemas)
- **Do** import `AgentStatus` from `src.core.constants` (not define locally)
- **Do** use `AgentTimeoutError` not generic `TimeoutError` for agent timeouts

## Code Review Fixes Applied
Recent fixes ensure proper imports and attribute resolution:
- ✅ Added `LockAcquisitionError` to `src/core/exceptions.py`
- ✅ Fixed `AgentState` initialization (removed `conversation_history`)
- ✅ Added `task_id` property to `Task` schema for backward compatibility
- ✅ Fixed `AgentStatus` duplication (use from constants)
- ✅ Fixed `AgentRole` imports (from prompt_templates, not schemas)
- ✅ Added `OrchestrationError` to core exceptions
- ✅ Unified exception handling across agent and orchestration layers
