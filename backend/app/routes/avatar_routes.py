import json
import queue

from flask import Blueprint, Response, jsonify, request, session, stream_with_context

from ..services.avatar_service import avatar_service


bp = Blueprint('avatar', __name__, url_prefix='/api/avatar')


def is_authenticated():
    return session.get('authenticated') is True


def _current_user_id() -> str:
    return str(session.get('user_id'))


@bp.route('/status', methods=['GET'])
def get_status():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    return jsonify(avatar_service.get_status()), 200


@bp.route('/profiles', methods=['GET'])
def get_profiles():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
    return jsonify({'profiles': avatar_service.get_profiles()}), 200


@bp.route('/sessions/start', methods=['POST'])
def start_session():
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        data = request.get_json() or {}
        conversation_id = str(data.get('conversation_id', '')).strip()
        profile_id = str(data.get('profile_id') or 'hiyori').strip()
        if not conversation_id:
            return jsonify({'error': 'conversation_id cannot be empty'}), 400
        return jsonify(
            avatar_service.start_session(
                user_id=_current_user_id(),
                conversation_id=conversation_id,
                profile_id=profile_id,
            )
        ), 200
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 503
    except Exception as exc:
        return jsonify({'error': f'Failed to start the realtime session: {exc}'}), 500


@bp.route('/sessions/<session_id>/text', methods=['POST'])
def send_text(session_id):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        data = request.get_json() or {}
        text = str(data.get('text', '')).strip()
        return jsonify(
            avatar_service.send_text(
                user_id=_current_user_id(),
                session_id=session_id,
                text=text,
            )
        ), 200
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 409
    except Exception as exc:
        return jsonify({'error': f'Failed to send realtime text: {exc}'}), 500


@bp.route('/sessions/<session_id>/events/ingest', methods=['POST'])
def ingest_event(session_id):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        data = request.get_json() or {}
        event_type = str(data.get('type', '')).strip()
        payload = data.get('payload') if isinstance(data.get('payload'), dict) else {}
        dedupe_key = data.get('dedupe_key')
        return jsonify(
            avatar_service.ingest_event(
                user_id=_current_user_id(),
                session_id=session_id,
                event_type=event_type,
                payload=payload,
                dedupe_key=dedupe_key,
            )
        ), 200
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 409
    except Exception as exc:
        return jsonify({'error': f'Failed to process the realtime event: {exc}'}), 500


@bp.route('/sessions/<session_id>/events', methods=['GET'])
def stream_events(session_id):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        cursor = int(request.args.get('cursor', 0))
        _session_doc, listener = avatar_service.stream_events(
            user_id=_current_user_id(),
            session_id=session_id,
            cursor=cursor,
        )

        def event_generator():
            try:
                while True:
                    try:
                        event = listener.get(timeout=15)
                    except queue.Empty:
                        yield ": keep-alive\n\n"
                        continue

                    if event["type"] == "close":
                        yield "event: close\ndata: {}\n\n"
                        return

                    payload = json.dumps(
                        {
                            "sequence": event["sequence"],
                            "timestamp": event["timestamp"],
                            "type": event["type"],
                            "payload": event["payload"],
                        },
                        ensure_ascii=False,
                    )
                    yield f"data: {payload}\n\n"
            finally:
                from ..services.realtime_events import event_broker

                event_broker.unsubscribe(session_id, listener)

        headers = {
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
        return Response(stream_with_context(event_generator()), mimetype='text/event-stream', headers=headers)
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'error': f'Failed to open the realtime event stream: {exc}'}), 500


@bp.route('/sessions/<session_id>/interrupt', methods=['POST'])
def interrupt_session(session_id):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        return jsonify(
            avatar_service.interrupt_session(user_id=_current_user_id(), session_id=session_id)
        ), 200
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 409
    except Exception as exc:
        return jsonify({'error': f'Failed to interrupt the realtime session: {exc}'}), 500


@bp.route('/sessions/<session_id>/stop', methods=['POST'])
def stop_session(session_id):
    if not is_authenticated():
        return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401

    try:
        return jsonify(
            avatar_service.stop_session(user_id=_current_user_id(), session_id=session_id)
        ), 200
    except PermissionError as exc:
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 409
    except Exception as exc:
        return jsonify({'error': f'Failed to stop the realtime session: {exc}'}), 500
