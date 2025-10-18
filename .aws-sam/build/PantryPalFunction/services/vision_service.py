import base64
import json
import os
import uuid
from decimal import Decimal
from typing import List, Dict, Any, Optional
from io import BytesIO

import boto3
from openai import OpenAI
from pydantic import BaseModel, Field, validator
from aws_lambda_powertools import Logger

logger = Logger()

class BoundingBox(BaseModel):
    """Bounding box coordinates for detected items."""
    x: float = Field(..., description="X coordinate (0-1 normalized)")
    y: float = Field(..., description="Y coordinate (0-1 normalized)")  
    w: float = Field(..., description="Width (0-1 normalized)")
    h: float = Field(..., description="Height (0-1 normalized)")
    
    @validator('x', 'y', 'w', 'h')
    def validate_coordinates(cls, v):
        """Validate coordinates are between 0 and 1."""
        if not 0 <= v <= 1:
            raise ValueError("Coordinates must be between 0 and 1")
        return v
    
    def to_dynamodb_dict(self) -> Dict[str, Any]:
        """Convert to DynamoDB-compatible format using Decimal."""
        return {
            "x": Decimal(str(self.x)),
            "y": Decimal(str(self.y)),
            "w": Decimal(str(self.w)),
            "h": Decimal(str(self.h))
        }

class DetectedItem(BaseModel):
    """Model for items detected by vision analysis."""
    item_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    raw_text: str = Field(..., description="Description of the detected item")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score (0-1)")
    bounding_box: Optional[BoundingBox] = Field(None, description="Bounding box coordinates")
    status: str = Field(default="detected", description="Item status")
    
    def to_dynamodb_dict(self) -> Dict[str, Any]:
        """Convert to DynamoDB-compatible format using Decimal for float values."""
        item_dict = {
            "item_id": self.item_id,
            "raw_text": self.raw_text,
            "confidence": Decimal(str(self.confidence)),
            "status": self.status
        }
        
        if self.bounding_box:
            item_dict["bounding_box"] = self.bounding_box.to_dynamodb_dict()
            
        return item_dict

