"""Shared constants, color tokens, enums, and validated dataclasses for ArloEQ."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Sequence

APP_NAME = "ArloEQ"
APP_VERSION = "1.0.0"
APP_USER_MODEL_ID = "ArloEQ.AdaptiveEqualizer.1.0"
SINGLE_INSTANCE_KEY = "ArloEQ_SingleInstance_Lock_v1"

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

CONFIG_PATH = BASE_DIR / "config.json"
PRESETS_PATH = DATA_DIR / "presets.json"
SONG_PROFILES_PATH = DATA_DIR / "song_profiles.json"

LOGO_SVG_PATH = ASSETS_DIR / "arloeq_logo.svg"
TRAY_SVG_PATH = ASSETS_DIR / "arloeq_tray.svg"
LOGO_PNG_PATH = ASSETS_DIR / "arloeq_logo.png"
LOGO_ICO_PATH = ASSETS_DIR / "arloeq_logo.ico"

DEFAULT_APO_PROFILE_PATH = r"C:\Program Files\EqualizerAPO\config\auto_eq_profile.txt"

FREQ_BANDS: tuple[int, ...] = (32, 64, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
FREQ_LABELS: tuple[str, ...] = ("32", "64", "125", "250", "500", "1k", "2k", "4k", "8k", "16k")
NUM_BANDS = len(FREQ_BANDS)

GAIN_MIN_DB = -12.0
GAIN_MAX_DB = 12.0
PREAMP_HEADROOM_DB = 0.5
BAND_NOISE_FLOOR_DBFS = -75.0
SPECTRUM_DISPLAY_MIN_DB = -80.0
SPECTRUM_DISPLAY_MAX_DB = 0.0

DEFAULT_PRESET_NAME = "Balanced Clarity"

# Macro tone-shaping weights across the 10 octave bands (32 Hz .. 16 kHz)
BASS_WEIGHTS: tuple[float, ...] = (0.85, 1.0, 0.55, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
VOICES_WEIGHTS: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0, 0.45, 0.85, 1.0, 0.65, 0.0, 0.0)
TREBLE_WEIGHTS: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.45, 0.90, 1.0)
MACRO_MIN_DB = -6.0
MACRO_MAX_DB = 12.0

# Dark mode palette tokens
COLOR_BG = "#121417"
COLOR_CARD = "#1C1F24"
COLOR_CARD_ALT = "#16191E"
COLOR_BORDER = "#2A2F38"
COLOR_TEXT = "#F1F5F9"
COLOR_TEXT_MUTED = "#94A3B8"
COLOR_ACCENT_BLUE = "#3B82F6"
COLOR_ACCENT_CYAN = "#06B6D4"
COLOR_ACCENT_TEAL = "#10B981"
COLOR_WARNING = "#F59E0B"
COLOR_DANGER = "#EF4444"


class OperationMode(str, Enum):
    """User-selectable high-level engine mode."""

    HYBRID = "hybrid"
    ALWAYS_ADAPTIVE = "always_adaptive"


class ActiveMode(str, Enum):
    """Current live state reported by the EQ engine."""

    MATCHED_PROFILE = "Matched Profile"
    ADAPTIVE_FFT = "Adaptive FFT"
    MANUAL = "Manual"


class EQFormat(str, Enum):
    """Equalizer APO configuration output format."""

    GRAPHIC = "graphic"
    PARAMETRIC = "parametric"


class PlaybackStatus(str, Enum):
    """Normalized SMTC playback status."""

    PLAYING = "PLAYING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    UNKNOWN = "UNKNOWN"


def clamp_value(value: float, low: float, high: float) -> float:
    """Clamp a numeric value strictly to [low, high]."""
    return max(low, min(high, float(value)))


def clamp_gains(gains: Sequence[float]) -> list[float]:
    """Clamp a 10-band gain sequence to safe [-12.0, +12.0] dB range."""
    if len(gains) != NUM_BANDS:
        raise ValueError(f"Expected {NUM_BANDS} gain values, got {len(gains)}")
    return [round(clamp_value(g, GAIN_MIN_DB, GAIN_MAX_DB), 2) for g in gains]


def gains_dict_to_list(gains_map: Mapping[str | int, Any]) -> list[float]:
    """Convert a {freq_hz: gain_db} mapping into an ordered 10-element float list."""
    result: list[float] = []
    for freq in FREQ_BANDS:
        raw = gains_map.get(str(freq), gains_map.get(freq, 0.0))
        try:
            val = float(raw)
        except (TypeError, ValueError):
            val = 0.0
        result.append(round(clamp_value(val, GAIN_MIN_DB, GAIN_MAX_DB), 2))
    return result


def gains_list_to_dict(gains: Sequence[float]) -> dict[str, float]:
    """Convert an ordered 10-element gain list into a JSON-friendly dict."""
    clamped = clamp_gains(gains)
    return {str(freq): round(val, 2) for freq, val in zip(FREQ_BANDS, clamped)}


def default_builtin_presets() -> list["PresetProfile"]:
    """Return the factory sound signature presets in pure dB."""
    return [
        PresetProfile(
            name="Balanced Clarity",
            description="Bass solid dan terkontrol, low-mid rapi tanpa kesan mendem, vokal dan treble jernih.",
            gains_db=[2.0, 2.5, 0.5, -1.5, -1.0, 0.0, 1.5, 2.0, 1.5, 1.0],
            builtin=True,
        ),
        PresetProfile(
            name="Movie Clarity",
            description="Dialog lantang, bass bertenaga, dan treble terbuka ala mode Movie Nahimic.",
            gains_db=[2.5, 4.0, 1.5, -2.0, 1.0, 3.5, 5.5, 4.5, 4.5, 3.5],
            builtin=True,
        ),
        PresetProfile(
            name="Warm Bass",
            description="Penekanan hangat pada sub-bass dan mid-bass dengan treble halus untuk dengar santai.",
            gains_db=[4.0, 4.5, 2.0, 0.0, -0.5, -0.5, 0.0, 0.5, 0.0, -0.5],
            builtin=True,
        ),
        PresetProfile(
            name="Vocal & Acoustic",
            description="Fokus pada kejelasan vokal, instrumen akustik, dan detail upper-mid hingga air band.",
            gains_db=[-1.0, 0.0, -0.5, -1.0, 0.5, 1.5, 2.5, 2.0, 1.5, 1.5],
            builtin=True,
        ),
        PresetProfile(
            name="Gaming Footsteps",
            description="Sub-bass dikontrol rapi agar ledakan tidak menutup langkah kaki dan arah suara.",
            gains_db=[0.0, 1.5, 0.5, -2.0, 0.5, 2.5, 4.5, 5.0, 4.0, 2.5],
            builtin=True,
        ),
    ]


@dataclass
class AppConfig:
    """Persistent application configuration loaded from config.json."""

    apo_profile_path: str = DEFAULT_APO_PROFILE_PATH
    dry_run: bool = True
    auto_eq_enabled: bool = True
    operation_mode: str = OperationMode.HYBRID.value
    eq_format: str = EQFormat.GRAPHIC.value
    active_preset: str = DEFAULT_PRESET_NAME
    ema_alpha: float = 0.2
    damping_factor: float = 0.4
    hysteresis_db: float = 0.5
    silence_threshold_dbfs: float = -55.0
    q_factor: float = 1.41
    smtc_poll_interval_sec: float = 1.0
    minimize_to_tray: bool = True
    voices_boost_db: float = 0.0
    bass_boost_db: float = 0.0
    treble_boost_db: float = 0.0
    surround_enabled: bool = False
    loudness_boost_db: float = 0.0

    def validated(self) -> "AppConfig":
        """Return a sanitized copy with safe numeric bounds and valid enums."""
        op_mode = self.operation_mode
        if op_mode not in {m.value for m in OperationMode}:
            op_mode = OperationMode.HYBRID.value

        eq_fmt = self.eq_format
        if eq_fmt not in {f.value for f in EQFormat}:
            eq_fmt = EQFormat.GRAPHIC.value

        return AppConfig(
            apo_profile_path=str(self.apo_profile_path or DEFAULT_APO_PROFILE_PATH).strip(),
            dry_run=bool(self.dry_run),
            auto_eq_enabled=bool(self.auto_eq_enabled),
            operation_mode=op_mode,
            eq_format=eq_fmt,
            active_preset=str(self.active_preset or DEFAULT_PRESET_NAME).strip(),
            ema_alpha=round(clamp_value(self.ema_alpha, 0.05, 0.8), 2),
            damping_factor=round(clamp_value(self.damping_factor, 0.1, 0.8), 2),
            hysteresis_db=round(clamp_value(self.hysteresis_db, 0.1, 2.0), 2),
            silence_threshold_dbfs=round(clamp_value(self.silence_threshold_dbfs, -90.0, -25.0), 1),
            q_factor=round(clamp_value(self.q_factor, 0.5, 4.0), 2),
            smtc_poll_interval_sec=round(clamp_value(self.smtc_poll_interval_sec, 0.5, 5.0), 2),
            minimize_to_tray=bool(self.minimize_to_tray),
            voices_boost_db=round(clamp_value(self.voices_boost_db, MACRO_MIN_DB, MACRO_MAX_DB), 1),
            bass_boost_db=round(clamp_value(self.bass_boost_db, MACRO_MIN_DB, MACRO_MAX_DB), 1),
            treble_boost_db=round(clamp_value(self.treble_boost_db, MACRO_MIN_DB, MACRO_MAX_DB), 1),
            surround_enabled=bool(self.surround_enabled),
            loudness_boost_db=round(clamp_value(self.loudness_boost_db, 0.0, 6.0), 1),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize validated config to a JSON dictionary."""
        return asdict(self.validated())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AppConfig":
        """Construct a validated AppConfig from a dictionary."""
        return cls(
            apo_profile_path=str(data.get("apo_profile_path", DEFAULT_APO_PROFILE_PATH)),
            dry_run=bool(data.get("dry_run", True)),
            auto_eq_enabled=bool(data.get("auto_eq_enabled", True)),
            operation_mode=str(data.get("operation_mode", OperationMode.HYBRID.value)),
            eq_format=str(data.get("eq_format", EQFormat.GRAPHIC.value)),
            active_preset=str(data.get("active_preset", DEFAULT_PRESET_NAME)),
            ema_alpha=float(data.get("ema_alpha", 0.2)),
            damping_factor=float(data.get("damping_factor", 0.4)),
            hysteresis_db=float(data.get("hysteresis_db", 0.5)),
            silence_threshold_dbfs=float(data.get("silence_threshold_dbfs", -55.0)),
            q_factor=float(data.get("q_factor", 1.41)),
            smtc_poll_interval_sec=float(data.get("smtc_poll_interval_sec", 1.0)),
            minimize_to_tray=bool(data.get("minimize_to_tray", True)),
            voices_boost_db=float(data.get("voices_boost_db", 0.0)),
            bass_boost_db=float(data.get("bass_boost_db", 0.0)),
            treble_boost_db=float(data.get("treble_boost_db", 0.0)),
            surround_enabled=bool(data.get("surround_enabled", False)),
            loudness_boost_db=float(data.get("loudness_boost_db", 0.0)),
        ).validated()


