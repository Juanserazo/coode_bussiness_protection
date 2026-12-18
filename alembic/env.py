from alembic import context

from coode_portal.db import engine
from coode_portal.models import Asset

if context.is_offline_mode():
    context.configure(url=engine.url, target_metadata=Asset.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Asset.metadata)
        with context.begin_transaction():
            context.run_migrations()
