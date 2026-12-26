from alembic import context

from server.database import get_engine
from server.models import Base


def run_migrations():
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
