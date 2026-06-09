from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from auth.users import authenticate, create_user, get_user

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"error": "username and password are required"}), 400

    user = authenticate(username, password)
    if not user:
        return jsonify({"error": "Invalid credentials"}), 401

    token = create_access_token(identity=username, additional_claims={"role": user["role"]})
    return jsonify({"access_token": token, "token_type": "Bearer", "user": user}), 200


@auth_bp.post("/register")
@jwt_required()
def register():
    """Admin-only: create a new user."""
    from flask_jwt_extended import get_jwt
    claims = get_jwt()
    if claims.get("role") != "admin":
        return jsonify({"error": "Admin access required"}), 403

    data = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    role = data.get("role", "viewer")

    if not username or not password:
        return jsonify({"error": "username and password are required"}), 400
    if role not in ("admin", "viewer"):
        return jsonify({"error": "role must be 'admin' or 'viewer'"}), 400

    try:
        user = create_user(username, password, role)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 409

    return jsonify({"message": "User created", "user": user}), 201


@auth_bp.get("/me")
@jwt_required()
def me():
    identity = get_jwt_identity()
    user = get_user(identity)
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user), 200
