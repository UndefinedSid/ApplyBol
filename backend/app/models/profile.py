from datetime import UTC, datetime
from sqlalchemy import DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UserProfileDB(Base):
    """Persistent user profile table storing structured JSON and raw transcript."""

    __tablename__ = "user_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    profile_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    raw_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )


class VoiceOnboardingLogDB(Base):
    """Telemetry log for ASR and extraction latency/provider benchmarking."""

    __tablename__ = "voice_onboarding_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    asr_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    extractor_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    asr_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    extraction_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class FormMappingLogDB(Base):
    """Telemetry log for Stage-1 ML vs Stage-2 LLM field mapping performance."""

    __tablename__ = "form_mapping_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    job_title: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    total_fields: Mapped[int] = mapped_column(Integer, nullable=False)
    ml_mapped_count: Mapped[int] = mapped_column(Integer, nullable=False)
    llm_mapped_count: Mapped[int] = mapped_column(Integer, nullable=False)
    mapping_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