@dataclass
class PresetProfile:
    """Target sound signature preset in dB."""

    name: str
    gains_db: list[float]
    description: str = ""
    builtin: bool = False

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.gains_db = clamp_gains(self.gains_db)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "builtin": self.builtin,
            "gains_db": gains_list_to_dict(self.gains_db),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PresetProfile":
        return cls(
            name=str(data.get("name", "Unnamed Preset")),
            description=str(data.get("description", "")),
            builtin=bool(data.get("builtin", False)),
            gains_db=gains_dict_to_list(data.get("gains_db", {})),
        )


@dataclass
class SongProfile:
    """Saved EQ profile matched against Windows SMTC media metadata."""

    id: str
    title: str
    artist: str
    gains_db: list[float]
    keywords: list[str] = field(default_factory=list)
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        self.artist = self.artist.strip()
        self.gains_db = clamp_gains(self.gains_db)
        self.keywords = [k.strip() for k in self.keywords if k and k.strip()]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "artist": self.artist,
            "keywords": self.keywords,
            "updated_at": self.updated_at,
            "gains_db": gains_list_to_dict(self.gains_db),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SongProfile":
        raw_keywords = data.get("keywords", [])
        keywords = [str(k) for k in raw_keywords] if isinstance(raw_keywords, list) else []
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            artist=str(data.get("artist", "")),
            keywords=keywords,
            updated_at=str(data.get("updated_at", "")),
            gains_db=gains_dict_to_list(data.get("gains_db", {})),
        )


