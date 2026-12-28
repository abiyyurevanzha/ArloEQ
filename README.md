<p align="center">
  <img src="assets/arloeq_logo.png" alt="ArloEQ Logo" width="96" />
</p>

<h1 align="center">ArloEQ</h1>

<p align="center">
  Adaptive 10-band Windows 11 desktop equalizer powered by PySide6, WASAPI loopback FFT, Windows SMTC, and Equalizer APO.
</p>

<p align="center">
  <strong>English</strong> | <a href="README.id.md">Bahasa Indonesia</a>
</p>

---

## Key Features
- **Mode A — Metadata Profile Matcher (Primary):** Reads active media title, artist, and playback status from browsers (Chrome, Zen, Firefox, YouTube) and media players via Windows SMTC, matching against `data/song_profiles.json`.
- **Mode B — Real-Time Adaptive FFT Analyzer (Automatic Fallback):** Captures Windows system output via `pyaudiowpatch` (Hann window, zero-padded FFT, 10 octave-centered bands 32 Hz–16 kHz) with Silence Gate, Damping Factor, EMA smoothing, and `0.5 dB` hysteresis deadband.
- **Auto-Preamp (Anti-Clipping):** Automatically computes `Preamp: -(max(0, max(gains)) + 0.5) dB` (with optional stereo widening headroom and capped **Loudness Lift**).
- **Dual Equalizer APO Output:** Supports both `GraphicEQ:` and Parametric PEQ (`Filter: ON PK ... Q ...`) with configurable Q-factor.
- **Quick Tone & Spatial Controls:** **Voices**, **Bass**, **Treble**, **Loudness Lift (cap 0 dB)**, and **Surround: ON/OFF** (also accessible from the System Tray menu).
- **Atomic File Writer & Dry-Run Fallback:** Writes to a temporary `.tmp` file and swaps via `os.replace()` with 3× retries. Automatically falls back to temporary Dry-Run on `PermissionError` without crashing.
- **Equalizer APO Health Diagnostics:** Read-only check of `config.txt`, `peace.txt` conflict detection, and active Windows device registry hooks with one-click **Check APO Health** and **Open Device Selector** actions.

---

## 1. Conda Environment Setup & Installation

Use **Conda** only to create the Python 3.11 environment, then install all Python packages with **`pip`** to avoid dependency conflicts:

```powershell
conda create -n arloeq python=3.11 -y
conda activate arloeq
pip install -r requirements.txt
```

> Note: Do not use `conda install` for the Python dependencies in this project.

---

## 2. Windows Audio Setup (Important)

1. **Disable or flatten Nahimic** (or any other built-in laptop EQ) to avoid double-processing.
2. **Configure Equalizer APO:**
   Open:
   ```
   C:\Program Files\EqualizerAPO\config\config.txt
   ```
   Add the following line (replacing `Include: peace.txt` if you no longer use Peace):
   ```
   Include: auto_eq_profile.txt
   ```
3. **Enable Equalizer APO on your active playback device:**
   Run `C:\Program Files\EqualizerAPO\DeviceSelector.exe` as **Administrator**, check your active **Headphones** / **Speakers**, click **OK**, and restart Windows if prompted.
4. *(Optional)* Ensure your Windows account has **Modify / Write** access to `C:\Program Files\EqualizerAPO\config` (right-click folder → **Properties** → **Security** → **Edit...** → **Users** → check **Modify**).

---

## 3. Logo Assets & Icon Regeneration (Optional)

Pre-rendered assets are included in `assets/`:
- `assets/arloeq_logo.svg` (main vector logo)
- `assets/arloeq_tray.svg` (high-contrast variant for 16×16 px System Tray)
- `assets/arloeq_logo.png` (256×256 px)
- `assets/arloeq_logo.ico` (multi-size 16–256 px Windows icon)

If you modify the SVG files, regenerate PNG/ICO icons with:
```powershell
python assets/generate_icons.py
```

---

## 4. Running & Testing ArloEQ

### Step A — Initial Test in Dry-Run Mode (Safe Default)
```powershell
conda activate arloeq
python main.py
```
1. Confirm the **`[Dry-Run]`** badge appears in the header.
2. Play music or video in a browser or media player.
3. Watch the real-time spectrum bars, smooth EQ curve, and auto-computed `Preamp:` preview inside **Settings → Live Equalizer APO Output Preview**.
4. Click **Save Current as Song Profile** to store a custom EQ curve for the current track.

### Step B — Switch to Live Mode (Equalizer APO)
1. Open the **Settings** tab.
2. Click **Check APO Health** and **Test Write** to verify Equalizer APO hooks and file permissions.
3. Uncheck **Dry-Run Mode**.
4. ArloEQ now updates `auto_eq_profile.txt` atomically whenever any band changes by `>= 0.5 dB`. Equalizer APO applies changes instantaneously without restarting.

---

## 5. Project Structure

```text
ArloEQ/
├── main.py                  # Entry point, single-instance lock, logging, Qt loop
├── requirements.txt         # pip dependency list
├── config.example.json      # Default config template (copy to config.json if needed)
├── AUDIT.md                 # Full bug audit, fixes, limitations, and roadmap
├── LICENSE                  # MIT License
├── README.md                # English documentation
├── README.id.md             # Indonesian documentation
├── .github/workflows/ci.yml # GitHub Actions CI (Windows, Python 3.11)
├── assets/
│   ├── arloeq_logo.svg      # Main ArloEQ vector logo
│   ├── arloeq_tray.svg      # High-contrast System Tray icon
│   ├── arloeq_logo.png      # Rendered 256×256 PNG
│   ├── arloeq_logo.ico      # Multi-size Windows icon
│   └── generate_icons.py    # SVG → PNG/ICO converter
├── data/
│   ├── presets.json         # Built-in target presets
│   └── song_profiles.json   # Local SMTC song/artist EQ profile database
├── core/
│   ├── constants.py         # 10-band constants, dB limits, dataclasses & palette
│   ├── audio_capture.py     # WASAPI loopback (pyaudiowpatch) + 10-band FFT
│   ├── media_detector.py    # Windows SMTC reader (winrt + winsdk fallback)
│   ├── eq_engine.py         # Hybrid matcher, adaptive FFT, EMA, damping, hysteresis
│   ├── apo_diagnostics.py   # Read-only config.txt & registry hook checker
│   ├── apo_writer.py        # Auto-preamp, GraphicEQ/PEQ formatter, atomic writer
│   └── profile_manager.py   # Thread-safe JSON CRUD & SMTC profile matching
├── ui/
│   ├── main_window.py       # Main PySide6 dark-mode window & profile dialogs
│   ├── spectrum_widget.py   # Custom QPainter spectrum + EQ curve overlay
│   └── tray_icon.py         # System Tray icon & quick menu
└── tests/
    └── test_arloeq_core.py  # Unit tests & headless GUI smoke tests
```

---

## 6. Running Automated Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
```

---

## Contributors

- **Abiyyu Daffa Revanzha** ([@abiyyurevanzha](https://github.com/abiyyurevanzha)) — Creator & Maintainer
- **Claude** — AI Assistant
- **Antigravity** — AI Coding Agent

## License

Licensed under the [MIT License](LICENSE).
