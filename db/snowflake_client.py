import snowflake.connector
from flask import current_app, g
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend


def _load_private_key(path: str, passphrase: str | None) -> bytes:
    """Load an RSA private key from a PEM file and return DER bytes for Snowflake."""
    with open(path, "rb") as f:
        pem_data = f.read()

    password = passphrase.encode() if passphrase else None
    private_key = serialization.load_pem_private_key(pem_data, password=password, backend=default_backend())
    return private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def get_snowflake_connection():
    """Return a per-request Snowflake connection, creating it if necessary."""
    if "snowflake_conn" not in g:
        cfg = current_app.config

        connect_kwargs = {
            "account": cfg["SNOWFLAKE_ACCOUNT"],
            "user": cfg["SNOWFLAKE_USER"],
            "database": cfg["SNOWFLAKE_DATABASE"],
            "schema": cfg["SNOWFLAKE_SCHEMA"],
            "warehouse": cfg["SNOWFLAKE_WAREHOUSE"],
            "role": cfg["SNOWFLAKE_ROLE"],
        }

        if cfg.get("SNOWFLAKE_PRIVATE_KEY_PATH"):
            # RSA key-pair authentication
            connect_kwargs["private_key"] = _load_private_key(
                cfg["SNOWFLAKE_PRIVATE_KEY_PATH"],
                cfg.get("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE"),
            )
        elif cfg.get("SNOWFLAKE_PASSWORD"):
            connect_kwargs["password"] = cfg["SNOWFLAKE_PASSWORD"]
        else:
            raise RuntimeError(
                "No Snowflake auth method configured. "
                "Set SNOWFLAKE_PRIVATE_KEY_PATH or SNOWFLAKE_PASSWORD in .env"
            )

        g.snowflake_conn = snowflake.connector.connect(**connect_kwargs)
    return g.snowflake_conn


def close_snowflake_connection(e=None):
    conn = g.pop("snowflake_conn", None)
    if conn is not None:
        conn.close()


def execute_query(sql: str, params: tuple = ()):
    """Execute a SQL query and return rows as a list of dicts."""
    conn = get_snowflake_connection()
    cursor = conn.cursor(snowflake.connector.DictCursor)
    try:
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        cursor.close()


def _show_names(cursor, sql: str) -> set[str]:
    """Run a SHOW command and return the set of names from the result."""
    cursor.execute(sql)
    rows = cursor.fetchall()
    col_names = [desc[0].lower() for desc in cursor.description]
    name_idx = col_names.index("name")
    return {row[name_idx] for row in rows}


def get_table_names() -> list[str]:
    """Return only regular tables — dynamic tables, views, and external tables excluded."""
    conn = get_snowflake_connection()
    cursor = conn.cursor()
    try:
        all_tables = _show_names(cursor, "SHOW TABLES IN SCHEMA")

        try:
            dynamic_tables = _show_names(cursor, "SHOW DYNAMIC TABLES IN SCHEMA")
        except Exception:
            dynamic_tables = set()

        return sorted(all_tables - dynamic_tables)
    finally:
        cursor.close()


def get_column_names(table_name: str) -> list[str]:
    rows = execute_query(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = CURRENT_SCHEMA() AND TABLE_NAME = %s "
        "ORDER BY ORDINAL_POSITION",
        (table_name.upper(),),
    )
    return [r["COLUMN_NAME"] for r in rows]
