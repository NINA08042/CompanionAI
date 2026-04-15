from pymongo.collection import Collection
from typing import Optional, List, Dict, Any
from datetime import datetime
from bson.objectid import ObjectId
from ..database import get_collection

class Message:
    """Message model class"""
    
    def __init__(self):
        self.collection: Collection = get_collection('messages')
    
    def create_message(self, conversation_id: ObjectId, role: str, content: str) -> Dict[str, Any]:
        """Create a new message"""
        message_data = {
            'conversation_id': conversation_id,
            'role': role,  # 'user' or 'assistant'
            'content': content,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
            'tokens': None,  # Optional: store token count
            'status': 'completed'  # 'pending', 'in_progress', 'completed', 'error'
        }
        
        # Insert message data
        result = self.collection.insert_one(message_data)
        
        # Return the created message
        return self.get_message_by_id(result.inserted_id)
    
    def get_message_by_id(self, message_id: ObjectId) -> Optional[Dict[str, Any]]:
        """Get message by ID"""
        return self.collection.find_one({'_id': message_id})
    
    def get_messages_by_conversation_id(self, conversation_id: ObjectId) -> List[Dict[str, Any]]:
        """Get all messages in a conversation"""
        return list(
            self.collection.find({'conversation_id': conversation_id})
            .sort('created_at', 1)  # Sort by creation time ascending
        )
    
    def update_message(self, message_id: ObjectId, **kwargs) -> bool:
        """Update message"""
        update_data = {'updated_at': datetime.utcnow()}
        update_data.update(kwargs)
        
        result = self.collection.update_one(
            {'_id': message_id},
            {'$set': update_data}
        )
        return result.modified_count > 0
    
    def update_message_status(self, message_id: ObjectId, status: str) -> bool:
        """Update message status"""
        return self.update_message(message_id, status=status)
    
    def update_message_content(self, message_id: ObjectId, content: str) -> bool:
        """Update message content"""
        return self.update_message(message_id, content=content)
    
    def count_messages_by_conversation(self, conversation_id: ObjectId) -> int:
        """Count messages in a conversation"""
        return self.collection.count_documents({'conversation_id': conversation_id})