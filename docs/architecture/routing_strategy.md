## Routing Strategy

### Overview

This document details the routing strategy for the Beaver's Choice Multi-Agent System, focusing on intelligent request distribution, load balancing, and agent selection mechanisms.

---

### Routing Architecture

#### Core Components

```
┌─────────────────────────────────────────────┐
│              Routing Layer                  │
├─────────────────────────────────────────────┤
│  • Router Agent                            │
│  • Intent Classifier                       │
│  • Priority Analyzer                       │
│  • Load Balancer                           │
│  • Agent Registry                          │
│  • Fallback Handler                        │
└─────────────────────────────────────────────┘
```

#### Routing Flow

```
Incoming Request
    ↓
   Authentication
    ↓
   Request Analysis
    ↓
   Intent Classification
    ↓
   Priority Assessment
    ↓
   Agent Selection
    ↓
   Load Balancing
    ↓
   Request Forwarding
    ↓
   Response Routing
```

---

### Routing Strategies

#### 1. Content-Based Routing

Route requests based on the content and intent of the message.

**Intent Classification Example:**

```python
class IntentClassifier:
    def classify(self, text: str) -> Dict:
    """
    Classify request intent into categories:
    - sales: Product inquiries, quotes, orders
    - support: Issues, complaints, returns
    - information: Product specs, pricing, availability
    - account: Billing, account changes
    - emergency: Urgent issues requiring immediate attention
    """
    intents = {
        'sales': ['buy', 'purchase', 'quote', 'order', 'price'],
        'support': ['help', 'issue', 'problem', 'broken', 'return'],
        'information': ['what is', 'how to', 'specification', 'details'],
        'account': ['billing', 'invoice', 'payment', 'account'],
        'emergency': ['urgent', 'critical', 'immediate', 'emergency']
    }
    text_lower = text.lower()
    detected_intents = []
    for intent, keywords in intents.items():
        if any(keyword in text_lower for keyword in keywords):
        detected_intents.append(intent)
    return {
        'primary_intent': detected_intents[0] if detected_intents else 'general',
        'secondary_intents': detected_intents[1:] if len(detected_intents) > 1 else [],
        'confidence': self.calculate_confidence(text, detected_intents)
    }
```

**Content Analysis Example:**

```python
class ContentAnalyzer:
    def analyze(self, text: str) -> Dict:
    analysis = {
        'complexity': self.assess_complexity(text),
        'sentiment': self.analyze_sentiment(text),
        'urgency': self.detect_urgency(text),
        'topic': self.extract_topic(text),
        'entities': self.extract_entities(text)
    }
    # Complexity assessment
    if len(text.split()) > 50:
        analysis['complexity'] = 'high'
    elif len(text.split()) > 20:
        analysis['complexity'] = 'medium'
    else:
        analysis['complexity'] = 'low'
    # Urgency detection
    urgency_keywords = ['urgent', 'asap', 'immediate', 'critical', 'emergency']
    if any(keyword in text.lower() for keyword in urgency_keywords):
        analysis['urgency'] = 'high'
    elif 'today' in text.lower() or 'soon' in text.lower():
        analysis['urgency'] = 'medium'
    else:
        analysis['urgency'] = 'low'
    return analysis
```

---

#### 2. Priority-Based Routing

Route requests based on urgency and business importance.

**Priority Levels Example:**

```python
class PriorityLevels:
    URGENT = {
    'level': 1,
    'description': 'Critical issues requiring immediate attention',
    'sla': '5 minutes',
    'examples': ['System down', 'Security breach', 'Emergency order']
    }
    HIGH = {
    'level': 2,
    'description': 'Important issues affecting business operations',
    'sla': '30 minutes',
    'examples': ['Large order issues', 'Key customer complaints', 'Payment failures']
    }
    MEDIUM = {
    'level': 3,
    'description': 'Standard business requests',
    'sla': '2 hours',
    'examples': ['Quote requests', 'Product inquiries', 'Standard support']
    }
    LOW = {
    'level': 4,
    'description': 'Non-critical requests',
    'sla': '24 hours',
    'examples': ['General information', 'Feedback', 'Non-urgent questions']
    }
```

**Priority Assignment Example:**

