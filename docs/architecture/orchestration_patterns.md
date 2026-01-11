# Orchestration Patterns

## Overview

This document describes the orchestration patterns used in the Beaver's Choice Multi-Agent System to coordinate complex workflows involving multiple agents.

---

## Core Orchestration Concepts

- **Workflow Definition**: A workflow is a coordinated sequence of agent tasks designed to accomplish a specific business objective. Each workflow consists of:
    - **Tasks**: Individual units of work assigned to specific agents
    - **Dependencies**: Relationships between tasks (sequential, parallel, conditional)
    - **State**: Shared data accessible to all tasks in the workflow
    - **Error Handling**: Strategies for dealing with task failures

- **Orchestration Components**:
    - **Orchestrator**: Central coordinator managing workflow execution
    - **Workflow Registry**: Catalog of available workflow templates
    - **Task Dispatcher**: Assigns tasks to available agents
    - **State Manager**: Maintains workflow state across tasks
    - **Monitor**: Tracks workflow progress and health

---

## Pattern Categories

### 1. Sequential Patterns

Tasks execute one after another in a defined order.

#### Linear Sequential Pattern

```
Task A → Task B → Task C → Final Result
```

**Use Cases:**
- Quote generation (sales → inventory → pricing → logistics)
- Order processing (validation → payment → fulfillment → notification)
- Customer onboarding (registration → verification → welcome)

**Implementation:**
```python
class LinearSequentialPattern:
        async def execute(self, tasks: List[Task]) -> Dict:
                result = {}
                for task in tasks:
                        task_result = await self.execute_task(task, result)
                        result.update(task_result)
                        if task_result.get('status') == 'failed':
                                break
                return result
```

#### Conditional Sequential Pattern

```
                            ┌─ Condition True ─→ Task B1 ──┐
Task A ────→ Evaluate Condition              │
                            └─ Condition False ─→ Task B2 ─┘
```

**Use Cases:**
- Credit check (if credit score > 700 → approve, else → manual review)
- Inventory routing (if in stock → ship, else → backorder or alternative)
- Support escalation (if simple issue → resolve, else → escalate)

**Implementation:**
```python
class ConditionalSequentialPattern:
        async def execute(self, tasks: List[Task], context: Dict) -> Dict:
                result = {}
                for task in tasks:
                        if task.condition:
                                if not await self.evaluate_condition(task.condition, context):
                                        continue  # Skip this task
                        task_result = await self.execute_task(task, result)
                        result.update(task_result)
                return result
```

---

### 2. Parallel Patterns

Multiple tasks execute simultaneously.

#### Fan-out/Fan-in Pattern

```
                 ┌─ Task B1 ─┐
Task A ──├─ Task B2 ─┼─→ Aggregate ─→ Task C
                 └─ Task B3 ─┘
```

**Use Cases:**
- Market research (parallel queries to multiple data sources)
- Product comparison (simultaneous checks of inventory, pricing, reviews)
- Customer verification (parallel checks: credit, identity, history)

**Implementation:**
```python
class FanOutFanInPattern:
        async def execute(self, tasks: List[Task]) -> Dict:
                # Fan-out: Execute all tasks in parallel
                task_futures = [self.execute_task(task) for task in tasks]
                results = await asyncio.gather(*task_futures, return_exceptions=True)
                
                # Fan-in: Aggregate results
                aggregated = self.aggregate_results(results)
                return aggregated
```

#### Map-Reduce Pattern

```
Input Data ─→ Split ─→ Map (Parallel Tasks) ─→ Reduce ─→ Output
```

**Use Cases:**
- Sales data analysis (map: analyze regions, reduce: national summary)
- Document processing (map: process pages, reduce: combine into report)
- Customer segmentation (map: analyze behaviors, reduce: create segments)

**Implementation:**
```python
class MapReducePattern:
        async def execute(self, data: List, map_task: Task, reduce_task: Task) -> Dict:
                # Map phase
                map_futures = [self.execute_task(map_task, chunk) for chunk in data]
                mapped_results = await asyncio.gather(*map_futures)
                
                # Reduce phase
                reduced = await self.execute_task(reduce_task, mapped_results)
                return reduced
```

---

### 3. Conditional Patterns

Workflow paths determined by conditions or events.

#### Branching Pattern

```
                                        ┌─ Condition 1 ─→ Path A ──┐
Start ─→ Decision ──├─ Condition 2 ─→ Path B ──┼─→ Merge
                                        └─ Condition 3 ─→ Path C ──┘
```

