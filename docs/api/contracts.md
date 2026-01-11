## 14. docs/api/contracts.md

# API Contracts

## Overview

This document defines the API contracts for the Beaver's Choice Multi-Agent System. These contracts specify the structure, behavior, and requirements for all API interactions within the system.

---

## API Design Principles

- **Consistency:** Uniform patterns across all endpoints
- **Idempotency:** Safe retry of operations where applicable
- **Statelessness:** Each request contains all necessary information
- **Versioning:** Clear versioning strategy for backward compatibility
- **Security:** Comprehensive authentication and authorization

### HTTP Methods Usage

| Method  | Description                        |
|---------|------------------------------------|
| GET     | Retrieve resources                 |
| POST    | Create new resources               |
| PUT     | Update entire resources (replace)  |
| PATCH   | Partial updates to resources       |
| DELETE  | Remove resources                   |

### Response Status Codes

#### 2xx Success

- **200 OK** – Request succeeded
- **201 Created** – Resource created successfully
- **202 Accepted** – Request accepted for processing
- **204 No Content** – Request succeeded, no body returned

#### 4xx Client Error

- **400 Bad Request** – Invalid request parameters
- **401 Unauthorized** – Authentication required
- **403 Forbidden** – Insufficient permissions
- **404 Not Found** – Resource not found
- **409 Conflict** – Resource state conflict
- **429 Too Many Requests** – Rate limit exceeded

#### 5xx Server Error

- **500 Internal Server Error** – Unexpected server error
- **502 Bad Gateway** – Upstream service error
- **503 Service Unavailable** – Service temporarily unavailable
- **504 Gateway Timeout** – Upstream service timeout

---

## Authentication & Authorization

### Authentication Methods

```json
{
    "authentication_methods": [
        {
            "method": "jwt_bearer",
            "description": "JSON Web Token bearer authentication",
            "header": "Authorization: Bearer {token}",
            "token_lifetime": "1 hour",
            "refresh_supported": true
        },
        {
            "method": "api_key",
            "description": "API key authentication for service-to-service",
            "header": "X-API-Key: {api_key}",
            "key_rotation": "90 days"
        },
        {
            "method": "oauth2_client_credentials",
            "description": "OAuth2 client credentials flow for machine-to-machine",
            "grants": ["client_credentials"],
            "scopes": ["agents:read", "agents:write"]
        }
    ]
}
```

### Authorization Scopes

```json
{
    "scopes": {
        "agents": {
            "read": "Read agent information and status",
            "write": "Create and update agents",
            "execute": "Execute agent tasks",
            "admin": "Full agent administration"
        },
        "workflows": {
            "read": "Read workflow information",
            "write": "Create and update workflows",
            "execute": "Execute workflows",
            "monitor": "Monitor workflow execution"
        },
        "data": {
            "read": "Read system data",
            "write": "Write system data",
            "export": "Export data",
            "admin": "Full data administration"
        },
        "system": {
            "monitor": "Monitor system health",
            "configure": "Configure system settings",
            "admin": "Full system administration"
        }
    }
}
```

---

## Base API Contract

### Request Structure

```json
{
    "request": {
        "headers": {
            "Authorization": "Bearer {jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Request-ID": "unique_request_id",
            "X-Correlation-ID": "correlation_id_for_tracing"
        },
        "path": "/api/v1/{resource}/{id}",
        "method": "GET|POST|PUT|PATCH|DELETE",
        "query_params": {
            "page": "1",
            "page_size": "20",
            "sort": "field_name",
            "filter": "field:value"
        },
        "body": {
            // Request-specific data
        }
    }
}
```

### Response Structure

```json
{
    "response": {
        "headers": {
            "Content-Type": "application/json",
            "X-Request-ID": "echoes_request_id",
            "X-Correlation-ID": "echoes_correlation_id",
            "X-RateLimit-Limit": "100",
            "X-RateLimit-Remaining": "95",
            "X-RateLimit-Reset": "1625097600"
        },
        "status": 200,
        "body": {
            "data": {
                // Response data
            },
            "metadata": {
                "request_id": "unique_request_id",
                "timestamp": "2024-01-15T10:30:00Z",
                "version": "1.0.0",
                "pagination": {
                    "page": 1,
                    "page_size": 20,
                    "total_pages": 5,
                    "total_items": 95
                }
            },
            "links": {
                "self": "/api/v1/resource/123",
                "next": "/api/v1/resource/123?page=2",
                "previous": null,
                "related": {
                    "agent": "/api/v1/agents/456"
                }
            }
        }
    }
}
```

### Error Response Structure

