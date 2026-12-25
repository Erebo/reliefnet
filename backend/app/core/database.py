from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.app.core.config import settings

# Engine configuration
connect_args = {}
db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

if db_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine_kwargs = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
    "echo": False,
}
if not db_url.startswith("sqlite"):
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(db_url, **engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def upgrade_schema(bind=engine):
    """
    Create missing tables, then add columns that older databases lack.

    `create_all` never alters an existing table. Rows that came from the seed
    script or the SMS simulator are marked when the column is first added.
    """
    Base.metadata.create_all(bind=bind)
    backfill = {
        "community_reports": """
            UPDATE community_reports SET is_demo_data = TRUE
            WHERE (reporter_name = 'Local Resident' AND notes IS NULL)
               OR notes IN (
                    SELECT 'Ingested via SMS Pipeline (Message ID #' || id || ')'
                    FROM sms_messages WHERE message_sid LIKE 'SIM\\_%' ESCAPE '\\'
               )""",
        "verification_records": """
            UPDATE verification_records SET is_demo_data = TRUE
            WHERE notes LIKE 'Ground floor submerged. 142 affected households%'""",
    }
    for table, mark_demo_rows in backfill.items():
        if "is_demo_data" in {c["name"] for c in inspect(bind).get_columns(table)}:
            continue
        with bind.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN is_demo_data BOOLEAN NOT NULL DEFAULT FALSE"))
            conn.execute(text(mark_demo_rows))
    if "confirmed_fields" not in {c["name"] for c in inspect(bind).get_columns("community_reports")}:
        with bind.begin() as conn:
            conn.execute(text("ALTER TABLE community_reports ADD COLUMN confirmed_fields VARCHAR(100)"))


def get_db():
    """FastAPI database session dependency."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
