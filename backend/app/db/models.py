from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class SegmentStatus(str, Enum):
    UPLOADED = "uploaded"
    ANALYZED = "analyzed"
    LABELED = "labeled"
    VALIDATED = "validated"
    REVIEWED = "reviewed"
    READY = "ready"
    FAILED = "failed"


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    atlas_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=TaskStatus.PENDING.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    segments: Mapped[list["Segment"]] = relationship(back_populates="task")


class Segment(Base):
    __tablename__ = "segments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"), nullable=True)
    segment_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_path: Mapped[str] = mapped_column(String(1024))
    original_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    original_atlas_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=SegmentStatus.UPLOADED.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    task: Mapped["Task | None"] = relationship(back_populates="segments")
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="segment")
    validations: Mapped[list["Validation"]] = relationship(back_populates="segment")
    reviews: Mapped[list["Review"]] = relationship(back_populates="segment")


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("segments.id"))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(100))
    observations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    segment: Mapped["Segment"] = relationship(back_populates="analyses")


class Validation(Base):
    __tablename__ = "validations"

    id: Mapped[int] = mapped_column(primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("segments.id"))
    rule_version: Mapped[str] = mapped_column(String(100))
    deterministic_errors: Mapped[str | None] = mapped_column(Text, nullable=True)
    critic_result: Mapped[str | None] = mapped_column(String(50), nullable=True)
    critic_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    segment: Mapped["Segment"] = relationship(back_populates="validations")


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("segments.id"))
    ai_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    human_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_result: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    segment: Mapped["Segment"] = relationship(back_populates="reviews")
