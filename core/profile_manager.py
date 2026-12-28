"""Thread-safe JSON persistence and case-insensitive SMTC profile matcher."""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from core.constants import (
    CONFIG_PATH,
    PRESETS_PATH,
    SONG_PROFILES_PATH,
    AppConfig,
    PresetProfile,
    SongProfile,
    default_builtin_presets,
)

logger = logging.getLogger(__name__)


class ProfileManager:
    """Manages config.json, data/presets.json, and data/song_profiles.json safely."""

    def __init__(
        self,
        config_path: Path = CONFIG_PATH,
        presets_path: Path = PRESETS_PATH,
        song_profiles_path: Path = SONG_PROFILES_PATH,
    ) -> None:
        self._lock = threading.RLock()
        self.config_path = Path(config_path)
        self.presets_path = Path(presets_path)
        self.song_profiles_path = Path(song_profiles_path)

        self._config = AppConfig()
        self._presets: dict[str, PresetProfile] = {}
        self._song_profiles: list[SongProfile] = []

        self.load_all()

    def load_all(self) -> None:
        """Load configuration, presets, and song profiles from disk with auto-recovery."""
        with self._lock:
            self._config = self._load_config()
            self._presets = self._load_presets()
            self._song_profiles = self._load_song_profiles()

    @staticmethod
    def _atomic_write_json(path: Path, payload: Any) -> None:
        """Atomically persist JSON payload via a sibling .tmp file and os.replace."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def _load_config(self) -> AppConfig:
        if not self.config_path.exists():
            cfg = AppConfig()
            self._atomic_write_json(self.config_path, cfg.to_dict())
            return cfg
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                raise ValueError("config.json root must be an object")
            return AppConfig.from_dict(raw)
        except Exception as exc:
            logger.warning("Malformed config.json (%s); restoring defaults.", exc)
            cfg = AppConfig()
            self._atomic_write_json(self.config_path, cfg.to_dict())
            return cfg

    def _load_presets(self) -> dict[str, PresetProfile]:
        builtins = {p.name: p for p in default_builtin_presets()}
        loaded: dict[str, PresetProfile] = {}

        if self.presets_path.exists():
            try:
                with open(self.presets_path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                items = raw.get("presets", []) if isinstance(raw, dict) else []
                for entry in items:
                    if isinstance(entry, dict):
                        preset = PresetProfile.from_dict(entry)
                        loaded[preset.name] = preset
            except Exception as exc:
                logger.warning("Malformed presets.json (%s); restoring factory presets.", exc)

        # Ensure all factory presets remain present while preserving any custom edits/additions.
        if not loaded:
            loaded = dict(builtins)
            self._save_presets_unlocked(loaded)
        else:
            missing_builtin = False
            for name, preset in builtins.items():
                if name not in loaded:
                    loaded[name] = preset
                    missing_builtin = True
            if missing_builtin:
                self._save_presets_unlocked(loaded)
        return loaded

    def _load_song_profiles(self) -> list[SongProfile]:
        if not self.song_profiles_path.exists():
            self._atomic_write_json(self.song_profiles_path, {"version": 1, "profiles": []})
            return []
        try:
            with open(self.song_profiles_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            items = raw.get("profiles", []) if isinstance(raw, dict) else []
            profiles: list[SongProfile] = []
            for entry in items:
                if isinstance(entry, dict):
                    profile = SongProfile.from_dict(entry)
                    if not profile.id:
                        profile.id = uuid.uuid4().hex[:12]
                    profiles.append(profile)
            return profiles
        except Exception as exc:
            logger.warning("Malformed song_profiles.json (%s); starting empty.", exc)
            self._atomic_write_json(self.song_profiles_path, {"version": 1, "profiles": []})
            return []

    def _save_presets_unlocked(self, presets: dict[str, PresetProfile]) -> None:
        payload = {
            "version": 1,
            "presets": [p.to_dict() for p in presets.values()],
        }
        self._atomic_write_json(self.presets_path, payload)

    def _save_song_profiles_unlocked(self, profiles: list[SongProfile]) -> None:
        payload = {
            "version": 1,
            "profiles": [p.to_dict() for p in profiles],
        }
        self._atomic_write_json(self.song_profiles_path, payload)

    # ---- Config API ----

    def get_config(self) -> AppConfig:
        """Return a validated copy of the active AppConfig."""
        with self._lock:
            return AppConfig.from_dict(self._config.to_dict())

    def save_config(self, config: AppConfig) -> AppConfig:
        """Validate and persist AppConfig to config.json."""
        validated = config.validated()
        with self._lock:
            self._config = validated
            self._atomic_write_json(self.config_path, validated.to_dict())
            return AppConfig.from_dict(validated.to_dict())

    # ---- Preset API ----

    def list_presets(self) -> list[PresetProfile]:
        """Return all available presets (built-in and custom)."""
        with self._lock:
            return [PresetProfile.from_dict(p.to_dict()) for p in self._presets.values()]

    def get_preset(self, name: str) -> PresetProfile | None:
        """Return a preset by exact name (case-insensitive fallback)."""
        with self._lock:
            if name in self._presets:
                return PresetProfile.from_dict(self._presets[name].to_dict())
            low = name.strip().lower()
            for key, preset in self._presets.items():
                if key.lower() == low:
                    return PresetProfile.from_dict(preset.to_dict())
            return None

    def save_preset(self, name: str, gains_db: Sequence[float], description: str = "") -> PresetProfile:
        """Create or update a preset profile and persist to presets.json."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Preset name cannot be empty.")
        with self._lock:
            existing = self._presets.get(clean_name)
            preset = PresetProfile(
                name=clean_name,
                gains_db=list(gains_db),
                description=description or (existing.description if existing else "Custom target curve"),
                builtin=existing.builtin if existing else False,
            )
            self._presets[clean_name] = preset
            self._save_presets_unlocked(self._presets)
            return PresetProfile.from_dict(preset.to_dict())

    def delete_preset(self, name: str) -> bool:
        """Delete a non-built-in preset by name. Returns True if removed."""
        with self._lock:
            preset = self._presets.get(name)
            if preset is None or preset.builtin:
                return False
            del self._presets[name]
            self._save_presets_unlocked(self._presets)
            return True

    # ---- Song Profile API ----

    def list_song_profiles(self) -> list[SongProfile]:
        """Return all saved SMTC song/artist EQ profiles."""
        with self._lock:
            return [SongProfile.from_dict(p.to_dict()) for p in self._song_profiles]

    def save_song_profile(
        self,
        title: str,
        artist: str,
        gains_db: Sequence[float],
        keywords: Sequence[str] | None = None,
        profile_id: str | None = None,
    ) -> SongProfile:
        """Create or update a song/artist EQ profile in song_profiles.json."""
        clean_title = title.strip()
        clean_artist = artist.strip()
        clean_keywords = [k.strip() for k in (keywords or []) if k and k.strip()]
        if not (clean_title or clean_artist or clean_keywords):
            raise ValueError("Provide at least a song title, artist, or keyword.")

        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            target_idx: int | None = None
            if profile_id:
                for idx, existing in enumerate(self._song_profiles):
                    if existing.id == profile_id:
                        target_idx = idx
                        break
            elif clean_title or clean_artist:
                low_t = clean_title.lower()
                low_a = clean_artist.lower()
                for idx, existing in enumerate(self._song_profiles):
                    if existing.title.lower() == low_t and existing.artist.lower() == low_a:
                        target_idx = idx
                        break
            else:
                norm_kw = sorted({k.lower() for k in clean_keywords})
                for idx, existing in enumerate(self._song_profiles):
                    if (
                        not existing.title
                        and not existing.artist
                        and sorted({k.lower() for k in existing.keywords}) == norm_kw
                    ):
                        target_idx = idx
                        break

            final_id = self._song_profiles[target_idx].id if target_idx is not None else uuid.uuid4().hex[:12]
            profile = SongProfile(
                id=final_id,
                title=clean_title,
                artist=clean_artist,
                gains_db=list(gains_db),
                keywords=clean_keywords,
                updated_at=now_iso,
            )
            if target_idx is not None:
                self._song_profiles[target_idx] = profile
            else:
                self._song_profiles.append(profile)
            self._save_song_profiles_unlocked(self._song_profiles)
            return SongProfile.from_dict(profile.to_dict())

    def delete_song_profile(self, profile_id: str) -> bool:
        """Delete a saved song profile by ID."""
        with self._lock:
            original_len = len(self._song_profiles)
            self._song_profiles = [p for p in self._song_profiles if p.id != profile_id]
            if len(self._song_profiles) == original_len:
                return False
            self._save_song_profiles_unlocked(self._song_profiles)
            return True

    def match_song_profile(self, title: str, artist: str) -> SongProfile | None:
        """Match SMTC title/artist against saved profiles using case-insensitive priority scoring.

        Priority:
          100: exact title AND exact artist
           80: exact title (profile has no artist or artist substring matches)
           60: substring title AND substring artist
           45: substring title only
           35: keyword match in "artist title"
           25: artist-only exact/substring match
        """
        q_title = title.strip().lower()
        q_artist = artist.strip().lower()
        if not q_title and not q_artist:
            return None
        combined = f"{q_artist} {q_title}".strip()

        with self._lock:
            best_score = 0
            best_profile: SongProfile | None = None

            for profile in self._song_profiles:
                p_title = profile.title.lower()
                p_artist = profile.artist.lower()
                score = 0

                if p_title and q_title and p_artist and q_artist:
                    if p_title == q_title and p_artist == q_artist:
                        score = 100
                    elif p_title == q_title and (p_artist in q_artist or q_artist in p_artist):
                        score = 88
                    elif (p_title in q_title or q_title in p_title) and (
                        p_artist in q_artist or q_artist in p_artist
                    ):
                        score = 60
                elif p_title and q_title:
                    if p_title == q_title:
                        score = 80 if not p_artist else 70
                    elif p_title in q_title:
                        score = 45
                elif p_artist and q_artist and not p_title:
                    if p_artist == q_artist:
                        score = 30
                    elif p_artist in q_artist:
                        score = 25

                if score == 0 and profile.keywords:
                    for kw in profile.keywords:
                        kw_low = kw.lower()
                        if kw_low and kw_low in combined:
                            score = max(score, 35)

                if score > best_score:
                    best_score = score
                    best_profile = profile

            if best_profile is None:
                return None
            return SongProfile.from_dict(best_profile.to_dict())