```python
class PriorityAssigner:
    def assign_priority(self, request: Dict) -> str:
    factors = {
        'customer_tier': self.get_customer_tier(request.get('customer_id')),
        'order_value': request.get('order_value', 0),
        'urgency_keywords': self.has_urgency_keywords(request.get('text', '')),
        'historical_importance': self.check_historical_importance(request)
    }
    score = 0
    if factors['customer_tier'] == 'platinum':
        score += 3
    elif factors['customer_tier'] == 'gold':
        score += 2
    elif factors['customer_tier'] == 'silver':
        score += 1
    if factors['order_value'] > 10000:
        score += 3
    elif factors['order_value'] > 5000:
        score += 2
    elif factors['order_value'] > 1000:
        score += 1
    if factors['urgency_keywords']:
        score += 2
    if score >= 5:
        return 'URGENT'
    elif score >= 3:
        return 'HIGH'
    elif score >= 1:
        return 'MEDIUM'
    else:
        return 'LOW'
```

---

#### 3. Load-Based Routing

Distribute requests based on agent availability and load.

**Load Balancing Algorithms Example:**

```python
class LoadBalancer:
    def __init__(self):
    self.agent_metrics = {}  # agent_id -> metrics
    def round_robin(self, agents: List[str]) -> str:
    if not hasattr(self, '_rr_index'):
        self._rr_index = 0
    agent = agents[self._rr_index % len(agents)]
    self._rr_index += 1
    return agent
    def least_connections(self, agents: List[str]) -> str:
    agent_loads = [(agent, self.agent_metrics.get(agent, {}).get('active_connections', 0))
              for agent in agents]
    return min(agent_loads, key=lambda x: x[1])[0]
    def weighted_distribution(self, agents: List[Dict]) -> str:
    total_weight = sum(agent['weight'] for agent in agents)
    selection_point = random.uniform(0, total_weight)
    current = 0
    for agent in agents:
        current += agent['weight']
        if current >= selection_point:
        return agent['id']
    return agents[0]['id']
    def adaptive_load_balancing(self, agents: List[str], request_complexity: str) -> str:
    suitable_agents = self.filter_by_capability(agents, request_complexity)
    if not suitable_agents:
        suitable_agents = agents
    scored_agents = []
    for agent in suitable_agents:
        score = self.calculate_agent_score(agent, request_complexity)
        scored_agents.append((agent, score))
    return max(scored_agents, key=lambda x: x[1])[0]
```

---

#### 4. Context-Aware Routing

Consider historical context and customer profile.

**Context Management Example:**

```python
class ContextAwareRouter:
    def __init__(self):
    self.context_store = {}  # session_id -> context
    def route_with_context(self, request: Dict) -> str:
    session_id = request.get('session_id')
    context = self.get_context(session_id)
    if context and context.get('current_agent'):
        current_agent = context['current_agent']
        if self.is_agent_available(current_agent) and \
           self.is_agent_suitable(current_agent, request):
        return current_agent
    return self.route_without_context(request)
    def update_context(self, session_id: str, agent_id: str, request: Dict):
    if session_id not in self.context_store:
        self.context_store[session_id] = {}
    context = self.context_store[session_id]
    context['current_agent'] = agent_id
    context['last_interaction'] = datetime.now().isoformat()
    context['request_history'] = context.get('request_history', [])
    context['request_history'].append({
        'timestamp': datetime.now().isoformat(),
        'type': request.get('type'),
        'agent': agent_id
    })
    if len(context['request_history']) > 10:
        context['request_history'] = context['request_history'][-10:]
```

---

### Agent Selection Algorithms

#### 1. Capability Matching

```python
class CapabilityMatcher:
    def __init__(self):
    self.agent_capabilities = self.load_agent_capabilities()
    def find_suitable_agents(self, request: Dict) -> List[str]:
    required_capabilities = self.extract_required_capabilities(request)
    suitable_agents = []
    for agent_id, capabilities in self.agent_capabilities.items():
        if self.has_all_capabilities(capabilities, required_capabilities):
        suitable_agents.append(agent_id)
    return suitable_agents
    def extract_required_capabilities(self, request: Dict) -> Set[str]:
    intent = request.get('intent', 'general')
    capability_map = {
        'sales': ['product_knowledge', 'quote_generation', 'order_processing'],
        'support': ['issue_resolution', 'customer_service', 'escalation_handling'],
        'technical': ['technical_knowledge', 'troubleshooting', 'specifications'],
        'billing': ['invoice_management', 'payment_processing', 'account_management']
    }
    return set(capability_map.get(intent, []))
```

#### 2. Performance-Based Selection

```python
class PerformanceBasedSelector:
    def __init__(self):
    self.performance_metrics = self.load_performance_metrics()
    def select_best_agent(self, agents: List[str], request_type: str) -> str:
    scored_agents = []
    for agent in agents:
        score = self.calculate_performance_score(agent, request_type)
        scored_agents.append((agent, score))
    scored_agents.sort(key=lambda x: x[1], reverse=True)
    return scored_agents[0][0] if scored_agents else None
```

