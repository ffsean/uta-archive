"""YouTube Data API scanning helpers migrated from notebook cell00.

The module has no import-time network calls and accepts an injected service,
which keeps it usable in GitHub Actions and straightforward to test.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Iterable
from urllib.parse import unquote_plus


def get_upload_playlist_id(channel_id: str) -> str:
    """Convert a YouTube channel UC... ID to its uploads UU... playlist."""
    value = str(channel_id or "").strip()
    return "UU" + value[2:] if value.startswith("UC") else value


def extract_playlist_id(value: str) -> str:
    """Extract a playlist ID from a URL or return a supplied ID unchanged."""
    raw = unquote_plus(str(value or "").strip())
    match = re.search(r"[?&]list=([A-Za-z0-9_-]+)", raw)
    if match:
        return match.group(1)
    return raw


def parse_playlist_input(raw: str) -> tuple[str, str | None]:
    """Parse optional trailing `,all` or `,check` playlist flags."""
    value = str(raw or "").strip()
    if "," in value:
        identifier, flag = value.rsplit(",", 1)
        flag = flag.strip().lower()
        if flag in {"all", "check"}:
            return identifier.strip(), flag
    return value, None


def is_valid_singing_title(title: str, keywords: Iterable[str] | None = None) -> bool:
    """Apply the legacy cell00 singing-title keyword filter."""
    if not isinstance(title, str):
        return False
    if keywords is None:
        keywords = (
            "歌枠", "歌回", "歌窗", "歌配信", "歌雑", "歌雜", "歌います", "歌う", "うた",
            "唄", "弾き語り", "歌ってみた", "歌って", "歌える", "歌のみ", "歌縛り",
            "カラオケ", "ライブ", "LIVE", "Live", "live", "シンガー", "ボーカル",
            "karaoke", "singing", "sing", "song", "songs", "vocal", "music", "cover",
            "唱歌", "翻唱", "歌唱", "setlist", "セットリスト", "セトリ",
        )
    lowered = title.casefold()
    return any(str(word).casefold() in lowered for word in keywords)


class YouTubeScanner:
    """Small stateful API client with quota-key rotation and safe-stop scanning."""

    def __init__(self, api_keys: Iterable[str], service_factory: Callable[[str], Any]):
        self.api_keys = [str(key).strip() for key in api_keys if str(key).strip()]
        self.service_factory = service_factory
        self.key_index = 0
        self.service = self._make_service()

    def _make_service(self):
        if self.key_index >= len(self.api_keys):
            return None
        return self.service_factory(self.api_keys[self.key_index])

    def rotate_key(self) -> bool:
        self.key_index += 1
        self.service = self._make_service()
        return self.service is not None

    def call_api(self, func: Callable[..., Any], **kwargs):
        """Execute a supplied request callable; rotate only on quotaExceeded.

        For a request that must survive key rotation, use _call_resource so the
        request is rebuilt from the newly-created service after each rotation.
        """
        while self.service is not None:
            try:
                return func(**kwargs).execute()
            except Exception as exc:
                if "quotaExceeded" not in str(exc):
                    raise
                if not self.rotate_key():
                    return None
        return None

    def _call_resource(self, resource_name: str, method_name: str, **kwargs):
        """Build the API request from the current service on every retry."""
        while self.service is not None:
            resource = getattr(self.service, resource_name)()
            request = getattr(resource, method_name)(**kwargs)
            try:
                return request.execute()
            except Exception as exc:
                if "quotaExceeded" not in str(exc):
                    raise
                if not self.rotate_key():
                    return None
        return None

    def scan_playlist(self, playlist_id: str, processed_ids: set[str] | None = None) -> list[dict[str, str]]:
        """Collect newest playlist videos and stop at the first processed ID."""
        processed = processed_ids or set()
        videos: list[dict[str, str]] = []
        token = None
        while self.service is not None:
            response = self._call_resource(
                "playlistItems", "list",
                part="snippet,contentDetails", playlistId=playlist_id,
                maxResults=50, pageToken=token,
            )
            if not response:
                break
            stop = False
            for item in response.get("items", []):
                details = item.get("contentDetails") or {}
                snippet = item.get("snippet") or {}
                video_id = details.get("videoId")
                if not video_id:
                    continue
                if video_id in processed:
                    stop = True
                    break
                videos.append({
                    "video_id": video_id,
                    "video_title": snippet.get("title", ""),
                    "published_at": details.get("videoPublishedAt") or snippet.get("publishedAt", ""),
                    # playlistItems includes the owning channel; publisher needs it
                    # to map a playlist song back to the existing vtubers.csv row.
                    "channel_id": snippet.get("channelId", ""),
                    "channel_name": snippet.get("channelTitle", ""),
                })
            token = response.get("nextPageToken")
            if stop or not token:
                break
        return videos

    def scan_channel(self, channel_id: str, processed_ids: set[str] | None = None) -> list[dict[str, str]]:
        """Scan a channel's uploads playlist using the legacy safe-stop rule."""
        return self.scan_playlist(get_upload_playlist_id(channel_id), processed_ids)


def call_api(client: YouTubeScanner, func: Callable[..., Any], **kwargs):
    """Functional wrapper matching the backend module interface."""
    return client.call_api(func, **kwargs)


def scan_channel(client: YouTubeScanner, channel_id: str, processed_ids: set[str] | None = None):
    return client.scan_channel(channel_id, processed_ids)


def scan_playlist(client: YouTubeScanner, playlist_id: str, processed_ids: set[str] | None = None):
    return client.scan_playlist(playlist_id, processed_ids)
