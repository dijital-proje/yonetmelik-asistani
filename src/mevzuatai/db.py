"""Relational schema (PostgreSQL; SQLite works for tests)."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class EdgeRow(Base):
    """Citation graph edge (Faz 1 graph store; see GraphStore)."""

    __tablename__ = "edges"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(200), index=True)
    target: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)
    edge_type: Mapped[str] = mapped_column(String(32), index=True)
    method: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float)
    raw: Mapped[str] = mapped_column(Text)
    target_hint: Mapped[str | None] = mapped_column(Text, nullable=True)


class QueryLog(Base):
    """Anonymous question log. No personal data is stored (masked before insert)."""

    __tablename__ = "query_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    question: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    retrieved: Mapped[list] = mapped_column(JSON, default=list)  # article ids
    cited: Mapped[list] = mapped_column(JSON, default=list)  # article ids cited in the answer
    answer: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    not_found: Mapped[bool] = mapped_column(Boolean, default=False)
    conflict: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    llm: Mapped[str] = mapped_column(String(100), default="")
    topic: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    query_id: Mapped[int] = mapped_column(ForeignKey("query_logs.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # +1 / -1
    wrong_source: Mapped[bool] = mapped_column(Boolean, default=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    # admin review
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | corrected | dismissed
    corrected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AdminUser(Base):
    __tablename__ = "admin_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))


class DocumentState(Base):
    """Admin-controlled publication state for documents."""

    __tablename__ = "document_state"
    document_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


@lru_cache
def get_engine(url: str) -> Engine:
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}  # type: ignore[dict-item]
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    return engine


def session_factory(url: str) -> sessionmaker:
    return sessionmaker(bind=get_engine(url), expire_on_commit=False)
