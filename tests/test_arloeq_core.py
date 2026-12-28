"""Automated unit tests and headless PySide6 smoke tests for ArloEQ."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.apo_diagnostics import check_apo_health
from core.apo_writer import APOWriter, calculate_preamp, format_apo_profile
from core.audio_capture import compute_octave_band_energies
from core.constants import (
    FREQ_BANDS,
    NUM_BANDS,
    ActiveMode,
    AppConfig,
    EQFormat,
    MediaInfo,
    OperationMode,
    PlaybackStatus,
    SpectrumFrame,
)
from core.eq_engine import EQEngine
from core.profile_manager import ProfileManager
from ui.main_window import MainWindow


class TestAudioAnalysis(unittest.TestCase):
    def test_sine_wave_peaks_at_1khz(self) -> None:
        sr = 48000
        n = 4096
        t = np.arange(n, dtype=np.float32) / sr
        tone = 0.5 * np.sin(2.0 * np.pi * 1000.0 * t)
        rms_db, bands = compute_octave_band_energies(tone, sr)

        self.assertGreater(rms_db, -15.0)
        self.assertEqual(len(bands), NUM_BANDS)
        idx_1k = FREQ_BANDS.index(1000)
        self.assertEqual(int(np.argmax(bands)), idx_1k)

    def test_silence_returns_floor(self) -> None:
        sr = 48000
        zeros = np.zeros((4096, 2), dtype=np.float32)
        rms_db, bands = compute_octave_band_energies(zeros, sr)
        self.assertLess(rms_db, -80.0)
        self.assertTrue(all(b < -80.0 for b in bands))


class TestAPOWriter(unittest.TestCase):
    def test_calculate_preamp(self) -> None:
        self.assertAlmostEqual(calculate_preamp([0.0] * NUM_BANDS), -0.5)
        self.assertAlmostEqual(calculate_preamp([-3.0, -1.0, 0.0, -2.0, -1.0, -0.5, -1.0, -2.0, -3.0, -4.0]), -0.5)
        self.assertAlmostEqual(calculate_preamp([2.0, 3.0, 0.5, -1.5, -1.0, 0.0, 1.5, 2.0, 1.5, 1.0]), -3.5)

    def test_format_graphic_and_parametric(self) -> None:
        gains = [2.0, 3.0, 0.5, -1.5, -1.0, 0.0, 1.5, 2.0, 1.5, 1.0]
        graphic = format_apo_profile(gains, EQFormat.GRAPHIC)
        self.assertIn("# Generated automatically by ArloEQ", graphic)
        self.assertIn("Preamp: -3.5 dB", graphic)
        self.assertIn("GraphicEQ: 32 2.0; 64 3.0;", graphic)

        peq = format_apo_profile(gains, EQFormat.PARAMETRIC, q_factor=1.41)
        self.assertIn("Preamp: -3.5 dB", peq)
        self.assertIn("Filter: ON PK Fc 1000 Hz Gain 0.0 dB Q 1.41", peq)

        sur = format_apo_profile(gains, EQFormat.GRAPHIC, surround_enabled=True, loudness_boost_db=2.0)
        self.assertIn("Channel: L R", sur)
        self.assertIn("Copy: L=1.15*L+-0.15*R R=-0.15*L+1.15*R", sur)
        self.assertIn("Preamp: -2.5 dB", sur)

    def test_macros_shape_effective_gains(self) -> None:
        cfg = AppConfig(voices_boost_db=4.0, bass_boost_db=3.0, treble_boost_db=2.0)
        engine = EQEngine(cfg, "Flat", [0.0] * NUM_BANDS)
        eff = engine.get_effective_gains()
        self.assertGreater(eff[1], 2.5)  # 64 Hz bass
        self.assertGreater(eff[6], 3.5)  # 2 kHz voices
        self.assertGreater(eff[9], 1.5)  # 16 kHz treble

    def test_atomic_write_and_dry_run(self) -> None:
        writer = APOWriter(max_retries=2, retry_delay_sec=0.01)
        gains = [1.0] * NUM_BANDS

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "auto_eq_profile.txt"
            dry_res = writer.write(target, gains, dry_run=True)
            self.assertTrue(dry_res.success)
            self.assertTrue(dry_res.dry_run)
            self.assertFalse(target.exists())

            live_res = writer.write(target, gains, dry_run=False)
            self.assertTrue(live_res.success)
            self.assertFalse(live_res.dry_run)
            self.assertTrue(target.exists())
            self.assertEqual(list(Path(tmpdir).glob("*.tmp")), [])
            self.assertIn("Preamp: -1.5 dB", target.read_text(encoding="utf-8"))

    def test_permission_error_fallback(self) -> None:
        writer = APOWriter(max_retries=3, retry_delay_sec=0.005)
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "locked.txt"
            with patch("core.apo_writer.os.replace", side_effect=PermissionError("locked")):
                res = writer.write(target, [0.5] * NUM_BANDS, dry_run=False)
            self.assertFalse(res.success)
            self.assertTrue(res.permission_error)
            self.assertTrue(res.dry_run)
            self.assertEqual(list(Path(tmpdir).glob("*.tmp")), [])


class TestProfileManager(unittest.TestCase):
    def test_default_presets_and_matching(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pm = ProfileManager(
                config_path=tmp / "config.json",
                presets_path=tmp / "presets.json",
                song_profiles_path=tmp / "song_profiles.json",
            )
            balanced = pm.get_preset("Balanced Clarity")
            self.assertIsNotNone(balanced)
            assert balanced is not None
            self.assertEqual(balanced.gains_db, [2.0, 2.5, 0.5, -1.5, -1.0, 0.0, 1.5, 2.0, 1.5, 1.0])

            pm.save_song_profile("Bohemian Rhapsody", "Queen", [1.0] * NUM_BANDS, keywords=["remaster"])
            pm.save_song_profile("", "Daft Punk", [2.0] * NUM_BANDS)

            exact = pm.match_song_profile("bohemian rhapsody", "queen")
            self.assertIsNotNone(exact)
            assert exact is not None
            self.assertEqual(exact.title, "Bohemian Rhapsody")

            sub = pm.match_song_profile("Bohemian Rhapsody (2011 Mix)", "Queen Official")
            self.assertIsNotNone(sub)
            assert sub is not None
            self.assertEqual(sub.title, "Bohemian Rhapsody")

            artist_only = pm.match_song_profile("Get Lucky", "Daft Punk")
            self.assertIsNotNone(artist_only)
            assert artist_only is not None
            self.assertEqual(artist_only.artist, "Daft Punk")

            self.assertTrue(pm.delete_song_profile(exact.id))
            self.assertIsNone(pm.match_song_profile("Bohemian Rhapsody", "Queen"))

    def test_keyword_only_profiles_do_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pm = ProfileManager(tmp / "c.json", tmp / "p.json", tmp / "s.json")
            p1 = pm.save_song_profile("", "", [1.0] * NUM_BANDS, keywords=["rock"])
            p2 = pm.save_song_profile("", "", [2.0] * NUM_BANDS, keywords=["jazz"])
            self.assertNotEqual(p1.id, p2.id)
            self.assertEqual(len(pm.list_song_profiles()), 2)


class TestAPODiagnostics(unittest.TestCase):
    def test_missing_include_and_peace_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_txt = tmp / "config.txt"
            cfg_txt.write_text("Include: peace.txt\n", encoding="utf-8")
            with patch("core.apo_diagnostics._read_registry_devices", return_value=(["Headphones"], ["Headphones"])):
                diag = check_apo_health(tmp / "auto_eq_profile.txt")
            self.assertFalse(diag.healthy)
            self.assertFalse(diag.config_includes_profile)
            self.assertTrue(diag.config_includes_peace)

            cfg_txt.write_text("Include: auto_eq_profile.txt\n", encoding="utf-8")
            with patch("core.apo_diagnostics._read_registry_devices", return_value=(["Headphones"], ["Headphones"])):
                ok_diag = check_apo_health(tmp / "auto_eq_profile.txt")
            self.assertTrue(ok_diag.healthy)
            self.assertTrue(ok_diag.config_includes_profile)

    def test_unhooked_device_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "config.txt").write_text("Include: auto_eq_profile.txt\n", encoding="utf-8")
            with (
                patch("core.apo_diagnostics.sys.platform", "win32"),
                patch("core.apo_diagnostics._read_registry_devices", return_value=(["Headphones"], [])),
            ):
                diag = check_apo_health(tmp / "auto_eq_profile.txt")
            self.assertFalse(diag.healthy)
            self.assertTrue(any("NOT enabled" in msg for msg in diag.issues))


class TestEQEngine(unittest.TestCase):
    def test_adaptive_silence_gate_and_hysteresis(self) -> None:
        cfg = AppConfig(ema_alpha=0.2, damping_factor=0.4, hysteresis_db=0.5, silence_threshold_dbfs=-55.0)
        engine = EQEngine(cfg, "Flat", [0.0] * NUM_BANDS)
        engine.mark_written([0.0] * NUM_BANDS)

        silent_frame = SpectrumFrame(
            band_dbfs=[-80.0] * NUM_BANDS,
            rms_dbfs=-70.0,
            sample_rate=48000,
            is_silent=True,
        )
        frozen = engine.process_spectrum(silent_frame)
        self.assertTrue(frozen.is_frozen)
        self.assertFalse(frozen.should_write)
        self.assertEqual(frozen.gains_db, [0.0] * NUM_BANDS)

        # Bass-heavy frame should trigger negative correction on bass bands after smoothing.
        loud_bands = [-20.0, -20.0, -28.0, -30.0, -30.0, -30.0, -30.0, -30.0, -30.0, -30.0]
        loud_frame = SpectrumFrame(band_dbfs=loud_bands, rms_dbfs=-22.0, sample_rate=48000, is_silent=False)
        upd = engine.process_spectrum(loud_frame)
        self.assertEqual(upd.active_mode, ActiveMode.ADAPTIVE_FFT)
        self.assertLess(upd.gains_db[0], 0.0)
        self.assertGreater(upd.gains_db[5], 0.0)

    def test_mode_a_matched_profile_priority(self) -> None:
        cfg = AppConfig(operation_mode=OperationMode.HYBRID.value, ema_alpha=0.2)
        engine = EQEngine(cfg, "Flat", [0.0] * NUM_BANDS)
        engine.mark_written([0.0] * NUM_BANDS)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pm = ProfileManager(tmp / "c.json", tmp / "p.json", tmp / "s.json")
            target = [4.0, 4.0, 2.0, 0.0, 0.0, 0.0, 1.0, 2.0, 1.0, 0.5]
            prof = pm.save_song_profile("Test Song", "Test Artist", target)

            media = MediaInfo(title="Test Song", artist="Test Artist", status=PlaybackStatus.PLAYING)
            upd = engine.process_media(media, prof)
            self.assertEqual(upd.active_mode, ActiveMode.MATCHED_PROFILE)
            self.assertGreater(upd.gains_db[0], 0.0)
            self.assertLess(upd.gains_db[0], 4.0)  # smoothed transition, no jump

            # Explicit manual preset switch overrides active match immediately.
            preset_upd = engine.set_target_preset("Custom", [-2.0] * NUM_BANDS, apply_now=True)
            self.assertEqual(preset_upd.active_mode, ActiveMode.ADAPTIVE_FFT)
            self.assertEqual(preset_upd.gains_db, [-2.0] * NUM_BANDS)
            self.assertTrue(preset_upd.should_write)

    def test_manual_hysteresis_uses_effective_gains(self) -> None:
        cfg = AppConfig(voices_boost_db=4.0, hysteresis_db=0.5)
        engine = EQEngine(cfg, "Flat", [0.0] * NUM_BANDS)
        eff = engine.get_effective_gains()
        engine.mark_written(eff)
        upd = engine.set_manual_gains([0.0] * NUM_BANDS, force_write=False)
        self.assertFalse(upd.should_write)


class TestHeadlessGUI(unittest.TestCase):
    def test_main_window_smoke(self) -> None:
        app = QApplication.instance() or QApplication(["test"])
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pm = ProfileManager(tmp / "c.json", tmp / "p.json", tmp / "s.json")
            win = MainWindow(profile_manager=pm, start_workers=False)

            media = MediaInfo(title="Demo Track", artist="Demo Artist", status=PlaybackStatus.PLAYING)
            win._on_media_changed(media)
            self.assertIn("Demo Track", win._media_lbl.text())

            frame = SpectrumFrame(
                band_dbfs=[-30.0, -28.0, -32.0, -34.0, -33.0, -31.0, -29.0, -28.0, -32.0, -36.0],
                rms_dbfs=-29.0,
                sample_rate=48000,
                is_silent=False,
            )
            win._on_spectrum_frame(frame)
            self.assertIn("Preamp:", win._preamp_lbl.text())

            win._on_reset_flat()
            self.assertEqual(win.engine.get_current_gains(), [0.0] * NUM_BANDS)
            self.assertEqual(win._mode_badge.text(), "[Manual]")

            win.shutdown()
            win.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