```json
{
    "error": {
        "code": "VALIDATION_ERROR",
        "message": "One or more validation errors occurred",
        "details": [
            {
                "field": "quantity",
                "message": "Must be a positive integer",
                "value": -5
            },
            {
                "field": "email",
                "message": "Must be a valid email address",
                "value": "invalid-email"
            }
        ],
        "request_id": "req_123456",
        "timestamp": "2024-01-15T10:30:00Z",
        "documentation_url": "https://docs.beaverschoice.com/errors/VALIDATION_ERROR"
    }
}
```

---

## Agent Management API

### Agent Resource

```json
{
    "agent": {
        "id": "agent_123456",
        "type": "sales_agent",
        "name": "Sales Specialist Agent",
        "description": "Handles customer inquiries and sales processes",
        "status": "active",
        "capabilities": [
            "product_recommendation",
            "quote_generation",
            "order_processing"
        ],
        "configuration": {
            "timeout_seconds": 30,
            "max_retries": 3,
            "memory_limit_mb": 512
        },
        "metrics": {
            "requests_processed": 1245,
            "success_rate": 0.98,
            "avg_response_time": 2.3,
            "last_heartbeat": "2024-01-15T10:29:45Z"
        },
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-15T10:29:45Z"
    }
}
```

### Endpoints

#### List Agents

```
GET /api/v1/agents
```

**Query Parameters:**

- `status` (optional): Filter by agent status
- `type` (optional): Filter by agent type
- `capability` (optional): Filter by capability
- `page` (optional): Page number, default 1
- `page_size` (optional): Items per page, default 20

**Response:**

```json
{
    "data": [
        {
            "id": "agent_123",
            "type": "sales_agent",
            "name": "Sales Specialist",
            "status": "active",
            "capabilities": ["product_recommendation", "quote_generation"],
            "metrics": {
                "requests_processed": 1245,
                "success_rate": 0.98
            }
        }
    ],
    "metadata": {
        "pagination": {
            "page": 1,
            "page_size": 20,
            "total_pages": 5,
            "total_items": 95
        }
    }
}
```

#### Get Agent

```
GET /api/v1/agents/{agent_id}
```

**Response:**

```json
{
    "data": {
        "id": "agent_123",
        "type": "sales_agent",
        "name": "Sales Specialist",
        "description": "Handles customer inquiries and sales processes",
        "status": "active",
        "configuration": {
            "timeout_seconds": 30,
            "max_retries": 3
        },
        "metrics": {
            "requests_processed": 1245,
            "success_rate": 0.98,
            "avg_response_time": 2.3,
            "current_tasks": 2,
            "queue_length": 5
        },
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-15T10:29:45Z"
    }
}
```

#### Create Agent

```
POST /api/v1/agents
```

**Request Body:**

```json
{
    "type": "sales_agent",
    "name": "New Sales Agent",
    "description": "Handles customer sales inquiries",
    "configuration": {
        "timeout_seconds": 30,
        "max_retries": 3,
        "capabilities": ["product_recommendation", "quote_generation"]
    }
}
```

**Response:**

```json
{
    "data": {
        "id": "agent_789",
        "type": "sales_agent",
        "name": "New Sales Agent",
        "status": "initializing",
        "created_at": "2024-01-15T10:30:00Z",
        "updated_at": "2024-01-15T10:30:00Z"
    },
    "links": {
        "self": "/api/v1/agents/agent_789",
        "status": "/api/v1/agents/agent_789/status"
    }
}
```

#### Update Agent

```
PUT /api/v1/agents/{agent_id}
```

**Request Body:**

```json
{
    "name": "Updated Sales Agent Name",
    "description": "Updated description",
    "configuration": {
        "timeout_seconds": 45,
        "max_retries": 5
    },
    "status": "maintenance"
}
```

**Response:**

```json
{
    "data": {
        "id": "agent_123",
        "name": "Updated Sales Agent Name",
        "status": "maintenance",
        "updated_at": "2024-01-15T10:35:00Z"
    }
}
```

#### Delete Agent

```
DELETE /api/v1/agents/{agent_id}
```

**Response:**

```json
{
    "data": {
        "id": "agent_123",
        "status": "deleted",
        "deleted_at": "2024-01-15T10:40:00Z"
    }
}
```

#### Execute Agent Task

```
POST /api/v1/agents/{agent_id}/execute
```

**Request Body:**

```json
{
    "task": "generate_quote",
    "parameters": {
        "customer_id": "cust_456",
        "product_sku": "PAP-A4-80GSM",
        "quantity": 1000
    },
    "context": {
        "session_id": "sess_789",
        "priority": "high"
    },
    "callback_url": "https://callback.example.com/results"
}
```

**Response:**

