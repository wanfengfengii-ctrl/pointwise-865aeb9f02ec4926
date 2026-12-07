from contextlib import contextmanager
import sqlite3


class BusinessError(Exception):
    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def open_database(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def _transaction(db, begin):
    db.execute(begin)
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def read_transaction(db):
    return _transaction(db, 'BEGIN')


def write_transaction(db):
    return _transaction(db, 'BEGIN IMMEDIATE')
