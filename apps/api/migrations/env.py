from alembic import context
from margin.adapters.config import database_url
from sqlalchemy import create_engine, text

with create_engine(database_url("MIGRATION_URL"), hide_parameters=True).begin() as connection:
    connection.execute(text("SELECT pg_advisory_xact_lock(68028511)"))
    context.configure(connection=connection)
    context.run_migrations()