```json
{
    "data": {
        "task_id": "task_123456",
        "agent_id": "agent_123",
        "status": "accepted",
        "estimated_completion": "2024-01-15T10:35:00Z",
        "monitor_url": "/api/v1/tasks/task_123456"
    }
}
```

#### Get Agent Status

```
GET /api/v1/agents/{agent_id}/status
```

**Response:**

```json
{
    "data": {
        "agent_id": "agent_123",
        "status": "busy",
        "current_tasks": [
            {
                "task_id": "task_123456",
                "started_at": "2024-01-15T10:30:00Z",
                "estimated_completion": "2024-01-15T10:35:00Z"
            }
        ],
        "queue_length": 3,
        "health": {
            "cpu_usage": 0.45,
            "memory_usage": 0.62,
            "last_heartbeat": "2024-01-15T10:29:45Z"
        },
        "metrics": {
            "requests_processed_today": 45,
            "success_rate_today": 0.96,
            "avg_response_time_today": 2.1
        }
    }
}
```

---

## Workflow Management API

### Workflow Resource

```json
{
    "workflow": {
        "id": "wf_123456",
        "name": "Sales Pipeline Workflow",
        "description": "Complete sales process from lead to delivery",
        "type": "sales_pipeline",
        "status": "running",
        "current_stage": "quote_generation",
        "stages": [
            {
                "name": "lead_qualification",
                "status": "completed",
                "started_at": "2024-01-15T10:00:00Z",
                "completed_at": "2024-01-15T10:05:00Z",
                "result": {
                    "lead_qualified": true,
                    "priority": "high"
                }
            },
            {
                "name": "needs_analysis",
                "status": "completed",
                "started_at": "2024-01-15T10:05:00Z",
                "completed_at": "2024-01-15T10:15:00Z"
            }
        ],
        "input_data": {
            "lead_id": "lead_789",
            "customer_id": "cust_456"
        },
        "output_data": null,
        "created_at": "2024-01-15T10:00:00Z",
        "updated_at": "2024-01-15T10:15:00Z",
        "created_by": "system",
        "assigned_agents": ["sales_agent_1", "pricing_agent_1"]
    }
}
```

### Endpoints

#### List Workflows

```
GET /api/v1/workflows
```

**Query Parameters:**

- `status` (optional): Filter by workflow status
- `type` (optional): Filter by workflow type
- `created_after` (optional): Filter workflows created after date
- `created_by` (optional): Filter by creator
- `page` (optional): Page number
- `page_size` (optional): Items per page

**Response:**

```json
{
    "data": [
        {
            "id": "wf_123",
            "name": "Sales Pipeline Workflow",
            "type": "sales_pipeline",
            "status": "running",
            "current_stage": "quote_generation",
            "progress": 0.5,
            "created_at": "2024-01-15T10:00:00Z",
            "updated_at": "2024-01-15T10:15:00Z"
        }
    ],
    "metadata": {
        "pagination": {
            "page": 1,
            "page_size": 20,
            "total_pages": 3,
            "total_items": 45
        }
    }
}
```

#### Create Workflow

```
POST /api/v1/workflows
```

**Request Body:**

```json
{
    "name": "Customer Support Workflow",
    "type": "customer_support",
    "input_data": {
        "customer_id": "cust_456",
        "issue_description": "Order not delivered",
        "priority": "high"
    },
    "parameters": {
        "auto_assign": true,
        "timeout_minutes": 60,
        "notify_customer": true
    },
    "callback_url": "https://callback.example.com/workflow-complete"
}
```

**Response:**

```json
{
    "data": {
        "id": "wf_789",
        "name": "Customer Support Workflow",
        "status": "created",
        "current_stage": "initialization",
        "created_at": "2024-01-15T10:30:00Z",
        "updated_at": "2024-01-15T10:30:00Z"
    },
    "links": {
        "self": "/api/v1/workflows/wf_789",
        "status": "/api/v1/workflows/wf_789/status",
        "execute": "/api/v1/workflows/wf_789/execute"
    }
}
```

#### Get Workflow

```
GET /api/v1/workflows/{workflow_id}
```

**Response:**

```json
{
    "data": {
        "id": "wf_123",
        "name": "Sales Pipeline Workflow",
        "type": "sales_pipeline",
        "status": "running",
        "current_stage": "quote_generation",
        "stages": [
            {
                "name": "lead_qualification",
                "status": "completed",
                "started_at": "2024-01-15T10:00:00Z",
                "completed_at": "2024-01-15T10:05:00Z"
            }
        ],
        "progress": 0.5,
        "estimated_completion": "2024-01-15T11:00:00Z",
        "created_at": "2024-01-15T10:00:00Z",
        "updated_at": "2024-01-15T10:15:00Z"
    }
}
```

