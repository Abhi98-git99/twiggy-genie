"""Alembic runs with a plain synchronous connection, so it works on any event loop."""

from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.db.models import Base

engine = create_engine(
    settings.sqlalchemy_url, connect_args={"prepare_threshold": None, "connect_timeout": 15}
)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
