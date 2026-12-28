"""Equalizer APO formatter and atomic file writer with retry and Dry-Run fallback."""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Sequence

from core.constants import (
    FREQ_BANDS,
    PREAMP_HEADROOM_DB,
    EQFormat,
    WriteResult,
    clamp_gains,
)

logger = logging.getLogger(__name__)


def calculate_preamp(
    gains: Sequence[float],
    loudness_boost_db: float = 0.0,
    surround_enabled: bool = False,
) -> float:
    """Compute anti-clipping preamp in dB: -(max(0.0, max(gains)) + 0.5) + optional loudness lift."""
    clamped = clamp_gains(gains)
    max_boost = max(0.0, max(clamped))
    base_preamp = -(max_boost + PREAMP_HEADROOM_DB)
    # Apply subtle stereo widening headroom only when Surround is enabled.
    if surround_enabled:
        base_preamp -= 1.0
    # Optional user-controlled makeup loudness lift (clamped to avoid extreme clipping).
    lift = max(0.0, min(6.0, float(loudness_boost_db)))
    return round(min(0.0, base_preamp + lift), 2)


def format_apo_profile(
    gains: Sequence[float],
    eq_format: str | EQFormat = EQFormat.GRAPHIC,
    q_factor: float = 1.41,
    mode_label: str = "",
    preset_label: str = "",
    surround_enabled: bool = False,
    loudness_boost_db: float = 0.0,
) -> str:
    """Format a 10-band EQ curve (plus optional M/S Surround) into valid Equalizer APO text."""
    clamped = clamp_gains(gains)
    preamp_db = calculate_preamp(
        clamped,
        loudness_boost_db=loudness_boost_db,
        surround_enabled=surround_enabled,
    )
    fmt_value = eq_format.value if isinstance(eq_format, EQFormat) else str(eq_format).lower()

    lines = ["# Generated automatically by ArloEQ"]
    meta_parts: list[str] = []
    if mode_label:
        meta_parts.append(f"Mode: {mode_label}")
    if preset_label:
        meta_parts.append(f"Profile: {preset_label}")
    if surround_enabled:
        meta_parts.append("Surround: ON")
    if loudness_boost_db > 0.0:
        meta_parts.append(f"Loudness: +{loudness_boost_db:.1f} dB")
    if meta_parts:
        lines.append(f"# {' | '.join(meta_parts)}")

    lines.append(f"Preamp: {preamp_db:.1f} dB")

    if fmt_value == EQFormat.PARAMETRIC.value:
        q_val = max(0.5, min(4.0, float(q_factor)))
        for freq, gain in zip(FREQ_BANDS, clamped):
            lines.append(f"Filter: ON PK Fc {freq} Hz Gain {gain:.1f} dB Q {q_val:.2f}")
    else:
        pairs = "; ".join(f"{freq} {gain:.1f}" for freq, gain in zip(FREQ_BANDS, clamped))
        lines.append(f"GraphicEQ: {pairs}")

    if surround_enabled:
        # Subtle mid/side stereo widener preserving center vocals (1.15 - 0.15 = 1.00).
        lines.append("Channel: L R")
        lines.append("Copy: L=1.15*L+-0.15*R R=-0.15*L+1.15*R")

    return "\n".join(lines) + "\n"


class APOWriter:
    """Writes EQ configurations to Equalizer APO atomically with Windows lock retries."""

    def __init__(self, max_retries: int = 3, retry_delay_sec: float = 0.08) -> None:
        self.max_retries = max(1, int(max_retries))
        self.retry_delay_sec = max(0.01, float(retry_delay_sec))

    def write(
        self,
        path: str | Path,
        gains: Sequence[float],
        eq_format: str | EQFormat = EQFormat.GRAPHIC,
        q_factor: float = 1.41,
        dry_run: bool = False,
        mode_label: str = "",
        preset_label: str = "",
        surround_enabled: bool = False,
        loudness_boost_db: float = 0.0,
    ) -> WriteResult:
        """Render and write Equalizer APO profile (or simulate in Dry-Run mode)."""
        target = Path(path)
        content = format_apo_profile(
            gains=gains,
            eq_format=eq_format,
            q_factor=q_factor,
            mode_label=mode_label,
            preset_label=preset_label,
            surround_enabled=surround_enabled,
            loudness_boost_db=loudness_boost_db,
        )
        timestamp = datetime.now().strftime("%H:%M:%S")

        if dry_run:
            return WriteResult(
                success=True,
                dry_run=True,
                message=f"Dry-Run simulated at {timestamp}",
                content=content,
                path=str(target),
                permission_error=False,
                timestamp=timestamp,
            )

        if not target.parent.exists():
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
            except PermissionError as exc:
                msg = f"Permission denied creating directory {target.parent}: {exc}"
                logger.warning(msg)
                return WriteResult(
                    success=False,
                    dry_run=True,
                    message=msg,
                    content=content,
                    path=str(target),
                    permission_error=True,
                    timestamp=timestamp,
                )
            except OSError as exc:
                msg = f"Directory unavailable ({target.parent}): {exc}"
                logger.warning(msg)
                return WriteResult(
                    success=False,
                    dry_run=True,
                    message=msg,
                    content=content,
                    path=str(target),
                    permission_error=False,
                    timestamp=timestamp,
                )

        tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        last_exc: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                with open(tmp_path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(content)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_path, target)
                return WriteResult(
                    success=True,
                    dry_run=False,
                    message=f"Updated APO at {timestamp}",
                    content=content,
                    path=str(target),
                    permission_error=False,
                    timestamp=timestamp,
                )
            except PermissionError as exc:
                last_exc = exc
                logger.warning(
                    "PermissionError writing %s (attempt %d/%d): %s",
                    target,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_sec * attempt)
            except OSError as exc:
                last_exc = exc
                logger.warning(
                    "OSError writing %s (attempt %d/%d): %s",
                    target,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_sec * attempt)
            finally:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass

        is_perm = isinstance(last_exc, PermissionError)
        reason = (
            "Permission denied writing Equalizer APO file (switched to temporary Dry-Run)."
            if is_perm
            else f"Failed writing Equalizer APO file: {last_exc}"
        )
        return WriteResult(
            success=False,
            dry_run=is_perm,
            message=reason,
            content=content,
            path=str(target),
            permission_error=is_perm,
            timestamp=timestamp,
        )

    @staticmethod
    def test_write_access(path: str | Path) -> tuple[bool, str]:
        """Verify whether the target Equalizer APO file path is writable by current user."""
        target = Path(path)
        if not target.parent.exists():
            return False, f"Folder not found: {target.parent}"

        probe = target.with_name(f".arloeq_write_test_{os.getpid()}.tmp")
        try:
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("# ArloEQ write test\n")
                fh.flush()
            probe.unlink()
            return True, f"Writable: {target.parent}"
        except PermissionError:
            return (
                False,
                f"No write permission in {target.parent}. Grant user Modify access or enable Dry-Run.",
            )
        except OSError as exc:
            return False, f"Write test failed: {exc}"
        finally:
            if probe.exists():
                try:
                    probe.unlink()
                except OSError:
                    pass
