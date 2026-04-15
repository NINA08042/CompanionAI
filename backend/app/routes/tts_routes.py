import os
from datetime import datetime

from flask import Blueprint, jsonify, request, send_file, session

from ..services.tts_service import tts_service
from ..utils.logger import log_error, log_info
from .chat_routes import is_authenticated


bp = Blueprint('tts', __name__)

temp_audio_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'temp_audio')
os.makedirs(temp_audio_dir, exist_ok=True)


def _audio_url(filename: str) -> str:
    return f"/api/tts/files/{filename}"


@bp.route('/tts/languages', methods=['GET'])
def get_supported_languages():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    return jsonify({'languages': tts_service.get_languages(), 'available': tts_service.is_available()}), 200


@bp.route('/tts/voices', methods=['GET'])
def get_available_voices():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    language = request.args.get('language')
    return jsonify({'voices': tts_service.get_voices(language), 'available': tts_service.is_available()}), 200


@bp.route('/tts/generate', methods=['POST'])
def generate_audio():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        data = request.get_json() or {}
        text = str(data.get('text', '')).strip()
        if not text:
            return jsonify({'error': 'Text cannot be empty'}), 400

        audio_format = tts_service.default_format()
        mime_type = tts_service.default_mime_type()
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        user_id = session.get('user_id', 'unknown')
        output_file = os.path.join(temp_audio_dir, f"tts_{user_id}_{timestamp}.{audio_format}")
        lang = str(data.get('lang') or data.get('language') or 'zh-cn').lower()
        voice = data.get('voice')
        speed = float(data.get('speed', 1.0))

        audio_path = tts_service.text_to_speech(
            text=text,
            output_file=output_file,
            lang=lang,
            voice=voice,
            speed=speed,
        )
        log_info(f"User {user_id} generated TTS audio: {os.path.basename(audio_path)}")
        return jsonify({
            'audio_url': _audio_url(os.path.basename(audio_path)),
            'mime_type': mime_type,
            'voice': voice,
            'language': lang,
            'available': True,
        }), 200
    except Exception as exc:
        log_error(f"TTS generate failed: {exc}")
        return jsonify({'error': f'TTS generation failed: {exc}', 'available': False}), 500


@bp.route('/tts/files/<filename>', methods=['GET'])
def serve_tts_file(filename):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    file_path = os.path.join(temp_audio_dir, filename)
    if not os.path.exists(file_path) or not os.path.abspath(file_path).startswith(os.path.abspath(temp_audio_dir)):
        return jsonify({'error': 'The audio file could not be found'}), 404

    suffix = os.path.splitext(filename)[1].lower()
    mime_type = 'audio/mpeg' if suffix == '.mp3' else 'audio/wav'
    return send_file(file_path, as_attachment=False, mimetype=mime_type)
