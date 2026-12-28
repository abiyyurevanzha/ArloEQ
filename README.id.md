<p align="center">
  <img src="assets/arloeq_logo.png" alt="ArloEQ Logo" width="96" />
</p>

<h1 align="center">ArloEQ</h1>

<p align="center">
  Equalizer desktop 10-band adaptif untuk Windows 11 berbasis PySide6, WASAPI loopback FFT, Windows SMTC, dan Equalizer APO.
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>Bahasa Indonesia</strong>
</p>

---

## Fitur Utama
- **Mode A — Metadata Profile Matcher (Prioritas Utama):** Membaca judul/artis/status dari browser (Chrome, Zen, Firefox, YouTube) maupun media player lewat Windows SMTC dan mencocokkannya dengan `data/song_profiles.json`.
- **Mode B — Real-Time Adaptive FFT Analyzer (Fallback Otomatis):** Menganalisis audio output Windows lewat `pyaudiowpatch` (Hann window, zero-padded FFT, 10 octave-centered bins 32 Hz–16 kHz), lengkap dengan Silence Gate, Damping Factor, EMA smoothing, dan Hysteresis deadband `0.5 dB`.
- **Auto-Preamp (Anti-Clipping):** Menghitung `Preamp: -(max(0, max(gains)) + 0.5) dB` secara otomatis (dengan headroom opsional untuk Surround dan **Loudness Lift** yang dibatasi hingga `0.0 dB`).
- **Format Equalizer APO Ganda:** Mendukung `GraphicEQ:` maupun Parametric PEQ (`Filter: ON PK ... Q ...`) dengan Q-factor yang dapat diatur.
- **Kontrol Cepat & Spatial:** **Voices**, **Bass**, **Treble**, **Loudness Lift (cap 0 dB)**, dan **Surround: ON/OFF** (juga tersedia di menu System Tray).
- **Atomic File Writer + Dry-Run Fallback:** Menulis ke file `.tmp` lalu `os.replace()` dengan retry 3×. Jika tidak ada izin tulis di `Program Files`, aplikasi otomatis beralih ke mode Dry-Run tanpa crash.
- **Diagnostik Equalizer APO Otomatis:** Memeriksa `config.txt`, konflik `peace.txt`, dan status hook perangkat aktif di registry Windows lewat tombol **Check APO Health** & **Open Device Selector**.

---

## 1. Setup Conda Environment & Instalasi Dependency

Gunakan **Conda** hanya untuk membuat environment Python 3.11, lalu instal seluruh library melalui **`pip`** agar bebas konflik dependency:

```powershell
conda create -n arloeq python=3.11 -y
conda activate arloeq
pip install -r requirements.txt
```

> Catatan: Jangan menggunakan `conda install` untuk dependency Python proyek ini.

---

## 2. Pengaturan Audio Windows (Penting)

1. **Matikan / Flatkan Nahimic** (atau software EQ bawaan laptop lain) agar tidak terjadi *double-processing*.
2. **Konfigurasi Equalizer APO:**
   Buka file:
   ```
   C:\Program Files\EqualizerAPO\config\config.txt
   ```
   Tambahkan baris berikut (ganti `Include: peace.txt` bila Peace tidak lagi dipakai):
   ```
   Include: auto_eq_profile.txt
   ```
3. **Aktifkan Equalizer APO pada perangkat audio aktif:**
   Buka `C:\Program Files\EqualizerAPO\DeviceSelector.exe` sebagai **Administrator**, centang **Headphones** / **Speakers** yang dipakai, klik **OK**, lalu restart Windows jika diminta.
4. *(Opsional)* Pastikan akun Windows Anda memiliki izin **Modify / Write** pada folder `C:\Program Files\EqualizerAPO\config` (klik kanan folder → **Properties** → **Security** → **Edit...** → pilih **Users** → centang **Modify**).

---

## 3. Aset Logo & Regenerasi Ikon (Opsional)

