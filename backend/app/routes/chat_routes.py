from flask import Blueprint, request, jsonify, session, g, send_file, Response, stream_with_context
from bson.objectid import ObjectId
import os
import tempfile
from datetime import datetime

from ..models.conversation import Conversation
from ..models.message import Message
from ..schemas.chat import MessageCreate, ConversationCreate, ConversationUpdate
from ..services.llm_service import LLMConfigurationError, LLMProviderError, llm_service
from ..services.tts_service import tts_service
import re
import json

# Create the temporary audio directory
temp_audio_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'temp_audio')
os.makedirs(temp_audio_dir, exist_ok=True)

# Create the blueprint
bp = Blueprint('chat', __name__)

# Helper: check whether the current request is authenticated
def is_authenticated():
    """Return whether the current session is authenticated."""
    return session.get('authenticated') is True

# Helper: return the current session-backed user payload
def get_current_user():
    """Read the current user identity from the session."""
    return {
        'id': session.get('user_id'),
        'username': session.get('username'),
        'email': session.get('email')
    }

# Attach the current user to the request context when authenticated
bp.before_request(lambda: setattr(g, 'current_user', get_current_user()) if is_authenticated() else None)


def serialize_message(message):
    if not message:
        return None

    serialized = dict(message)
    if '_id' in serialized:
        serialized['id'] = str(serialized.pop('_id'))
    if 'conversation_id' in serialized:
        serialized['conversation_id'] = str(serialized['conversation_id'])
    for field in ('created_at', 'updated_at'):
        value = serialized.get(field)
        if hasattr(value, 'isoformat'):
            serialized[field] = value.isoformat()
    return serialized


def serialize_conversation(conversation):
    if not conversation:
        return None

    serialized = dict(conversation)
    if '_id' in serialized:
        serialized['id'] = str(serialized.pop('_id'))
    if 'user_id' in serialized:
        serialized['user_id'] = str(serialized['user_id'])
    if 'messages' in serialized and isinstance(serialized['messages'], list):
        serialized['messages'] = [str(message_id) if isinstance(message_id, ObjectId) else message_id for message_id in serialized['messages']]
        serialized['message_count'] = len(serialized['messages'])
    for field in ('created_at', 'updated_at'):
        value = serialized.get(field)
        if hasattr(value, 'isoformat'):
            serialized[field] = value.isoformat()
    return serialized


def load_owned_conversation(conversation_model, conversation_id, user_id, *, include_inactive=False):
    conversation = conversation_model.get_conversation_by_id(conversation_id, include_inactive=include_inactive)
    if not conversation:
        return None, (jsonify({"error": "The conversation could not be found"}), 404)
    if str(conversation['user_id']) != user_id:
        return None, (jsonify({"error": "You do not have permission to access this conversation"}), 403)
    return conversation, None


def maybe_update_default_title(conversation_model, conversation, conversation_id, content):
    if conversation['title'].startswith("对话 - ") or conversation['title'].startswith("Conversation "):
        new_title = content[:20] + ("..." if len(content) > 20 else "")
        conversation_model.update_conversation_title(conversation_id, new_title)

