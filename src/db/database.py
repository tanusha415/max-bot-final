from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from src.db.config import config

engine = create_engine(config.db_url, echo=True)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()