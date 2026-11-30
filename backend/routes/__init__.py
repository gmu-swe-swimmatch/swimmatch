"""Blueprint registration."""


def register_blueprints(app):
    from backend.routes.ai import ai_bp
    from backend.routes.athlete import athlete_bp
    from backend.routes.auth import auth_bp
    from backend.routes.messages import messages_bp
    from backend.routes.pages import pages_bp
    from backend.routes.posts import posts_bp
    from backend.routes.schools import schools_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(athlete_bp)
    app.register_blueprint(schools_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(posts_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(ai_bp)