# Simple response generator retained for fallback and test scenarios
class SimpleResponseGenerator:
    CJK_RE = re.compile(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]')

    # Predefined response templates
    RESPONSE_TEMPLATES = {
        r'你好|hello|hi': {
            "en": [
                "Hello! I'm an AI assistant. How can I help you today?",
                "Hi! It's good to see you. What would you like to talk about?",
                "Hello! What can I help you with?"
            ],
            "zh": [
                "你好！我是一个 AI 助手，有什么我可以帮助你的吗？",
                "嗨！很高兴见到你。你想聊点什么？",
                "你好！我能为你提供什么帮助呢？"
            ],
        },
        r'你是谁|你叫什么|who are you|what is your name': {
            "en": [
                "I am an AI assistant built with Flask, MongoDB, and integrated AI services.",
                "I am a conversational assistant designed to demonstrate a ChatGPT-style application workflow.",
                "I am your AI chat assistant, ready to help with questions and tasks."
            ],
            "zh": [
                "我是一个基于 Flask、MongoDB 和集成 AI 服务开发的 AI 助手。",
                "我是一个对话助手，用来展示 ChatGPT 风格应用的工作流程。",
                "我是你的 AI 聊天助手，随时为你提供帮助。"
            ],
        },
        r'天气|气温|weather|temperature': {
            "en": [
                "I'm sorry, but I do not have live weather access right now.",
                "I cannot query the weather directly, but if you tell me the location I can still suggest what to check.",
                "I am not connected to a live weather API, so I cannot provide a reliable weather report."
            ],
            "zh": [
                "很抱歉，我目前没有实时天气信息的访问权限。",
                "我无法直接查询天气，但如果你告诉我地点，我可以建议你接下来该查什么。",
                "我没有连接到实时天气 API，所以无法提供可靠的天气信息。"
            ],
        },
        r'帮助|使用|功能|help|feature|usage': {
            "en": [
                "I can chat with you, answer questions, and work with uploaded knowledge documents.",
                "At the moment I support core conversation features. Send a question or message and I will do my best to help.",
                "I am a demonstration assistant that provides core chat and knowledge-support capabilities."
            ],
            "zh": [
                "我可以和你聊天、回答问题，并结合你上传的知识文档来提供帮助。",
                "目前我支持核心对话功能。输入你的问题或消息，我会尽力回复。",
                "我是一个演示型助手，提供基础聊天和知识支持能力。"
            ],
        }
    }

    # Default fallback replies
    DEFAULT_RESPONSES = {
        "en": [
            "Sorry, I'm not fully sure what you mean yet. Could you rephrase that?",
            "That question is a little broad. If you give me more detail, I can answer more precisely.",
            "I'm not completely certain, but I'm happy to try. Which part would you like to focus on?",
            "That is a good question. I may not have a perfect answer, but I will do my best to help.",
            "I'm still learning. Please try asking the same thing in a slightly different way."
        ],
        "zh": [
            "抱歉，我还不能完全确定你的意思。你可以换一种说法吗？",
            "这个问题稍微有点宽泛。如果你提供更多细节，我可以回答得更准确。",
            "我暂时还不能完全确定答案，但我愿意继续帮你。你想先聚焦哪一部分？",
            "这是一个很好的问题。虽然我未必能给出完美答案，但我会尽力帮助你。",
            "我还在学习中，你可以尝试换一种表达方式再问我。"
        ],
    }

    @classmethod
    def detect_language(cls, user_message: str) -> str:
        return 'zh' if cls.CJK_RE.search(user_message or "") else 'en'
    
    @classmethod
    def generate_response(cls, user_message):
        # Lowercase the input for simple pattern matching
        user_message_lower = user_message.lower()
        language = cls.detect_language(user_message)
        
        # Attempt to match a predefined template
        for pattern, responses in cls.RESPONSE_TEMPLATES.items():
            if re.search(pattern, user_message_lower):
                # Return the first template response for the detected language
                return responses[language][0]
        
        # Fall back to a default response when no template matches
        import random
        return random.choice(cls.DEFAULT_RESPONSES[language])

# Get the conversation list
@bp.route('/conversations', methods=['GET'])
def get_conversations():
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    try:
        # Read the current user id from the session
        user_id = session.get('user_id')
        conversation_model = Conversation()
        conversations = conversation_model.get_conversations_by_user_id(ObjectId(user_id))
        # Convert ObjectIds for JSON serialisation
        return jsonify([serialize_conversation(conv) for conv in conversations]), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Create a conversation
