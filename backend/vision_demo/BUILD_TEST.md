# PantryPal - Build & Test Guide

This guide shows how to build and test the PantryPal serverless monolith using **AWS Serverless MCP tools** for consistent, production-ready Lambda functions.

## Prerequisites

- AWS CLI configured with credentials
- Docker installed and running
- AWS SAM CLI installed

## Build Process with MCP Tools

### 1. Container-Based Build

Use the AWS Serverless MCP server for consistent builds:

```python
# MCP Tool: sam_build
mcp__aws-serverless-mcp-server__sam_build(
    project_directory="/Users/nate/Projects/ppal",
    use_container=True
)
```

**Why Container Build?**
- Ensures Python dependencies compile in Lambda runtime environment
- Eliminates "works on my machine" issues
- Handles native dependencies correctly for AWS Lambda

**Build Output:**
```
Build Succeeded
Built Artifacts  : .aws-sam/build
Built Template   : .aws-sam/build/template.yaml
```

## Local Testing with MCP Tools

### 3. Function-Level Testing

Test individual Lambda invocations:

```python
# MCP Tool: sam_local_invoke - Health Check
mcp__aws-serverless-mcp-server__sam_local_invoke(
    project_directory="/Users/nate/Projects/ppal",
    resource_name="PantryPalFunction",
    event_file="/Users/nate/Projects/ppal/test-events/health-check.json"
)
```

**Expected Health Check Response:**
```json
{
  "statusCode": 200,
  "body": "{\"status\":\"healthy\",\"timestamp\":\"2025-09-17T01:40:31.299349\",\"services\":{\"dynamodb\":\"healthy\",\"s3\":\"healthy\"}}",
  "multiValueHeaders": {
    "Content-Type": ["application/json"]
  }
}
```

### 4. Session Creation Testing

```python
# MCP Tool: sam_local_invoke - Session Creation
mcp__aws-serverless-mcp-server__sam_local_invoke(
    project_directory="/Users/nate/Projects/ppal",
    resource_name="PantryPalFunction",
    event_file="/Users/nate/Projects/ppal/test-events/create-session.json"
)
```

**Test Event Format:**
```json
{
  "httpMethod": "POST",
  "path": "/sessions",
  "headers": {"Content-Type": "application/json"},
  "body": "{\"user_id\": \"test-user-123\", \"image_url\": \"s3://test-bucket/test-image.jpg\"}",
  "requestContext": {
    "requestId": "test-request-id",
    "stage": "test"
  }
}
```

### 5. Observability Testing

**Structured Logging Output:**
```json
{
  "level": "INFO",
  "location": "create_session:147",
  "message": "Session creation requested",
  "timestamp": "2025-09-17T01:40:40.604+0000",
  "correlation_id": "test-request-id",
  "function_name": "PantryPalFunction"
}
```

**CloudWatch Metrics (EMF Format):**
```json
{
  "_aws": {
    "Timestamp": 1758073241056,
    "CloudWatchMetrics": [{
      "Namespace": "PantryPal",
      "Metrics": [{"Name": "SessionCreated", "Unit": "Count"}]
    }]
  },
  "SessionCreated": [1.0]
}
```

**⚠️ Critical**: Initialize metrics with `Metrics(namespace="PantryPal")` to avoid schema validation errors

## Test Events

Create test events in `test-events/` directory:

### Health Check Event
```bash
# test-events/health-check.json
{
  "httpMethod": "GET",
  "path": "/health",
  "headers": {"Content-Type": "application/json"},
  "requestContext": {"requestId": "test-request-id"}
}
```

### Session Creation Event
```bash
# test-events/create-session.json
{
  "httpMethod": "POST", 
  "path": "/sessions",
  "body": "{\"user_id\": \"test-user-123\", \"image_url\": \"s3://test-bucket/test-image.jpg\"}"
}
```

## Validation Testing

### Lambda Powertools Integration
- ✅ APIGatewayRestResolver handles routing
- ✅ Pydantic validates request/response models
- ✅ Structured logging with correlation IDs
- ✅ Custom metrics in PantryPal namespace
- ✅ X-Ray tracing captures performance

### Error Handling
- ✅ Proper HTTP status codes (400, 404, 500)
- ✅ Validation errors return structured responses
- ✅ Unhandled exceptions logged with context
- ✅ Metrics track error rates

## Local Development Workflow

1. **Make Code Changes**
2. **Build**: `sam_build(use_container=True)`
3. **Test**: `sam_local_invoke()` with various event files
4. **Validate**: Check logs for proper structure and metrics
5. **Iterate**: Repeat until ready for deployment

## Local Development Workflow

1. **Make Code Changes**
2. **Build**: `sam_build(use_container=True, parallel=True)`
3. **Test**: `sam_local_invoke()` with test events
4. **Validate**: Check logs for structure and metrics
5. **Debug**: DynamoDB errors expected locally (Float→Decimal conversion needed for production)

## Next Steps

Once local testing passes, proceed to `DEPLOY.md` for AWS deployment using MCP tools.