"""Small shared helpers: logging, JSON, subprocesses, media probes, colours."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, List, Optional, Sequence

LOG = logging.getLogger("roblox_story")


class CommandError(RuntimeError):
    """Raised when an external command exits non-zero."""

    def __init__(self, cmd: Sequence[str], returncode: int, stderr: str = ""):
        self.cmd = list(cmd)
        self.returncode = returncode
        self.stderr = stderr
        tail = stderr.strip().splitlines()[-12:]
        message = f"Command failed ({returncode}): {' '.join(self.cmd)}"
        if tail:
            message += "\n" + "\n".join(tail)
        super().__init__(message)


def setup_logging(log_file: Optional[Path] = None, level: str = "INFO") -> logging.Logger:
    """Configure console logging once and optionally mirror it to a file."""
    LOG.setLevel(getattr(logging, level.upper(), logging.INFO))
    LOG.propagate = False
    if not LOG.handlers:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
        LOG.addHandler(console)
    if log_file is not None:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        resolved = str(log_file.resolve())
        already = any(
            isinstance(handler, logging.FileHandler)
            and getattr(handler, "baseFilename", "") == resolved
            for handler in LOG.handlers
        )
        if not already:
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
            )
            LOG.addHandler(file_handler)
    return LOG


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def json_dump(data: Any, path: Path, indent: int = 2) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=indent, ensure_ascii=False)
        handle.write("\n")
    tmp.replace(path)
    return path


def json_load(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def slugify(text: str, max_length: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (slug or "roblox-story")[:max_length].strip("-")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    raw = (value or "#ffffff").lstrip("#")
    if len(raw) == 3:
        raw = "".join(char * 2 for char in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex colour: {value!r}")
    return tuple(int(raw[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]


def hex_to_rgba(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    red, green, blue = hex_to_rgb(value)
    return red, green, blue, alpha


def run_command(
    cmd: Sequence[str],
    *,
    cwd: Optional[Path] = None,
    timeout: Optional[float] = None,
    log_file: Optional[Path] = None,
    check: bool = True,
    env: Optional[dict] = None,
) -> subprocess.CompletedProcess:
    """Run a command, capture output, optionally append it to a log file."""
    cmd = [str(part) for part in cmd]
    LOG.debug("run: %s", " ".join(cmd))
    merged_env = os.environ.copy()
    if env:
        merged_env.update({str(key): str(value) for key, value in env.items()})
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            timeout=timeout,
            capture_output=True,
            text=True,
            env=merged_env,
        )
    except FileNotFoundError as exc:
        raise CommandError(cmd, 127, str(exc)) from exc
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        raise CommandError(cmd, 124, f"Timed out after {timeout}s\n{stderr}") from exc

    if log_file is not None:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as handle:
            handle.write(f"\n$ {' '.join(cmd)}\n")
            if result.stdout:
                handle.write(result.stdout)
            if result.stderr:
                handle.write(result.stderr)

    if check and result.returncode != 0:
        raise CommandError(cmd, result.returncode, result.stderr or result.stdout)
    return result


def which(binary: str) -> Optional[str]:
    return shutil.which(binary)


def ensure_ffmpeg(*binaries: str) -> None:
    """Fail early with a clear message when required media tools are absent."""
    required = binaries or ("ffmpeg", "ffprobe")
    missing = [binary for binary in required if shutil.which(binary) is None]
    if missing:
        raise FileNotFoundError(f"Missing required tools: {', '.join(missing)}")


def ffprobe_json(path: Path) -> dict:
    result = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    return json.loads(result.stdout)


def media_duration(path: Path) -> float:
    try:
        probe = ffprobe_json(path)
        return float(probe.get("format", {}).get("duration", 0.0) or 0.0)
    except Exception:
        return 0.0


def audio_duration(path: Path) -> float:
    return media_duration(path)


def safe_rmtree(path: Path) -> None:
    path = Path(path)
    if path.exists():
        shutil.rmtree(path)


def find_font(preferred_name: str, assets_fonts: Path, fallbacks: Iterable[str] = ()) -> Optional[Path]:
    """Find a bundled font first, then a system font by filename stem."""
    for bundled_name in (
        f"{preferred_name}.ttf",
        f"{preferred_name}-Regular.ttf",
        f"{preferred_name}-Bold.ttf",
    ):
        bundled = assets_fonts / bundled_name
        if bundled.exists():
            return bundled
    candidates = list(fallbacks) + [
        "DejaVuSans-Bold.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Bold.ttf",
    ]
    search_roots = [
        Path("/usr/share/fonts"),
        Path("/system/fonts"),
        Path("/data/data/ai.antigem/files/usr/share/fonts"),
        Path.home() / ".fonts",
        assets_fonts,
    ]
    for candidate in candidates:
        for root in search_roots:
            if not root.exists():
                continue
            for match in root.rglob(candidate):
                return match
    return None


def count_words(text: str) -> int:
    return len([word for word in re.split(r"\s+", text.strip()) if word])


def write_silent_wav(path: Path, duration: float, sample_rate: int = 44100) -> Path:
    import wave

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(duration * sample_rate))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * frames)
    return path


def copy_if_missing(source: Path, destination: Path) -> Path:
    destination = Path(destination)
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    return destination


def now_stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def format_seconds(value: float) -> str:
    return f"{value:.2f}s"
