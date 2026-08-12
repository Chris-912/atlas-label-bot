from dataclasses import dataclass

from app.schemas import ActionObservation


@dataclass
class FrameSample:
    path: str
    index: int
    time_sec: float | None = None

    @property
    def caption(self) -> str:
        if self.time_sec is not None:
            return f"Frame {self.index} (~{self.time_sec:.1f}s)"
        return f"Frame {self.index}"


def subsample_frames(frames: list[FrameSample], max_count: int = 6) -> list[FrameSample]:
    if len(frames) <= max_count:
        return frames
    if max_count <= 1:
        return [frames[0]]
    step = (len(frames) - 1) / (max_count - 1)
    indices = [round(i * step) for i in range(max_count)]
    return [frames[i] for i in dict.fromkeys(indices)]