#### Execute Workflow

```
POST /api/v1/workflows/{workflow_id}/execute
```

**Request Body:**

```json
{
    "parameters": {
        "priority": "high",
        "notify_on_complete": true
    }
}
```

**Response:**

```json
{
    "data": {
        "workflow_id": "wf_123",
        "execution_id": "exec_456",
        "status": "started",
        "started_at": "2024-01-15T10:30:00Z",
        "estimated_completion": "2024-01-15T11:00:00Z"
    }
}
```

#### Update Workflow

```
PATCH /api/v1/workflows/{workflow_id}
```

**Request Body:**

```json
{
    "status": "paused",
    "metadata": {
        "pause_reason": "awaiting_customer_response",
        "resume_after": "2024-01-16T09:00:00Z"
    }
}
```

**Response:**

```json
{
    "data": {
        "id": "wf_123",
        "status": "paused",
        "updated_at": "2024-01-15T10:35:00Z",
        "metadata": {
            "pause_reason": "awaiting_customer_response",
            "resume_after": "2024-01-16T09:00:00Z"
        }
    }
}
```

#### Cancel Workflow

```
POST /api/v1/workflows/{workflow_id}/cancel
```

**Request Body:**

```json
{
    "reason": "customer_cancelled_order",
    "notify_agents": true
}
```

**Response:**

```json
{
    "data": {
        "workflow_id": "wf_123",
        "status": "cancelled",
        "cancelled_at": "2024-01-15T10:40:00Z",
        "cancellation_reason": "customer_cancelled_order"
    }
}
```

---

## Message Processing API

### Message Resource

```json
{
    "message": {
        "id": "msg_123456",
        "session_id": "sess_789",
        "sender": {
            "type": "customer",
            "id": "cust_456",
            "name": "John Doe"
        },
        "recipient": {
            "type": "agent",
            "id": "agent_123",
            "name": "Sales Specialist"
        },
        "content": {
            "text": "I need a quote for 1000 reams of A4 paper",
            "type": "text",
            "format": "plain"
        },
        "context": {
            "conversation_history": ["msg_123455"],
            "customer_tier": "gold",
            "order_history": ["ord_789", "ord_790"]
        },
        "metadata": {
            "priority": "high",
            "channel": "web_chat",
            "language": "en",
            "sent_at": "2024-01-15T10:30:00Z",
            "received_at": "2024-01-15T10:30:01Z"
        },
        "processing": {
            "status": "processing",
            "assigned_agent": "agent_123",
            "started_at": "2024-01-15T10:30:02Z",
            "estimated_completion": "2024-01-15T10:32:00Z"
        },
        "response": null
    }
}
```

### Endpoints

#### Send Message

```
POST /api/v1/messages
```

**Request Body:**

```json
{
    "session_id": "sess_789",
    "sender": {
        "type": "customer",
        "id": "cust_456",
        "name": "John Doe"
    },
    "content": {
        "text": "I need a quote for 1000 reams of A4 paper",
        "type": "text"
    },
    "context": {
        "customer_tier": "gold",
        "preferred_channel": "email"
    },
    "metadata": {
        "priority": "high",
        "channel": "web",
        "request_response": true
    }
}
```

**Response:**

```json
{
    "data": {
        "message_id": "msg_123456",
        "session_id": "sess_789",
        "status": "received",
        "assigned_agent": "sales_agent_1",
        "estimated_response_time": "2 minutes",
        "queue_position": 3,
        "monitor_url": "/api/v1/messages/msg_123456/status"
    }
}
```

#### Get Message Status

```
GET /api/v1/messages/{message_id}
```

**Response:**

```json
{
    "data": {
        "id": "msg_123456",
        "status": "processing",
        "processing": {
            "current_stage": "agent_processing",
            "agent_id": "sales_agent_1",
            "progress": 0.6,
            "estimated_completion": "2024-01-15T10:32:00Z"
        },
        "response": {
            "status": "pending",
            "estimated_generation": "2024-01-15T10:31:30Z"
        }
    }
}
```

#### Get Message Response

```
GET /api/v1/messages/{message_id}/response
```

**Response:**

