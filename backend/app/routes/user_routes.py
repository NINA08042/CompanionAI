from flask import Blueprint, request, jsonify, session, redirect, url_for
from bson.objectid import ObjectId
from datetime import datetime
from pydantic import ValidationError

from ..models.user import User
from ..schemas.user import UserRegister, UserLogin, UserResponse, TokenResponse
from ..utils.auth import hash_password, verify_password

bp = Blueprint('user', __name__, url_prefix='/api/users')

user_model = User()


def serialize_datetime(value):
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return datetime.utcnow().isoformat()


FIELD_LABELS = {
    'username': 'Username',
    'email': 'Email',
    'password': 'Password',
}


def _normalize_validation_message(field_name, raw_message, error_type):
    field_label = FIELD_LABELS.get(field_name, 'Input')
    message = raw_message or 'The submitted value is invalid'

    if 'value is not a valid email address' in message or error_type == 'value_error.email':
        return 'Please enter a valid email address'
    if 'ensure this value has at least 3 characters' in message and field_name == 'username':
        return 'Username must be at least 3 characters long'
    if 'ensure this value has at least 6 characters' in message and field_name == 'password':
        return 'Password must be at least 6 characters long'
    if message.startswith('Value error,'):
        return message.split('Value error,', 1)[1].strip()
    if message.startswith('value_error'):
        return f'{field_label} is not in a valid format'
    return message


def format_validation_error(exc: ValidationError) -> str:
    messages = []
    for item in exc.errors():
        loc = item.get('loc') or []
        field_name = str(loc[-1]) if loc else ''
        normalized = _normalize_validation_message(field_name, item.get('msg', ''), item.get('type', ''))
        messages.append(normalized)
    return '; '.join(dict.fromkeys(messages)) or 'Please provide valid input'

@bp.route('/register', methods=['POST'])
def register():
    """User registration endpoint."""
    try:
        # Read the submitted payload
        data = request.get_json()
        
        # Validate request structure
        user_data = UserRegister(**data)
        
        # Check whether the email address is already registered
        if user_model.email_exists(user_data.email):
            return jsonify({'error': 'This email address is already in use'}), 400
        
        # Check whether the username is already taken
        if user_model.username_exists(user_data.username):
            return jsonify({'error': 'This username is already taken'}), 400
        
        # Hash the password before persistence
        hashed_password = hash_password(user_data.password)
        
        # Create the user record
        user = user_model.create_user(
            username=user_data.username,
            email=user_data.email,
            password_hash=hashed_password
        )
        
        # Return the created user summary
        return jsonify({
            'message': 'Registration completed successfully',
            'user': {
                'id': str(user['_id']),
                'username': user['username'],
                'email': user['email'],
                'created_at': user['created_at'].isoformat()
            }
        }), 201
        
    except ValidationError as e:
        return jsonify({'error': format_validation_error(e)}), 400
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': 'Registration failed. Please try again shortly.'}), 500

@bp.route('/login', methods=['POST'])
def login():
    """User sign-in endpoint using session authentication."""
    try:
        # Read the submitted payload
        data = request.get_json()
        
        # Validate request structure
        login_data = UserLogin(**data)
        
        # Look up the user by email
        user = user_model.get_user_by_email(login_data.email)
        
        # Verify the supplied password
        if not user or not verify_password(login_data.password, user['password_hash']):
            return jsonify({'error': 'Incorrect email or password'}), 401
        
        # Refresh the last-login timestamp
        user_model.update_last_login(user['_id'])
        
        # Persist the authenticated session state
        session['user_id'] = str(user['_id'])
        session['username'] = user['username']
        session['email'] = user['email']
        session['authenticated'] = True
        
        # Return the session-backed user payload
        return jsonify({
            'message': 'Signed in successfully',
            'user': {
                'id': str(user['_id']),
                'username': user['username'],
                'email': user['email'],
                'created_at': serialize_datetime(user.get('created_at')),
                'last_login': serialize_datetime(user.get('last_login'))
            }
        }), 200
        
    except ValidationError as e:
        return jsonify({'error': format_validation_error(e)}), 400
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': 'Sign-in failed. Please try again shortly.'}), 500

# Helper: check whether the current request is authenticated
def is_authenticated():
    """Return whether the current session is authenticated."""
    return session.get('authenticated') is True

@bp.route('/profile', methods=['GET'])
def get_profile():
    """Return the current user profile from the session-backed identity."""
    try:
        # Confirm that the request is authenticated
        if not is_authenticated():
            return jsonify({'error': 'You are not signed in yet. Please log in first.'}), 401
        
        # Read the current user id from the session
        user_id = session.get('user_id')
        
        # Load the persisted user record
        user = user_model.get_user_by_id(ObjectId(user_id))
        
        if not user:
            return jsonify({'error': 'The user account could not be found'}), 404
        
        # Return the profile payload
        return jsonify({
            'id': str(user['_id']),
            'username': user['username'],
            'email': user['email'],
            'created_at': serialize_datetime(user.get('created_at')),
            'last_login': serialize_datetime(user.get('last_login'))
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to load the user profile. Please try again shortly.'}), 500

@bp.route('/logout', methods=['POST'])
def logout():
    """User sign-out endpoint that clears the session."""
    try:
        # Remove all authentication data from the session
        session.clear()
        return jsonify({'message': 'Signed out successfully'}), 200
    except Exception as e:
        return jsonify({'error': 'Sign-out failed. Please try again shortly.'}), 500
