"""Hybrid adaptive EQ engine combining SMTC profile matching and FFT spectral smoothing."""

from __future__ import annotations

import threading
from typing import Sequence

from core.apo_writer import calculate_preamp
from core.constants import (
    BAND_NOISE_FLOOR_DBFS,
    BASS_WEIGHTS,
    GAIN_MAX_DB,
    GAIN_MIN_DB,
    NUM_BANDS,
    TREBLE_WEIGHTS,
    VOICES_WEIGHTS,
    ActiveMode,
    AppConfig,
    EQUpdate,
    MediaInfo,
    OperationMode,
    PlaybackStatus,
    SongProfile,
    SpectrumFrame,
    clamp_gains,
    clamp_value,
)


class EQEngine:
    """Thread-safe 10-band EQ decision engine with EMA smoothing, damping, and hysteresis."""

    def __init__(
        self,
        config: AppConfig,
        target_preset_name: str,
        target_curve: Sequence[float],
    ) -> None:
        self._lock = threading.RLock()
        self._config = config.validated()
        self._target_preset_name = target_preset_name
        self._target_curve = clamp_gains(target_curve)
        self._current_gains = list(self._target_curve)
        self._last_written_gains: list[float] | None = None

        self._media = MediaInfo()
        self._matched_profile: SongProfile | None = None
        self._active_mode = (
            ActiveMode.ADAPTIVE_FFT if self._config.auto_eq_enabled else ActiveMode.MANUAL
        )

    def _effective_gains_unlocked(self) -> list[float]:
        """Apply quick Voices, Bass, and Treble macro shaping on top of the active 10-band curve."""
        bass = self._config.bass_boost_db
        voices = self._config.voices_boost_db
        treble = self._config.treble_boost_db
        if bass == 0.0 and voices == 0.0 and treble == 0.0:
            return list(self._current_gains)
        shaped: list[float] = []
        for idx, base in enumerate(self._current_gains):
            delta = (
                bass * BASS_WEIGHTS[idx]
                + voices * VOICES_WEIGHTS[idx]
                + treble * TREBLE_WEIGHTS[idx]
            )
            shaped.append(round(clamp_value(base + delta, GAIN_MIN_DB, GAIN_MAX_DB), 2))
        return shaped

    def _exceeds_hysteresis(self, gains: Sequence[float]) -> bool:
        if self._last_written_gains is None:
            return True
        threshold = self._config.hysteresis_db
        return any(
            abs(new_g - old_g) >= threshold for new_g, old_g in zip(gains, self._last_written_gains)
        )

    def _make_update(self, should_write: bool, is_frozen: bool = False) -> EQUpdate:
        gains_copy = self._effective_gains_unlocked()
        profile_name = ""
        if self._matched_profile is not None and self._active_mode == ActiveMode.MATCHED_PROFILE:
            profile_name = (
                f"{self._matched_profile.artist} - {self._matched_profile.title}".strip(" -")
            )
        return EQUpdate(
            gains_db=gains_copy,
            preamp_db=calculate_preamp(
                gains_copy,
                loudness_boost_db=self._config.loudness_boost_db,
                surround_enabled=self._config.surround_enabled,
            ),
            active_mode=self._active_mode,
            should_write=should_write,
            matched_profile_name=profile_name,
            target_preset_name=self._target_preset_name,
            is_frozen=is_frozen,
        )

    def update_config(self, config: AppConfig) -> None:
        """Apply updated runtime configuration."""
        with self._lock:
            self._config = config.validated()
            if not self._config.auto_eq_enabled:
                self._active_mode = ActiveMode.MANUAL
            elif self._config.operation_mode == OperationMode.ALWAYS_ADAPTIVE.value:
                self._active_mode = ActiveMode.ADAPTIVE_FFT
            elif self._matched_profile is not None and self._media.status != PlaybackStatus.STOPPED:
                self._active_mode = ActiveMode.MATCHED_PROFILE
            else:
                self._active_mode = ActiveMode.ADAPTIVE_FFT

    def get_state(self) -> EQUpdate:
        """Return a snapshot of the current EQ state."""
        with self._lock:
            return self._make_update(should_write=False)

    def get_current_gains(self) -> list[float]:
        """Return a copy of the base (pre-macro) 10-band gain values."""
        with self._lock:
            return list(self._current_gains)

    def get_effective_gains(self) -> list[float]:
        """Return a copy of the final 10-band gain values including Voices/Bass/Treble macros."""
        with self._lock:
            return self._effective_gains_unlocked()

    def mark_written(self, gains: Sequence[float]) -> None:
        """Record gains successfully committed to Equalizer APO (for hysteresis tracking)."""
        with self._lock:
            self._last_written_gains = clamp_gains(gains)

    def set_auto_eq(self, enabled: bool) -> EQUpdate:
        """Toggle Auto-EQ on/off. Turning off enters Manual mode cleanly."""
        with self._lock:
            self._config.auto_eq_enabled = bool(enabled)
            if not enabled:
                self._active_mode = ActiveMode.MANUAL
            elif (
                self._config.operation_mode == OperationMode.HYBRID.value
                and self._matched_profile is not None
                and self._media.status != PlaybackStatus.STOPPED
            ):
                self._active_mode = ActiveMode.MATCHED_PROFILE
            else:
                self._active_mode = ActiveMode.ADAPTIVE_FFT
            return self._make_update(should_write=False)

    def set_target_preset(self, name: str, gains_db: Sequence[float], apply_now: bool = False) -> EQUpdate:
        """Switch active target curve preset."""
        with self._lock:
            self._target_preset_name = name
            self._target_curve = clamp_gains(gains_db)
            should_write = False
            if apply_now or not self._config.auto_eq_enabled:
                self._current_gains = list(self._target_curve)
                if apply_now:
                    # Allow explicit preset choice to take effect immediately until next media change.
                    self._matched_profile = None
                    if self._config.auto_eq_enabled:
                        self._active_mode = ActiveMode.ADAPTIVE_FFT
                should_write = True
            return self._make_update(should_write=should_write)

    def set_manual_gains(self, gains_db: Sequence[float], force_write: bool = True) -> EQUpdate:
        """Override EQ gains manually and switch engine into Manual mode."""
        with self._lock:
            self._config.auto_eq_enabled = False
            self._active_mode = ActiveMode.MANUAL
            self._current_gains = clamp_gains(gains_db)
            should_write = force_write or self._exceeds_hysteresis(self._effective_gains_unlocked())
            return self._make_update(should_write=should_write)

    def reset_flat(self) -> EQUpdate:
        """Reset all 10 bands to 0.0 dB and enter Manual mode."""
        return self.set_manual_gains([0.0] * NUM_BANDS, force_write=True)

    def process_media(self, media: MediaInfo, matched_profile: SongProfile | None) -> EQUpdate:
        """Process updated SMTC metadata and optional matched SongProfile (Mode A)."""
        with self._lock:
            self._media = media
            self._matched_profile = matched_profile

            if not self._config.auto_eq_enabled:
                self._active_mode = ActiveMode.MANUAL
                return self._make_update(should_write=False)

            use_match = (
                self._config.operation_mode == OperationMode.HYBRID.value
                and matched_profile is not None
                and media.status != PlaybackStatus.STOPPED
            )
            if use_match:
                self._active_mode = ActiveMode.MATCHED_PROFILE
                alpha = max(self._config.ema_alpha, 0.35)
                next_gains = [
                    round(
                        clamp_value(
                            alpha * target + (1.0 - alpha) * prev,
                            GAIN_MIN_DB,
                            GAIN_MAX_DB,
                        ),
                        2,
                    )
                    for target, prev in zip(matched_profile.gains_db, self._current_gains)
                ]
                self._current_gains = next_gains
                should_write = self._exceeds_hysteresis(self._effective_gains_unlocked())
                return self._make_update(should_write=should_write)

            self._active_mode = ActiveMode.ADAPTIVE_FFT
            return self._make_update(should_write=False)

    def process_spectrum(self, frame: SpectrumFrame) -> EQUpdate:
        """Process one 10-band FFT frame for Mode A convergence or Mode B adaptive EQ."""
        with self._lock:
            if not self._config.auto_eq_enabled:
                self._active_mode = ActiveMode.MANUAL
                return self._make_update(should_write=False)

            # Mode A: keep smoothly converging toward the matched song profile.
            if (
                self._config.operation_mode == OperationMode.HYBRID.value
                and self._matched_profile is not None
                and self._media.status != PlaybackStatus.STOPPED
            ):
                self._active_mode = ActiveMode.MATCHED_PROFILE
                alpha = max(self._config.ema_alpha, 0.35)
                next_gains = [
                    round(
                        clamp_value(
                            alpha * target + (1.0 - alpha) * prev,
                            GAIN_MIN_DB,
                            GAIN_MAX_DB,
                        ),
                        2,
                    )
                    for target, prev in zip(self._matched_profile.gains_db, self._current_gains)
                ]
                # Snap cleanly once within 0.05 dB so sliders settle crisply.
                if max(abs(a - b) for a, b in zip(next_gains, self._matched_profile.gains_db)) < 0.05:
                    next_gains = list(self._matched_profile.gains_db)
                self._current_gains = next_gains
                return self._make_update(
                    should_write=self._exceeds_hysteresis(self._effective_gains_unlocked())
                )

            # Mode B: Real-time adaptive FFT correction around the selected target curve.
            self._active_mode = ActiveMode.ADAPTIVE_FFT

            # Silence / noise gate: freeze current EQ rather than boosting background noise.
            if frame.is_silent or frame.rms_dbfs < self._config.silence_threshold_dbfs:
                return self._make_update(should_write=False, is_frozen=True)

            active_energies = [e for e in frame.band_dbfs if e >= BAND_NOISE_FLOOR_DBFS]
            if not active_energies:
                return self._make_update(should_write=False, is_frozen=True)

            mean_energy = sum(active_energies) / len(active_energies)
            damping = self._config.damping_factor
            alpha = self._config.ema_alpha
            low_floor = max(BAND_NOISE_FLOOR_DBFS, frame.rms_dbfs - 30.0)

            next_gains: list[float] = []
            for idx in range(NUM_BANDS):
                band_e = frame.band_dbfs[idx]
                rel_e = clamp_value(band_e - mean_energy, -8.0, 8.0)

                # Confidence taper avoids boosting near-silent extreme bands (32 Hz / 16 kHz).
                if band_e <= low_floor:
                    confidence = 0.0
                elif band_e >= low_floor + 12.0:
                    confidence = 1.0
                else:
                    confidence = (band_e - low_floor) / 12.0

                correction = clamp_value(-damping * rel_e * confidence, -6.0, 6.0)
                desired = clamp_value(self._target_curve[idx] + correction, GAIN_MIN_DB, GAIN_MAX_DB)
                smoothed = alpha * desired + (1.0 - alpha) * self._current_gains[idx]
                next_gains.append(round(clamp_value(smoothed, GAIN_MIN_DB, GAIN_MAX_DB), 2))

            self._current_gains = next_gains
            should_write = self._exceeds_hysteresis(self._effective_gains_unlocked())
            return self._make_update(should_write=should_write, is_frozen=False)
