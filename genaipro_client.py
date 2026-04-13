"""
GenAIPro API Client — Veo V2 Video & Image Generation

Covers all Veo V2 endpoints:
  - Text-to-Video
  - Frames-to-Video (start + end frame)
  - Ingredients-to-Video (reference images)
  - Create Image (with optional reference images)
  - Task polling & history
  - Credits
"""

import time
import requests
from pathlib import Path
from dataclasses import dataclass, field

BASE_URL = "https://genaipro.vn/api"

# Aspect ratios
VIDEO_LANDSCAPE = "VIDEO_ASPECT_RATIO_LANDSCAPE"
VIDEO_PORTRAIT = "VIDEO_ASPECT_RATIO_PORTRAIT"
IMAGE_LANDSCAPE = "IMAGE_ASPECT_RATIO_LANDSCAPE"
IMAGE_PORTRAIT = "IMAGE_ASPECT_RATIO_PORTRAIT"

# Task statuses
STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"


@dataclass
class TaskResult:
    id: str
    prompt: str
    status: str
    file_urls: list[str] = field(default_factory=list)
    error: str | None = None
    created_at: str = ""


class GenAIProClient:
    """Client for the GenAIPro Veo V2 API."""

    def __init__(self, api_token: str):
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_token}",
        })

    # ── Credits ──────────────────────────────────────────────────────

    def get_credits(self) -> list[dict]:
        """Get Veo credit quota and usage by package."""
        resp = self.session.get(f"{BASE_URL}/v2/veo/credits")
        resp.raise_for_status()
        return resp.json()

    # ── History ──────────────────────────────────────────────────────

    def get_histories(self, page: int = 1, page_size: int = 20) -> dict:
        """Get paginated generation history."""
        resp = self.session.get(
            f"{BASE_URL}/v2/veo/histories",
            params={"page": page, "page_size": page_size},
        )
        resp.raise_for_status()
        return resp.json()

    # ── Task polling ─────────────────────────────────────────────────

    def get_task(self, task_id: str) -> TaskResult:
        """Get current status of a generation task."""
        resp = self.session.get(f"{BASE_URL}/v2/veo/tasks/{task_id}")
        resp.raise_for_status()
        data = resp.json()
        return TaskResult(
            id=data["id"],
            prompt=data.get("prompt", ""),
            status=data["status"],
            file_urls=data.get("file_urls", []),
            error=data.get("error"),
            created_at=data.get("created_at", ""),
        )

    def poll_until_done(
        self, task_id: str, interval: float = 5.0, timeout: float = 600.0
    ) -> TaskResult:
        """Poll a task until it completes or fails. Returns the final TaskResult."""
        elapsed = 0.0
        while elapsed < timeout:
            result = self.get_task(task_id)
            if result.status in (STATUS_COMPLETED, STATUS_FAILED):
                return result
            time.sleep(interval)
            elapsed += interval
        raise TimeoutError(
            f"Task {task_id} did not complete within {timeout}s"
        )

    # ── Text-to-Video ────────────────────────────────────────────────

    def text_to_video(
        self,
        prompt: str,
        aspect_ratio: str = VIDEO_LANDSCAPE,
        number_of_videos: int = 1,
    ) -> list[dict]:
        """
        Generate videos from a text prompt.

        Returns list of task dicts with 'id' for polling.
        """
        resp = self.session.post(
            f"{BASE_URL}/v2/veo/text-to-video",
            json={
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "number_of_videos": number_of_videos,
            },
        )
        resp.raise_for_status()
        return resp.json()["histories"]

    # ── Frames-to-Video ──────────────────────────────────────────────

    def frames_to_video(
        self,
        prompt: str,
        start_image: str | Path,
        end_image: str | Path | None = None,
        aspect_ratio: str = VIDEO_LANDSCAPE,
        number_of_videos: int = 1,
    ) -> list[dict]:
        """
        Generate video from start frame (required) and optional end frame.

        start_image / end_image: file paths to JPEG/PNG/WEBP images (max 20 MB each).
        Returns list of task dicts with 'id' for polling.
        """
        files = [("start_image", _open_image(start_image))]
        if end_image is not None:
            files.append(("end_image", _open_image(end_image)))

        data = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "number_of_videos": str(number_of_videos),
        }
        resp = self.session.post(
            f"{BASE_URL}/v2/veo/frames-to-video",
            data=data,
            files=files,
        )
        resp.raise_for_status()
        return resp.json()["histories"]

    # ── Ingredients-to-Video ─────────────────────────────────────────

    def ingredients_to_video(
        self,
        prompt: str,
        reference_images: list[str | Path],
        number_of_videos: int = 1,
    ) -> list[dict]:
        """
        Generate video from 1-3 reference images and a text prompt.
        Aspect ratio is fixed to landscape.

        Returns list of task dicts with 'id' for polling.
        """
        if not 1 <= len(reference_images) <= 3:
            raise ValueError("Provide 1 to 3 reference images")

        files = [
            ("reference_images", _open_image(img)) for img in reference_images
        ]
        data = {
            "prompt": prompt,
            "number_of_videos": str(number_of_videos),
        }
        resp = self.session.post(
            f"{BASE_URL}/v2/veo/ingredients-to-video",
            data=data,
            files=files,
        )
        resp.raise_for_status()
        return resp.json()["histories"]

    # ── Create Image ─────────────────────────────────────────────────

    def create_image(
        self,
        prompt: str,
        aspect_ratio: str = IMAGE_LANDSCAPE,
        number_of_images: int = 1,
        reference_images: list[str | Path] | None = None,
    ) -> dict:
        """
        Generate AI images from a text prompt, with optional reference images (0-5).

        Returns a task status dict with 'id' for polling.
        """
        files = []
        if reference_images:
            if len(reference_images) > 5:
                raise ValueError("Maximum 5 reference images allowed")
            files = [
                ("reference_images", _open_image(img))
                for img in reference_images
            ]

        data = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "number_of_images": str(number_of_images),
        }
        resp = self.session.post(
            f"{BASE_URL}/v2/veo/create-image",
            data=data,
            files=files if files else None,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Download helper ──────────────────────────────────────────────

    def download_file(self, url: str, dest: str | Path) -> Path:
        """Download a generated file to a local path."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        resp = self.session.get(url, stream=True)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return dest

    # ── User info ────────────────────────────────────────────────────

    def get_user_info(self) -> dict:
        """Get basic user info (id, username, balance)."""
        resp = self.session.get(f"{BASE_URL}/v2/me")
        resp.raise_for_status()
        return resp.json()


# ── Helpers ──────────────────────────────────────────────────────────

def _open_image(path: str | Path) -> tuple[str, bytes, str]:
    """Open an image file and return a (filename, bytes, mime) tuple for multipart upload."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {p}")

    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    mime = mime_map.get(p.suffix.lower(), "application/octet-stream")
    return (p.name, p.read_bytes(), mime)
