import os
import boto3
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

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
        """Update the detected items for a session"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET detected_items = :items, updated_at = :updated_at',
                ExpressionAttributeValues={
                    ':items': detected_items,
                    ':updated_at': datetime.utcnow().isoformat()
                }
            )
            return True
        except Exception as e:
            print(f"Error updating detected items for session {session_id}: {str(e)}")
            return False
    
    def update_session_confirmed_items(self, session_id: str, confirmed_items: List[Dict[str, Any]]) -> bool:
        """Update the confirmed items for a session"""
        try:
            if not self.table:
                raise Exception("DynamoDB table not configured")
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET confirmed_items = :items, updated_at = :updated_at',
                ExpressionAttributeValues={
                    ':items': confirmed_items,
                    ':updated_at': datetime.utcnow().isoformat()
                }
            )
            return True
        except Exception as e:
            print(f"Error updating confirmed items for session {session_id}: {str(e)}")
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
            print(f"Error generating image URL: {str(e)}")
            return f"https://{self.s3_bucket}.s3.amazonaws.com/{object_key}"