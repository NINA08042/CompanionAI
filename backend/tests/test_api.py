import io
import json
import os
import tempfile
import unittest
from datetime import datetime
from queue import Queue
from unittest.mock import patch

from bson.objectid import ObjectId

from app import create_app
from app.routes import avatar_routes, chat_routes, rag_routes, tts_routes, user_routes
from app.services.llm_service import LLMConfigurationError
class FakeUserModel:
    def __init__(self):
        self.user_id = ObjectId()
        self.user = {
            '_id': self.user_id,
            'username': 'tester',
            'email': 'tester@example.com',
            'password_hash': 'hashed::secret123',
            'created_at': datetime.utcnow(),
            'last_login': datetime.utcnow(),
        }

    def email_exists(self, email):
        return email == 'taken@example.com'

    def username_exists(self, username):
        return username == 'taken'

    def create_user(self, username, email, password_hash):
        return {
            '_id': ObjectId(),
            'username': username,
            'email': email,
            'created_at': datetime.utcnow(),
        }

    def get_user_by_email(self, email):
        if email == self.user['email']:
            return dict(self.user)
        return None

    def update_last_login(self, user_id):
        self.user['last_login'] = datetime.utcnow()

    def get_user_by_id(self, user_id):
        if user_id == self.user_id:
            return dict(self.user)
        return None


class FakeConversation:
    add_calls = []
    owner_id = ObjectId('65b7f31a0000000000000001')

    def __init__(self):
        self.user_id = self.__class__.owner_id
        self.conversation_id = ObjectId('65b7f31a0000000000000002')
        self.document = {
            '_id': self.conversation_id,
            'user_id': self.user_id,
            'title': 'Conversation - Default title',
            'messages': [],
            'active': True,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
        }

    def get_conversations_by_user_id(self, user_id):
        return [dict(self.document)]

    def create_conversation(self, user_id, title=None):
        document = dict(self.document)
        document['user_id'] = user_id
        document['title'] = title or document['title']
        return document

    def get_conversation_by_id(self, conversation_id, include_inactive=False):
        if conversation_id == self.conversation_id and (include_inactive or self.document['active']):
            return dict(self.document)
        return None

    def add_message_to_conversation(self, conversation_id, message_id):
        self.__class__.add_calls.append((conversation_id, message_id))
        return True

    def update_conversation_title(self, conversation_id, title):
        self.document['title'] = title
        return True

    def delete_conversation(self, conversation_id, user_id):
        self.document['active'] = False
        return True


class FakeMessage:
    created = []

    def get_messages_by_conversation_id(self, conversation_id):
        return []

    def create_message(self, conversation_id, role, content):
        payload = {
            '_id': ObjectId(),
            'conversation_id': conversation_id,
            'role': role,
            'content': content,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
        }
        self.__class__.created.append(payload)
        return dict(payload)