@bp.route('/conversations', methods=['POST'])
def create_conversation():
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    # Read the current user id from the session
    user_id = session.get('user_id')
    data = request.json or {}
    
    try:
        title = data.get('title', f"Conversation - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        conversation_model = Conversation()
        conversation = conversation_model.create_conversation(ObjectId(user_id), title)
        return jsonify(serialize_conversation(conversation)), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Serve a temporary audio file
@bp.route('/audio/<filename>', methods=['GET'])
def serve_audio_file(filename):
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    # Build the audio file path
    audio_path = os.path.join(temp_audio_dir, filename)
    
    # Validate that the file exists and remains inside the temp directory
    if not os.path.exists(audio_path) or not os.path.abspath(audio_path).startswith(os.path.abspath(temp_audio_dir)):
        return jsonify({'error': 'The audio file could not be found'}), 404
    
    # Stream the audio file to the client
    return send_file(audio_path, as_attachment=False, mimetype='audio/wav')

# Get conversation details
@bp.route('/conversations/<conversation_id>', methods=['GET'])
def get_conversation(conversation_id):
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    # Read the current user id from the session
    user_id = session.get('user_id')
    try:
        # Convert the id to an ObjectId
        conv_id = ObjectId(conversation_id)
        
        # Verify that the conversation belongs to the current user
        conversation_model = Conversation()
        message_model = Message()
        
        conversation, error_response = load_owned_conversation(conversation_model, conv_id, user_id)
        if error_response:
            return error_response
        
        # Load conversation messages
        messages = message_model.get_messages_by_conversation_id(conv_id)
        # Convert ObjectIds inside message payloads
        for msg in messages:
            serialized = serialize_message(msg)
            msg.clear()
            msg.update(serialized)
        
        conversation = serialize_conversation(conversation)
        conversation['messages'] = messages
        
        return jsonify(conversation), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Update the conversation title
@bp.route('/conversations/<conversation_id>', methods=['PUT'])
def update_conversation(conversation_id):
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    # Read the current user id from the session
    user_id = session.get('user_id')
    data = request.json or {}
    
    try:
        # Convert the id to an ObjectId
        conv_id = ObjectId(conversation_id)
        conversation_model = Conversation()
        
        # Verify that the conversation belongs to the current user
        conversation, error_response = load_owned_conversation(conversation_model, conv_id, user_id)
        if error_response:
            return error_response
        
        title = data.get('title')
        if title:
            success = conversation_model.update_conversation_title(conv_id, title)
            if not success:
                return jsonify({"error": "Failed to update the conversation title"}), 500
            # Reload the updated conversation
            conversation = conversation_model.get_conversation_by_id(conv_id)
        
        return jsonify(serialize_conversation(conversation)), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Delete a conversation
@bp.route('/conversations/<conversation_id>', methods=['DELETE'])
def delete_conversation(conversation_id):
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    # Read the current user id from the session
    user_id = session.get('user_id')
    try:
        # Convert the id to an ObjectId
        conv_id = ObjectId(conversation_id)
        user_obj_id = ObjectId(user_id)
        conversation_model = Conversation()
        
        # Verify that the conversation belongs to the current user
        conversation, error_response = load_owned_conversation(conversation_model, conv_id, user_id)
        if error_response:
            return error_response
        
        # Delete the conversation
        success = conversation_model.delete_conversation(conv_id, user_obj_id)
        if not success:
            return jsonify({"error": "Failed to delete the conversation"}), 500
        
        return jsonify({"message": "Conversation deleted successfully"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Send a non-streaming message
@bp.route('/chat', methods=['POST'])
def send_message():
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    
    from ..utils.logger import log_info, log_error
    
    # Read the current user id from the session
    user_id = session.get('user_id')
    data = request.json or {}
    
    try:
        conversation_id = data.get('conversation_id')
        content = data.get('message')
        
        if not conversation_id or not content:
            log_info(f"User {user_id} submitted a message without required parameters")
            return jsonify({"error": "Missing required parameters"}), 400
        
        # Read optional TTS parameters
        generate_audio = data.get('generate_audio', False)
        audio_lang = data.get('audio_lang', 'zh-cn')
        audio_voice = data.get('audio_voice', 'zh_female')
        audio_speed = data.get('audio_speed', 1.0)
        
        # Convert ids to ObjectId values
        conv_id = ObjectId(conversation_id)
        user_obj_id = ObjectId(user_id)
        
        # Instantiate the required data models
        conversation_model = Conversation()
        message_model = Message()
        
        # Verify that the conversation belongs to the current user
        conversation, error_response = load_owned_conversation(conversation_model, conv_id, user_id)
        if error_response:
            log_info(f"User {user_id} attempted to access an invalid conversation {conversation_id}")
            return error_response
        
        # Load conversation history to support contextual responses
        conversation_history = message_model.get_messages_by_conversation_id(conv_id)
        # Convert ObjectIds inside history payloads
        for msg in conversation_history:
            if '_id' in msg:
                msg['id'] = str(msg['_id'])
                del msg['_id']
            # Ensure conversation_id is serialised as a string as well
            if 'conversation_id' in msg:
                msg['conversation_id'] = str(msg['conversation_id'])
        
        # Read the RAG flag, enabled by default
        use_rag = data.get('use_rag', True)
        
        # Format conversation history for the LLM
        formatted_history = llm_service.format_conversation_history(conversation_history)

        # Persist the user message
        user_message = message_model.create_message(
            conversation_id=conv_id,
            role="user",
            content=content
        )
        conversation_model.add_message_to_conversation(conv_id, user_message['_id'])
        user_message = serialize_message(user_message)
        log_info(f"User {user_id} sent a message to conversation {conversation_id}")
        
        # Generate the assistant reply, optionally with RAG enhancement
        audio_file = None
        try:
            response_content = llm_service.generate_response(
                user_message=content,
                conversation_history=formatted_history,
                user_id=user_id,
                use_rag=use_rag
            )

            if generate_audio:
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                output_file = os.path.join(temp_audio_dir, f"assistant_resp_{user_id}_{timestamp}.wav")

                tts_service.text_to_speech(
                    text=response_content,
                    output_file=output_file,
                    lang=audio_lang,
                    voice=audio_voice,
                    speed=float(audio_speed)
                )
                audio_file = output_file
        except LLMConfigurationError as e:
            log_error(f"Text LLM configuration is missing: {e}")
            return jsonify({"error": str(e)}), 503
        except LLMProviderError as e:
            log_error(f"Response generation failed: {e}", exc_info=True)
            return jsonify({"error": str(e)}), 502
        except Exception as e:
            log_error(f"Response generation failed: {e}", exc_info=True)
            return jsonify({"error": "The Volcano text LLM request failed"}), 502
        
        # Persist the assistant reply
        assistant_message = message_model.create_message(
            conversation_id=conv_id,
            role="assistant",
            content=response_content
        )
        log_info(f"Generated an assistant reply for conversation {conversation_id}")
        
        # Update the conversation metadata and message references
        conversation_model.add_message_to_conversation(conv_id, assistant_message['_id'])
        
        # Replace the default title with a more meaningful one when appropriate
        maybe_update_default_title(conversation_model, conversation, conv_id, content)
        assistant_message = serialize_message(assistant_message)
        
        # Include the generated audio URL when audio was produced
        if audio_file and os.path.exists(audio_file):
            response_data = {
                "message": assistant_message,
                "audio_available": True,
                "audio_url": f"/api/chats/audio/{os.path.basename(audio_file)}"
            }
            return jsonify(response_data), 201
        
        # Return the assistant reply
        return jsonify({"message": assistant_message, "audio_available": False}), 201
    except Exception as e:
        log_error(f"An error occurred while processing the message: {e}", exc_info=True)
        return jsonify({"error": "An error occurred while processing the message"}), 500

# Send a streaming message
@bp.route('/chat/stream', methods=['POST'])
def send_message_stream():
    # Confirm that the request is authenticated
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    from ..utils.logger import log_info, log_error

    # Read the current user id from the session
    user_id = session.get('user_id')
    data = request.json or {}

    try:
        conversation_id = data.get('conversation_id')
        content = data.get('message')
        use_rag = data.get('use_rag', True)

        if not conversation_id or not content:
            log_info(f"User {user_id} submitted a streaming message without required parameters")
            return jsonify({"error": "Missing required parameters"}), 400

        # Convert the id to an ObjectId
        conv_id = ObjectId(conversation_id)

        # Instantiate the required data models
        conversation_model = Conversation()
        message_model = Message()

        # Verify that the conversation belongs to the current user
        conversation, error_response = load_owned_conversation(conversation_model, conv_id, user_id)
        if error_response:
            log_info(f"User {user_id} attempted to access an invalid conversation {conversation_id}")
            return error_response

        # Load conversation history
        conversation_history = message_model.get_messages_by_conversation_id(conv_id)
        for msg in conversation_history:
            if '_id' in msg:
                msg['id'] = str(msg['_id'])
                del msg['_id']
            if 'conversation_id' in msg:
                msg['conversation_id'] = str(msg['conversation_id'])

        formatted_history = llm_service.format_conversation_history(conversation_history)

        # Persist the user message
        user_message = message_model.create_message(
            conversation_id=conv_id,
            role="user",
            content=content
        )
        conversation_model.add_message_to_conversation(conv_id, user_message['_id'])
        log_info(f"User {user_id} sent a streaming message to conversation {conversation_id}")

        def stream():
            accumulated = []
            try:
                for delta in llm_service.stream_response(
                    user_message=content,
                    conversation_history=formatted_history,
                    user_id=user_id,
                    use_rag=use_rag
                ):
                    accumulated.append(delta)
                    payload = {"event": "delta", "content": delta}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

                full_content = ''.join(accumulated).strip()
                if not full_content:
                    full_content = SimpleResponseGenerator.generate_response(content)

                assistant_message = message_model.create_message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_content
                )
                conversation_model.add_message_to_conversation(conv_id, assistant_message['_id'])

                maybe_update_default_title(conversation_model, conversation, conv_id, content)
                assistant_message = serialize_message(assistant_message)

                payload = {"event": "done", "message": assistant_message}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception as e:
                log_error(f"Streaming response generation failed: {e}", exc_info=True)
                payload = {
                    "event": "error",
                    "message": str(e) if str(e) else "Streaming response generation failed",
                    "refresh_required": True,
                }
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        headers = {
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
        return Response(stream_with_context(stream()), mimetype='text/event-stream', headers=headers)
    except Exception as e:
        log_error(f"An error occurred while processing the streaming message: {e}", exc_info=True)
        return jsonify({"error": "An error occurred while processing the message"}), 500
