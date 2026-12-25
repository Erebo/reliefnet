from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint

from backend.app.core.database import Base


class LLMReading(Base):
    """A saved LLM answer, so the same text is never sent twice."""

    __tablename__ = "llm_readings"
    __table_args__ = (UniqueConstraint("kind", "key", name="uq_llm_reading_kind_key"),)

    id = Column(Integer, primary_key=True)
    kind = Column(String(20), nullable=False)  # "read" or "rank"
    key = Column(String(64), nullable=False)  # hash of the prompt version and what was sent
    model = Column(String(100), nullable=False)
    result = Column(Text, nullable=True)  # JSON; empty when the answer failed its checks
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
