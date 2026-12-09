"""Дерекқорға қосылу. Файл жолы AGRO_DB айнымалысымен өзгертіледі."""
import os
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

DB_PATH = os.getenv("AGRO_DB", "agrochoice_v2.sqlite3")
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False, "timeout": 15},
                       pool_size=20, max_overflow=40)


@event.listens_for(engine, "connect")
def _fk_on(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")


def init_db():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