#### 3. Cost-Based Selection

```python
class CostBasedSelector:
    def __init__(self):
    self.agent_costs = {
        'gpt4_agent': 0.03,
        'gpt3_agent': 0.0015,
        'claude_agent': 0.02,
        'rule_based_agent': 0.0001,
        'human_agent': 0.50
    }
    def select_cost_effective_agent(self, agents: List[str], request_complexity: str) -> str:
    agent_scores = []
    for agent in agents:
        capability_score = self.get_capability_score(agent, request_complexity)
        cost = self.agent_costs.get(agent, 1.0)
        score = capability_score / (cost + 0.001)
        agent_scores.append((agent, score))
    return max(agent_scores, key=lambda x: x[1])[0]
```

---

### Routing Decision Engine

#### Decision Matrix

```python
class RoutingDecisionEngine:
    def __init__(self):
    self.strategies = {
        'content_based': ContentBasedRouter(),
        'priority_based': PriorityBasedRouter(),
        'load_based': LoadBalancer(),
        'context_aware': ContextAwareRouter(),
        'performance_based': PerformanceBasedSelector(),
        'cost_based': CostBasedSelector()
    }
    async def route_request(self, request: Dict) -> Dict:
    routing_decision = {
        'request_id': request.get('request_id'),
        'timestamp': datetime.now().isoformat(),
        'steps': []
    }
    analysis = await self.analyze_request(request)
    routing_decision['analysis'] = analysis
    routing_decision['steps'].append('request_analysis')
    strategy = self.select_primary_strategy(analysis)
    routing_decision['primary_strategy'] = strategy
    routing_decision['steps'].append(f'select_strategy_{strategy}')
    candidates = await self.get_candidate_agents(analysis)
    routing_decision['candidate_agents'] = candidates
    routing_decision['steps'].append('get_candidates')
    if not candidates:
        routing_decision['error'] = 'No suitable agents available'
        return routing_decision
    filtered_candidates = candidates
    for secondary_strategy in self.select_secondary_strategies(analysis):
        filtered_candidates = await self.apply_strategy(
        secondary_strategy, filtered_candidates, analysis)
        if not filtered_candidates:
        filtered_candidates = candidates
        break
    selected_agent = await self.make_final_selection(filtered_candidates, analysis)
    routing_decision['selected_agent'] = selected_agent
    routing_decision['steps'].append('final_selection')
    if not await self.validate_selection(selected_agent, analysis):
        routing_decision['warning'] = 'Selection validation failed'
        selected_agent = await self.apply_fallback_strategy(candidates, analysis)
        routing_decision['selected_agent'] = selected_agent
        routing_decision['steps'].append('fallback_selection')
    return routing_decision
    def select_primary_strategy(self, analysis: Dict) -> str:
    if analysis.get('urgency') == 'high':
        return 'priority_based'
    elif analysis.get('complexity') == 'high':
        return 'performance_based'
    elif analysis.get('intent') in ['sales', 'support']:
        return 'content_based'
    else:
        return 'load_based'
```

---

### Fallback Strategies

#### 1. Cascading Fallback

```python
class CascadingFallback:
    def __init__(self):
    self.fallback_chain = [
        'primary_agent_pool',
        'secondary_agent_pool',
        'general_agent_pool',
        'rule_based_system',
        'human_escalation'
    ]
    async def route_with_fallback(self, request: Dict) -> str:
    for pool in self.fallback_chain:
        agents = await self.get_agents_from_pool(pool)
        suitable_agents = await self.filter_suitable_agents(agents, request)
        if suitable_agents:
        selected = await self.select_agent(suitable_agents, request)
        if selected:
            return selected
    return 'emergency_response_agent'
```

#### 2. Retry with Different Strategy

```python
class RetryRouter:
    async def route_with_retry(self, request: Dict, max_attempts: int = 3) -> str:
    strategies = ['performance_based', 'load_based', 'content_based', 'random']
    for attempt in range(max_attempts):
        strategy = strategies[attempt % len(strategies)]
        try:
        agent = await self.route_with_strategy(strategy, request)
        if agent:
            return agent
        except Exception as e:
        logger.warning(f"Routing attempt {attempt + 1} failed: {e}")
        continue
    raise RoutingError("All routing attempts failed")
```

---

### Monitoring and Metrics

