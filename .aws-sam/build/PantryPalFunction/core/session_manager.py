import os
import boto3
from decimal import Decimal
from typing import Dict, Any, List, Optional, Union
from datetime import datetime, timedelta
from aws_lambda_powertools import Logger

logger = Logger()

class SessionManager:
    def __init__(self):
        self.dynamodb = boto3.resource('dynamodb')
        self.s3_client = boto3.client('s3')
        self.table_name = os.environ.get('INGESTION_SESSION_TABLE')
        self.table = self.dynamodb.Table(self.table_name) if self.table_name else None
        
        # For S3 operations, we'll use a default bucket or create one dynamically
        self.s3_bucket = os.environ.get('IMAGE_STORAGE_BUCKET', 'pantrypal-images-default')
    
    def create_session(self, session_data: Dict[str, Any]) -> bool:
        """Create a new ingestion session in DynamoDB"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            self.table.put_item(Item=session_data)
            return True
        except Exception as e:
            print(f"Error creating session: {str(e)}")
            return False
    
    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a session from DynamoDB"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            response = self.table.get_item(
                Key={'session_id': session_id}
            )
            return response.get('Item')
        except Exception as e:
            print(f"Error getting session {session_id}: {str(e)}")
            return None
    
    def update_session_status(self, session_id: str, status: str) -> bool:
        """Update the status of a session"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET #status = :status, updated_at = :updated_at',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':status': status,
                    ':updated_at': datetime.utcnow().isoformat()
                }
            )
            return True
        except Exception as e:
            print(f"Error updating session status {session_id}: {str(e)}")
            return False
    
    def update_session_detected_items(self, session_id: str, detected_items: List[Dict[str, Any]]) -> bool:
        """Update the detected items for a session with DynamoDB-compatible data"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            # Convert detected items to DynamoDB-compatible format
            dynamodb_items = self._convert_to_dynamodb_format(detected_items)
            
            logger.info(f"Updating detected items for session {session_id}: {len(dynamodb_items)} items")
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET detected_items = :items, updated_at = :updated_at',
                ExpressionAttributeValues={
                    ':items': dynamodb_items,
                    ':updated_at': datetime.utcnow().isoformat()
                }
            )
            return True
        except Exception as e:
            logger.error(f"Error updating detected items for session {session_id}: {str(e)}")
            return False
    
    def update_session_confirmed_items(self, session_id: str, confirmed_items: List[Dict[str, Any]]) -> bool:
        """Update the confirmed items for a session with DynamoDB-compatible data"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            # Convert confirmed items to DynamoDB-compatible format
            dynamodb_items = self._convert_to_dynamodb_format(confirmed_items)
            
            logger.info(f"Updating confirmed items for session {session_id}: {len(dynamodb_items)} items")
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET confirmed_items = :items, updated_at = :updated_at',
                ExpressionAttributeValues={
                    ':items': dynamodb_items,
                    ':updated_at': datetime.utcnow().isoformat()
                }
            )
            return True
        except Exception as e:
            logger.error(f"Error updating confirmed items for session {session_id}: {str(e)}")
            return False
    
    def generate_presigned_upload_url(self, object_key: str, expiration: int = 3600) -> str:
        """Generate a presigned URL for uploading an image to S3"""
        try:
            url = self.s3_client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': self.s3_bucket,
                    'Key': object_key,
                    'ContentType': 'image/jpeg'
                },
                ExpiresIn=expiration
            )
            return url
        except Exception as e:
            print(f"Error generating presigned URL: {str(e)}")
            raise e
    
    def get_image_url(self, object_key: str) -> str:
        """Generate a URL to access an uploaded image"""
        try:
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.s3_bucket,
                    'Key': object_key
                },
                ExpiresIn=3600
            )
            return url
        except Exception as e:
            logger.error(f"Error generating image URL: {str(e)}")
            return f"https://{self.s3_bucket}.s3.amazonaws.com/{object_key}"
    
    def _convert_to_dynamodb_format(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Convert items to DynamoDB-compatible format by converting floats to Decimals.
        
        Args:
            items: List of items with potentially float values
            
        Returns:
            List of items with float values converted to Decimal
        """
        def convert_floats_to_decimals(obj):
            """Recursively convert float values to Decimal for DynamoDB compatibility."""
            if isinstance(obj, dict):
                return {key: convert_floats_to_decimals(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_floats_to_decimals(item) for item in obj]
            elif isinstance(obj, float):
                return Decimal(str(obj))
            else:
                return obj
        
        try:
            converted_items = []
            for item in items:
                converted_item = convert_floats_to_decimals(item)
                converted_items.append(converted_item)
            
            logger.info(f"Converted {len(converted_items)} items to DynamoDB format")
            return converted_items
            
        except Exception as e:
            logger.error(f"Error converting items to DynamoDB format: {str(e)}")
            # Return original items as fallback
            return items