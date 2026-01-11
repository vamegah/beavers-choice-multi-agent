# Beaver's Choice Multi-Agent System API Documentation

## Overview
This document describes the RESTful API for interacting with the Beaver's Choice Paper Company Multi-Agent System.

## Base URL

- Production: `https://api.beaverschoice.com/v1`
- Local development: `http://localhost:8000/api/v1`

## Authentication

All API requests require authentication using JWT tokens.

### Get Authentication Token

**Endpoint:**  
`POST /auth/token`

**Request:**
```json
{
    "username": "sales_agent",
    "password": "secure_password",
    "agent_id": "agent_123"
}
```

**Response:**
```json
{
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
    "token_type": "bearer",
    "expires_in": 3600
}
```

---

## Agent Endpoints

### List All Agents

**Endpoint:**  
`GET /agents`

**Query Parameters:**
- `status` (optional): Filter by agent status (`idle`, `busy`, `error`)
- `role` (optional): Filter by agent role (`sales`, `support`, etc.)

**Response:**
```json
{
    "agents": [
        {
            "agent_id": "sales_001",
            "name": "Sales Specialist",
            "role": "sales",
            "status": "idle",
            "capabilities": ["product_recommendation", "quote_generation"],
            "last_activity": "2024-01-15T10:30:00Z"
        }
    ],
    "total": 45,
    "page": 1,
    "page_size": 20
}
```

### Get Agent Status

**Endpoint:**  
`GET /agents/{agent_id}`

**Response:**
```json
{
    "agent_id": "sales_001",
    "name": "Sales Specialist",
    "role": "sales",
    "status": "busy",
    "current_task": {
        "task_id": "task_789",
        "description": "Generate quote for customer 456",
        "started_at": "2024-01-15T10:25:00Z"
    },
    "metrics": {
        "tasks_completed": 1245,
        "success_rate": 0.98,
        "avg_response_time": 2.3
    }
}
```

---

## Message Endpoints

### Send Message to System

**Endpoint:**  
`POST /messages`

**Request:**
```json
{
    "content": "I need a quote for 1000 reams of A4 paper with next-day delivery",
    "customer_id": "cust_456",
    "priority": "high",
    "channel": "web",
    "metadata": {
        "session_id": "sess_789",
        "user_agent": "Chrome/120.0"
    }
}
```

**Response:**
```json
{
    "message_id": "msg_123456",
    "content": "I'll help you with that quote. Let me check inventory and pricing.",
    "agent_id": "sales_001",
    "timestamp": "2024-01-15T10:30:15Z",
    "status": "processing",
    "next_steps": [
        {
            "action": "inventory_check",
            "agent": "inventory_agent",
            "estimated_completion": "2024-01-15T10:30:30Z"
        },
        {
            "action": "pricing_calculation",
            "agent": "pricing_agent",
            "estimated_completion": "2024-01-15T10:31:00Z"
        }
    ]
}
```

### Get Message Status

**Endpoint:**  
`GET /messages/{message_id}`

**Response:**
```json
{
    "message_id": "msg_123456",
    "original_content": "I need a quote for 1000 reams of A4 paper...",
    "responses": [
        {
            "agent_id": "sales_001",
            "content": "I'll help you with that quote...",
            "timestamp": "2024-01-15T10:30:15Z"
        },
        {
            "agent_id": "inventory_agent",
            "content": "Inventory check complete: 1500 reams available",
            "timestamp": "2024-01-15T10:30:28Z"
        }
    ],
    "workflow_id": "wf_789",
    "status": "in_progress",
    "assigned_agents": ["sales_001", "inventory_agent", "pricing_agent"],
    "estimated_completion": "2024-01-15T10:32:00Z"
}
```

---

## Workflow Endpoints

### Create Workflow

**Endpoint:**  
`POST /workflows`

**Request:**
```json
{
    "name": "Large Order Quote",
    "description": "Generate quote for large paper order",
    "input_data": {
        "customer_id": "cust_456",
        "product_sku": "PAP-A4-80GSM",
        "quantity": 1000,
        "delivery_date": "2024-01-17"
    },
    "agents_required": ["sales", "inventory", "pricing", "logistics"]
}
```