#### Routing Metrics Collection

```python
class RoutingMetrics:
    def __init__(self):
    self.metrics = {
        'requests_processed': 0,
        'routing_decisions': {},
        'agent_selections': {},
        'error_counts': {},
        'response_times': []
    }
    def record_routing_decision(self, request_id: str, decision: Dict):
    self.metrics['requests_processed'] += 1
    strategy = decision.get('primary_strategy', 'unknown')
    self.metrics['routing_decisions'][strategy] = \
        self.metrics['routing_decisions'].get(strategy, 0) + 1
    agent = decision.get('selected_agent', 'unknown')
    self.metrics['agent_selections'][agent] = \
        self.metrics['agent_selections'].get(agent, 0) + 1
    if 'error' in decision:
        error_type = decision.get('error', 'unknown')
        self.metrics['error_counts'][error_type] = \
        self.metrics['error_counts'].get(error_type, 0) + 1
    def get_routing_health(self) -> Dict:
    total_requests = self.metrics['requests_processed']
    error_rate = sum(self.metrics['error_counts'].values()) / max(total_requests, 1)
    return {
        'total_requests': total_requests,
        'error_rate': error_rate,
        'top_strategies': self.get_top_items(self.metrics['routing_decisions'], 5),
        'top_agents': self.get_top_items(self.metrics['agent_selections'], 5),
        'common_errors': self.get_top_items(self.metrics['error_counts'], 3)
    }
```

---

### Configuration Management

#### Routing Configuration

```python
class RoutingConfig:
    def __init__(self):
    self.config = {
        'strategies': {
        'content_based': {
            'enabled': True,
            'weight': 0.4,
            'min_confidence': 0.7
        },
        'priority_based': {
            'enabled': True,
            'weight': 0.3,
            'urgent_threshold': 0.8
        },
        'load_based': {
            'enabled': True,
            'weight': 0.2,
            'max_utilization': 0.8
        },
        'performance_based': {
            'enabled': True,
            'weight': 0.1,
            'min_success_rate': 0.9
        }
        },
        'fallback': {
        'enabled': True,
        'max_attempts': 3,
        'escalation_threshold': 0.95
        },
        'monitoring': {
        'collect_metrics': True,
        'alert_on_errors': True,
        'error_threshold': 0.05
        }
    }
    def update_config(self, updates: Dict):
    self.deep_update(self.config, updates)
    logger.info(f"Routing config updated: {updates}")
    def get_strategy_weights(self) -> Dict[str, float]:
    enabled_strategies = {
        name: cfg['weight'] 
        for name, cfg in self.config['strategies'].items() 
        if cfg['enabled']
    }
    total_weight = sum(enabled_strategies.values())
    if total_weight == 0:
        return {name: 1.0/len(enabled_strategies) for name in enabled_strategies}
    return {name: weight/total_weight for name, weight in enabled_strategies.items()}
```

---

### Testing and Validation

#### Routing Test Suite

```python
class RoutingTests:
    def test_content_based_routing(self):
    test_cases = [
        {
        'input': 'I need a quote for 1000 reams of A4 paper',
        'expected_agent': 'sales_agent',
        'expected_intent': 'sales'
        },
        {
        'input': 'My order #12345 hasn\'t arrived yet',
        'expected_agent': 'support_agent',
        'expected_intent': 'support'
        },
        {
        'input': 'URGENT: System is down, need immediate help!',
        'expected_agent': 'emergency_agent',
        'expected_intent': 'emergency'
        }
    ]
    router = Router()
    for test_case in test_cases:
        result = await router.route({'text': test_case['input']})
        assert result['selected_agent'] == test_case['expected_agent'], \
        f"Failed for input: {test_case['input']}"
    def test_load_balancing(self):
    agents = ['agent1', 'agent2', 'agent3']
    balancer = LoadBalancer()
    selections = []
    for _ in range(1000):
        agent = balancer.round_robin(agents)
        selections.append(agent)
    counts = Counter(selections)
    for agent in agents:
        ratio = counts[agent] / 1000
        assert 0.3 <= ratio <= 0.36, f"Uneven distribution for {agent}: {ratio}"
    def test_fallback_mechanism(self):
    router = Router()
    router.agent_registry.mark_unavailable('sales_agent')
    router.agent_registry.mark_unavailable('support_agent')
    result = await router.route({
        'text': 'I need help with an order',
        'session_id': 'test_session'
    })
    assert result['selected_agent'] != 'sales_agent', \
        "Should not select unavailable agent"
    assert 'warning' in result or 'fallback_selection' in result['steps'], \
        "Should indicate fallback was used"
```

