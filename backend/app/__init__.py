from __future__ import annotations

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, send_from_directory, session, url_for
from flask_cors import CORS

from .services.avatar_profiles import LIVE2D_CORE_DIR, LIVE2D_MODEL_DIR


load_dotenv()


work_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.abspath(os.path.join(work_dir, "..", "frontend", "templates"))
static_dir = os.path.abspath(os.path.join(work_dir, "..", "frontend", "static"))


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or "dev-secret-key-for-session-management"
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_PERMANENT"] = True
    app.config["SESSION_USE_SIGNER"] = True
    app.config["PERMANENT_SESSION_LIFETIME"] = 86400 * 7
    app.config["TESTING"] = config_name == "testing"

    CORS(app, origins=["*"], supports_credentials=True)

    if not app.config["TESTING"]:
        from .database import initialize_db
        from .utils.cleanup_utils import initialize_cleanup

        initialize_db()
        initialize_cleanup()

    from .routes import avatar_routes, chat_routes, rag_routes, tts_routes, user_routes

    app.register_blueprint(user_routes.bp, url_prefix="/api/users")
    app.register_blueprint(chat_routes.bp, url_prefix="/api/chats")
    app.register_blueprint(tts_routes.bp, url_prefix="/api")
    app.register_blueprint(rag_routes.bp)
    app.register_blueprint(avatar_routes.bp)

    @app.route("/")
    def index():
        if session.get("authenticated") is True:
            return redirect(url_for("chat"))
        return render_template("index.html")

    @app.route("/chat")
    def chat():
        return render_template("chat.html")

    @app.route("/login")
    def login():
        if session.get("authenticated") is True:
            return redirect(url_for("chat"))
        return render_template("login.html")

    @app.route("/register")
    def register():
        if session.get("authenticated") is True:
            return redirect(url_for("chat"))
        return render_template("register.html")

    @app.route("/static/<path:filename>")
    def serve_static(filename: str):
        return send_from_directory(static_dir, filename)

    @app.route("/live2d-core/<path:filename>")
    def serve_live2d_core(filename: str):
        if not os.path.isdir(LIVE2D_CORE_DIR):
            return jsonify({"error": "The Live2D SDK resource directory could not be found"}), 404
        return send_from_directory(LIVE2D_CORE_DIR, filename)

    @app.route("/live2d-model/<path:filename>")
    def serve_live2d_model(filename: str):
        if not os.path.isdir(LIVE2D_MODEL_DIR):
            return jsonify({"error": "The Live2D model directory could not be found"}), 404
        return send_from_directory(LIVE2D_MODEL_DIR, filename)

    return app


app = create_app(os.getenv("APP_ENV"))
