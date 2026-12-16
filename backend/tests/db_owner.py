"""Owner access for test setup and inspection; row-level security does not apply to it."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import database_url

owner_engine = create_engine(database_url(os.environ["MIGRATION_DATABASE_URL"]))
OwnerSession = sessionmaker(bind=owner_engine, expire_on_commit=False)
