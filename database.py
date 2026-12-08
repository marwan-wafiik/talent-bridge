import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from slowapi import Limiter
from slowapi.util import get_remote_address

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./talentbridge.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

limiter = Limiter(key_func=get_remote_address)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
