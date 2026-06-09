from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from db.snowflake_client import execute_query, get_table_names, get_column_names

sf_bp = Blueprint("snowflake", __name__, url_prefix="/api")

# Safelist of characters allowed in table/column names to prevent injection.
_SAFE = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def _safe_identifier(name: str) -> str:
    """Raise ValueError if name contains characters outside the safelist."""
    if not name or not all(c in _SAFE for c in name):
        raise ValueError(f"Invalid identifier: {name!r}")
    return name.upper()


# ── Meta endpoints ────────────────────────────────────────────────────────────

@sf_bp.get("/tables")
@jwt_required()
def list_tables():
    """Return all table names in the configured schema."""
    try:
        tables = get_table_names()
        return jsonify({"tables": tables, "count": len(tables)}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@sf_bp.get("/tables/<string:table_name>/columns")
@jwt_required()
def list_columns(table_name: str):
    """Return column names for a given table."""
    try:
        name = _safe_identifier(table_name)
        columns = get_column_names(name)
        return jsonify({"table": name, "columns": columns}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ── Data endpoints ────────────────────────────────────────────────────────────

@sf_bp.get("/tables/<string:table_name>/data")
@jwt_required()
def get_table_data(table_name: str):
    """
    Return rows from a table with optional filtering and pagination.

    Query params:
      limit   int   max rows to return (default 100, max 1000)
      offset  int   row offset for pagination (default 0)
      filter  str   simple equality filter in the form  column=value
                    (can be repeated for multiple columns)
    """
    try:
        name = _safe_identifier(table_name)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    # Pagination
    try:
        limit = min(int(request.args.get("limit", 100)), 1000)
        offset = int(request.args.get("offset", 0))
    except ValueError:
        return jsonify({"error": "limit and offset must be integers"}), 400

    # Build WHERE clause from ?filter=col=val params
    where_clauses: list[str] = []
    bind_values: list[str] = []
    for raw in request.args.getlist("filter"):
        if "=" not in raw:
            return jsonify({"error": f"Invalid filter format: {raw!r} — use column=value"}), 400
        col, _, val = raw.partition("=")
        try:
            safe_col = _safe_identifier(col.strip())
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        where_clauses.append(f"{safe_col} = %s")
        bind_values.append(val)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    sql = f"SELECT * FROM {name} {where_sql} LIMIT %s OFFSET %s"
    bind_values += [limit, offset]

    try:
        rows = execute_query(sql, tuple(bind_values))
        return jsonify({"table": name, "count": len(rows), "offset": offset, "rows": rows}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@sf_bp.get("/tables/<string:table_name>/data/<string:pk_column>/<string:pk_value>")
@jwt_required()
def get_row_by_pk(table_name: str, pk_column: str, pk_value: str):
    """Return a single row identified by a primary-key column and value."""
    try:
        name = _safe_identifier(table_name)
        col = _safe_identifier(pk_column)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    try:
        rows = execute_query(f"SELECT * FROM {name} WHERE {col} = %s LIMIT 1", (pk_value,))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

    if not rows:
        return jsonify({"error": "Row not found"}), 404
    return jsonify({"table": name, "row": rows[0]}), 200


@sf_bp.post("/query")
@jwt_required()
def run_query():
    """
    Execute a read-only SQL query supplied in the request body.
    Only SELECT statements are accepted.

    Body (JSON):
      sql    str   the SELECT statement to execute
      limit  int   max rows (default 100, max 1000)
    """
    from flask_jwt_extended import get_jwt
    claims = get_jwt()
    if claims.get("role") != "admin":
        return jsonify({"error": "Admin access required for custom queries"}), 403

    data = request.get_json(silent=True) or {}
    sql: str = data.get("sql", "").strip()

    if not sql:
        return jsonify({"error": "sql is required"}), 400
    if not sql.upper().startswith("SELECT"):
        return jsonify({"error": "Only SELECT statements are allowed"}), 400

    limit = min(int(data.get("limit", 100)), 1000)
    # Append a LIMIT if the query doesn't already have one.
    if "LIMIT" not in sql.upper():
        sql = f"{sql} LIMIT {limit}"

    try:
        rows = execute_query(sql)
        return jsonify({"count": len(rows), "rows": rows}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
