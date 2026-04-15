import os
import shutil
from typing import List, Dict, Any, Optional
from datetime import datetime
from bson.objectid import ObjectId

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from ..models.knowledge_document import KnowledgeDocument
from ..utils.document_parser import DocumentParser
from ..utils.logger import log_info, log_error, log_warning


class RAGService:
    """RAG service responsible for knowledge management and retrieval augmentation."""
    
    # ChromaDB persistence path
    CHROMA_PERSIST_DIR = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        'chroma_db'
    )
    
    # Temporary upload directory
    UPLOAD_DIR = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        'uploads'
    )
    
    # Retrieval configuration
    TOP_K = 3  # Number of most relevant chunks to return
    
    def __init__(self):
        # Ensure required directories exist
        os.makedirs(self.CHROMA_PERSIST_DIR, exist_ok=True)
        os.makedirs(self.UPLOAD_DIR, exist_ok=True)
        
        # Initialise the ChromaDB client
        self.chroma_client = chromadb.PersistentClient(
            path=self.CHROMA_PERSIST_DIR,
            settings=Settings(anonymized_telemetry=False)
        )
        
        # Initialise the embedding model lazily
        self._embedding_model = None
        
        # Initialise the document model
        self.document_model = KnowledgeDocument()
        
        log_info("RAG service initialised")
    
    @property
    def embedding_model(self):
        """Load the embedding model lazily."""
        if self._embedding_model is None:
            log_info("Loading the embedding model...")
            self._embedding_model = SentenceTransformer(
                'paraphrase-multilingual-MiniLM-L12-v2'
            )
            log_info("Embedding model loaded")
        return self._embedding_model
    
    def _get_collection_name(self, user_id: str) -> str:
        """Return the ChromaDB collection name for a user."""
        return f"user_{user_id}_knowledge"
    
    def _get_or_create_collection(self, user_id: str):
        """Return or create the ChromaDB collection for a user."""
        collection_name = self._get_collection_name(user_id)
        return self.chroma_client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
    
    def upload_document(self, user_id: ObjectId, file, filename: str) -> Dict[str, Any]:
        """
        Upload and process a document.
        
        Args:
            user_id: User identifier.
            file: Uploaded file object.
            filename: Original filename.
        
        Returns:
            The persisted document record.
        """
        user_id_str = str(user_id)
        
        # Check whether the user can upload another document
        if not self.document_model.can_user_upload(user_id):
            raise ValueError(f"The document limit has been reached ({KnowledgeDocument.MAX_DOCUMENTS_PER_USER})")
        
        # Validate the file type
        if not KnowledgeDocument.is_allowed_file(filename):
            raise ValueError(f"Unsupported file type. Allowed types: {', '.join(KnowledgeDocument.ALLOWED_EXTENSIONS)}")
        
        file_type = KnowledgeDocument.get_file_extension(filename)
        
        # Save the upload to a temporary path
        user_upload_dir = os.path.join(self.UPLOAD_DIR, user_id_str)
        os.makedirs(user_upload_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_filename = f"{timestamp}_{filename}"
        file_path = os.path.join(user_upload_dir, safe_filename)
        
        file.save(file_path)
        
        # Validate the file size
        file_size = os.path.getsize(file_path)
        if file_size > KnowledgeDocument.MAX_FILE_SIZE:
            os.remove(file_path)
            raise ValueError(f"The file is too large. The maximum size is {KnowledgeDocument.MAX_FILE_SIZE // (1024*1024)}MB")
        
        # Create the document record
        document = self.document_model.create_document(
            user_id=user_id,
            filename=filename,
            file_type=file_type,
            file_size=file_size,
            metadata={'storage_path': file_path}
        )
        
        try:
            # Mark the document as processing
            self.document_model.update_document_status(
                document['_id'],
                KnowledgeDocument.STATUS_PROCESSING
            )
            
            # Parse the document into chunks
            chunks = DocumentParser.parse_file(file_path, file_type)
            
            if not chunks:
                raise ValueError("The document is empty")
            
            # Store chunks in the vector database
            self._store_chunks(user_id_str, document['_id'], chunks, filename)
            
            # Mark the document as processed
            self.document_model.update_document_status(
                document['_id'],
                KnowledgeDocument.STATUS_PROCESSED,
                chunk_count=len(chunks)
            )
            
            log_info(f"Document processing completed: {filename}, user: {user_id_str}, chunks: {len(chunks)}")
            
            # Return the updated document
            return self.document_model.get_document_by_id(document['_id'])
            
        except Exception as e:
            # Mark the document as failed
            self.document_model.update_document_status(
                document['_id'],
                KnowledgeDocument.STATUS_FAILED,
                error_message=str(e)
            )
            log_error(f"Document processing failed: {filename}, error: {str(e)}")
            raise
    
    def _store_chunks(self, user_id: str, document_id: ObjectId, 
                      chunks: List[Dict[str, Any]], source: str):
        """Store document chunks in the vector database."""
        collection = self._get_or_create_collection(user_id)
        
        # Prepare the payload
        ids = []
        documents = []
        metadatas = []
        
        doc_id_str = str(document_id)
        
        for chunk in chunks:
            chunk_id = f"{doc_id_str}_{chunk['metadata']['chunk_index']}"
            ids.append(chunk_id)
            documents.append(chunk['content'])
            metadatas.append({
                'document_id': doc_id_str,
                'chunk_index': chunk['metadata']['chunk_index'],
                'source': source
            })
        
        # Generate embeddings
        embeddings = self.embedding_model.encode(documents).tolist()
        
        # Store data in ChromaDB
        collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
            embeddings=embeddings
        )
        
        log_info(f"Stored {len(chunks)} document chunks in the vector database")
    
    def delete_document(self, user_id: ObjectId, document_id: ObjectId) -> bool:
        """
        Delete a document and its vectors.
        
        Args:
            user_id: User identifier.
            document_id: Document identifier.
        
        Returns:
            Whether deletion succeeded.
        """
        user_id_str = str(user_id)
        doc_id_str = str(document_id)
        
        # Load the document record
        document = self.document_model.get_document_by_id(document_id)
        if not document or str(document['user_id']) != user_id_str:
            return False
        
        try:
            # Remove data from the vector database
            collection = self._get_or_create_collection(user_id_str)
            
            # Find all chunks that belong to the document
            results = collection.get(
                where={"document_id": doc_id_str}
            )
            
            if results['ids']:
                collection.delete(ids=results['ids'])
                log_info(f"Deleted {len(results['ids'])} document chunks from the vector database")
            
            # Remove the stored file
            if document.get('metadata', {}).get('storage_path'):
                storage_path = document['metadata']['storage_path']
                if os.path.exists(storage_path):
                    os.remove(storage_path)
            
            # Remove the MongoDB record
            self.document_model.delete_document(document_id, user_id)
            
            log_info(f"Document deletion completed: {document['filename']}")
            return True
            
        except Exception as e:
            log_error(f"Document deletion failed: {str(e)}")
            return False
    
    def get_user_documents(self, user_id: ObjectId) -> List[Dict[str, Any]]:
        """Return all documents that belong to a user."""
        documents = self.document_model.get_documents_by_user_id(user_id)
        
        # Convert ObjectIds for JSON serialisation
        for doc in documents:
            doc['id'] = str(doc['_id'])
            del doc['_id']
            doc['user_id'] = str(doc['user_id'])
        
        return documents
    
    def query_knowledge(self, user_id: str, query: str, top_k: int = None) -> List[Dict[str, Any]]:
        """
        Query the knowledge base.
        
        Args:
            user_id: User identifier.
            query: Query text.
            top_k: Number of results to return.
        
        Returns:
            A list of relevant document chunks.
        """
        if top_k is None:
            top_k = self.TOP_K
        
        try:
            collection = self._get_or_create_collection(user_id)
            
            # Check whether the collection contains data
            if collection.count() == 0:
                return []
            
            # Generate the query embedding
            query_embedding = self.embedding_model.encode([query]).tolist()
            
            # Retrieve similar documents
            results = collection.query(
                query_embeddings=query_embedding,
                n_results=min(top_k, collection.count())
            )
            
            # Format the results
            formatted_results = []
            if results['documents'] and results['documents'][0]:
                for i, doc in enumerate(results['documents'][0]):
                    formatted_results.append({
                        'content': doc,
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'distance': results['distances'][0][i] if results['distances'] else None
                    })
            
            log_info(f"Knowledge query completed with {len(formatted_results)} relevant chunks")
            return formatted_results
            
        except Exception as e:
            log_error(f"Knowledge query failed: {str(e)}")
            return []
    
    def get_augmented_context(self, user_id: str, query: str) -> str:
        """
        Build augmented context for RAG.
        
        Args:
            user_id: User identifier.
            query: User query.
        
        Returns:
            Augmented context text.
        """
        results = self.query_knowledge(user_id, query)
        
        if not results:
            return ""
        
        # Build the final context block
        context_parts = []
        for i, result in enumerate(results, 1):
            source = result['metadata'].get('source', 'Unknown source')
            content = result['content']
            context_parts.append(f"[Reference {i}] (Source: {source})\n{content}")
        
        return "\n\n".join(context_parts)


# Create the shared RAG service instance.
rag_service = RAGService()
