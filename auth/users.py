import bcrypt

# In-memory user store — replace with a real database for production.
# Passwords are stored as bcrypt hashes.
_USERS: dict[str, dict] = {}


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_user(username: str, password: str, role: str = "viewer") -> dict:
    if username in _USERS:
        raise ValueError(f"User '{username}' already exists")
    _USERS[username] = {"username": username, "password_hash": _hash(password), "role": role}
    return {"username": username, "role": role}


def authenticate(username: str, password: str) -> dict | None:
    user = _USERS.get(username)
    if user and _verify(password, user["password_hash"]):
        return {"username": user["username"], "role": user["role"]}
    return None


def get_user(username: str) -> dict | None:
    user = _USERS.get(username)
    if user:
        return {"username": user["username"], "role": user["role"]}
    return None


# Seed a default admin so the API is usable out of the box.
create_user("admin", "admin123", role="admin")