```json
{
    "data": {
        "message_id": "msg_123456",
        "response_id": "resp_789",
        "agent_id": "sales_agent_1",
        "content": {
            "text": "I can help you with that quote for A4 paper. Let me check inventory and pricing for 1000 reams.",
            "type": "text",
            "suggested_actions": [
                {
                    "type": "button",
                    "text": "Provide delivery address",
                    "value": "address_request"
                },
                {
                    "type": "button",
                    "text": "Specify paper weight",
                    "value": "weight_request"
                }
            ]
        },
        "metadata": {
            "generated_at": "2024-01-15T10:31:45Z",
            "processing_time": "105 seconds",
            "confidence": 0.92
        },
        "next_steps": [
            {
                "action": "inventory_check",
                "agent": "inventory_agent",
                "estimated_completion": "2024-01-15T10:32:30Z"
            },
            {
                "action": "pricing_calculation",
                "agent": "pricing_agent",
                "estimated_completion": "2024-01-15T10:33:00Z"
            }
        ]
    }
}
```

#### List Conversation Messages

```
GET /api/v1/sessions/{session_id}/messages
```

**Query Parameters:**

- `limit` (optional): Number of messages to return, default 50
- `before` (optional): Return messages before this timestamp
- `after` (optional): Return messages after this timestamp

**Response:**

```json
{
    "data": [
        {
            "id": "msg_123455",
            "sender": "customer",
            "content": "Hello, I need paper supplies",
            "timestamp": "2024-01-15T10:28:00Z"
        },
        {
            "id": "msg_123456",
            "sender": "agent",
            "content": "Hello! I can help you with paper supplies. What type of paper are you looking for?",
            "timestamp": "2024-01-15T10:28:30Z"
        }
    ],
    "metadata": {
        "session_id": "sess_789",
        "message_count": 2,
        "time_range": {
            "start": "2024-01-15T10:28:00Z",
            "end": "2024-01-15T10:28:30Z"
        }
    }
}
```

---

## State Management API

### State Resource

```json
{
    "state": {
        "key": "session:sess_789:conversation",
        "category": "conversation",
        "entity_id": "sess_789",
        "data": {
            "current_topic": "paper_quote",
            "customer_preferences": {
                "preferred_paper_type": "A4",
                "budget_range": "2000-3000"
            },
            "conversation_history": ["msg_123455", "msg_123456"],
            "next_actions": ["check_inventory", "calculate_price"]
        },
        "metadata": {
            "version": "v2",
            "created_at": "2024-01-15T10:00:00Z",
            "updated_at": "2024-01-15T10:30:00Z",
            "updated_by": "sales_agent_1",
            "ttl_seconds": 3600,
            "expires_at": "2024-01-15T11:30:00Z"
        },
        "access_control": {
            "read_roles": ["agent", "system"],
            "write_roles": ["agent"],
            "delete_roles": ["system"]
        }
    }
}
```

### Endpoints

#### Get State

```
GET /api/v1/state/{category}/{entity_id}
```

**Query Parameters:**

- `version` (optional): Specific version to retrieve
- `include_metadata` (optional): Include metadata in response, default false

**Response:**

```json
{
    "data": {
        "key": "session:sess_789:conversation",
        "data": {
            "current_topic": "paper_quote",
            "customer_preferences": {
                "preferred_paper_type": "A4"
            }
        },
        "metadata": {
            "version": "v2",
            "updated_at": "2024-01-15T10:30:00Z"
        }
    }
}
```

#### Set State

```
PUT /api/v1/state/{category}/{entity_id}
```

**Request Body:**

```json
{
    "data": {
        "current_topic": "paper_quote",
        "customer_preferences": {
            "preferred_paper_type": "A4",
            "budget_range": "2000-3000"
        }
    },
    "metadata": {
        "ttl_seconds": 3600,
        "update_strategy": "merge"
    }
}
```

**Response:**

```json
{
    "data": {
        "key": "session:sess_789:conversation",
        "status": "updated",
        "version": "v3",
        "updated_at": "2024-01-15T10:35:00Z",
        "expires_at": "2024-01-15T11:35:00Z"
    }
}
```

#### Update State (Partial)

```
PATCH /api/v1/state/{category}/{entity_id}
```

**Request Body:**

```json
{
    "updates": {
        "customer_preferences.budget_range": "2500-3500",
        "next_actions": ["check_inventory", "calculate_price", "generate_quote"]
    },
    "metadata": {
        "update_reason": "customer_updated_budget"
    }
}
```

**Response:**

```json
{
    "data": {
        "key": "session:sess_789:conversation",
        "status": "updated",
        "version": "v4",
        "updated_at": "2024-01-15T10:36:00Z"
    }
}
```

#### Delete State

```
DELETE /api/v1/state/{category}/{entity_id}
```

**Query Parameters:**

- `permanent` (optional): Permanent deletion, default false (soft delete)

**Response:**

```json
{
    "data": {
        "key": "session:sess_789:conversation",
        "status": "deleted",
        "deleted_at": "2024-01-15T10:40:00Z",
        "permanent": false
    }
}
```

