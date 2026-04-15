from flask import Blueprint, request, jsonify, session
from bson.objectid import ObjectId

# Create the blueprint
bp = Blueprint('rag', __name__, url_prefix='/api/rag')

rag_service = None
knowledge_document_cls = None


def get_rag_service():
    global rag_service
    if rag_service is None:
        from ..services.rag_service import rag_service as imported_rag_service

        rag_service = imported_rag_service
    return rag_service


def get_knowledge_document_cls():
    global knowledge_document_cls
    if knowledge_document_cls is None:
        from ..models.knowledge_document import KnowledgeDocument

        knowledge_document_cls = KnowledgeDocument
    return knowledge_document_cls


def is_authenticated():
    """Return whether the current request is authenticated."""
    return session.get('authenticated') is True


@bp.route('/documents', methods=['GET'])
def get_documents():
    """Return the current user's knowledge documents."""
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        service = get_rag_service()
        KnowledgeDocument = get_knowledge_document_cls()
        user_id = ObjectId(session.get('user_id'))
        documents = service.get_user_documents(user_id)
        
        return jsonify({
            'documents': documents,
            'total': len(documents),
            'max_allowed': KnowledgeDocument.MAX_DOCUMENTS_PER_USER
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to load knowledge documents. Please try again shortly.'}), 500


@bp.route('/upload', methods=['POST'])
def upload_document():
    """Upload and process a knowledge document."""
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        # Ensure an uploaded file is present
        if 'file' not in request.files:
            return jsonify({'error': 'No uploaded file was provided'}), 400
        
        file = request.files['file']
        
        if file.filename == '':
            return jsonify({'error': 'No file was selected'}), 400
        
        user_id = ObjectId(session.get('user_id'))
        service = get_rag_service()
        
        # Upload and process the document
        document = service.upload_document(user_id, file, file.filename)
        
        # Convert identifiers for JSON serialisation
        document['id'] = str(document['_id'])
        del document['_id']
        document['user_id'] = str(document['user_id'])
        
        return jsonify({
            'message': 'Document uploaded successfully',
            'document': document
        }), 201
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': 'Upload failed. Please try again shortly.'}), 500


@bp.route('/documents/<document_id>', methods=['DELETE'])
def delete_document(document_id):
    """Delete a knowledge document."""
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        user_id = ObjectId(session.get('user_id'))
        doc_id = ObjectId(document_id)
        service = get_rag_service()
        
        success = service.delete_document(user_id, doc_id)
        
        if success:
            return jsonify({'message': 'Document deleted successfully'}), 200
        else:
            return jsonify({'error': 'The document does not exist or you do not have permission to delete it'}), 404
            
    except Exception as e:
        return jsonify({'error': 'Delete failed. Please try again shortly.'}), 500


@bp.route('/query', methods=['POST'])
def query_knowledge():
    """Query the knowledge base."""
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        data = request.get_json()
        query = data.get('query', '')
        
        if not query:
            return jsonify({'error': 'The query cannot be empty'}), 400
        
        user_id = session.get('user_id')
        service = get_rag_service()
        
        results = service.query_knowledge(user_id, query)
        
        return jsonify({
            'query': query,
            'results': results,
            'count': len(results)
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Knowledge query failed. Please try again shortly.'}), 500


@bp.route('/status', methods=['GET'])
def get_rag_status():
    """Return the current RAG service status."""
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        service = get_rag_service()
        KnowledgeDocument = get_knowledge_document_cls()
        user_id = ObjectId(session.get('user_id'))
        documents = service.get_user_documents(user_id)
        
        processed_count = sum(1 for d in documents if d.get('status') == 'processed')
        total_chunks = sum(d.get('chunk_count', 0) for d in documents)
        
        return jsonify({
            'enabled': True,
            'document_count': len(documents),
            'processed_count': processed_count,
            'total_chunks': total_chunks,
            'max_documents': KnowledgeDocument.MAX_DOCUMENTS_PER_USER
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to load the knowledge-base status. Please try again shortly.'}), 500
