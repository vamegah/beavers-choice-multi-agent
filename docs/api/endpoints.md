# API Endpoints Reference

## Overview

This document provides a detailed reference for all API endpoints in the Beaver's Choice Multi-Agent System. Each endpoint includes URL, method, parameters, request/response examples, and usage notes.

---

## Base Information

**Base URLs:**

- **Production:** `https://api.beaverschoice.com/api/v1`
- **Development:** `http://localhost:8000/api/v1`
- **Staging:** `https://staging-api.beaverschoice.com/api/v1`

**Authentication:**  
All endpoints require authentication unless noted as public. Supported methods:

- **Bearer Token (Recommended):**
    ```
    Authorization: Bearer {jwt_token}
    ```
- **API Key (Service-to-service):**
    ```
    X-API-Key: {api_key}
    ```
- **OAuth2 (Machine-to-machine):**
    ```
    Authorization: Bearer {access_token}
    ```

**Common Headers:**
```http
Content-Type: application/json
Accept: application/json
X-Request-ID: {unique_request_id}
X-Correlation-ID: {correlation_id}
User-Agent: {client_identifier}
```

---

## Authentication Endpoints

### Get Authentication Token

**POST** `/auth/token`  
Exchange credentials for JWT token.

**Request Body (Password Grant):**
```json
{
    "grant_type": "password",
    "username": "agent_user",
    "password": "secure_password",
    "agent_id": "agent_123",
    "scope": "agents:read agents:write"
}
```
**Request Body (Client Credentials):**
```json
{
    "grant_type": "client_credentials",
    "client_id": "service_client",
    "client_secret": "client_secret",
    "scope": "system:monitor"
}
```
**Response:**
```json
{
    "data": {
        "access_token": "...",
        "token_type": "bearer",
        "expires_in": 3600,
        "refresh_token": "refresh_token_here",
        "scope": "agents:read agents:write",
        "agent_id": "agent_123"
    }
}
```
**Error Responses:**  
- 400 Bad Request: Invalid grant type or missing parameters  
- 401 Unauthorized: Invalid credentials  
- 403 Forbidden: Insufficient permissions

**Usage Notes:**
- Tokens expire after 1 hour
- Use refresh token to obtain new access token
- Include `agent_id` when authenticating as an agent

---

### Refresh Token

**POST** `/auth/token/refresh`  
Refresh expired access token.

**Request Body:**
```json
{
    "grant_type": "refresh_token",
    "refresh_token": "refresh_token_here"
}
```
_Response is the same as the token endpoint._

**Error Responses:**  
- 400 Bad Request: Invalid refresh token  
- 401 Unauthorized: Refresh token expired or invalid

---

### Revoke Token

**POST** `/auth/token/revoke`  
Revoke access token.

**Request Body:**
```json
{
    "token": "access_token_here",
    "token_type_hint": "access_token"
}
```
**Response:**
```json
{
    "data": {
        "revoked": true,
        "timestamp": "2024-01-15T10:30:00Z"
    }
}
```

---

### Get API Key

**POST** `/auth/api-keys`  
Generate new API key for service account.

**Request Body:**
```json
{
    "name": "Inventory Service",
    "description": "API key for inventory management service",
    "permissions": ["inventory:read", "inventory:write"],
    "expires_in": 2592000
}
```
**Response:**
```json
{
    "data": {
        "api_key": "sk_live_abc123def456",
        "name": "Inventory Service",
        "permissions": ["inventory:read", "inventory:write"],
        "created_at": "2024-01-15T10:30:00Z",
        "expires_at": "2024-02-14T10:30:00Z",
        "warning": "Store this key securely. It will not be shown again."
    }
}
```
**Error Responses:**  
- 403 Forbidden: Insufficient permissions to create API key

---

## Agent Management Endpoints

### List Agents

**GET** `/agents`  
Retrieve list of all agents with filtering and pagination.

**Query Parameters:**

| Parameter      | Type     | Required | Default      | Description                                 |
| -------------- | -------- | -------- | ------------ | ------------------------------------------- |
| status         | string   | No       | -            | Filter by status (active, inactive, etc.)   |
| type           | string   | No       | -            | Filter by agent type                        |
| capability     | string   | No       | -            | Filter by capability                        |
| created_after  | datetime | No       | -            | Filter agents created after timestamp       |
| updated_after  | datetime | No       | -            | Filter agents updated after timestamp       |
| page           | integer  | No       | 1            | Page number for pagination                  |
| page_size      | integer  | No       | 20           | Number of agents per page                   |
| sort           | string   | No       | created_at:desc | Sort field and direction                  |

**Response:**  
See example JSON in the original document.

**Usage Notes:**
- Use pagination for large result sets
- Combine filters for more specific queries
- Sort by multiple fields: `sort=status:asc,created_at:desc`

---

### Get Agent

**GET** `/agents/{agent_id}`  
Retrieve detailed information about a specific agent.

**Path Parameters:**

| Parameter | Type   | Required | Description                  |
| --------- | ------ | -------- | ---------------------------- |
| agent_id  | string | Yes      | Unique identifier of the agent |

**Response:**  
See example JSON in the original document.

---

### Create Agent

**POST** `/agents`  
Create a new agent instance.

**Request Body:**  
See example JSON in the original document.

**Usage Notes:**
- Agent will be in `initializing` status after creation
- Use the configure endpoint to complete setup
- Activation may require additional configuration

---

### Update Agent

**PUT** `/agents/{agent_id}`  
Update agent configuration and properties.

**Request Body:**  
See example JSON in the original document.

---

### Delete Agent

**DELETE** `/agents/{agent_id}`  
Remove an agent from the system.

**Query Parameters:**

