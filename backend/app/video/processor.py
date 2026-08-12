import json
import subprocess
from pathlib import Path
from typing import Any

from app.config import settings


from app.video.frames import FrameSample


class VideoProcessor:
    """Video metadata and frame extraction using ffprobe/ffmpeg when available."""

    def __init__(self, storage_path: str | None = None) -> None:
        path = Path(storage_path or settings.video_storage_path)
        if not path.is_absolute():
            path = settings.project_root / (storage_path or settings.video_storage_path)
        self.storage_path = path
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def get_metadata(self, video_path: str | Path) -> dict[str, Any]:
        path = Path(video_path)
        metadata: dict[str, Any] = {
            "path": str(path),
            "filename": path.name,
            "size_bytes": path.stat().st_size if path.exists() else 0,
        }

        try:
            result = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_format",
                    "-show_streams",
                    str(path),
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            probe = json.loads(result.stdout)
            video_stream = next(
                (s for s in probe.get("streams", []) if s.get("codec_type") == "video"),
                {},
            )
            metadata.update(
                {
                    "duration_seconds": float(probe.get("format", {}).get("duration", 0) or 0),
                    "width": video_stream.get("width"),
                    "height": video_stream.get("height"),
                    "fps": self._parse_fps(video_stream.get("avg_frame_rate", "0/0")),
                    "codec": video_stream.get("codec_name"),
                }
            )
        except (FileNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError):
            metadata["ffprobe_available"] = False

        return metadata

    @staticmethod
    def _parse_fps(fps_str: str) -> float | None:
        if not fps_str or fps_str == "0/0":
            return None
        if "/" in fps_str:
            num, den = fps_str.split("/", 1)
            den_f = float(den)
            return float(num) / den_f if den_f else None
        return float(fps_str)

    def extract_segment_frames(
        self,
        video_path: str | Path,
        output_dir: str | Path | None = None,
        max_frames: int | None = None,
    ) -> list[FrameSample]:
        max_frames = max_frames if max_frames is not None else settings.vision_max_frames
        image_size = settings.vision_image_size
        path = Path(video_path)
        out = Path(output_dir) if output_dir else path.parent / f"{path.stem}_frames"
        metadata = self.get_metadata(path)
        duration = float(metadata.get("duration_seconds") or 0)

        if duration <= 0:
            cap_frames = min(max_frames, 5)
            target_fps = 1.0
        elif duration <= 8:
            cap_frames = min(max_frames, 5)
            target_fps = max(1.5, cap_frames / duration)
        else:
            cap_frames = max_frames
            target_fps = max(1.0, min(cap_frames / duration, 2.0))

        paths = self.extract_frames(path, out, fps=target_fps, max_frames=cap_frames, image_size=image_size)
        if not paths:
            paths = self._extract_frames_opencv(path, out, cap_frames, image_size=image_size)

        samples: list[FrameSample] = []
        for i, fp in enumerate(paths):
            time_sec = (i / max(len(paths) - 1, 1)) * duration if duration > 0 else None
            samples.append(FrameSample(path=fp, index=i + 1, time_sec=time_sec))
        return samples

    def extract_frames(
        self,
        video_path: str | Path,
        output_dir: str | Path,
        fps: float = 1.0,
        max_frames: int = 16,
        image_size: int | None = None,
    ) -> list[str]:
        image_size = image_size or settings.vision_image_size
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        pattern = str(out / "frame_%04d.jpg")

        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(video_path),
                    "-vf",
                    f"fps={fps},scale={image_size}:-1",
                    "-frames:v",
                    str(max_frames),
                    pattern,
                ],
                capture_output=True,
                check=True,
                timeout=120,
            )
        except (FileNotFoundError, subprocess.CalledProcessError):
            return self._extract_frames_opencv(video_path, out, max_frames, image_size=image_size)

        return sorted(str(p) for p in out.glob("frame_*.jpg"))

    def _extract_frames_opencv(
        self, video_path: str | Path, output_dir: Path, max_frames: int, image_size: int | None = None
    ) -> list[str]:
        image_size = image_size or settings.vision_image_size
        try:
            import cv2
        except ImportError:
            return []

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return []

        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or max_frames
        step = max(total // max_frames, 1)
        paths: list[str] = []

        for i, frame_idx in enumerate(range(0, total, step)):
            if i >= max_frames:
                break
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok:
                break
            frame = self._resize_frame(frame, max_width=image_size)
            out_path = output_dir / f"frame_{i + 1:04d}.jpg"
            import cv2

            cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
            paths.append(str(out_path))

        cap.release()
        return paths

    def extract_frames_for_range(
        self,
        video_path: str | Path,
        start_sec: float,
        end_sec: float,
        output_dir: str | Path | None = None,
        max_frames: int | None = None,
    ) -> list[FrameSample]:
        """Extract evenly spaced frames between start_sec and end_sec (Atlas segment window)."""
        max_frames = max_frames if max_frames is not None else settings.batch_frames_per_segment
        image_size = settings.vision_image_size
        path = Path(video_path)
        start_sec = max(0.0, start_sec)
        end_sec = max(start_sec, end_sec)
        span = end_sec - start_sec

        out = Path(output_dir) if output_dir else path.parent / f"{path.stem}_seg_{int(start_sec * 10)}"
        out.mkdir(parents=True, exist_ok=True)

        if span <= 0:
            times = [start_sec]
        elif max_frames == 1:
            times = [start_sec + span / 2]
        else:
            times = [start_sec + (span * i / (max_frames - 1)) for i in range(max_frames)]

        try:
            import cv2
        except ImportError:
            return []

        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        samples: list[FrameSample] = []

        for i, time_sec in enumerate(times):
            cap.set(cv2.CAP_PROP_POS_MSEC, time_sec * 1000.0)
            ok, frame = cap.read()
            if not ok:
                continue
            frame = self._resize_frame(frame, max_width=image_size)
            out_path = out / f"frame_{i + 1:04d}.jpg"
            cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
            samples.append(FrameSample(path=str(out_path), index=i + 1, time_sec=time_sec))

        cap.release()
        return samples

    @staticmethod
    def _resize_frame(frame, max_width: int | None = None):
        max_width = max_width or settings.vision_image_size
        import cv2

        height, width = frame.shape[:2]
        if width <= max_width:
            return frame
        scale = max_width / width
        new_size = (max_width, int(height * scale))
        return cv2.resize(frame, new_size, interpolation=cv2.INTER_AREA)
