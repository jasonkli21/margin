import os

from sqlalchemy.engine import make_url


def local() -> bool:
    env = os.environ["APP_ENV"]
    if env not in ("test", "local", "staging", "production"):
        raise ValueError("Invalid APP_ENV")
    return env in ("local", "test")


def database_url(key: str = "DATABASE_URL") -> str:
    value = os.environ[key]
    url = make_url(value)
    if url.drivername != "postgresql+psycopg" or not url.host or not url.password:
        raise ValueError("Expected a password-authenticated psycopg URL")
    if not local() and (
        url.query.get("sslmode") != "verify-full"
        or set(url.query) - {"sslmode", "sslrootcert", "channel_binding"}
    ):
        raise ValueError("Use verify-full TLS")
    return value
