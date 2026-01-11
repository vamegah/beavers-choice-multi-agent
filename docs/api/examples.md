# API Usage Examples

This document provides practical examples of using the Beaver's Choice Multi-Agent System API for common scenarios. Each example includes complete request/response cycles and implementation guidance.

---

## Quick Start Examples

### 1. Basic Authentication and Setup

**Get API Token**

```bash
curl -X POST https://api.beaverschoice.com/api/v1/auth/token \
    -H "Content-Type: application/json" \
    -d '{
        "grant_type": "client_credentials",
        "client_id": "your_client_id",
        "client_secret": "your_client_secret",
        "scope": "agents:read workflows:read"
    }'
```

**Response:**

```json
{
    "data": {
        "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
        "token_type": "bearer",
        "expires_in": 3600,
        "scope": "agents:read workflows:read"
    }
}
```

**Store Token for Subsequent Requests**

```bash
# Store token in environment variable
export BEAVERS_TOKEN="eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."

# Or create a reusable function
beavers_api() {
    curl -X "$1" "https://api.beaverschoice.com/api/v1$2" \
        -H "Authorization: Bearer $BEAVERS_TOKEN" \
        -H "Content-Type: application/json" \
        "${@:3}"
}
```

---

### 2. Check System Health

```bash
curl -X GET https://api.beaverschoice.com/api/v1/health \
    -H "Authorization: Bearer $BEAVERS_TOKEN"
```

**Response:**

```json
{
    "data": {
        "status": "healthy",
        "timestamp": "2024-01-15T10:30:00Z",
        "version": "1.0.0",
        "services": {
            "database": {"status": "healthy"},
            "redis": {"status": "healthy"},
            "agents": {"status": "healthy"}
        }
    }
}
```

---

## Agent Management Examples

### 3. List Available Agents

```python
import requests
import json

def list_agents():
        url = "https://api.beaverschoice.com/api/v1/agents"
        headers = {
                "Authorization": "Bearer YOUR_TOKEN",
                "Content-Type": "application/json"
        }
        params = {
                "type": "sales_agent",
                "status": "active",
                "page": 1,
                "page_size": 10,
                "sort": "metrics.avg_response_time:asc"
        }
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()
        print(f"Found {data['metadata']['pagination']['total_items']} agents")
        print(f"Page {data['metadata']['pagination']['page']} of {data['metadata']['pagination']['total_pages']}")
        for agent in data['data']:
                print(f"\nAgent: {agent['name']} ({agent['id']})")
                print(f"Status: {agent['status']}")
                print(f"Capabilities: {', '.join(agent['capabilities'])}")
                print(f"Metrics: {agent['metrics']['requests_processed']} requests, "
                            f"{agent['metrics']['success_rate']*100:.1f}% success rate")
        return data

# Usage
agents_data = list_agents()
```

**Response Processing:**

```python
# Extract agent IDs for further operations
agent_ids = [agent['id'] for agent in agents_data['data']]

# Find the fastest agent (lowest avg response time)
fastest_agent = min(agents_data['data'], key=lambda x: x['metrics']['avg_response_time'])
print(f"Fastest agent: {fastest_agent['name']} ({fastest_agent['metrics']['avg_response_time']}s avg response)")

# Find agents with specific capability
quote_agents = [agent for agent in agents_data['data'] if 'quote_generation' in agent['capabilities']]
print(f"{len(quote_agents)} agents can generate quotes")
```

---

### 4. Create and Configure a New Agent

```python
import requests
import time

def create_sales_agent():
        url = "https://api.beaverschoice.com/api/v1/agents"
        headers = {
                "Authorization": "Bearer YOUR_TOKEN",
                "Content-Type": "application/json"
        }
        agent_config = {
                "type": "sales_agent",
                "name": "Premium Sales Specialist",
                "description": "Handles high-value customer sales and complex quotes",
                "configuration": {
                        "timeout_seconds": 45,
                        "max_retries": 5,
                        "concurrent_tasks": 3,
                        "memory_limit_mb": 1024
                },
                "capabilities": [
                        "product_recommendation",
                        "quote_generation",
                        "negotiation",
                        "complex_order_processing"
                ],
                "initial_state": "inactive",
                "metadata": {
                        "deployment_environment": "production",
                        "customer_tier_focus": ["platinum", "gold"],
                        "specialization": ["large_orders", "custom_solutions"]
                }
        }
        response = requests.post(url, headers=headers, json=agent_config)
        response.raise_for_status()
        agent_data = response.json()['data']
        agent_id = agent_data['id']
        print(f"Created agent: {agent_data['name']} ({agent_id})")
        print(f"Status: {agent_data['status']}")
        print(f"Configuration URL: {agent_data['configuration_url']}")
        print("Waiting for agent initialization...")
        time.sleep(5)
        status_url = f"https://api.beaverschoice.com/api/v1/agents/{agent_id}/status"
        status_response = requests.get(status_url, headers=headers)
        status_data = status_response.json()['data']
        print(f"Current status: {status_data['status']}")
        print(f"Health: {status_data['health']}")
        return agent_id

# Usage
new_agent_id = create_sales_agent()
```