---

### Performance Optimization

#### Caching Routing Decisions

```python
class RoutingCache:
    def __init__(self, ttl_seconds: int = 300):
    self.cache = {}
    self.ttl = ttl_seconds
    async def get_cached_route(self, request_hash: str) -> Optional[str]:
    entry = self.cache.get(request_hash)
    if entry and entry['expires_at'] > datetime.now():
        return entry['agent']
    return None
    async def cache_route(self, request_hash: str, agent: str):
    self.cache[request_hash] = {
        'agent': agent,
        'cached_at': datetime.now().isoformat(),
        'expires_at': datetime.now() + timedelta(seconds=self.ttl)
    }
    if len(self.cache) > 1000:
        self.clean_expired()
    def clean_expired(self):
    now = datetime.now()
    expired_keys = [
        key for key, entry in self.cache.items()
        if entry['expires_at'] <= now
    ]
    for key in expired_keys:
        del self.cache[key]
```

#### Pre-computed Routing Tables

```python
class PrecomputedRouter:
    def __init__(self):
    self.routing_table = self.build_routing_table()
    def build_routing_table(self) -> Dict:
    table = {}
    common_patterns = [
        (['quote', 'price', 'cost'], 'sales_agent'),
        (['problem', 'issue', 'broken'], 'support_agent'),
        (['urgent', 'emergency', 'critical'], 'emergency_agent'),
        (['technical', 'spec', 'specification'], 'technical_agent'),
        (['invoice', 'billing', 'payment'], 'billing_agent')
    ]
    for keywords, agent in common_patterns:
        for keyword in keywords:
        table[keyword] = agent
    return table
    async def route_common_request(self, text: str) -> Optional[str]:
    text_lower = text.lower()
    for keyword, agent in self.routing_table.items():
        if keyword in text_lower:
        return agent
    return None
```

---

### Security Considerations

#### Input Validation

```python
class RoutingInputValidator:
    def validate_request(self, request: Dict) -> Tuple[bool, List[str]]:
    errors = []
    if 'text' not in request or not request['text'].strip():
        errors.append('Request text is required')
    if 'session_id' not in request:
        errors.append('Session ID is required')
    text = request.get('text', '')
    if len(text) > 10000:
        errors.append('Request text too long (max 10000 characters)')
    if self.contains_malicious_content(text):
        errors.append('Request contains potentially malicious content')
    if self.exceeds_rate_limit(request.get('session_id')):
        errors.append('Rate limit exceeded')
    return len(errors) == 0, errors
    def contains_malicious_content(self, text: str) -> bool:
    malicious_patterns = [
        r'<script.*?>',
        r'on\w+\s*=',
        r'javascript:',
        r'data:',
        r'vbscript:'
    ]
    for pattern in malicious_patterns:
        if re.search(pattern, text, re.IGNORECASE):
        return True
    return False
```

---

### Deployment Considerations

#### Configuration by Environment

```python
class EnvironmentSpecificRouting:
    def __init__(self, environment: str):
    self.environment = environment
    self.configs = {
        'development': {
        'strategies': ['content_based', 'load_based'],
        'fallback_enabled': False,
        'cache_enabled': False,
        'monitoring_level': 'debug'
        },
        'staging': {
        'strategies': ['content_based', 'load_based', 'performance_based'],
        'fallback_enabled': True,
        'cache_enabled': True,
        'monitoring_level': 'info'
        },
        'production': {
        'strategies': ['content_based', 'priority_based', 'load_based', 
                  'performance_based', 'cost_based'],
        'fallback_enabled': True,
        'cache_enabled': True,
        'monitoring_level': 'warning'
        }
    }
    def get_config(self) -> Dict:
    return self.configs.get(self.environment, self.configs['development'])
```

---

### Conclusion

The routing strategy for Beaver's Choice Multi-Agent System employs a multi-layered approach combining content analysis, priority assessment, load balancing, and context awareness. This ensures:

- **Efficient Request Distribution:** Requests are routed to the most appropriate agents.
- **Optimal Resource Utilization:** Agent workloads are balanced effectively.
- **High Availability:** Fallback mechanisms handle agent failures gracefully.
- **Performance Monitoring:** Comprehensive metrics track routing effectiveness.
- **Security:** Input validation and rate limiting protect the system.

The routing system is designed to be configurable, allowing tuning for different environments and workloads. Regular monitoring and testing ensure the routing strategy continues to meet performance and reliability requirements as the system scales.