| Parameter | Type    | Required | Default | Description                                 |
| --------- | ------- | -------- | ------- | ------------------------------------------- |
| force     | boolean | No       | false   | Force deletion even if agent is active      |
| archive   | boolean | No       | true    | Archive agent data instead of permanent deletion |

**Usage Notes:**
- By default, agents are archived and can be restored
- Set `force=true` to delete active agents
- Set `archive=false` for permanent deletion (irreversible)

---

### Execute Agent Task

**POST** `/agents/{agent_id}/execute`  
Execute a specific task with the agent.

**Request Body:**  
See example JSON in the original document.

---

### Get Agent Status

**GET** `/agents/{agent_id}/status`  
Get current status and health of an agent.

**Query Parameters:**

| Parameter | Type    | Required | Default | Description                                 |
| --------- | ------- | -------- | ------- | ------------------------------------------- |
| detailed  | boolean | No       | false   | Include detailed health metrics             |
| history   | integer | No       | 0       | Number of status history entries to include |

---

## Workflow Management Endpoints

### List Workflows

**GET** `/workflows`  
Retrieve list of workflows with filtering and pagination.

**Query Parameters:**  
See table in the original document.

---

### Create Workflow

**POST** `/workflows`  
Create a new workflow instance.

**Request Body:**  
See example JSON in the original document.

---

### Get Workflow Details

**GET** `/workflows/{workflow_id}`  
Get detailed information about a workflow.

**Query Parameters:**  
See table in the original document.

---

### Execute Workflow

**POST** `/workflows/{workflow_id}/execute`  
Start or resume workflow execution.

**Request Body:**  
See example JSON in the original document.

---

### Update Workflow

**PATCH** `/workflows/{workflow_id}`  
Update workflow properties and state.

**Request Body:**  
See example JSON in the original document.

---

### Cancel Workflow

**POST** `/workflows/{workflow_id}/cancel`  
Cancel an active workflow.

**Request Body:**  
See example JSON in the original document.

---

## Message Processing Endpoints

### Send Message

**POST** `/messages`  
Send a message to the system for processing.

**Request Body:**  
See example JSON in the original document.

---

### Get Message Status

**GET** `/messages/{message_id}`  
Get current status of a message.

---

### Get Message Response

**GET** `/messages/{message_id}/response`  
Get the response for a processed message.

**Query Parameters:**

| Parameter | Type    | Required | Default | Description                                 |
| --------- | ------- | -------- | ------- | ------------------------------------------- |
| wait      | boolean | No       | false   | Wait for response if not ready              |
| timeout   | integer | No       | 30      | Timeout in seconds when waiting             |

---

## State Management Endpoints

### Get State

**GET** `/state/{category}/{entity_id}`  
Retrieve state data for a specific entity.

**Query Parameters:**  
See table in the original document.

---

### Set State

**PUT** `/state/{category}/{entity_id}`  
Create or replace state data.

**Request Body:**  
See example JSON in the original document.

---

### Update State (Partial)

**PATCH** `/state/{category}/{entity_id}`  
Update specific fields in state data.

**Request Body:**  
See example JSON in the original document.

---

## Monitoring & Analytics Endpoints

### System Health

**GET** `/health`  
Get overall system health status.

**Query Parameters:**  
See table in the original document.

---

### Get Metrics

**GET** `/metrics`  
Get system metrics for specified period.

**Query Parameters:**  
See table in the original document.

---

### Get Performance Metrics

**GET** `/metrics/performance`  
Get detailed performance metrics.

**Query Parameters:**  
See table in the original document.

---

## WebSocket Endpoints

### WebSocket Connection

**WebSocket:** `wss://api.beaverschoice.com/api/v1/ws`  
Real-time updates via WebSocket.

- **Authentication:** Include token in query string or first message.
- **Connection URL:**  
    ```
    wss://api.beaverschoice.com/api/v1/ws?token={jwt_token}
    ```
- **Initial Handshake Message:**  
    See example JSON in the original document.

---

### Subscribe to Channels

**WebSocket Message:**  
See example JSON in the original document.

---

### Real-time Updates

- **Agent Status Update**
- **Workflow Progress Update**
- **Task Completion Notification**
- **System Alert**

See example JSONs in the original document.

---

## Batch Operations

### Batch Agent Tasks

**POST** `/batch/agents/tasks`  
Execute multiple agent tasks in batch.

**Request Body:**  
See example JSON in the original document.

---

### Batch Workflow Creation

**POST** `/batch/workflows`  
Create multiple workflows in batch.

**Request Body:**  
See example JSON in the original document.

---

## Utility Endpoints

### Echo Test

**GET/POST** `/test/echo`  
Echo back request data for testing.

---

### Simulate Delay

**GET/POST** `/test/delay/{milliseconds}`  
Simulate delayed response for testing.

---

### Generate Error

**GET** `/test/error/{code}`  
Generate specific error response for testing.

---

## Rate Limiting Information

### Check Rate Limits

**GET** `/rate-limits`  
Get current rate limit status for authenticated client.

---

## Webhook Management

### List Webhooks

**GET** `/webhooks`  
List registered webhooks for authenticated client.

---

### Create Webhook

**POST** `/webhooks`  
Register a new webhook.

**Request Body:**  
See example JSON in the original document.

---

### Test Webhook

**POST** `/webhooks/{webhook_id}/test`  
Send test event to webhook.

---

## Conclusion

This endpoints reference provides comprehensive documentation for all API interactions with the Beaver's Choice Multi-Agent System.

**Key features:**
- Comprehensive coverage of system capabilities via RESTful API
- Consistent request/response patterns
- Detailed documentation with parameters, examples, and error cases
- Real-time support via WebSocket endpoints
- Batch operations for efficient bulk processing
- Built-in endpoints for testing and validation

For implementation details and client libraries, refer to the SDK documentation and code examples.
