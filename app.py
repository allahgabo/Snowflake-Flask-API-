from flask import Flask, jsonify
from flask_jwt_extended import JWTManager

from config import Config
from db.snowflake_client import close_snowflake_connection
from routes.auth_routes import auth_bp
from routes.snowflake_routes import sf_bp


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    JWTManager(app)

    # Clean up the Snowflake connection at the end of every request.
    app.teardown_appcontext(close_snowflake_connection)

    app.register_blueprint(auth_bp)
    app.register_blueprint(sf_bp)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"}), 200

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_):
        return jsonify({"error": "Method not allowed"}), 405

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="0.0.0.0", port=5003)
