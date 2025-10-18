import json
import os
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.event_handler import APIGatewayRestResolver
from aws_lambda_powertools.event_handler.exceptions import BadRequestError, InternalServerError, NotFoundError
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.parser import parse
from aws_lambda_powertools.utilities.typing import LambdaContext
from pydantic import BaseModel, ValidationError

from core.session_manager import SessionManager
from services.vision_service import VisionService
from services.product_matcher import ProductMatcher

# Initialize AWS Lambda Powertools
logger = Logger()
tracer = Tracer()
metrics = Metrics(namespace="PantryPal")

# Initialize API Gateway resolver
app = APIGatewayRestResolver()

# Initialize services
session_manager = SessionManager()
vision_service = VisionService()
product_matcher = ProductMatcher()

# Pydantic models for request/response validation
class CreateSessionRequest(BaseModel):
    user_id: str
    image_url: str

class CreateSessionResponse(BaseModel):
    session_id: str
    status: str

class GetSessionResponse(BaseModel):
    session_id: str
    user_id: str
    status: str
    source_image_url: Optional[str] = None
    detected_items: List[Dict[str, Any]] = []
    created_at: str

class PresignedUrlRequest(BaseModel):
    user_id: str
    file_extension: str = "jpg"

class PresignedUrlResponse(BaseModel):
    upload_url: str
    image_key: str

class ConfirmSessionRequest(BaseModel):
    confirmed_items: List[Dict[str, Any]]

@app.get("/")
@tracer.capture_method
def root():
    """Health check endpoint"""
    logger.info("Root endpoint accessed")
    metrics.add_metric(name="RootEndpointHit", unit=MetricUnit.Count, value=1)
    
    return {
        "message": "PantryPal API - Serverless Monolith", 
        "version": "2.0.0",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/health")
@tracer.capture_method
def health():
    """Detailed health check"""
    logger.info("Health check requested")
    metrics.add_metric(name="HealthCheck", unit=MetricUnit.Count, value=1)
    
    # Test basic service connectivity
    health_status = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "services": {
            "dynamodb": "unknown",
            "s3": "unknown"
        }
    }
    
    try:
        # Test DynamoDB connectivity
        if session_manager.table:
            health_status["services"]["dynamodb"] = "healthy"
        
        # Test S3 connectivity  
        if session_manager.s3_client:
            health_status["services"]["s3"] = "healthy"
            
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        health_status["status"] = "degraded"
    
    return health_status

@app.post("/upload-url")
@tracer.capture_method
def get_presigned_url():
    """Generate presigned URL for image upload"""
    logger.info("Presigned URL requested")
    
    try:
        # Parse and validate request
        request_data = parse(app.current_event.body, model=PresignedUrlRequest)
        
        logger.info(f"Generating presigned URL for user: {request_data.user_id}")
        
        # Generate unique key for the image
        image_key = f"uploads/{request_data.user_id}/{uuid.uuid4()}.{request_data.file_extension}"
        
        # Generate presigned URL for S3 upload
        upload_url = session_manager.generate_presigned_upload_url(image_key)
        
        metrics.add_metric(name="PresignedUrlGenerated", unit=MetricUnit.Count, value=1)
        
        response = PresignedUrlResponse(
            upload_url=upload_url,
            image_key=image_key
        )
        
        return response.dict()
        
    except ValidationError as e:
        logger.error(f"Validation error in presigned URL request: {str(e)}")
        metrics.add_metric(name="ValidationError", unit=MetricUnit.Count, value=1)
        raise BadRequestError(f"Invalid request: {str(e)}")
    
    except Exception as e:
        logger.error(f"Error generating presigned URL: {str(e)}")
        metrics.add_metric(name="PresignedUrlError", unit=MetricUnit.Count, value=1)
        raise InternalServerError(f"Failed to generate upload URL: {str(e)}")

@app.post("/sessions")
@tracer.capture_method
def create_session():
    """Create a new detection session"""
    logger.info("Session creation requested")
    
    try:
        # Parse and validate request
        request_data = parse(app.current_event.body, model=CreateSessionRequest)
        
        logger.info(f"Creating session for user: {request_data.user_id}")
        
        # Create new session
        session_id = str(uuid.uuid4())
        session_data = {
            "session_id": session_id,
            "user_id": request_data.user_id,
            "status": "detecting",
            "source_image_url": request_data.image_url,
            "created_at": datetime.utcnow().isoformat(),
            "detected_items": []
        }
        
        # Save session to DynamoDB
        success = session_manager.create_session(session_data)
        if not success:
            raise InternalServerError("Failed to create session")
        
        # Start background processing
        start_background_processing(session_id, request_data.image_url)
        
        metrics.add_metric(name="SessionCreated", unit=MetricUnit.Count, value=1)
        
        response = CreateSessionResponse(
            session_id=session_id,
            status="detecting"
        )
        
        logger.info(f"Session created successfully: {session_id}")
        return response.dict()
        
    except ValidationError as e:
        logger.error(f"Validation error in session creation: {str(e)}")
        metrics.add_metric(name="ValidationError", unit=MetricUnit.Count, value=1)
        raise BadRequestError(f"Invalid request: {str(e)}")
    
    except Exception as e:
        logger.error(f"Error creating session: {str(e)}")
        metrics.add_metric(name="SessionCreationError", unit=MetricUnit.Count, value=1)
        raise InternalServerError(f"Failed to create session: {str(e)}")

