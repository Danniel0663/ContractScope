"""Connect to the project warehouse without embedding credentials."""
import os

import psycopg2
from psycopg2.extras import RealDictCursor


def connect(*, read_only=False):
    connection = psycopg2.connect(
        host=os.getenv("CS_DB_HOST", "127.0.0.1"),
        port=os.getenv("CS_DB_PORT", "15433"),
        user=os.getenv("POSTGRES_USER", "contractscope"),
        dbname=os.getenv("POSTGRES_DB", "contractscope"),
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
        cursor_factory=RealDictCursor,
    )
    if read_only:
        connection.set_session(readonly=True)
    return connection