File ikon siap pakai sudah tersedia di folder `assets/`:
- `assets/arloeq_logo.svg` (logo utama vektor)
- `assets/arloeq_tray.svg` (variasi kontras tinggi untuk System Tray 16×16 px)
- `assets/arloeq_logo.png` (256×256 px)
- `assets/arloeq_logo.ico` (multi-size 16–256 px untuk Window/Taskbar Windows 11)

Jika Anda mengubah SVG, jalankan ulang:
```powershell
python assets/generate_icons.py
```

---

## 4. Menjalankan & Menguji ArloEQ

### Langkah A — Uji Awal di Mode Dry-Run (Default Aman)
```powershell
conda activate arloeq
python main.py
```
1. Pastikan badge **`[Dry-Run]`** tampil di header.
2. Putar musik/video di browser atau media player.
3. Amati bar spektrum real-time bergerak, kurva EQ berubah halus, nilai `Preamp:` ikut terhitung, dan preview file APO tampil di tab **Settings → Live Equalizer APO Output Preview**.
4. Klik **Save Current as Song Profile** untuk menyimpan kurva favorit lagu yang sedang diputar.

### Langkah B — Aktifkan Mode Live (Equalizer APO)
1. Buka tab **Settings**.
2. Klik **Check APO Health** dan **Test Write** untuk memastikan hook Equalizer APO serta izin tulis sudah aman.
3. Hilangkan centang **Dry-Run Mode**.
4. ArloEQ akan memperbarui `auto_eq_profile.txt` secara atomik setiap kali ada perubahan band `>= 0.5 dB`. Equalizer APO menerapkan perubahan secara instan tanpa restart.

---

## 5. Struktur Proyek

```text
ArloEQ/
├── main.py                  # Entry point, single-instance lock, logging, Qt loop
├── requirements.txt         # Daftar package pip
├── config.example.json      # Template konfigurasi default (salin ke config.json bila perlu)
├── AUDIT.md                 # Hasil audit bug, perbaikan, kekurangan, dan roadmap
├── LICENSE                  # MIT License
├── README.md                # Dokumentasi Bahasa Inggris
├── README.id.md             # Dokumentasi Bahasa Indonesia
├── .github/workflows/ci.yml # CI otomatis GitHub Actions (Windows, Python 3.11)
├── assets/
│   ├── arloeq_logo.svg      # Logo utama vektor ArloEQ
│   ├── arloeq_tray.svg      # Ikon kontras tinggi untuk System Tray
│   ├── arloeq_logo.png      # Hasil render 256×256
│   ├── arloeq_logo.ico      # Multi-size Windows icon
│   └── generate_icons.py    # Utilitas konversi SVG -> PNG/ICO
├── data/
│   ├── presets.json         # Preset bawaan
│   └── song_profiles.json   # Database profil lagu/artis SMTC
├── core/
│   ├── constants.py         # Konstanta 10 band, batas dB, skema dataclass & palette
│   ├── audio_capture.py     # WASAPI loopback (pyaudiowpatch) + FFT 10-band
│   ├── media_detector.py    # Windows SMTC reader (winrt + fallback winsdk)
│   ├── eq_engine.py         # Hybrid matcher, adaptive FFT, EMA, damping, hysteresis
│   ├── apo_diagnostics.py   # Pemeriksaan read-only config.txt & hook registry APO
│   ├── apo_writer.py        # Auto-preamp, GraphicEQ/PEQ formatter, atomic writer
│   └── profile_manager.py   # Thread-safe CRUD JSON & SMTC profile matching
├── ui/
│   ├── main_window.py       # Window utama PySide6 (dark mode) & dialog profil
│   ├── spectrum_widget.py   # Custom QPainter spectrum + EQ curve overlay
│   └── tray_icon.py         # System Tray icon & quick menu
└── tests/
    └── test_arloeq_core.py  # Unit test & headless GUI smoke test
```

---

## 6. Menjalankan Pengujian Otomatis

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
```

---

## Contributors

- **Abiyyu Daffa Revanzha** ([@abiyyurevanzha](https://github.com/abiyyurevanzha)) — Creator & Maintainer
- **Claude** — AI Assistant
- **Antigravity** — AI Coding Agent

## Lisensi

Dirilis di bawah [MIT License](LICENSE).
