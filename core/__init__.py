"""ArloEQ core audio analysis, media detection, EQ engine, and Equalizer APO integration."""

from core.apo_diagnostics import APODiagnostics, check_apo_health
from core.apo_writer import APOWriter, calculate_preamp, format_apo_profile
from core.audio_capture import AudioCaptureWorker, compute_octave_band_energies
from core.constants import (
    APP_NAME,
    APP_VERSION,
    FREQ_BANDS,
    FREQ_LABELS,
    GAIN_MAX_DB,
    GAIN_MIN_DB,
    PREAMP_HEADROOM_DB,
    ActiveMode,
    AppConfig,
    EQFormat,
    EQUpdate,
    MediaInfo,
    OperationMode,
    PlaybackStatus,
    PresetProfile,
    SongProfile,
    SpectrumFrame,
    WriteResult,
)
from core.eq_engine import EQEngine
from core.media_detector import MediaDetectorWorker
from core.profile_manager import ProfileManager

__all__ = [
    "APP_NAME",
    "APP_VERSION",
    "APODiagnostics",
    "APOWriter",
    "ActiveMode",
    "AppConfig",
    "AudioCaptureWorker",
    "EQEngine",
    "EQFormat",
    "EQUpdate",
    "FREQ_BANDS",
    "FREQ_LABELS",
    "GAIN_MAX_DB",
    "GAIN_MIN_DB",
    "MediaDetectorWorker",
    "MediaInfo",
    "OperationMode",
    "PREAMP_HEADROOM_DB",
    "PlaybackStatus",
    "PresetProfile",
    "ProfileManager",
    "SongProfile",
    "SpectrumFrame",
    "WriteResult",
    "calculate_preamp",
    "check_apo_health",
    "compute_octave_band_energies",
    "format_apo_profile",
]
