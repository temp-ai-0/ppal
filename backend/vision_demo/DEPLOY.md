# PantryPal - Deployment Guide

Complete deployment process using **AWS Serverless MCP tools** for production-ready serverless deployment with proper observability and monitoring.

## Prerequisites

- Complete `BUILD_TEST.md` successfully
- AWS CLI configured with deployment permissions
- Docker running for container builds

## Deployment Process with MCP Tools

### 1. Build for Production

First, ensure clean production build:

```python
# MCP Tool: sam_build
mcp__aws-serverless-mcp-server__sam_build(
    project_directory="/Users/nate/Projects/ppal",
    use_container=True,
    parallel=True
)
```

**Production Build Features:**
- Container isolation ensures Lambda runtime compatibility
- Parallel builds for faster packaging
- Dependencies optimized for cold start performance

### 2. Deploy to AWS

Use guided deployment for first-time setup:

```python
# MCP Tool: sam_deploy (First deployment)
mcp__aws-serverless-mcp-server__sam_deploy(
    application_name="pantrypal-api",
    project_directory="/Users/nate/Projects/ppal",
    region="us-east-2",  # Choose your region
    capabilities=["CAPABILITY_IAM"],
    resolve_s3=True  # Auto-creates deployment bucket
)
```

**✅ Deployment Success Indicators:**
- All CloudFormation resources `CREATE_COMPLETE`
- Stack outputs show API Gateway URL, S3 bucket, DynamoDB table
- Auto-S3 bucket creation simplifies first deployment
- Regional deployment (us-east-2) works seamlessly

### 3. Deployment Outputs

**AWS Resources Created:**

```yaml
# Lambda Function
PantryPalFunction:
  Type: AWS::Serverless::Function
  Properties:
    FunctionName: pantrypal-stack-api
    Runtime: python3.9
    MemorySize: 1024
    Timeout: 900  # 15 minutes for image processing
```

```yaml
# DynamoDB Table  
IngestionSessionTable:
  Type: AWS::DynamoDB::Table
  Properties:
    TableName: pantrypal-stack-ingestion-sessions
    BillingMode: PAY_PER_REQUEST  # Scales automatically
```

```yaml
# S3 Bucket
ImageStorageBucket:
  Type: AWS::S3::Bucket
  Properties:
    BucketName: pantrypal-stack-image-storage
    CorsConfiguration: # Enabled for direct client uploads
```

### 4. Retrieve Deployment Information

After successful deployment, get endpoints:

```bash
# Stack Outputs
PantryPalApi: https://abc123.execute-api.us-east-1.amazonaws.com/Prod/
ImageStorageBucket: pantrypal-stack-image-storage
IngestionSessionTable: pantrypal-stack-ingestion-sessions
```

### 5. Post-Deployment Verification

Test deployed endpoints directly:

```bash
# Test health endpoint
curl https://your-api-url.execute-api.us-east-2.amazonaws.com/Prod/health

# Test presigned URL generation  
curl -X POST https://your-api-url/Prod/upload-url \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test-user", "file_extension": "jpg"}'

# Test session creation
curl -X POST https://your-api-url/Prod/sessions \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test-user", "image_url": "s3://bucket/test.jpg"}'
```

**Verified Test Results:**
1. ✅ Health check: Service connectivity verified
2. ✅ Presigned URLs: S3 upload URLs generated successfully  
3. ✅ Session creation: Background processing (3 items detected, 5 candidates found)
4. ✅ CloudWatch logs: Structured JSON with correlation IDs
5. ✅ Custom metrics: `SessionCreated`, `ItemsDetected`, `BackgroundProcessingSuccess`

## Monitoring & Observability

### CloudWatch Logs

View structured logs with correlation IDs:

```python
# MCP Tool: sam_logs
mcp__aws-serverless-mcp-server__sam_logs(
    stack_name="pantrypal-stack",
    resource_name="PantryPalFunction",
    start_time="5mins ago"
)
```

**Log Structure:**
```json
{
  "level": "INFO",
  "location": "create_session:153", 
  "message": "Creating session for user: test-user-123",
  "timestamp": "2025-09-17T01:40:40.606+0000",
  "correlation_id": "abc-123-def",
  "function_name": "pantrypal-stack-api"
}
```

### CloudWatch Metrics

Monitor custom metrics in `PantryPal` namespace:

```python
# MCP Tool: get_metrics  
mcp__aws-serverless-mcp-server__get_metrics(
    project_name="pantrypal-api",
    resources=["lambda", "apiGateway"],
    region="us-east-2"
)
```

**Verified Working Metrics:**
- `SessionCreated`: New detection sessions  
- `ItemsDetected`: Vision analysis results (3 items detected)
- `ProductCandidatesFound`: Product matching success (5 candidates found)
- `BackgroundProcessingSuccess`: End-to-end workflow completion
- `ColdStart`: Lambda performance monitoring

### X-Ray Tracing

Distributed tracing captures:
- API Gateway → Lambda latency
- DynamoDB operation performance  
- S3 presigned URL generation time
- Vision service processing duration
- Product matching algorithm performance

## Production Configuration

### Environment Variables (Auto-configured)
```bash
INGESTION_SESSION_TABLE=pantrypal-stack-ingestion-sessions
IMAGE_STORAGE_BUCKET=pantrypal-stack-image-storage
```

### IAM Permissions (Auto-created)
- DynamoDB: Read/Write to session table
- S3: Read/Write to image bucket
- CloudWatch: Logs and metrics publishing
- X-Ray: Trace data publishing

## Scaling Considerations

**Current Capacity:**
- Lambda: 1000 concurrent executions (default)
- DynamoDB: Scales automatically with pay-per-request
- S3: Unlimited storage
- API Gateway: 10,000 requests/second default

**Cost Optimization:**
- Pay only for actual usage
- Lambda scales to zero when idle
- DynamoDB charges per request
- S3 charges per storage and transfer

## Subsequent Deployments

After initial setup, use streamlined deployment:

```python
# MCP Tool: sam_deploy (Updates)
mcp__aws-serverless-mcp-server__sam_deploy(
    application_name="pantrypal-api", 
    project_directory="/Users/nate/Projects/ppal"
    # Uses saved configuration from samconfig.toml
)
```

## Custom Domain Setup (Optional)

For production API with custom domain:

```python
# MCP Tool: configure_domain
mcp__aws-serverless-mcp-server__configure_domain(
    project_name="pantrypal-stack",
    domain_name="api.pantrypal.com",  # Your domain
    create_certificate=True,
    create_route53_record=True
)
```

## Cleanup

Remove all AWS resources:

```bash
sam delete --stack-name pantrypal-stack
```

**Resources Deleted:**
- Lambda function and execution role
- DynamoDB table and data
- S3 bucket (if empty)
- API Gateway and logs
- CloudWatch log groups
- X-Ray traces (automatically expire)

## Next Steps

1. **iOS Integration**: Use your API Gateway URL from deployment outputs
2. **Data Types**: Convert Float confidence scores to Decimal for DynamoDB compatibility  
3. **Real VLM**: Replace mock vision service with OpenAI/Anthropic API
4. **Production Monitoring**: Set up CloudWatch alarms for error rates and latency
5. **Scaling**: Break out vision/matching services when ready for production load