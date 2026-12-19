from __future__ import annotations

import base64
import json
import os
import urllib.request
from pathlib import Path

from tools.base import ToolResult

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MiB
_ALLOWED_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


class VisionAnalyzer:
    def __init__(
        self,
        model: str = "gpt-4.1-mini",
        allowed_root: str | Path | None = None,
        max_bytes: int = MAX_IMAGE_BYTES,
    ):
        self.model = model
        root = allowed_root or os.getenv("AIBA_WORKSPACE_DIR") or Path.cwd()
        self.allowed_root = Path(root).expanduser().resolve()
        self.max_bytes = max_bytes

    def analyze(
        self,
        image_path: str,
        instruction: str = "Describe the interface and actionable elements.",
    ) -> ToolResult:
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            return ToolResult(False, error="OPENAI_API_KEY is required for vision analysis")
        try:
            resolved = Path(image_path).expanduser().resolve(strict=True)
        except FileNotFoundError:
            return ToolResult(False, error="Image not found")
        except OSError as exc:
            return ToolResult(False, error=f"Invalid image path: {exc}")
        if not resolved.is_relative_to(self.allowed_root):
            return ToolResult(False, error="Image path is outside the allowed workspace directory")
        if not resolved.is_file():
            return ToolResult(False, error="Image path must be a regular file")
        mime = _ALLOWED_IMAGE_TYPES.get(resolved.suffix.lower())
        if not mime:
            return ToolResult(
                False,
                error=f"Unsupported image format: {resolved.suffix or '(none)'}",
            )
        size = resolved.stat().st_size
        if size <= 0:
            return ToolResult(False, error="Image file is empty")
        if size > self.max_bytes:
            return ToolResult(
                False,
                error=f"Image exceeds maximum allowed size ({self.max_bytes} bytes)",
            )
        data = base64.b64encode(resolved.read_bytes()).decode("ascii")
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": instruction},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{data}"},
                        },
                    ],
                }
            ],
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return ToolResult(
                    True,
                    json.loads(r.read())["choices"][0]["message"]["content"],
                )
        except Exception as exc:
            return ToolResult(False, error=f"Vision request failed: {exc}")