**Use Cases:**
- Order routing (based on customer type, order size, location)
- Support triage (based on issue type, urgency, customer tier)
- Pricing calculation (based on volume, customer history, promotions)

**Implementation:**
```python
class BranchingPattern:
        async def execute(self, decision_task: Task, branches: Dict[str, List[Task]]) -> Dict:
                # Evaluate decision
                decision = await self.execute_task(decision_task)
                branch_key = decision.get('selected_branch')
                
                if branch_key not in branches:
                        return {'error': f'Invalid branch: {branch_key}'}
                
                # Execute selected branch
                branch_tasks = branches[branch_key]
                return await self.execute_sequential(branch_tasks)
```

#### Event-Driven Pattern

```
                 ┌─ Event A ─→ Handler A ─┐
Monitor ─├─ Event B ─→ Handler B ─┼─→ Respond
                 └─ Event C ─→ Handler C ─┘
```

**Use Cases:**
- Inventory alerts (low stock → reorder, out of stock → notify sales)
- Customer behavior (abandoned cart → reminder, repeat purchase → thank you)
- System monitoring (high load → scale up, error spike → alert)

**Implementation:**
```python
class EventDrivenPattern:
        def __init__(self):
                self.event_handlers = {}
                
        async def monitor(self):
                while True:
                        event = await self.detect_event()
                        if event.type in self.event_handlers:
                                handler = self.event_handlers[event.type]
                                asyncio.create_task(handler(event))
```

---

### 4. Stateful Patterns

Workflows that maintain and share state across tasks.

#### Saga Pattern

```
Task 1 → Task 2 → Task 3 → ... → Task N
     ↓        ↓        ↓              ↓
Compensate ←──────────────┘ (if any fails)
```

**Use Cases:**
- Order processing with rollback (if payment fails, cancel reservation)
- Multi-step registrations (if any step fails, rollback previous steps)
- Resource allocation (if final allocation fails, release reserved resources)

**Implementation:**
```python
class SagaPattern:
        async def execute(self, tasks: List[Task]) -> Dict:
                completed = []
                try:
                        for task in tasks:
                                result = await self.execute_task(task)
                                completed.append((task, result))
                        return {'status': 'completed', 'results': completed}
                except Exception as e:
                        # Compensate in reverse order
                        for task, _ in reversed(completed):
                                await self.execute_compensation(task)
                        return {'status': 'failed', 'error': str(e)}
```

#### State Machine Pattern

```
                 ┌───────────────┐
                 │               │
Start ─→ │ State 1       │ ─→ Event 1 ─→ │ State 2 │
                 │               │ ←─ Event 2 ──┘
                 └───────────────┘
```

**Use Cases:**
- Order lifecycle (pending → processing → shipped → delivered)
- Customer support ticket (open → assigned → in progress → resolved)
- Quote workflow (draft → sent → negotiated → accepted/rejected)

**Implementation:**
```python
class StateMachinePattern:
        def __init__(self, states: Dict, transitions: Dict):
                self.current_state = 'start'
                self.states = states
                self.transitions = transitions
        
        async def process_event(self, event: str, data: Dict) -> Dict:
                transition = self.transitions.get((self.current_state, event))
                if not transition:
                        return {'error': f'Invalid transition from {self.current_state} on {event}'}
                
                # Execute state action
                action = self.states[self.current_state].get('exit_action')
                if action:
                        await self.execute_action(action, data)
                
                # Transition to new state
                self.current_state = transition['next_state']
                
                # Execute entry action
                action = self.states[self.current_state].get('entry_action')
                if action:
                        await self.execute_action(action, data)
                
                return {'new_state': self.current_state, 'data': data}
```

---

### 5. Composite Patterns

Combinations of basic patterns for complex scenarios.

#### Pipeline Pattern

```
Input → Stage 1 → Stage 2 → ... → Stage N → Output
     ↓        ↓        ↓              ↓        ↓
Transform Filter   Enrich         Validate Format
```

**Use Cases:**
- Data processing pipelines
- Document generation workflows
- Report compilation processes

**Implementation:**
```python
class PipelinePattern:
        async def execute(self, stages: List[Stage], input_data: Any) -> Any:
                data = input_data
                for stage in stages:
                        data = await stage.process(data)
                        if data is None:  # Stage can filter out data
                                return None
                return data
```

#### Choreography Pattern

```
Agent A → Event → Agent B → Event → Agent C
     ↓                              ↑
     └────────── Event ─────────────┘
```

**Use Cases:**
- Decentralized workflows where agents coordinate directly
- Event-driven microservices architectures
- Real-time collaboration systems