#### Search State

```
POST /api/v1/state/search
```

**Request Body:**

```json
{
    "category": "conversation",
    "filters": [
        {
            "field": "data.current_topic",
            "operator": "equals",
            "value": "paper_quote"
        },
        {
            "field": "metadata.updated_at",
            "operator": "greater_than",
            "value": "2024-01-15T00:00:00Z"
        }
    ],
    "sort": {
        "field": "metadata.updated_at",
        "order": "desc"
    },
    "pagination": {
        "page": 1,
        "page_size": 20
    }
}
```

**Response:**

```json
{
    "data": [
        {
            "key": "session:sess_789:conversation",
            "data": {
                "current_topic": "paper_quote"
            },
            "metadata": {
                "updated_at": "2024-01-15T10:30:00Z"
            }
        }
    ],
    "metadata": {
        "total_matches": 15,
        "page": 1,
        "page_size": 20
    }
}
```

---

## Monitoring & Analytics API

### Metrics Resource

```json
{
    "metrics": {
        "timestamp": "2024-01-15T10:30:00Z",
        "period": "last_hour",
        "agent_metrics": {
            "total_agents": 45,
            "active_agents": 42,
            "avg_response_time": 2.3,
            "success_rate": 0.98,
            "error_rate": 0.02,
            "throughput": 1245
        },
        "workflow_metrics": {
            "active_workflows": 23,
            "completed_workflows": 45,
            "avg_completion_time": "15 minutes",
            "success_rate": 0.95,
            "escalation_rate": 0.12
        },
        "system_metrics": {
            "cpu_usage": 0.45,
            "memory_usage": 0.62,
            "disk_usage": 0.35,
            "api_requests": 2456,
            "avg_api_response_time": 150
        },
        "business_metrics": {
            "orders_processed": 23,
            "quotes_generated": 45,
            "customer_satisfaction": 4.7,
            "revenue_impact": 125000.50
        }
    }
}
```

### Endpoints

#### Get System Health

```
GET /api/v1/health
```

**Response:**

```json
{
    "data": {
        "status": "healthy",
        "timestamp": "2024-01-15T10:30:00Z",
        "services": {
            "database": {
                "status": "healthy",
                "response_time": 25
            },
            "redis": {
                "status": "healthy",
                "response_time": 5
            },
            "agents": {
                "status": "healthy",
                "active": 42,
                "total": 45
            }
        },
        "version": "1.0.0",
        "uptime": "7 days, 3 hours, 15 minutes"
    }
}
```

#### Get Metrics

```
GET /api/v1/metrics
```

**Query Parameters:**

- `period` (optional): Time period (last_hour, today, week, month)
- `granularity` (optional): Data granularity (minute, hour, day)
- `metrics` (optional): Comma-separated list of metrics to include

**Response:**

```json
{
    "data": {
        "timestamp": "2024-01-15T10:30:00Z",
        "period": "last_hour",
        "agent_metrics": {
            "active_agents": 42,
            "avg_response_time": 2.3,
            "success_rate": 0.98
        },
        "system_metrics": {
            "cpu_usage": 0.45,
            "memory_usage": 0.62
        }
    }
}
```

#### Get Performance Metrics

```
GET /api/v1/metrics/performance
```

**Query Parameters:**

- `agent_id` (optional): Filter by specific agent
- `workflow_id` (optional): Filter by specific workflow
- `start_time` (optional): Start time for metrics
- `end_time` (optional): End time for metrics

**Response:**

```json
{
    "data": {
        "time_range": {
            "start": "2024-01-15T09:30:00Z",
            "end": "2024-01-15T10:30:00Z"
        },
        "performance_metrics": {
            "throughput": {
                "requests_per_minute": 20.8,
                "peak_requests_per_minute": 35,
                "trough_requests_per_minute": 12
            },
            "response_times": {
                "p50": 150,
                "p95": 450,
                "p99": 850,
                "max": 1200
            },
            "error_rates": {
                "total_errors": 24,
                "error_rate": 0.02,
                "error_types": {
                    "timeout": 12,
                    "validation": 8,
                    "system": 4
                }
            }
        }
    }
}
```

#### Get Agent Performance

```
GET /api/v1/agents/{agent_id}/metrics
```

**Query Parameters:**

- `period` (optional): Time period for metrics
- `detailed` (optional): Include detailed metrics, default false

**Response:**