@dataclass
class MediaInfo:
    """Snapshot of the currently active Windows SMTC media session."""

    title: str = ""
    artist: str = ""
    album: str = ""
    app_id: str = ""
    status: PlaybackStatus = PlaybackStatus.UNKNOWN

    @property
    def has_media(self) -> bool:
        return bool(self.title.strip() or self.artist.strip())

    @property
    def display_text(self) -> str:
        title = self.title.strip()
        artist = self.artist.strip()
        if title and artist:
            return f"{artist} — {title}"
        if title:
            return title
        if artist:
            return artist
        return "No Media Detected / General Audio"


@dataclass
class SpectrumFrame:
    """One 10-band FFT spectral analysis frame emitted by AudioCaptureWorker."""

    band_dbfs: list[float]
    rms_dbfs: float
    sample_rate: int
    is_silent: bool


@dataclass
class EQUpdate:
    """Output state computed by EQEngine after processing audio, media, or manual input."""

    gains_db: list[float]
    preamp_db: float
    active_mode: ActiveMode
    should_write: bool
    matched_profile_name: str = ""
    target_preset_name: str = ""
    is_frozen: bool = False


@dataclass
class WriteResult:
    """Result returned by APOWriter after attempting to save Equalizer APO config."""

    success: bool
    dry_run: bool
    message: str
    content: str = ""
    path: str = ""
    permission_error: bool = False
    timestamp: str = ""