@app.get("/sessions/<session_id>")
@tracer.capture_method
def get_session(session_id: str):
    """Get session status and results"""
    logger.info(f"Session status requested: {session_id}")
    
    try:
        session_data = session_manager.get_session(session_id)
        if not session_data:
            logger.warning(f"Session not found: {session_id}")
            metrics.add_metric(name="SessionNotFound", unit=MetricUnit.Count, value=1)
            raise NotFoundError("Session not found")
        
        metrics.add_metric(name="SessionRetrieved", unit=MetricUnit.Count, value=1)
        
        # Validate response data
        response = GetSessionResponse(**session_data)
        return response.dict()
        
    except NotFoundError:
        raise
    except Exception as e:
        logger.error(f"Error retrieving session {session_id}: {str(e)}")
        metrics.add_metric(name="SessionRetrievalError", unit=MetricUnit.Count, value=1)
        raise InternalServerError(f"Failed to retrieve session: {str(e)}")

@app.post("/sessions/<session_id>/confirm")
@tracer.capture_method
def confirm_session(session_id: str):
    """Confirm detected items and finalize session"""
    logger.info(f"Session confirmation requested: {session_id}")
    
    try:
        # Parse and validate request
        request_data = parse(app.current_event.body, model=ConfirmSessionRequest)
        
        logger.info(f"Confirming {len(request_data.confirmed_items)} items for session: {session_id}")
        
        # Update session with confirmed items
        success = session_manager.update_session_status(session_id, "complete")
        if not success:
            raise InternalServerError("Failed to update session status")
        
        success = session_manager.update_session_confirmed_items(session_id, request_data.confirmed_items)
        if not success:
            raise InternalServerError("Failed to update confirmed items")
        
        metrics.add_metric(name="SessionConfirmed", unit=MetricUnit.Count, value=1)
        metrics.add_metric(name="ItemsConfirmed", unit=MetricUnit.Count, value=len(request_data.confirmed_items))
        
        logger.info(f"Session confirmed successfully: {session_id}")
        return {"status": "success", "message": "Items confirmed and added to pantry"}
        
    except ValidationError as e:
        logger.error(f"Validation error in session confirmation: {str(e)}")
        metrics.add_metric(name="ValidationError", unit=MetricUnit.Count, value=1)
        raise BadRequestError(f"Invalid request: {str(e)}")
    
    except Exception as e:
        logger.error(f"Error confirming session {session_id}: {str(e)}")
        metrics.add_metric(name="SessionConfirmationError", unit=MetricUnit.Count, value=1)
        raise InternalServerError(f"Failed to confirm session: {str(e)}")

@tracer.capture_method
def start_background_processing(session_id: str, image_url: str):
    """
    Start the background processing workflow.
    For this POC, we'll process synchronously but update status incrementally.
    """
    logger.info(f"Starting background processing for session: {session_id}")
    
    try:
        # Step 1: Call vision service
        logger.info(f"Starting vision analysis for session: {session_id}")
        session_manager.update_session_status(session_id, "detecting")
        
        # Extract S3 key from image URL if needed
        s3_key = image_url.split('/')[-1] if '/' in image_url else image_url
        
        # Use new get_items_from_image method with DynamoDB-compatible data
        detected_items_models = vision_service.get_items_from_image(s3_key)
        
        # Convert to DynamoDB-compatible format
        detected_items = [item.to_dynamodb_dict() for item in detected_items_models]
        
        logger.info(f"Vision analysis complete. Detected {len(detected_items)} items for session: {session_id}")
        
        # Update session with detected items (now DynamoDB-compatible)
        session_manager.update_session_detected_items(session_id, detected_items)
        
        # Step 2: Match products
        logger.info(f"Starting product matching for session: {session_id}")
        session_manager.update_session_status(session_id, "matching")
        
        total_matches = 0
        for item in detected_items:
            # Use new USDA API integration
            candidate_objects = product_matcher.find_product_candidates(item["raw_text"])
            # Convert MatchedCandidate objects to dict format for storage
            candidates = [candidate.to_dict() for candidate in candidate_objects]
            item["matched_candidates"] = candidates
            item["status"] = "confirmed" if candidates else "unmatched"
            total_matches += len(candidates)
        
        logger.info(f"Product matching complete. Found {total_matches} total candidates for session: {session_id}")
        
        # Step 3: Final update
        session_manager.update_session_detected_items(session_id, detected_items)
        session_manager.update_session_status(session_id, "awaiting_confirmation")
        
        # Add metrics
        metrics.add_metric(name="ItemsDetected", unit=MetricUnit.Count, value=len(detected_items))
        metrics.add_metric(name="ProductCandidatesFound", unit=MetricUnit.Count, value=total_matches)
        metrics.add_metric(name="BackgroundProcessingSuccess", unit=MetricUnit.Count, value=1)
        
        logger.info(f"Background processing completed successfully for session: {session_id}")
        
    except Exception as e:
        # Update session with error status
        logger.error(f"Background processing error for session {session_id}: {str(e)}")
        session_manager.update_session_status(session_id, "error")
        metrics.add_metric(name="BackgroundProcessingError", unit=MetricUnit.Count, value=1)
        raise

@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_REST)
@tracer.capture_lambda_handler
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: Dict[str, Any], context: LambdaContext) -> Dict[str, Any]:
    """AWS Lambda handler function using Powertools"""
    logger.info("Lambda function invoked", extra={"event": event})
    
    try:
        return app.resolve(event, context)
    except Exception as e:
        logger.exception("Unhandled error in Lambda function")
        metrics.add_metric(name="UnhandledError", unit=MetricUnit.Count, value=1)
        raise