---

### 5. Execute Agent Task with Error Handling

```python
import requests
import time
import json

def execute_agent_task_with_retry(agent_id, task_params, max_retries=3):
        url = f"https://api.beaverschoice.com/api/v1/agents/{agent_id}/execute"
        headers = {
                "Authorization": "Bearer YOUR_TOKEN",
                "Content-Type": "application/json"
        }
        for attempt in range(max_retries):
                try:
                        print(f"Attempt {attempt + 1} to execute task...")
                        response = requests.post(url, headers=headers, json=task_params, timeout=30)
                        response.raise_for_status()
                        task_data = response.json()['data']
                        task_id = task_data['task_id']
                        print(f"Task accepted: {task_id}")
                        print(f"Queue position: {task_data.get('queue_position', 'N/A')}")
                        print(f"Estimated completion: {task_data['estimated_completion']}")
                        result = monitor_task_completion(task_id)
                        return result
                except requests.exceptions.Timeout:
                        print(f"Timeout on attempt {attempt + 1}")
                        if attempt < max_retries - 1:
                                wait_time = 2 ** attempt
                                print(f"Waiting {wait_time} seconds before retry...")
                                time.sleep(wait_time)
                        else:
                                raise Exception("Max retries exceeded")
                except requests.exceptions.RequestException as e:
                        print(f"Request failed: {e}")
                        if attempt < max_retries - 1:
                                time.sleep(1)
                        else:
                                raise

def monitor_task_completion(task_id, poll_interval=5, timeout=300):
        url = f"https://api.beaverschoice.com/api/v1/tasks/{task_id}"
        headers = {"Authorization": "Bearer YOUR_TOKEN"}
        start_time = time.time()
        while time.time() - start_time < timeout:
                try:
                        response = requests.get(url, headers=headers, timeout=10)
                        response.raise_for_status()
                        task_status = response.json()['data']
                        if task_status['status'] == 'completed':
                                print(f"Task completed successfully!")
                                return task_status['result']
                        elif task_status['status'] == 'failed':
                                print(f"Task failed: {task_status.get('error', 'Unknown error')}")
                                raise Exception(f"Task failed: {task_status.get('error')}")
                        elif task_status['status'] == 'cancelled':
                                print("Task was cancelled")
                                return None
                        else:
                                progress = task_status.get('progress', 0)
                                print(f"Task in progress: {progress*100:.1f}% complete")
                except requests.exceptions.RequestException as e:
                        print(f"Error checking task status: {e}")
                time.sleep(poll_interval)
        raise Exception(f"Task monitoring timeout after {timeout} seconds")

# Usage example
task_params = {
        "task": "generate_quote",
        "parameters": {
                "customer_id": "cust_456",
                "products": [
                        {
                                "sku": "PAP-A4-80GSM",
                                "quantity": 1000,
                                "delivery_date": "2024-01-20"
                        }
                ],
                "customer_tier": "gold",
                "urgent": True
        },
        "options": {
                "timeout": 300,
                "priority": "high",
                "callback_url": "https://your-callback.com/task-complete"
        }
}

try:
        result = execute_agent_task_with_retry("sales_agent_1", task_params)
        print(f"Task result: {json.dumps(result, indent=2)}")
except Exception as e:
        print(f"Failed to execute task: {e}")
```

---

*The document continues with further examples for workflow management, batch processing, message handling, conversation management, state management, monitoring, analytics, and error handling. Each section provides code snippets and explanations for practical API usage scenarios.*

