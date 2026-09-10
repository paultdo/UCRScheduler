"""Local, credential-free storage. Paths do not depend on the working directory."""
from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = f"sqlite:///{DATA_DIR / 'scheduler.sqlite3'}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})

@event.listens_for(engine, "connect")
def configure_sqlite(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def initialize_database(bind=engine):
    Base.metadata.create_all(bind)
    # Additive migration for databases created before availability support.
    columns = {column["name"] for column in inspect(bind).get_columns("sections")}
    additions = {"waitCapacity": "INTEGER", "waitCount": "INTEGER",
                 "waitAvailable": "INTEGER", "reservedSeatSummary": "JSON",
                 "availability_updated_at": "FLOAT"}
    with bind.begin() as connection:
        for name, sql_type in additions.items():
            if name not in columns:
                connection.execute(text(f'ALTER TABLE sections ADD COLUMN "{name}" {sql_type}'))

def get_db():
    with SessionLocal() as db:
        yield db