**Response:**
```json
{
    "workflow_id": "wf_789",
    "name": "Large Order Quote",
    "status": "created",
    "tasks": [
        {
            "task_id": "task_1",
            "agent_role": "sales",
            "description": "Initial customer consultation",
            "status": "pending"
        },
        {
            "task_id": "task_2",
            "agent_role": "inventory",
            "description": "Check stock availability",
            "status": "pending"
        }
    ],
    "created_at": "2024-01-15T10:30:00Z",
    "estimated_completion": "2024-01-15T10:35:00Z"
}
```

### Get Workflow Status

**Endpoint:**  
`GET /workflows/{workflow_id}`

**Response:**
```json
{
    "workflow_id": "wf_789",
    "name": "Large Order Quote",
    "status": "in_progress",
    "progress": 0.5,
    "current_task": {
        "task_id": "task_3",
        "agent_role": "pricing",
        "description": "Calculate final price with discounts",
        "started_at": "2024-01-15T10:32:00Z"
    },
    "completed_tasks": [
        {
            "task_id": "task_1",
            "agent_role": "sales",
            "result": "Customer requirements confirmed",
            "completed_at": "2024-01-15T10:30:30Z"
        },
        {
            "task_id": "task_2",
            "agent_role": "inventory",
            "result": "Stock confirmed: 1500 units available",
            "completed_at": "2024-01-15T10:31:15Z"
        }
    ],
    "output_data": {
        "quote_id": "QT-2024-001",
        "total_price": 2450.00,
        "currency": "USD",
        "valid_until": "2024-01-22"
    }
}
```

---

## System Endpoints

### Health Check

**Endpoint:**  
`GET /health`

**Response:**
```json
{
    "status": "healthy",
    "timestamp": "2024-01-15T10:30:00Z",
    "services": {
        "database": "healthy",
        "redis": "healthy",
        "qdrant": "healthy",
        "agents": {
            "total": 45,
            "healthy": 44,
            "unhealthy": 1
        }
    },
    "version": "1.0.0"
}
```

### System Metrics

**Endpoint:**  
`GET /metrics`

**Response:**
```json
{
    "timestamp": "2024-01-15T10:30:00Z",
    "period": "last_hour",
    "agent_metrics": {
        "total_messages": 1245,
        "avg_response_time": 2.3,
        "success_rate": 0.98,
        "error_rate": 0.02
    },
    "business_metrics": {
        "quotes_generated": 45,
        "orders_processed": 23,
        "total_sales": 125000.50,
        "customer_satisfaction": 4.7
    },
    "system_metrics": {
        "cpu_usage": 0.45,
        "memory_usage": 0.62,
        "active_connections": 125
    }
}
```

---

## Error Handling

### Error Response Format

```json
{
    "error": {
        "code": "INVALID_REQUEST",
        "message": "The request contains invalid parameters",
        "details": {
            "field": "quantity",
            "issue": "Must be a positive integer"
        },
        "request_id": "req_123456",
        "timestamp": "2024-01-15T10:30:00Z"
    }
}
```

### Common Error Codes

- **400**: Bad Request - Invalid parameters
- **401**: Unauthorized - Missing or invalid authentication
- **403**: Forbidden - Insufficient permissions
- **404**: Not Found - Resource not found
- **429**: Too Many Requests - Rate limit exceeded
- **500**: Internal Server Error - System error
- **503**: Service Unavailable - System maintenance

---

## Rate Limiting

- **Default Limit:** 100 requests per minute per API key
- **Burst Limit:** 150 requests per minute

**Headers:**
- `X-RateLimit-Limit`: Total requests allowed
- `X-RateLimit-Remaining`: Remaining requests
- `X-RateLimit-Reset`: Time when limit resets

---

## WebSocket API

### Connect to Agent Stream

**Endpoint:**  
`ws://localhost:8000/api/v1/ws/agents`

**Connection Parameters:**
- `agent_id`: Your agent identifier
- `token`: JWT authentication token

**Message Format:**
```json
{
    "type": "agent_message",
    "agent_id": "sales_001",
    "content": "Hello, how can I help you?",
    "timestamp": "2024-01-15T10:30:00Z",
    "message_id": "msg_123456"
}
```

---

## Versioning

- API version is included in the URL path: `/api/v1/`
- Breaking changes will result in a new version
- Deprecated versions will be supported for 6 months

---

## SDKs and Clients

- **Python SDK:** `pip install beavers-choice-sdk`
- **JavaScript SDK:** `npm install beavers-choice-client`
- **Postman Collection:** Available in `/docs/postman/`

