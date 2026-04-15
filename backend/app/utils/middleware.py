from flask import jsonify
# Simplified authentication middleware without JWT.
from functools import wraps
from flask import jsonify

def get_current_user_id():
    """Return the current user identifier in the simplified setup."""
    return "default_user"  # Return the default user identifier.
