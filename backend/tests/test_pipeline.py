import asyncio

import pytest

from app.db.models import Segment
from app.db.session import SessionLocal, init_db
from app.services.pipeline import LabelingPipeline


@pytest.fixture
def db():
    init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_mock_pipeline_runs(db, tmp_path, monkeypatch):
    from app.config import settings

    video = tmp_path / "test.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00")

    monkeypatch.setattr(settings, "ai_api_key", "")

    segment = Segment(video_path=str(video), original_filename="test.mp4")
    db.add(segment)
    db.commit()
    db.refresh(segment)

    pipeline = LabelingPipeline(db)
    result = asyncio.run(pipeline.run_full_pipeline(segment.id))

    assert result.final_label
    assert result.observations.actions
    assert result.validation.recommendation in ("ready", "review", "stop")
