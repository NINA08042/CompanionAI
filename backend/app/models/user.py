from pymongo.collection import Collection
from typing import Optional, Dict, Any
from datetime import datetime
from bson.objectid import ObjectId
from ..database import get_collection

class User:
    """User model class"""
    
    def __init__(self):
        self.collection: Collection = get_collection('users')
    
    def create_user(self, username: str, email: str, password_hash: str) -> Dict[str, Any]:
        """Create a new user"""
        user_data = {
            'username': username,
            'email': email,
            'password_hash': password_hash,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
            'last_login': None,
            'active': True
        }
        
        # Insert user data
        result = self.collection.insert_one(user_data)
        
        # Return the created user info (without password hash)
        user = self.get_user_by_id(result.inserted_id)
        if user:
            user.pop('password_hash', None)
        return user
    
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Get user by email"""
        return self.collection.find_one({'email': email})
    
    def get_user_by_id(self, user_id: ObjectId) -> Optional[Dict[str, Any]]:
        """Get user by ID"""
        return self.collection.find_one({'_id': user_id})
    
    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """Get user by username"""
        return self.collection.find_one({'username': username})
    
    def update_last_login(self, user_id: ObjectId) -> None:
        """Update user's last login time"""
        self.collection.update_one(
            {'_id': user_id},
            {'$set': {'last_login': datetime.utcnow()}}
        )
    
    def email_exists(self, email: str) -> bool:
        """Check if email exists"""
        return self.collection.count_documents({'email': email}) > 0
    
    def username_exists(self, username: str) -> bool:
        """Check if username exists"""
        return self.collection.count_documents({'username': username}) > 0