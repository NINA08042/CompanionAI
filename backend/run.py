from app import app
import os

if __name__ == '__main__':
    # Use port 5001 by default to avoid common system port conflicts
    port = int(os.environ.get('PORT', 5001))
    # Start the application and listen on all interfaces
    app.run(host='0.0.0.0', port=port, debug=True)
