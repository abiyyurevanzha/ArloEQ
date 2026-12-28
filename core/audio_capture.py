"""WASAPI loopback real-time audio capture and 10-band octave FFT analyzer."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QThread, Signal
from scipy.signal.windows import hann

from core.constants import FREQ_BANDS, SpectrumFrame

logger = logging.getLogger(__name__)

_SQRT2 = math.sqrt(2.0)
_EPS = 1e-12


def compute_octave_band_energies(samples: np.ndarray, sample_rate: int) -> tuple[float, list[float]]:
    """Compute overall RMS (dBFS) and 10 octave-centered band energies (dBFS).

    Uses a Hann window and energy-normalized FFT power integration so pink-like
    broadband audio produces approximately flat band readings.
    """
    arr = np.asarray(samples, dtype=np.float32)
    if arr.size == 0 or sample_rate <= 0:
        return -100.0, [-100.0] * len(FREQ_BANDS)

    if arr.ndim > 1:
        mono = np.mean(arr, axis=1, dtype=np.float32)
    else:
        mono = arr

    mono = mono - np.mean(mono)
    rms = float(np.sqrt(np.mean(mono * mono) + _EPS))
    rms_dbfs = float(max(-100.0, min(0.0, 20.0 * math.log10(max(rms, _EPS)))))

    n = mono.size
    window = hann(n, sym=False).astype(np.float32)
    win_energy = float(np.sum(window * window) + _EPS)

    # Zero-pad to at least 8192 bins for smoother low-frequency (32–125 Hz) resolution
    # while keeping Parseval normalization anchored to the unpadded frame length n.
    n_fft = max(8192, 1 << (n - 1).bit_length())
    spectrum = np.fft.rfft(mono * window, n=n_fft)
    power = (np.abs(spectrum) ** 2) / win_energy
    if power.size > 2:
        power[1:-1] *= 2.0

    freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sample_rate))
    nyquist = float(sample_rate) / 2.0

    band_dbfs: list[float] = []
    for idx, fc in enumerate(FREQ_BANDS):
        low = 20.0 if idx == 0 else fc / _SQRT2
        high = min(22000.0, nyquist) if idx == len(FREQ_BANDS) - 1 else min(nyquist, fc * _SQRT2)

        if low >= nyquist or high <= low:
            band_dbfs.append(-100.0)
            continue

        mask = (freqs >= low) & (freqs < high)
        if np.any(mask):
            band_power = float(np.sum(power[mask]))
        else:
            nearest = int(np.argmin(np.abs(freqs - fc)))
            band_power = float(power[nearest])

        # Normalize by unpadded frame length so readings match exact dBFS.
        band_rms = math.sqrt(max(band_power / max(n, 1), _EPS))
        db = 20.0 * math.log10(max(band_rms, _EPS))
        band_dbfs.append(round(max(-100.0, min(0.0, db)), 2))

    return round(rms_dbfs, 2), band_dbfs


class AudioCaptureWorker(QThread):
    """Non-blocking background WASAPI loopback capture thread powered by pyaudiowpatch."""

    spectrum_ready = Signal(object)  # SpectrumFrame
    device_status = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, silence_threshold_dbfs: float = -55.0, emit_interval_sec: float = 0.085) -> None:
        super().__init__()
        self._stop_event = threading.Event()
        self._buffer_lock = threading.Lock()
        self._ring_chunks: deque[np.ndarray] = deque(maxlen=16)
        self._silence_threshold = float(silence_threshold_dbfs)
        self._emit_interval = max(0.04, float(emit_interval_sec))

    def set_silence_threshold(self, threshold_dbfs: float) -> None:
        """Update the silence gate threshold safely from the UI thread."""
        self._silence_threshold = float(threshold_dbfs)

    def stop(self) -> None:
        """Signal the capture loop to terminate promptly."""
        self._stop_event.set()

    def _select_loopback_device(self, pa, pyaudio_mod) -> dict | None:
        """Find the default Windows WASAPI output loopback device."""
        try:
            wasapi_info = pa.get_host_api_info_by_type(pyaudio_mod.paWASAPI)
        except Exception:
            try:
                wasapi_info = pa.get_host_api_info_by_name("Windows WASAPI")
            except Exception:
                wasapi_info = None

        if wasapi_info is not None:
            try:
                default_speakers = pa.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
                if default_speakers.get("isLoopbackDevice", False):
                    return default_speakers

                for loopback in pa.get_loopback_device_info_generator():
                    if default_speakers["name"] in loopback["name"]:
                        return loopback
            except Exception as exc:
                logger.debug("Default WASAPI speaker lookup failed: %s", exc)

        # Fallback: first available loopback device.
        try:
            for loopback in pa.get_loopback_device_info_generator():
                return loopback
        except Exception:
            pass
        return None

    def _emit_silent_frame(self, sample_rate: int) -> None:
        self.spectrum_ready.emit(
            SpectrumFrame(
                band_dbfs=[-100.0] * len(FREQ_BANDS),
                rms_dbfs=-100.0,
                sample_rate=sample_rate,
                is_silent=True,
            )
        )

    def run(self) -> None:
        """Continuously capture WASAPI loopback audio via callback mode and emit FFT frames."""
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            msg = "pyaudiowpatch not installed — audio spectrum capture disabled."
            logger.warning(msg)
            self.device_status.emit("Audio: pyaudiowpatch missing")
            self.error_occurred.emit(msg)
            while not self._stop_event.wait(1.0):
                pass
            return

        while not self._stop_event.is_set():
            pa = None
            stream = None
            sample_rate = 48000
            try:
                pa = pyaudio.PyAudio()
                device = self._select_loopback_device(pa, pyaudio)
                if device is None:
                    self.device_status.emit("Audio: No WASAPI loopback device found (retrying...)")
                    self._emit_silent_frame(sample_rate)
                    self._stop_event.wait(3.0)
                    continue

                channels = max(1, int(device.get("maxInputChannels", 2)))
                sample_rate = int(device.get("defaultSampleRate", 48000))
                chunk_size = 8192 if sample_rate >= 88200 else 4096
                dev_name = str(device.get("name", "WASAPI Loopback"))
                dev_index = int(device["index"])
                self.device_status.emit(f"Audio: {dev_name} ({sample_rate} Hz)")

                rolling_buf = np.zeros(chunk_size, dtype=np.float32)
                with self._buffer_lock:
                    self._ring_chunks.clear()

                def _audio_callback(in_data, frame_count, time_info, status_flags):
                    if in_data:
                        samples = np.frombuffer(in_data, dtype=np.float32)
                        if channels > 1 and samples.size >= channels:
                            usable = (samples.size // channels) * channels
                            mono = np.mean(
                                samples[:usable].reshape(-1, channels), axis=1, dtype=np.float32
                            )
                        else:
                            mono = samples.copy()
                        with self._buffer_lock:
                            self._ring_chunks.append(mono)
                    return (None, pyaudio.paContinue)

                stream = pa.open(
                    format=pyaudio.paFloat32,
                    channels=channels,
                    rate=sample_rate,
                    input=True,
                    frames_per_buffer=chunk_size // 2,
                    input_device_index=dev_index,
                    stream_callback=_audio_callback,
                )
                stream.start_stream()

                last_data_time = time.monotonic()
                last_device_check = time.monotonic()
                while not self._stop_event.is_set():
                    self._stop_event.wait(self._emit_interval)
                    if self._stop_event.is_set():
                        break

                    # Re-check default output device periodically so headphone plugs/unplugs work live.
                    now = time.monotonic()
                    if now - last_device_check >= 3.0:
                        last_device_check = now
                        current_dev = self._select_loopback_device(pa, pyaudio)
                        if current_dev is not None and int(current_dev["index"]) != dev_index:
                            logger.info(
                                "Default output switched (%s -> %s); reopening loopback.",
                                dev_name,
                                current_dev.get("name"),
                            )
                            break

                    with self._buffer_lock:
                        if self._ring_chunks:
                            merged = np.concatenate(list(self._ring_chunks), axis=0)
                            self._ring_chunks.clear()
                        else:
                            merged = None

                    if merged is None or merged.size == 0:
                        # WASAPI loopback sends no callbacks when output is completely idle.
                        if now - last_data_time > 0.25:
                            rolling_buf.fill(0.0)
                            self._emit_silent_frame(sample_rate)
                        continue

                    last_data_time = now
                    if merged.size >= chunk_size:
                        rolling_buf[:] = merged[-chunk_size:]
                    else:
                        shift = merged.size
                        rolling_buf[:-shift] = rolling_buf[shift:]
                        rolling_buf[-shift:] = merged

                    rms_dbfs, band_dbfs = compute_octave_band_energies(rolling_buf, sample_rate)
                    is_silent = rms_dbfs < self._silence_threshold
                    self.spectrum_ready.emit(
                        SpectrumFrame(
                            band_dbfs=band_dbfs,
                            rms_dbfs=rms_dbfs,
                            sample_rate=sample_rate,
                            is_silent=is_silent,
                        )
                    )

            except Exception as exc:
                if not self._stop_event.is_set():
                    msg = f"WASAPI capture error: {exc}"
                    logger.warning(msg)
                    self.device_status.emit("Audio: Capture unavailable (retrying...)")
                    self.error_occurred.emit(msg)
                    self._emit_silent_frame(sample_rate)
                    self._stop_event.wait(3.0)
            finally:
                if stream is not None:
                    try:
                        if stream.is_active():
                            stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