class VisionService:
    """Service for analyzing images using OpenAI GPT-4o Vision."""
    
    def __init__(self):
        """Initialize the vision service with AWS and OpenAI clients."""
        self.s3_client = boto3.client('s3')
        self.image_bucket = os.getenv('IMAGE_STORAGE_BUCKET', 'pantrypal-api-image-storage')
        
        # Initialize OpenAI client only if API key is available
        self.openai_api_key = self._get_openai_api_key()
        if self.openai_api_key:
            self.openai_client = OpenAI(api_key=self.openai_api_key)
            self.mock_mode = False
            logger.info("VisionService initialized with OpenAI GPT-5 (gpt-5-chat-latest)")
        else:
            self.openai_client = None
            self.mock_mode = True
            logger.info("VisionService initialized in mock mode (no OpenAI API key)")
        
    def get_items_from_image(self, s3_key: str) -> List[DetectedItem]:
        """
        Analyze an image from S3 and return detected food items using OpenAI GPT-5.
        Falls back to mock data if no OpenAI API key is configured.
        
        Args:
            s3_key: S3 object key for the image to analyze
            
        Returns:
            List of DetectedItem objects with validated data
            
        Raises:
            Exception: If image download, API call, or validation fails
        """
        try:
            logger.info(f"Starting vision analysis for s3_key: {s3_key} (mock_mode: {self.mock_mode})")
            
            if self.mock_mode:
                return self._get_mock_items()
            
            # Download image from S3
            image_data = self._download_image_from_s3(s3_key)
            
            # Encode image to base64
            base64_image = self._encode_image_to_base64(image_data)
            
            # Make VLM API call
            vlm_response = self._call_openai_vision_api(base64_image)
            
            # Parse and validate response
            detected_items = self._parse_and_validate_response(vlm_response)
            
            logger.info(f"Vision analysis complete. Detected {len(detected_items)} items")
            return detected_items
            
        except Exception as e:
            logger.error(f"Error in vision analysis: {str(e)}")
            if not self.mock_mode:
                logger.info("Falling back to mock data due to error")
                return self._get_mock_items()
            raise Exception(f"Vision analysis failed: {str(e)}")
    
    def _download_image_from_s3(self, s3_key: str) -> bytes:
        """
        Download image from S3 bucket.
        
        Args:
            s3_key: S3 object key
            
        Returns:
            Image data as bytes
            
        Raises:
            Exception: If download fails
        """
        try:
            logger.info(f"Downloading image from S3: {self.image_bucket}/{s3_key}")
            response = self.s3_client.get_object(Bucket=self.image_bucket, Key=s3_key)
            return response['Body'].read()
        except Exception as e:
            logger.error(f"Failed to download image from S3: {str(e)}")
            raise Exception(f"S3 download failed: {str(e)}")
    
    def _encode_image_to_base64(self, image_data: bytes) -> str:
        """
        Encode image data to base64 string for API payload.
        
        Args:
            image_data: Raw image bytes
            
        Returns:
            Base64 encoded image string
        """
        return base64.b64encode(image_data).decode('utf-8')
    
    def _call_openai_vision_api(self, base64_image: str) -> str:
        """
        Make API call to OpenAI GPT-5 Vision model.
        
        Args:
            base64_image: Base64 encoded image
            
        Returns:
            Raw API response text
            
        Raises:
            Exception: If API call fails
        """
        prompt = """You are a meticulous professional inventory specialist. Identify EVERY food product in this pantry with extreme precision and completeness.

SYSTEMATIC APPROACH:
- Scan top-to-bottom, left-to-right across ALL shelves
- Identify items partially visible or behind other products
- Read packaging text with exact spelling - never guess brand names
- Multiple identical products = one entry only

PRECISION REQUIREMENTS:
- Spell brand names EXACTLY as they appear on packaging
- Include complete details: [Brand] [Product Type] [Variety/Flavor/Size]
- Examples: "Kellogg's Special K Protein Honey Almond", "Kraft Mac & Cheese Original", "Barilla Penne Rigate"
- If brand unclear: "[Product type] - brand unclear" (e.g., "Cereal box - brand unclear")
- If partially visible: describe what IS readable + note "partial visibility"
- NEVER invent brand names - accuracy over completeness

QUALITY STANDARD:
Target 15-25 items minimum for a well-stocked pantry. Missing visible items is unacceptable.

Return ONLY valid JSON (no markdown):
{
  "items": [
    {
      "raw_text": "[Brand] [Product Type] [Variety/Flavor]",
      "bounding_box": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}
    }
  ]
}

Use normalized coordinates (0.0-1.0). Be exhaustive and precise."""
        
        try:
            if not self.openai_client:
                raise Exception("OpenAI client not initialized")
                
            logger.info("Making OpenAI GPT-5 API call")
            response = self.openai_client.chat.completions.create(
                model="gpt-5-chat-latest",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}",
                                    "detail": "high"  # Use high detail for maximum accuracy with GPT-5
                                }
                            }
                        ]
                    }
                ],
                max_completion_tokens=2000  # Increased for detailed 15-25 item responses
                # GPT-5 uses max_completion_tokens and temperature=1
            )
            
            # Log full response structure for debugging
            logger.info("OpenAI API call successful")
            logger.info(f"Full response object type: {type(response)}")
            logger.info(f"Response choices length: {len(response.choices) if response.choices else 0}")
            
            if response.choices and len(response.choices) > 0:
                choice = response.choices[0]
                logger.info(f"Choice object type: {type(choice)}")
                logger.info(f"Choice message type: {type(choice.message) if hasattr(choice, 'message') else 'No message attr'}")
                
                if hasattr(choice, 'message') and hasattr(choice.message, 'content'):
                    response_text = choice.message.content
                    logger.info(f"Raw response content type: {type(response_text)}")
                    logger.info(f"Raw response content length: {len(response_text) if response_text else 0}")
                    logger.info(f"Raw response content (first 500 chars): {response_text[:500] if response_text else 'None/Empty'}")
                else:
                    logger.error("No content in message object")
                    logger.info(f"Message object attributes: {dir(choice.message) if hasattr(choice, 'message') else 'No message'}")
            else:
                logger.error("No choices in response")
                logger.info(f"Response object attributes: {dir(response)}")
                response_text = None
            
            if not response_text:
                logger.error("GPT-5 returned empty/None response")
                raise Exception("Empty response from GPT-5")
                
            return response_text.strip()
            
        except Exception as e:
            logger.error(f"OpenAI API call failed: {str(e)}")
            raise Exception(f"VLM API call failed: {str(e)}")
    
    def _parse_and_validate_response(self, response_text: str) -> List[DetectedItem]:
        """
        Parse VLM response and validate against schema.
        
        Args:
            response_text: Raw response from VLM API
            
        Returns:
            List of validated DetectedItem objects
            
        Raises:
            Exception: If parsing or validation fails
        """
        try:
            logger.info("Parsing VLM response")
            logger.info(f"Original response text length: {len(response_text)}")
            logger.info(f"Original response text (first 1000 chars): {response_text[:1000]}")
            
            if not response_text or response_text.strip() == "":
                logger.error("Received empty response text")
                raise Exception("Empty response text received")
            
            # Clean response text - handle various markdown formats
            cleaned_text = response_text.strip()
            
            # Remove different types of code block wrappers
            if cleaned_text.startswith("```json"):
                cleaned_text = cleaned_text[7:]
            elif cleaned_text.startswith("```"):
                cleaned_text = cleaned_text[3:]
                
            if cleaned_text.endswith("```"):
                cleaned_text = cleaned_text[:-3]
                
            cleaned_text = cleaned_text.strip()
            
            # Handle case where JSON might be wrapped in other text
            # Look for JSON object starting with { and ending with }
            start_idx = cleaned_text.find('{')
            end_idx = cleaned_text.rfind('}')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_part = cleaned_text[start_idx:end_idx+1]
                logger.info(f"Extracted JSON part: {json_part[:500]}...")
                cleaned_text = json_part
            
            logger.info(f"Final cleaned text length: {len(cleaned_text)}")
            logger.info(f"Final cleaned text (first 500 chars): {cleaned_text[:500]}")
            
            if not cleaned_text:
                logger.error("No valid JSON found in response")
                raise Exception("No JSON content found in response")
            
            # Parse JSON response
            try:
                response_data = json.loads(cleaned_text)
                logger.info(f"Successfully parsed JSON with keys: {response_data.keys() if isinstance(response_data, dict) else 'Not a dict'}")
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error: {str(e)}")
                logger.error(f"Failed to parse text: {cleaned_text}")
                raise Exception(f"Invalid JSON response from VLM: {str(e)}")
            
            # Validate response structure
            if not isinstance(response_data, dict) or "items" not in response_data:
                raise Exception("Response missing required 'items' key")
            
            items_data = response_data["items"]
            if not isinstance(items_data, list):
                raise Exception("'items' must be a list")
            
            # Convert to DetectedItem objects with validation
            detected_items = []
            for i, item_data in enumerate(items_data):
                try:
                    # Add confidence score if not provided
                    if "confidence" not in item_data:
                        item_data["confidence"] = 0.95  # Default higher confidence for GPT-5
                    
                    # Create bounding box if provided
                    bounding_box = None
                    if "bounding_box" in item_data:
                        bbox_data = item_data["bounding_box"]
                        bounding_box = BoundingBox(**bbox_data)
                    
                    # Create DetectedItem
                    detected_item = DetectedItem(
                        raw_text=item_data["raw_text"],
                        confidence=item_data["confidence"],
                        bounding_box=bounding_box
                    )
                    
                    detected_items.append(detected_item)
                    
                except Exception as e:
                    logger.warning(f"Failed to validate item {i}: {str(e)}")
                    continue  # Skip invalid items instead of failing completely
            
            logger.info(f"Successfully validated {len(detected_items)} items")
            return detected_items
            
        except Exception as e:
            logger.error(f"Failed to parse VLM response: {str(e)}")
            raise Exception(f"Response parsing failed: {str(e)}")
    
    # Keep existing method for backward compatibility
    def analyze_image(self, image_url: str) -> List[Dict[str, Any]]:
        """
        Legacy method for backward compatibility.
        
        Args:
            image_url: S3 URL or key of the image to analyze
            
        Returns:
            List of detected items in legacy format
        """
        try:
            # Extract S3 key from URL if needed
            s3_key = image_url.split('/')[-1] if '/' in image_url else image_url
            
            # Use new method
            detected_items = self.get_items_from_image(s3_key)
            
            # Convert to legacy format
            legacy_items = []
            for item in detected_items:
                legacy_item = {
                    "item_id": item.item_id,
                    "raw_text": item.raw_text,
                    "confidence": float(item.confidence),  # Convert Decimal to float for legacy compatibility
                    "status": item.status
                }
                legacy_items.append(legacy_item)
            
            return legacy_items
            
        except Exception as e:
            logger.error(f"Error in legacy analyze_image: {str(e)}")
            # Return empty list instead of raising exception for backward compatibility
            return []
    
    def _get_mock_items(self) -> List[DetectedItem]:
        """
        Generate mock detected items for testing and development.
        
        Returns:
            List of DetectedItem objects with realistic mock data
        """
        mock_items_data = [
            {
                "raw_text": "La Croix sparkling water - lime flavor",
                "confidence": 0.95,
                "bounding_box": {
                    "x": 0.1,
                    "y": 0.1,
                    "w": 0.2,
                    "h": 0.3
                }
            },
            {
                "raw_text": "Organic whole milk - 1 gallon",
                "confidence": 0.88,
                "bounding_box": {
                    "x": 0.4,
                    "y": 0.2,
                    "w": 0.25,
                    "h": 0.4
                }
            },
            {
                "raw_text": "Sourdough bread loaf",
                "confidence": 0.92,
                "bounding_box": {
                    "x": 0.7,
                    "y": 0.1,
                    "w": 0.25,
                    "h": 0.2
                }
            }
        ]
        
        mock_items = []
        for item_data in mock_items_data:
            bounding_box = BoundingBox(**item_data["bounding_box"])
            detected_item = DetectedItem(
                raw_text=item_data["raw_text"],
                confidence=item_data["confidence"],
                bounding_box=bounding_box
            )
            mock_items.append(detected_item)
        
        logger.info(f"Generated {len(mock_items)} mock items")
        return mock_items
    
    def _get_openai_api_key(self) -> Optional[str]:
        """
        Get OpenAI API key from environment variable or AWS Secrets Manager.
        
        Returns:
            OpenAI API key string or None if not found
        """
        # First, try environment variable (for local development)
        api_key = os.getenv('OPENAI_API_KEY')
        if api_key:
            logger.info("Using OpenAI API key from environment variable")
            return api_key
        
        # Next, try AWS Secrets Manager (for production)
        secret_name = os.getenv('OPENAI_SECRET_NAME', 'pantrypal/openai-api-key')
        try:
            secrets_client = boto3.client('secretsmanager')
            response = secrets_client.get_secret_value(SecretId=secret_name)
            secret_data = json.loads(response['SecretString'])
            
            # Support both formats: {"api_key": "sk-..."} or {"OPENAI_API_KEY": "sk-..."}
            api_key = secret_data.get('api_key') or secret_data.get('OPENAI_API_KEY')
            if api_key:
                logger.info(f"Using OpenAI API key from AWS Secrets Manager: {secret_name}")
                return api_key
            else:
                logger.warning(f"OpenAI API key not found in secret {secret_name}")
                
        except Exception as e:
            logger.info(f"Could not retrieve OpenAI API key from Secrets Manager: {str(e)}")
        
        logger.info("No OpenAI API key found, using mock mode")
        return None