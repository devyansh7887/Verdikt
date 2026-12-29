"""Each invocation migrates its own new, randomly named PostgreSQL schema."""

import os
from uuid import uuid4

import psycopg
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

schema = "test_" + uuid4().hex
url = make_url(os.environ["DATABASE_URL"])
with psycopg.connect(
    url.set(drivername="postgresql").render_as_string(hide_password=False)
) as conn:
    conn.execute("CREATE SCHEMA " + schema)
os.environ["DATABASE_URL"] = url.update_query_dict(
    {"options": "-csearch_path=" + schema}
).render_as_string(hide_password=False)
command.upgrade(Config("alembic.ini"), "v1")
command.upgrade(Config("alembic.ini"), "head")
