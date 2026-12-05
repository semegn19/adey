"""PGVector RAG corpus chunk and encrypted survivor-safe conversation models."""

import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

RAG_EMBED_DIM = 384


class RagChunk(Base):
    """Audited knowledge chunk with hybrid PGVector + TSVECTOR search support (FR-040)."""

    __tablename__ = "rag_chunks"
    __table_args__ = (
        Index("ix_rag_chunks_text_tsv", "text_tsv", postgresql_using="gin"),
        Index(
            "ix_rag_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    chunk_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    secondary_categories: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)),
        nullable=False,
        default=list,
    )
    lang: Mapped[str] = mapped_column(String(12), nullable=False, default="en", index=True)
    corpus_tier: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    authority_weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    jurisdiction: Mapped[str] = mapped_column(String(128), nullable=False, default="Ethiopia")
    publisher: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    year: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(64), nullable=False, default="Current")
    source_url: Mapped[str | None] = mapped_column(String(600), nullable=True)
    page_hint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    t4_caution: Mapped[str | None] = mapped_column(Text, nullable=True)
    translation_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    text_tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple', coalesce(title, '') || ' ' || text)", persisted=True),
        nullable=False,
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(RAG_EMBED_DIM), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class RagConversation(Base):
    """Encrypted, TTL-bounded RAG assistant session scoped to a user or guest."""

    __tablename__ = "rag_conversations"
    __table_args__ = (
        Index("ix_rag_conversations_subject", "subject_type", "subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lang: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    title_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_notes_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    messages: Mapped[list["RagMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="RagMessage.created_at",
    )


class RagMessage(Base):
    """Field-encrypted turn inside a RAG conversation."""

    __tablename__ = "rag_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("rag_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    safety_flags: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        index=True,
    )

    conversation: Mapped[RagConversation] = relationship(back_populates="messages")
