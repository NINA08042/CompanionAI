from pymongo.collection import Collection
from typing import Optional, List, Dict, Any
from datetime import datetime
from bson.objectid import ObjectId
from ..database import get_collection

class Conversation:
    """Conversation model class"""
    
    def __init__(self):
        self.collection: Collection = get_collection('conversations')
    
    def create_conversation(self, user_id: ObjectId, title: str = None) -> Dict[str, Any]:
        """Create a new conversation"""
        # If no title is provided, use the default title
        if not title:
            title = f"Conversation {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        
        conversation_data = {
            'user_id': user_id,
            'title': title,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
            'messages': [],  # Store message ID references
            'active': True
        }
        
        # Insert conversation data
        result = self.collection.insert_one(conversation_data)
        
        # Return the created conversation
        return self.get_conversation_by_id(result.inserted_id)
    
    def get_conversation_by_id(self, conversation_id: ObjectId, include_inactive: bool = False) -> Optional[Dict[str, Any]]:
        """Get conversation by ID"""
        query = {'_id': conversation_id}
        if not include_inactive:
            query['active'] = True
        return self.collection.find_one(query)
    
    def get_conversations_by_user_id(self, user_id: ObjectId) -> List[Dict[str, Any]]:
        """Get all conversations for a user"""
        return list(
            self.collection.find({'user_id': user_id, 'active': True})
            .sort('updated_at', -1)  # Sort by update time descending
        )
    
    def update_conversation_title(self, conversation_id: ObjectId, title: str) -> bool:
        """Update conversation title"""
        result = self.collection.update_one(
            {'_id': conversation_id},
            {'$set': {'title': title, 'updated_at': datetime.utcnow()}}
        )
        return result.modified_count > 0
    
    def add_message_to_conversation(self, conversation_id: ObjectId, message_id: ObjectId) -> bool:
        """Add message reference to conversation"""
        result = self.collection.update_one(
            {'_id': conversation_id},
            {
                '$push': {'messages': message_id},
                '$set': {'updated_at': datetime.utcnow()}
            }
        )
        return result.modified_count > 0
    
    def delete_conversation(self, conversation_id: ObjectId, user_id: ObjectId) -> bool:
        """Delete conversation"""
        # Soft delete: mark conversation as inactive
        result = self.collection.update_one(
            {'_id': conversation_id, 'user_id': user_id},
            {'$set': {'active': False, 'updated_at': datetime.utcnow()}}
        )
        return result.modified_count > 0
    
    def count_user_conversations(self, user_id: ObjectId) -> int:
        """Count active conversations for a user"""
        return self.collection.count_documents({'user_id': user_id, 'active': True})