class APITestCase(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('MONGO_URI', 'mongodb://localhost:27017/chatgpt_clone')
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        self.fake_user_model = FakeUserModel()
        FakeConversation.owner_id = self.fake_user_model.user_id
        self.user_patcher = patch.object(user_routes, 'user_model', self.fake_user_model)
        self.user_patcher.start()
        self.hash_password_patcher = patch.object(user_routes, 'hash_password', lambda password: f'hashed::{password}')
        self.verify_password_patcher = patch.object(
            user_routes,
            'verify_password',
            lambda password, password_hash: password_hash == f'hashed::{password}',
        )
        self.hash_password_patcher.start()
        self.verify_password_patcher.start()

        self.conversation_patcher = patch.object(chat_routes, 'Conversation', FakeConversation)
        self.message_patcher = patch.object(chat_routes, 'Message', FakeMessage)
        self.llm_patcher = patch.object(chat_routes.llm_service, 'stream_response', lambda **_: iter(['Hel', 'lo']))
        self.conversation_patcher.start()
        self.message_patcher.start()
        self.llm_patcher.start()

        self.rag_patcher = patch.object(
            rag_routes,
            'rag_service',
            type(
                'FakeRagService',
                (),
                {
                    'get_user_documents': staticmethod(
                        lambda user_id: [
                            {'status': 'processed', 'chunk_count': 8},
                            {'status': 'uploaded', 'chunk_count': 0},
                        ]
                    )
                },
            )(),
        )
        self.knowledge_document_patcher = patch.object(
            rag_routes,
            'knowledge_document_cls',
            type('FakeKnowledgeDocument', (), {'MAX_DOCUMENTS_PER_USER': 50}),
        )
        self.rag_patcher.start()
        self.knowledge_document_patcher.start()

        self.temp_audio_dir = tempfile.TemporaryDirectory()
        self.tts_audio_path = os.path.join(self.temp_audio_dir.name, 'tts.mp3')
        with open(self.tts_audio_path, 'wb') as handle:
            handle.write(b'fake-audio')
        self.tts_patchers = [
            patch.object(tts_routes.tts_service, 'get_languages', lambda: [{'code': 'zh-cn', 'name': 'Chinese (Simplified)'}]),
            patch.object(tts_routes.tts_service, 'get_voices', lambda language=None: [{'id': 'voice-1', 'name': 'Voice 1'}]),
            patch.object(tts_routes.tts_service, 'default_format', lambda: 'mp3'),
            patch.object(tts_routes.tts_service, 'default_mime_type', lambda: 'audio/mpeg'),
            patch.object(tts_routes.tts_service, 'text_to_speech', lambda **_: self.tts_audio_path),
            patch.object(tts_routes, 'temp_audio_dir', self.temp_audio_dir.name),
        ]
        for patcher in self.tts_patchers:
            patcher.start()

        listener = Queue()
        listener.put_nowait(
            {
                'sequence': 1,
                'timestamp': 1.0,
                'type': 'assistant_text',
                'payload': {'text': 'Hello', 'message_id': 'msg-1'},
            }
        )
        listener.put_nowait({'sequence': 1, 'timestamp': 1.1, 'type': 'close', 'payload': {}})
        self.avatar_patchers = [
            patch.object(avatar_routes.avatar_service, 'get_status', lambda: {'enabled': True, 'configured': True, 'available': True, 'profiles_count': 3, 'message': 'ok'}),
            patch.object(avatar_routes.avatar_service, 'get_profiles', lambda: [{'id': 'hiyori', 'name': 'Hiyori'}]),
            patch.object(avatar_routes.avatar_service, 'start_session', lambda **_: {'session_id': 'session-1', 'conversation_id': 'conv-1', 'room_id': 'room-1', 'rtc': {'app_id': 'app', 'user_id': 'user-1', 'token': 'rtc'}, 'agent_user_id': 'voiceChat_hiyori', 'events_url': '/api/avatar/sessions/session-1/events'}),
            patch.object(avatar_routes.avatar_service, 'send_text', lambda **_: {'ok': True, 'assistant_text': 'Hello'}), 
            patch.object(avatar_routes.avatar_service, 'ingest_event', lambda **_: {'success': True, 'sequence': 2}),
            patch.object(avatar_routes.avatar_service, 'interrupt_session', lambda **_: {'success': True}),
            patch.object(avatar_routes.avatar_service, 'stop_session', lambda **_: {'success': True}),
            patch.object(avatar_routes.avatar_service, 'stream_events', lambda **_: ({'id': 'session-1'}, listener)),
        ]
        for patcher in self.avatar_patchers:
            patcher.start()

        with self.client.session_transaction() as session:
            session['authenticated'] = True
            session['user_id'] = str(self.fake_user_model.user_id)
            session['username'] = self.fake_user_model.user['username']
            session['email'] = self.fake_user_model.user['email']

    def tearDown(self):
        self.user_patcher.stop()
        self.hash_password_patcher.stop()
        self.verify_password_patcher.stop()
        self.conversation_patcher.stop()
        self.message_patcher.stop()
        self.llm_patcher.stop()
        self.rag_patcher.stop()
        self.knowledge_document_patcher.stop()
        for patcher in reversed(self.tts_patchers):
            patcher.stop()
        for patcher in reversed(self.avatar_patchers):
            patcher.stop()
        self.temp_audio_dir.cleanup()
        FakeConversation.add_calls = []
        FakeMessage.created = []

    def test_register_and_login_use_session_auth(self):
        register_response = self.client.post(
            '/api/users/register',
            json={'username': 'new_user', 'email': 'new@example.com', 'password': 'secret123'},
        )
        self.assertEqual(register_response.status_code, 201)

        self.fake_user_model.user['last_login'] = None
        login_response = self.client.post(
            '/api/users/login',
            json={'email': 'tester@example.com', 'password': 'secret123'},
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.get_json()['user']['email'], 'tester@example.com')

    def test_register_validation_error_is_user_friendly(self):
        response = self.client.post(
            '/api/users/register',
            json={'username': 'bad name', 'email': 'invalid-email', 'password': '123456'},
        )

        self.assertEqual(response.status_code, 400)
        payload = response.get_json()
        self.assertIn('Username can only contain letters, numbers, and underscores', payload['error'])
        self.assertNotIn('details', payload)

    def test_root_page_shows_welcome_for_anonymous_and_redirects_when_authenticated(self):
        with self.client.session_transaction() as session:
            session.clear()

        anonymous_response = self.client.get('/')
        self.assertEqual(anonymous_response.status_code, 200)
        self.assertIn('CompanionAI', anonymous_response.data.decode('utf-8'))

        with self.client.session_transaction() as session:
            session['authenticated'] = True
            session['user_id'] = str(self.fake_user_model.user_id)
            session['username'] = self.fake_user_model.user['username']
            session['email'] = self.fake_user_model.user['email']

        authenticated_response = self.client.get('/', follow_redirects=False)
        self.assertEqual(authenticated_response.status_code, 302)
        self.assertTrue(authenticated_response.headers['Location'].endswith('/chat'))

    def test_stream_chat_done_payload_is_json_safe_and_no_duplicate_fallback_needed(self):
        response = self.client.post(
            '/api/chats/chat/stream',
            json={'conversation_id': '65b7f31a0000000000000002', 'message': 'hello'},
        )

        self.assertEqual(response.status_code, 200)
        body = response.data.decode('utf-8')
        self.assertIn('"event": "done"', body)
        self.assertIn('"content": "Hello"', body)
        self.assertIn('"created_at": "', body)
        self.assertEqual(len(FakeConversation.add_calls), 2)
        self.assertEqual(FakeMessage.created[0]['role'], 'user')
        self.assertEqual(FakeMessage.created[1]['role'], 'assistant')

    def test_rag_status_uses_current_session_user(self):
        response = self.client.get('/api/rag/status')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['document_count'], 2)
        self.assertEqual(data['processed_count'], 1)
        self.assertEqual(data['total_chunks'], 8)

    def test_tts_endpoints_return_structured_contract(self):
        languages_response = self.client.get('/api/tts/languages')
        self.assertEqual(languages_response.status_code, 200)
        self.assertEqual(languages_response.get_json()['languages'][0]['code'], 'zh-cn')

        generate_response = self.client.post(
            '/api/tts/generate',
            json={'text': 'Hello, world', 'language': 'en-us', 'voice': 'voice-1', 'speed': 1.0},
        )
        self.assertEqual(generate_response.status_code, 200)
        payload = generate_response.get_json()
        self.assertTrue(payload['audio_url'].startswith('/api/tts/files/'))
        self.assertEqual(payload['mime_type'], 'audio/mpeg')

    def test_chat_returns_explicit_error_when_volc_text_llm_is_unconfigured(self):
        with patch.object(
            chat_routes.llm_service,
            'generate_response',
            side_effect=LLMConfigurationError('The Volcano text LLM is not configured. Set VOLC_ARK_API_KEY.'),
        ):
            response = self.client.post(
                '/api/chats/chat',
                json={'conversation_id': '65b7f31a0000000000000002', 'message': 'hello'},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn('VOLC_ARK_API_KEY', response.get_json()['error'])
        self.assertEqual(len(FakeMessage.created), 1)
        self.assertEqual(FakeMessage.created[0]['role'], 'user')

    def test_stream_chat_returns_explicit_error_when_volc_text_llm_is_unconfigured(self):
        with patch.object(
            chat_routes.llm_service,
            'stream_response',
            side_effect=LLMConfigurationError('The Volcano text LLM is not configured. Set VOLC_ARK_API_KEY.'),
        ):
            response = self.client.post(
                '/api/chats/chat/stream',
                json={'conversation_id': '65b7f31a0000000000000002', 'message': 'hello'},
            )

        self.assertEqual(response.status_code, 200)
        body = response.data.decode('utf-8')
        self.assertIn('VOLC_ARK_API_KEY', body)
        self.assertIn('"event": "error"', body)
        self.assertEqual(len(FakeMessage.created), 1)
        self.assertEqual(FakeMessage.created[0]['role'], 'user')

    def test_avatar_routes_cover_session_lifecycle_and_sse(self):
        status_response = self.client.get('/api/avatar/status')
        self.assertEqual(status_response.status_code, 200)
        self.assertTrue(status_response.get_json()['available'])

        start_response = self.client.post(
            '/api/avatar/sessions/start',
            json={'conversation_id': 'conv-1', 'profile_id': 'hiyori'},
        )
        self.assertEqual(start_response.status_code, 200)
        self.assertEqual(start_response.get_json()['session_id'], 'session-1')

        text_response = self.client.post('/api/avatar/sessions/session-1/text', json={'text': 'Hello'})
        self.assertEqual(text_response.status_code, 200)
        self.assertTrue(text_response.get_json()['ok'])

        ingest_response = self.client.post(
            '/api/avatar/sessions/session-1/events/ingest',
            json={'type': 'user_transcript', 'payload': {'text': 'Hello', 'definite': True, 'paragraph': True}},
        )
        self.assertEqual(ingest_response.status_code, 200)
        self.assertTrue(ingest_response.get_json()['success'])

        stream_response = self.client.get('/api/avatar/sessions/session-1/events')
        self.assertEqual(stream_response.status_code, 200)
        body = stream_response.data.decode('utf-8')
        self.assertIn('"type": "assistant_text"', body)

        interrupt_response = self.client.post('/api/avatar/sessions/session-1/interrupt', json={})
        self.assertEqual(interrupt_response.status_code, 200)
        self.assertTrue(interrupt_response.get_json()['success'])

        stop_response = self.client.post('/api/avatar/sessions/session-1/stop', json={})
        self.assertEqual(stop_response.status_code, 200)
        self.assertTrue(stop_response.get_json()['success'])


if __name__ == '__main__':
    unittest.main()
