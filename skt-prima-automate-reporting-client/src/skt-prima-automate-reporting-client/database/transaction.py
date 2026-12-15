import sqlite3
from contextlib import contextmanager


@contextmanager
def transaction(connection: sqlite3.Connection):
    connection.execute("BEGIN")
    try:
        yield connection
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
