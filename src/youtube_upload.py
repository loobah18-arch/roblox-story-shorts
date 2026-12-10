"""YouTube metadata generation and guarded upload.

Audit note (2026-12): this repository previously had **no** YouTube uploader.
The credential source of truth is the sister repo
``loobah18-arch/roblox-auto-shorts``, which uses env/secret names
``CLIENT_ID``, ``CLIENT_SECRET`` and ``REFRESH_TOKEN`` plus an encrypted
refresh token at ``analytics/token.enc`` (OpenSSL AES-256-CBC, PBKDF2,
passphrase = client secret; see its ``yt_auth.yml``). This module adopts
exactly that scheme so the same secrets/token work in both repos:

- credentials are read from the environment only, accepting
  ``CLIENT_ID``/``YOUTUBE_CLIENT_ID``/``GOOGLE_CLIENT_ID`` (and the
  matching secret/token names);
- when ``analytics/token.enc`` is present (the workflow fetches it from
  ``roblox-auto-shorts`` at runtime), it is decrypted with the client
  secret and preferred over the ``REFRESH_TOKEN`` env value
  (``IGNORE_STORED_TOKEN=1`` skips it);
- GitHub secret *values* cannot be read or copied between repos via any
  API, so ``CLIENT_ID``/``CLIENT_SECRET`` must be mirrored into this
  repo's secrets once by the owner (same values as roblox-auto-shorts);
- the default privacy is ``unlisted`` and upload is disabled unless the
  pipeline is explicitly run with ``--upload unlisted|private|public``;
- a video that failed QC is never uploaded;
- a SHA-256 state file prevents duplicate uploads of the same file/title;
- secrets are never logged or written to artifacts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ALLOWED_PRIVACY = {"private", "unlisted", "public"}
_CREDENTIAL_ENV = {
    "client_id": ("CLIENT_ID", "YOUTUBE_CLIENT_ID", "GOOGLE_CLIENT_ID"),
    "client_secret": ("CLIENT_SECRET", "YOUTUBE_CLIENT_SECRET", "GOOGLE_CLIENT_SECRET"),
    "refresh_token": ("REFRESH_TOKEN", "YOUTUBE_REFRESH_TOKEN", "GOOGLE_REFRESH_TOKEN"),
}


def _clean(text: str, limit: int) -> str:
    cleaned = " ".join(str(text or "").split()).strip()
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[: limit - 1].rsplit(" ", 1)[0]
    return (cut or cleaned[: limit - 1]).rstrip() + "…"


def _timestamp(seconds: float) -> str:
    total = int(round(float(seconds)))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def build_upload_metadata(story: Any, shot_plan: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    data = story.dict() if hasattr(story, "dict") else dict(story)
    title = _clean(data.get("title") or "A Roblox Story", 92)
    premise = str(data.get("premise") or "").strip()
    objective = str(data.get("objective") or "").strip()
    lines: List[str] = []
    if premise:
        lines.append(premise)
    if objective and objective not in premise:
        lines.append(f"Goal: {objective}")
    lines.append("An original blocky 3D story short generated automatically (story, voice, storyboard, render, captions and QC in GitHub Actions).")
    if shot_plan and shot_plan.get("shots"):
        lines.append("")
        lines.append("Chapters:")
        seen_scenes = set()
        for shot in shot_plan["shots"]:
            scene = shot.get("scene")
            if scene in seen_scenes:
                continue
            seen_scenes.add(scene)
            label = shot.get("beat") or f"scene {scene}"
            lines.append(f"{_timestamp(float(shot.get('start', 0.0)))} {str(label).title()}")
    tags: List[str] = []
    for source in [data.get("keywords") or [], [data.get("story_archetype") or "", data.get("narrative_archetype") or ""]]:
        for item in source:
            tag = str(item).strip().lstrip("#")
            tag = re.sub(r"\s+", " ", tag)
            if tag and tag.lower() not in {t.lower() for t in tags}:
                tags.append(tag[:48])
    for tag in ["roblox story", "roblox shorts", "blocky story", "animated story"]:
        if tag not in {t.lower() for t in tags}:
            tags.append(tag)
    tags = tags[:18]
    hashtags = [f"#{re.sub(r'[^A-Za-z0-9]', '', tag)}" for tag in tags[:8]]
    hashtags = [tag for tag in hashtags if len(tag) > 1]
    description = "\n".join(lines)
    if hashtags:
        description += "\n\n" + " ".join(hashtags)
    return {
        "title": title,
        "description": _clean(description, 4700),
        "tags": tags,
        "hashtags": hashtags,
        "category_id": "24",
        "made_for_kids": False,
        "privacy_default": "unlisted",
    }



def _stored_refresh_token(client_secret: str) -> Optional[str]:
    """Decrypt ``analytics/token.enc`` as in roblox-auto-shorts.

    The sister repo's ``yt_auth.yml`` stores the OAuth refresh token with
    ``openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -a`` using the client
    secret as passphrase. Returns ``None`` when absent/undecryptable or
    when ``IGNORE_STORED_TOKEN`` is set. The passphrase is passed via env,
    never argv/logs.
    """
    if not client_secret or os.environ.get("IGNORE_STORED_TOKEN", "").strip().lower() in {"1", "true", "yes"}:
        return None
    candidates: List[Path] = []
    override = os.environ.get("YOUTUBE_TOKEN_ENC_PATH", "").strip()
    if override:
        candidates.append(Path(override))
    candidates.append(Path.cwd() / "analytics" / "token.enc")
    candidates.append(Path(__file__).resolve().parents[1] / "analytics" / "token.enc")
    token_path = next((path for path in candidates if path.exists()), None)
    if token_path is None:
        return None
    try:
        import subprocess

        result = subprocess.run(
            [
                "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                "-a", "-pass", "env:_YT_TOKPASS", "-in", str(token_path),
            ],
            env={**os.environ, "_YT_TOKPASS": str(client_secret).strip()},
            capture_output=True,
            timeout=30,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None
    token = result.stdout.decode(errors="ignore").strip()
    return token or None

def _credentials() -> Dict[str, str]:
    values: Dict[str, str] = {}
    missing: List[str] = []
    for key, names in _CREDENTIAL_ENV.items():
        value = ""
        for name in names:
            value = os.environ.get(name, "").strip()
            if value:
                break
        values[key] = value
        if not value:
            missing.append(names[0])
    values["_missing"] = missing  # type: ignore[assignment]
    return values


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_state(path: Optional[Path]) -> Dict[str, Any]:
    if path and Path(path).exists():
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_state(path: Optional[Path], state: Dict[str, Any]) -> None:
    if path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def upload_video(
    video_path: Path,
    metadata: Dict[str, Any],
    *,
    privacy: str = "unlisted",
    qc_passed: bool = True,
    state_path: Optional[Path] = None,
    thumbnail_path: Optional[Path] = None,
    dry_run: bool = False,
    http_client: Any = None,
) -> Dict[str, Any]:
    """Upload ``video_path`` if QC passed and credentials are configured.

    ``http_client`` is injectable for tests; production uses ``requests``.
    Returns a JSON-serialisable status dict. Never raises for missing
    credentials or duplicates — those are explicit statuses.
    """
    privacy = (privacy or "unlisted").lower()
    if privacy not in ALLOWED_PRIVACY:
        raise ValueError(f"privacy must be one of {sorted(ALLOWED_PRIVACY)}")
    video_path = Path(video_path)
    if not qc_passed:
        return {"status": "skipped_failed_qc", "privacy": privacy}
    if not video_path.exists():
        return {"status": "failed_missing_file", "privacy": privacy, "path": str(video_path)}

    file_hash = _file_sha256(video_path)
    upload_key = hashlib.sha256(f"{file_hash}:{metadata.get('title','')}".encode("utf-8")).hexdigest()
    state = _load_state(state_path)
    uploads = state.get("uploads", {}) if isinstance(state.get("uploads", {}), dict) else {}
    if upload_key in uploads:
        return {
            "status": "skipped_duplicate",
            "privacy": privacy,
            "video_id": uploads[upload_key].get("video_id"),
            "upload_key": upload_key,
        }
    if dry_run:
        return {"status": "dry_run", "privacy": privacy, "upload_key": upload_key, "would_upload": str(video_path)}

    credentials = _credentials()
    credentials.pop("_missing", None)
    # roblox-auto-shorts scheme: stored encrypted token wins over env token.
    stored_token = _stored_refresh_token(credentials.get("client_secret", ""))
    if stored_token:
        credentials["refresh_token"] = stored_token
    missing = [
        names[0]
        for key, names in _CREDENTIAL_ENV.items()
        if not str(credentials.get(key, "")).strip()
    ]
    if missing:
        return {"status": "skipped_missing_credentials", "privacy": privacy, "missing_env": missing}

    if http_client is None:
        import requests  # local import: keeps module importable without deps for metadata-only use

        http_client = requests

    token_response = http_client.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": credentials["client_id"],
            "client_secret": credentials["client_secret"],
            "refresh_token": credentials["refresh_token"],
            "grant_type": "refresh_token",
        },
        timeout=60,
    )
    token_response.raise_for_status()
    access_token = token_response.json().get("access_token", "")
    if not access_token:
        return {"status": "failed_token", "privacy": privacy}

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(video_path.stat().st_size),
    }
    body = {
        "snippet": {
            "title": metadata.get("title", "A Roblox Story")[:100],
            "description": metadata.get("description", "")[:5000],
            "tags": metadata.get("tags", []),
            "categoryId": str(metadata.get("category_id", "24")),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": bool(metadata.get("made_for_kids", False)),
        },
    }
    init_response = http_client.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers=headers,
        json=body,
        timeout=60,
    )
    init_response.raise_for_status()
    session_uri = init_response.headers.get("Location", "")
    if not session_uri:
        return {"status": "failed_no_upload_session", "privacy": privacy}

    payload = video_path.read_bytes()
    upload_response = http_client.put(
        session_uri,
        data=payload,
        headers={"Content-Type": "video/mp4", "Content-Length": str(len(payload))},
        timeout=1800,
    )
    upload_response.raise_for_status()
    result = upload_response.json() if hasattr(upload_response, "json") else {}
    video_id = result.get("id") if isinstance(result, dict) else None

    thumbnail_status = "not_requested"
    if thumbnail_path and Path(thumbnail_path).exists() and video_id:
        try:
            thumb_response = http_client.post(
                "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                params={"videoId": video_id, "uploadType": "media"},
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "image/png"},
                data=Path(thumbnail_path).read_bytes(),
                timeout=300,
            )
            thumb_response.raise_for_status()
            thumbnail_status = "uploaded"
        except Exception:
            thumbnail_status = "failed"

    uploads[upload_key] = {
        "video_id": video_id,
        "privacy": privacy,
        "file_sha256": file_hash,
        "uploaded_utc": datetime.now(timezone.utc).isoformat(),
        "thumbnail_status": thumbnail_status,
    }
    state["uploads"] = uploads
    _save_state(state_path, state)
    return {
        "status": "uploaded",
        "privacy": privacy,
        "video_id": video_id,
        "url": f"https://youtu.be/{video_id}" if video_id else None,
        "thumbnail_status": thumbnail_status,
        "upload_key": upload_key,
    }