**Implementation:**
```python
class ChoreographyPattern:
        def __init__(self):
                self.event_bus = EventBus()
        
        async def coordinate(self, agents: List[Agent], initial_event: Event):
                # Agents subscribe to events they care about
                for agent in agents:
                        self.event_bus.subscribe(agent)
                
                # Start the choreography
                await self.event_bus.publish(initial_event)
```

---

## Pattern Selection Guide

### Decision Matrix

| Complexity Level | Pattern Type           | When to Use                                      |
|------------------|-----------------------|--------------------------------------------------|
| Simple           | Linear Sequential     | Straightforward, step-by-step processes with no conditions |
| Moderate         | Conditional Sequential<br>Branching<br>Parallel | Processes with decision points<br>Multiple possible paths<br>Independent tasks that can run simultaneously |
| Complex          | Saga<br>State Machine<br>Fan-out/Fan-in | Transactions requiring rollback<br>Complex state transitions<br>Aggregating multiple sources |
| Advanced         | Choreography<br>Composite Patterns<br>Event-Driven | Decentralized coordination<br>Combining multiple patterns<br>Reactive, event-based systems |

### Selection Criteria

- **Task Dependencies**: Sequential vs Parallel
- **Error Handling Requirements**: Compensation vs Retry
- **State Management**: Shared state vs Independent
- **Scalability Needs**: Parallel execution capabilities
- **Complexity**: Number of decision points and branches
- **Monitoring Requirements**: Visibility into workflow progress

---

## Implementation Examples

### Example 1: Quote Generation Workflow

**Pattern:** Linear Sequential + Conditional + Parallel

1. Customer Inquiry → Sales Agent
2. If large order → Credit Check (Parallel)
     - Credit Agent: Check credit score
     - Customer Agent: Verify history
3. Inventory Check → Inventory Agent
4. Pricing Calculation → Pricing Agent
5. Delivery Options → Logistics Agent
6. If international → Compliance Check → Compliance Agent
7. Generate Quote → Sales Agent

**Implementation:**
```python
class QuoteGenerationWorkflow:
        async def execute(self, inquiry: Dict) -> Dict:
                workflow = LinearSequentialPattern()
                
                tasks = [
                        Task(agent='sales', action='process_inquiry'),
                        Task(agent='sales', action='check_order_size', 
                                 condition=lambda ctx: ctx.get('quantity', 0) > 1000),
                        ParallelTask([
                                Task(agent='credit', action='check_score'),
                                Task(agent='customer', action='verify_history')
                        ], condition=lambda ctx: ctx.get('needs_credit_check', False)),
                        Task(agent='inventory', action='check_stock'),
                        Task(agent='pricing', action='calculate_price'),
                        Task(agent='logistics', action='get_delivery_options'),
                        Task(agent='compliance', action='check_export',
                                 condition=lambda ctx: ctx.get('international', False)),
                        Task(agent='sales', action='generate_quote')
                ]
                
                return await workflow.execute(tasks, inquiry)
```

---

### Example 2: Order Fulfillment Saga

**Pattern:** Saga Pattern with Compensation

1. Reserve Inventory → Inventory Agent
2. Process Payment → Billing Agent
3. If payment fails → Release Inventory (Compensation)
4. Generate Shipping Label → Logistics Agent
5. Update Order Status → Sales Agent
6. Send Notification → Notification Agent

**Implementation:**
```python
class OrderFulfillmentSaga:
        async def execute(self, order: Dict) -> Dict:
                saga = SagaPattern()
                
                tasks = [
                        Task(agent='inventory', action='reserve',
                                 compensation='release'),
                        Task(agent='billing', action='process_payment',
                                 compensation='refund'),
                        Task(agent='logistics', action='create_label'),
                        Task(agent='sales', action='update_status'),
                        Task(agent='notification', action='send_confirmation')
                ]
                
                return await saga.execute(tasks, order)
```

---

### Example 3: Customer Support State Machine

**Pattern:** State Machine Pattern

**States:**
- New: Ticket created
- Assigned: Agent assigned
- In Progress: Being worked on
- Waiting: Awaiting customer response
- Resolved: Issue fixed
- Closed: Ticket closed

**Transitions:**
- New → assign → Assigned
- Assigned → start → In Progress
- In Progress → request_info → Waiting
- Waiting → receive_info → In Progress
- In Progress → resolve → Resolved
- Resolved → close → Closed