```json
{
    "data": {
        "agent_id": "sales_agent_1",
        "period": "last_24_hours",
        "summary": {
            "requests_processed": 245,
            "success_rate": 0.97,
            "avg_response_time": 2.1,
            "availability": 0.998
        },
        "detailed_metrics": {
            "by_hour": [
                {
                    "hour": "2024-01-15T09:00:00Z",
                    "requests": 15,
                    "success_rate": 0.93,
                    "avg_response_time": 2.3
                }
            ],
            "by_task_type": {
                "quote_generation": {
                    "count": 45,
                    "avg_time": 3.2,
                    "success_rate": 0.96
                },
                "order_processing": {
                    "count": 30,
                    "avg_time": 1.8,
                    "success_rate": 0.98
                }
            }
        }
    }
}
```

---

## Rate Limiting

### Rate Limit Headers

```
X-RateLimit-Limit: 100      # Total requests allowed in window
X-RateLimit-Remaining: 95   # Remaining requests in window
X-RateLimit-Reset: 1625097600  # Unix timestamp when limit resets
X-RateLimit-Policy: standard # Rate limit policy applied
```

### Rate Limit Policies

```json
{
    "rate_limits": {
        "standard": {
            "requests_per_minute": 100,
            "burst_limit": 150,
            "window_size": 60
        },
        "elevated": {
            "requests_per_minute": 500,
            "burst_limit": 750,
            "window_size": 60
        },
        "admin": {
            "requests_per_minute": 1000,
            "burst_limit": 1500,
            "window_size": 60
        },
        "webhook": {
            "requests_per_minute": 1000,
            "burst_limit": 2000,
            "window_size": 60
        }
    }
}
```

---

## WebSocket API

### Connection

```
WebSocket URL: wss://api.beaverschoice.com/api/v1/ws
```

### Authentication

```json
{
    "type": "auth",
    "token": "jwt_token_here",
    "agent_id": "agent_123",
    "channels": ["agent_updates", "workflow_updates"]
}
```

### Message Types

#### Agent Status Updates

```json
{
    "type": "agent_status",
    "agent_id": "agent_123",
    "status": "busy",
    "current_task": "task_456",
    "timestamp": "2024-01-15T10:30:00Z"
}
```

#### Workflow Progress Updates

```json
{
    "type": "workflow_progress",
    "workflow_id": "wf_123",
    "stage": "quote_generation",
    "progress": 0.75,
    "estimated_completion": "2024-01-15T10:35:00Z",
    "timestamp": "2024-01-15T10:30:00Z"
}
```

#### Task Completion Notification

```json
{
    "type": "task_complete",
    "task_id": "task_456",
    "agent_id": "agent_123",
    "result": {
        "status": "success",
        "data": {
            "quote_id": "QT-2024-001",
            "total": 2450.00
        }
    },
    "timestamp": "2024-01-15T10:30:00Z"
}
```

#### System Alert

```json
{
    "type": "system_alert",
    "alert_id": "alert_789",
    "severity": "warning",
    "message": "High CPU usage detected",
    "timestamp": "2024-01-15T10:30:00Z",
    "actions": [
        {
            "type": "acknowledge",
            "url": "/api/v1/alerts/alert_789/acknowledge"
        }
    ]
}
```

---

## Error Codes

### Common Error Codes

```json
{
    "error_codes": {
        "AUTH_ERRORS": {
            "INVALID_TOKEN": {
                "code": "AUTH_001",
                "message": "Invalid authentication token",
                "http_status": 401
            },
            "EXPIRED_TOKEN": {
                "code": "AUTH_002",
                "message": "Authentication token has expired",
                "http_status": 401
            },
            "INSUFFICIENT_PERMISSIONS": {
                "code": "AUTH_003",
                "message": "Insufficient permissions for this operation",
                "http_status": 403
            }
        },
        "VALIDATION_ERRORS": {
            "INVALID_REQUEST": {
                "code": "VAL_001",
                "message": "Request contains invalid parameters",
                "http_status": 400
            },
            "MISSING_REQUIRED_FIELD": {
                "code": "VAL_002",
                "message": "Required field is missing",
                "http_status": 400
            },
            "INVALID_FORMAT": {
                "code": "VAL_003",
                "message": "Field format is invalid",
                "http_status": 400
            }
        },
        "RESOURCE_ERRORS": {
            "NOT_FOUND": {
                "code": "RES_001",
                "message": "Resource not found",
                "http_status": 404
            },
            "ALREADY_EXISTS": {
                "code": "RES_002",
                "message": "Resource already exists",
                "http_status": 409
            },
            "CONFLICT": {
                "code": "RES_003",
                "message": "Resource state conflict",
                "http_status": 409
            }
        },
        "SYSTEM_ERRORS": {
            "INTERNAL_ERROR": {
                "code": "SYS_001",
                "message": "Internal server error",
                "http_status": 500
            },
            "SERVICE_UNAVAILABLE": {
                "code": "SYS_002",
                "message": "Service temporarily unavailable",
                "http_status": 503
            },
            "TIMEOUT": {
                "code": "SYS_003",
                "message": "Request timeout",
                "http_status": 504
            }
        },
        "AGENT_ERRORS": {
            "AGENT_UNAVAILABLE": {
                "code": "AGT_001",
                "message": "Agent is currently unavailable",
                "http_status": 503
            },
            "AGENT_BUSY": {
                "code": "AGT_002",
                "message": "Agent is busy processing other requests",
                "http_status": 429
            },
            "TASK_FAILED": {
                "code": "AGT_003",
                "message": "Agent task execution failed",
                "http_status": 500
            }
        }
    }
}
```

