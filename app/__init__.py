from flask import Flask
from dotenv import load_dotenv
from config import Config

from app.routes.sessions import sessions_bp
from app.extensions import db, migrate, login_manager
from app.routes.admin import admin_bp
from app.routes.notifications import notifications_bp
from app.models import Notification

def create_app():
    load_dotenv()

    app = Flask(__name__)
   
    app.jinja_env.globals["Notification"] = Notification
    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.profile import profile_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(sessions_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(notifications_bp)

    return app
