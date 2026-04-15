from pymongo.collection import Collection
from typing import Optional, List, Dict, Any
from datetime import datetime
from bson.objectid import ObjectId
from ..database import get_collection


class KnowledgeDocument:
    """Knowledge document model used by the RAG workflow."""
    
    # Document status constants
    STATUS_UPLOADING = "uploading"
    STATUS_PROCESSING = "processing"
    STATUS_PROCESSED = "processed"
    STATUS_FAILED = "failed"
    
    # Configuration constants
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    MAX_DOCUMENTS_PER_USER = 50
    ALLOWED_EXTENSIONS = {'pdf', 'txt', 'docx', 'md'}
    
    def __init__(self):
        self.collection: Collection = get_collection('knowledge_documents')
    
    def create_document(self, user_id: ObjectId, filename: str, file_type: str, 
                       file_size: int, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """Create a new knowledge document record."""
        document_data = {
            'user_id': user_id,
            'filename': filename,
            'file_type': file_type,
            'file_size': file_size,
            'chunk_count': 0,
            'status': self.STATUS_UPLOADING,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
            'metadata': metadata or {},
            'error_message': None
        }
        
        result = self.collection.insert_one(document_data)
        return self.get_document_by_id(result.inserted_id)
    
    def get_document_by_id(self, document_id: ObjectId) -> Optional[Dict[str, Any]]:
        """Return a document by its identifier."""
        return self.collection.find_one({'_id': document_id})
    
    def get_documents_by_user_id(self, user_id: ObjectId, 
                                  include_failed: bool = False) -> List[Dict[str, Any]]:
        """Return all documents that belong to a user."""
        query = {'user_id': user_id}
        if not include_failed:
            query['status'] = {'$ne': self.STATUS_FAILED}
        
        return list(
            self.collection.find(query)
            .sort('created_at', -1)
        )
    
    def update_document_status(self, document_id: ObjectId, status: str, 
                               chunk_count: int = None, error_message: str = None) -> bool:
        """Update the processing status of a document."""
        update_data = {
            'status': status,
            'updated_at': datetime.utcnow()
        }
        
        if chunk_count is not None:
            update_data['chunk_count'] = chunk_count
        
        if error_message is not None:
            update_data['error_message'] = error_message
        
        result = self.collection.update_one(
            {'_id': document_id},
            {'$set': update_data}
        )
        return result.modified_count > 0
    
    def delete_document(self, document_id: ObjectId, user_id: ObjectId) -> bool:
        """Permanently delete a document."""
        result = self.collection.delete_one({
            '_id': document_id,
            'user_id': user_id
        })
        return result.deleted_count > 0
    
    def count_user_documents(self, user_id: ObjectId) -> int:
        """Count the active documents owned by a user."""
        return self.collection.count_documents({
            'user_id': user_id,
            'status': {'$ne': self.STATUS_FAILED}
        })
    
    def can_user_upload(self, user_id: ObjectId) -> bool:
        """Check whether the user can upload another document."""
        return self.count_user_documents(user_id) < self.MAX_DOCUMENTS_PER_USER
    
    @classmethod
    def is_allowed_file(cls, filename: str) -> bool:
        """Check whether the file type is allowed."""
        if '.' not in filename:
            return False
        ext = filename.rsplit('.', 1)[1].lower()
        return ext in cls.ALLOWED_EXTENSIONS
    
    @classmethod
    def get_file_extension(cls, filename: str) -> str:
        """Return the file extension."""
        if '.' not in filename:
            return ''
        return filename.rsplit('.', 1)[1].lower()
