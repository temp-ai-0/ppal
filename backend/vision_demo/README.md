# PantryPal - Serverless Monolith POC
A production-ready serverless backend for the PantryPal iOS app that uses computer vision to detect and catalog pantry items from photos. **Status: Fully Operational** with real OpenAI GPT-5 and USDA API integration.

## Architecture

This is a **"serverless monolith"** - a single AWS Lambda function using **AWS Lambda Powertools** that handles all API endpoints. Perfect for rapid POC development while maintaining production-ready observability and native Lambda patterns.

### Core Components

- **AWS Lambda Powertools**: Native logging, metrics, tracing, and event handling (Python 3.9)
- **APIGatewayRestResolver**: Efficient routing with automatic response formatting
- **Pydantic Validation**: Request/response validation integrated with Lambda parser
- **DynamoDB**: Stores `IngestionSession` records with automatic Decimal conversion for floats
- **S3**: Stores uploaded images with presigned URL support and CORS configuration
- **Vision Service**: **OpenAI GPT-5** integration with intelligent fallback to mock data
- **Product Matcher**: **USDA FoodData Central API** integration with confidence scoring

## Workflow

1. **Upload**: iOS app gets presigned S3 URL and uploads image
2. **Detect**: POST `/sessions` starts async vision processing  
3. **Poll**: GET `/sessions/{id}` checks processing status
4. **Confirm**: POST `/sessions/{id}/confirm` finalizes detected items

## Quick Start

### Prerequisites

- AWS CLI configured
- SAM CLI installed  
- Docker (for container builds)

### Build & Test

Follow the detailed guide: **[BUILD_TEST.md](BUILD_TEST.md)**

### Deploy

Follow the deployment guide: **[DEPLOY.md](DEPLOY.md)**

### Test End-to-End

```bash
python3 test_api.py <YOUR_API_GATEWAY_URL>
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/upload-url` | Get presigned S3 upload URL |
| POST | `/sessions` | Create detection session |
| GET | `/sessions/{id}` | Get session status |
| POST | `/sessions/{id}/confirm` | Confirm detected items |

## Data Models

### IngestionSession
```json
{
  "session_id": "uuid",
  "user_id": "uuid", 
  "status": "detecting|matching|awaiting_confirmation|complete",
  "source_image_url": "s3://...",
  "detected_items": [
    {
      "item_id": "uuid",
      "raw_text": "La Croix sparkling water - lime",
      "status": "confirmed",
      "matched_candidates": [
        {
          "product_id": "lacroix-lime-12pk",
          "name": "La Croix Lime Sparkling Water",
          "confidence": 0.95
        }
      ]
    }
  ]
}
```

## Future Scaling

When ready to scale beyond POC:

1. **Extract Services**: Move `vision_service` and `product_matcher` to dedicated Lambda functions
2. **Add Queues**: Use SQS for async processing between services  
3. **Real Database**: Replace mock product data with actual product API
4. **Real VLM**: Integrate OpenAI GPT-4 Vision or Anthropic Claude Vision

The clean modular structure makes this transition seamless.