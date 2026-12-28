"""Background Windows SMTC (System Media Transport Controls) metadata poller."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from PySide6.QtCore import QThread, Signal

from core.constants import MediaInfo, PlaybackStatus

logger = logging.getLogger(__name__)


def _import_smtc_backend() -> tuple[Any, Any, str] | tuple[None, None, str]:
    """Import winrt (preferred for Python 3.11+) or fallback to winsdk."""
    try:
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as SessionManager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as PBStatus,
        )

        return SessionManager, PBStatus, "winrt"
    except ImportError:
        pass

    try:
        from winsdk.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as SessionManager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as PBStatus,
        )

        return SessionManager, PBStatus, "winsdk"
    except ImportError:
        pass

    return None, None, "unavailable"


def _map_playback_status(raw_status: Any, pb_enum: Any) -> PlaybackStatus:
    try:
        if raw_status == pb_enum.PLAYING:
            return PlaybackStatus.PLAYING
        if raw_status == pb_enum.PAUSED:
            return PlaybackStatus.PAUSED
        if raw_status == pb_enum.STOPPED:
            return PlaybackStatus.STOPPED
    except Exception:
        pass
    return PlaybackStatus.UNKNOWN


class MediaDetectorWorker(QThread):
    """Non-blocking thread polling Windows SMTC for active media title, artist, and status."""

    media_changed = Signal(object)  # MediaInfo
    status_message = Signal(str)

    def __init__(self, poll_interval_sec: float = 1.0) -> None:
        super().__init__()
        self._stop_event = threading.Event()
        self._poll_interval = max(0.5, float(poll_interval_sec))
        self._last_signature: tuple[str, str, str, str] | None = None

    def set_poll_interval(self, interval_sec: float) -> None:
        """Adjust SMTC polling interval safely from the UI thread."""
        self._poll_interval = max(0.5, float(interval_sec))

    def stop(self) -> None:
        """Signal the polling loop to exit promptly."""
        self._stop_event.set()

    async def _poll_once(self, manager: Any, pb_enum: Any) -> MediaInfo:
        """Query SMTC sessions, preferring any currently PLAYING session."""
        target_session = None
        target_status = PlaybackStatus.UNKNOWN

        current = manager.get_current_session()
        if current is not None:
            try:
                info = current.get_playback_info()
                st = _map_playback_status(info.playback_status, pb_enum)
                if st == PlaybackStatus.PLAYING:
                    target_session = current
                    target_status = st
            except Exception:
                pass

        if target_session is None:
            try:
                sessions = manager.get_sessions()
                for session in sessions:
                    try:
                        info = session.get_playback_info()
                        st = _map_playback_status(info.playback_status, pb_enum)
                        if st == PlaybackStatus.PLAYING:
                            target_session = session
                            target_status = st
                            break
                    except Exception:
                        continue
            except Exception:
                pass

        if target_session is None and current is not None:
            target_session = current
            try:
                info = current.get_playback_info()
                target_status = _map_playback_status(info.playback_status, pb_enum)
            except Exception:
                target_status = PlaybackStatus.UNKNOWN

        if target_session is None:
            return MediaInfo(status=PlaybackStatus.STOPPED)

        try:
            props = await target_session.try_get_media_properties_async()
            title = str(getattr(props, "title", "") or "").strip() if props else ""
            artist = str(getattr(props, "artist", "") or "").strip() if props else ""
            album = str(getattr(props, "album_title", "") or "").strip() if props else ""
            app_id = str(getattr(target_session, "source_app_user_model_id", "") or "").strip()
            return MediaInfo(
                title=title,
                artist=artist,
                album=album,
                app_id=app_id,
                status=target_status,
            )
        except Exception as exc:
            logger.debug("SMTC media property lookup failed: %s", exc)
            return MediaInfo(status=target_status)

    def _emit_if_changed(self, info: MediaInfo) -> None:
        signature = (info.title, info.artist, info.app_id, info.status.value)
        if signature != self._last_signature:
            self._last_signature = signature
            self.media_changed.emit(info)

    def run(self) -> None:
        """Run dedicated asyncio loop polling Windows SMTC until stopped."""
        session_mgr_cls, pb_enum, backend = _import_smtc_backend()
        if session_mgr_cls is None:
            msg = "SMTC unavailable (install winrt-Windows.Media.Control or winsdk)"
            logger.warning(msg)
            self.status_message.emit(msg)
            self._emit_if_changed(MediaInfo(status=PlaybackStatus.UNKNOWN))
            while not self._stop_event.wait(1.0):
                pass
            return

        self.status_message.emit(f"SMTC active ({backend})")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        manager = None

        try:
            while not self._stop_event.is_set():
                try:
                    if manager is None:
                        manager = loop.run_until_complete(session_mgr_cls.request_async())
                    media = loop.run_until_complete(self._poll_once(manager, pb_enum))
                    self._emit_if_changed(media)
                except Exception as exc:
                    logger.debug("SMTC poll error (%s); resetting manager.", exc)
                    manager = None
                    self._emit_if_changed(MediaInfo(status=PlaybackStatus.UNKNOWN))
                self._stop_event.wait(self._poll_interval)
        finally:
            try:
                loop.close()
            except Exception:
                pass