---

## Versioning Strategy

### API Versioning

- `/api/v1/...` – Current stable version
- `/api/v2/...` – Future version (when released)
- `/api/beta/...` – Beta features (subject to change)

### Deprecation Policy

- **Announcement:** Deprecated endpoints announced 6 months in advance
- **Documentation:** Clear documentation of deprecated endpoints
- **Sunset Period:** 6 months after deprecation announcement
- **Migration Guide:** Provided for moving to new endpoints
- **Version Headers:** Clients can request specific versions

### Version Headers

```
Accept: application/vnd.beaverschoice.v1+json
Accept: application/vnd.beaverschoice.v2+json
X-API-Version: 1
```

---

## Pagination

### Pagination Parameters

```json
{
    "pagination": {
        "page": 1,
        "page_size": 20,
        "total_pages": 5,
        "total_items": 95,
        "has_next": true,
        "has_previous": false
    }
}
```

### Pagination Links

```json
{
    "links": {
        "self": "/api/v1/resource?page=1&page_size=20",
        "next": "/api/v1/resource?page=2&page_size=20",
        "previous": null,
        "first": "/api/v1/resource?page=1&page_size=20",
        "last": "/api/v1/resource?page=5&page_size=20"
    }
}
```

---

## Caching Headers

### Cache Control

```
Cache-Control: public, max-age=300            # Cache for 5 minutes
Cache-Control: private, no-cache              # Do not cache
Cache-Control: no-store                       # Do not store at all
ETag: "abc123"                                # Entity tag for conditional requests
Last-Modified: Wed, 15 Jan 2024 10:30:00 GMT  # Last modification time
```

### Conditional Requests

```
If-None-Match: "abc123"        # Return 304 if ETag matches
If-Modified-Since: Wed, 15 Jan 2024 10:00:00 GMT  # Return 304 if not modified
```

---

## Webhooks

### Webhook Subscription

```json
{
    "webhook": {
        "id": "wh_123456",
        "url": "https://callback.example.com/webhook",
        "events": ["agent_status_changed", "workflow_completed"],
        "secret": "webhook_secret_here",
        "status": "active",
        "created_at": "2024-01-15T00:00:00Z",
        "last_delivery": "2024-01-15T10:30:00Z"
    }
}
```

### Webhook Payload

```json
{
    "event": "workflow_completed",
    "data": {
        "workflow_id": "wf_123",
        "status": "completed",
        "result": {
            "order_id": "ORD-456",
            "total": 2450.00
        }
    },
    "timestamp": "2024-01-15T10:30:00Z",
    "webhook_id": "wh_123456",
    "signature": "sha256_signature_here"
}
```

---

## Testing & Mocking

### Test Endpoints

```
GET /api/v1/test/echo          # Echo request for testing
POST /api/v1/test/delay/{ms}   # Simulate delayed response
GET /api/v1/test/error/{code}  # Return specific error code
POST /api/v1/test/webhook      # Test webhook delivery
```

### Mock Data Endpoints

```
GET /api/v1/mock/agents        # Get mock agent data
GET /api/v1/mock/workflows     # Get mock workflow data
GET /api/v1/mock/messages      # Get mock message data
POST /api/v1/mock/reset        # Reset mock data
```

---

## Conclusion

This API contract defines the complete interface for the Beaver's Choice Multi-Agent System. All implementations must adhere to these contracts to ensure consistency, reliability, and interoperability across the system.

**Key principles:**

- **Consistent Structure:** Uniform request/response formats
- **Comprehensive Error Handling:** Clear error codes and messages
- **Security First:** Robust authentication and authorization
- **Versioning Support:** Clear migration paths for API changes
- **Monitoring Ready:** Built-in metrics and health checks
- **Developer Friendly:** Clear documentation and examples

All API consumers should refer to this contract when integrating with the system, and any deviations must be documented and approved through the API governance process.