**Implementation:**
```python
class SupportTicketStateMachine:
        def __init__(self):
                self.states = {
                        'new': {'entry_action': 'notify_team'},
                        'assigned': {'entry_action': 'notify_agent'},
                        'in_progress': {},
                        'waiting': {'entry_action': 'notify_customer'},
                        'resolved': {'entry_action': 'request_feedback'},
                        'closed': {'entry_action': 'archive_ticket'}
                }
                
                self.transitions = {
                        ('new', 'assign'): {'next_state': 'assigned'},
                        ('assigned', 'start'): {'next_state': 'in_progress'},
                        ('in_progress', 'request_info'): {'next_state': 'waiting'},
                        ('waiting', 'receive_info'): {'next_state': 'in_progress'},
                        ('in_progress', 'resolve'): {'next_state': 'resolved'},
                        ('resolved', 'close'): {'next_state': 'closed'}
                }
                
                self.state_machine = StateMachinePattern(self.states, self.transitions)
```

---

## Error Handling Strategies

### Retry Strategy

```python
class RetryStrategy:
        def __init__(self, max_retries=3, backoff_factor=2):
                self.max_retries = max_retries
                self.backoff_factor = backoff_factor
        
        async def execute_with_retry(self, task: Task, context: Dict) -> Dict:
                for attempt in range(self.max_retries):
                        try:
                                return await self.execute_task(task, context)
                        except Exception as e:
                                if attempt == self.max_retries - 1:
                                        raise
                                await asyncio.sleep(self.backoff_factor ** attempt)
```

### Circuit Breaker Strategy

```python
class CircuitBreaker:
        def __init__(self, failure_threshold=5, recovery_timeout=60):
                self.failure_count = 0
                self.failure_threshold = failure_threshold
                self.recovery_timeout = recovery_timeout
                self.state = 'closed'  # closed, open, half-open
        
        async def execute(self, task: Task, context: Dict) -> Dict:
                if self.state == 'open':
                        if time.time() - self.last_failure > self.recovery_timeout:
                                self.state = 'half-open'
                        else:
                                raise CircuitBreakerOpenError()
                
                try:
                        result = await self.execute_task(task, context)
                        if self.state == 'half-open':
                                self.state = 'closed'
                                self.failure_count = 0
                        return result
                except Exception as e:
                        self.failure_count += 1
                        if self.failure_count >= self.failure_threshold:
                                self.state = 'open'
                                self.last_failure = time.time()
                        raise
```

---

## Monitoring and Observability

### Workflow Metrics

```python
class WorkflowMetrics:
        def __init__(self):
                self.metrics = {
                        'workflow_start_time': None,
                        'task_durations': {},
                        'error_count': 0,
                        'retry_count': 0
                }
        
        def record_task_start(self, task_id: str):
                self.metrics['task_durations'][task_id] = {
                        'start': time.time(),
                        'end': None,
                        'duration': None
                }
        
        def record_task_end(self, task_id: str, success: bool):
                if task_id in self.metrics['task_durations']:
                        self.metrics['task_durations'][task_id]['end'] = time.time()
                        duration = self.metrics['task_durations'][task_id]['end'] - \
                                            self.metrics['task_durations'][task_id]['start']
                        self.metrics['task_durations'][task_id]['duration'] = duration
                
                if not success:
                        self.metrics['error_count'] += 1
```

---

## Best Practices

1. **Pattern Selection**
     - Start simple and add complexity only when needed
     - Choose patterns based on business requirements, not technical preferences
     - Consider maintenance overhead of complex patterns

2. **Error Handling**
     - Always implement comprehensive error handling
     - Use appropriate retry strategies for transient failures
     - Implement compensation for critical operations
     - Log all errors with sufficient context

3. **State Management**
     - Keep workflow state minimal and focused
     - Use immutable state where possible
     - Implement state versioning for conflict resolution
     - Regularly purge completed workflow states

4. **Monitoring**
     - Instrument all workflow steps
     - Track key metrics: duration, success rate, error types
     - Set up alerts for abnormal patterns
     - Maintain audit trails for compliance

5. **Testing**
     - Test each pattern in isolation
     - Test error scenarios thoroughly
     - Use simulation for complex workflows
     - Implement chaos testing for resilience

---

## Conclusion

Orchestration patterns are fundamental to building robust multi-agent systems. By selecting appropriate patterns and combining them effectively, the Beaver's Choice system can handle complex business workflows while maintaining reliability, scalability, and maintainability.

Each pattern has its strengths and trade-offs. The key to successful orchestration is understanding these trade-offs and applying patterns judiciously based on specific business requirements.

