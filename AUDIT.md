# ArloEQ Audit & Roadmap

Hasil pemeriksaan menyeluruh kode, integrasi sistem Windows 11, dan Equalizer APO.

## 1. Penyebab Utama Masalah ("Tidak Ada Bedanya")
- **Equalizer APO belum aktif pada perangkat audio aktif:** Registry `HKLM\SOFTWARE\EqualizerAPO\Child APOs` hanya berisi perangkat lama yang sudah tidak aktif, sehingga `Headphones (Realtek(R) Audio)` dan `Speakers (Realtek(R) Audio)` tidak pernah melewati Equalizer APO.
- **Konflik awal `config.txt`:** Sebelumnya `config.txt` hanya memuat `Include: peace.txt`, bukan `Include: auto_eq_profile.txt`.
- **Perbedaan karakter suara vs Nahimic:** Mode Movie Nahimic sebelumnya memberi boost tinggi (`Voices +6 dB`, `Bass +4 dB`, `Treble +5 dB`) plus efek spatial/limiter internal, sehingga preset awal yang lembut dengan `Preamp: -3.0 dB` terasa lebih pelan dan mendem.

## 2. Bug yang Ditemukan & Sudah Diperbaiki
1. **`core/audio_capture.py` — pemanggilan Host API WASAPI salah:** `get_host_api_info_by_type(get_host_api_index_by_type_id(13))` mengirim *index*, bukan *type ID*, sehingga selalu gagal diam-diam ke fallback. Diperbaiki menggunakan `pyaudio.paWASAPI`.
2. **`core/audio_capture.py` — buffer parsial merusak resolusi bass (32–125 Hz):** Callback parsial dianalisis langsung tanpa *rolling buffer* penuh dan tanpa *zero-padding*. Diperbaiki memakai *rolling ring buffer* mono `float32` penuh + `n_fft >= 8192` (normalisasi tetap ke panjang frame asli `n`).
3. **`core/audio_capture.py` — perpindahan perangkat output tidak terdeteksi:** Saat pengguna berpindah antara Speaker/Headphones, stream loopback tetap menempel di perangkat lama. Ditambahkan pengecekan ulang perangkat default setiap 3 detik.
4. **`core/eq_engine.py` — pemilihan preset manual tertimpa kembali:** Memilih preset saat mode Hybrid + lagu cocok langsung tertimpa oleh profil lagu pada frame FFT berikutnya. Diperbaiki dengan mereset `_matched_profile` sementara saat preset dipilih manual.
5. **`core/eq_engine.py` — hysteresis manual mengabaikan macro:** `set_manual_gains(..., force_write=False)` membandingkan nilai mentah, bukan nilai efektif setelah macro `Voices/Bass/Treble`. Diperbaiki memakai `_effective_gains_unlocked()`.
6. **`core/profile_manager.py` — profil keyword-only saling menimpa:** Menyimpan dua profil tanpa `title`/`artist` saling menimpa karena pencocokan string kosong. Diperbaiki dengan pencocokan khusus himpunan keyword.
7. **`ui/main_window.py` — disk I/O berlebihan saat menggeser slider:** Setiap piksel geseran slider langsung memicu `fsync` ke `config.json` dan penulisan APO. Ditambahkan *debounce* `QTimer` (250 ms untuk config, 40 ms untuk APO).
8. **`ui/main_window.py` — pengaturan `Q-Factor` dan `SMTC Poll Interval` belum terhubung:** Field ada di `config.json` namun tidak memiliki kontrol UI. Kini tersedia di tab **Settings**.
9. **`main.py` — error tak tertangani senyap & socket IPC tidak dilepas:** Ditambahkan `sys.excepthook` ke `logs/arloeq.log` dan `conn.deleteLater()` pada `QLocalServer`.
10. **Pembersihan kecil:** Hapus import dan atribut mati (`COLOR_DANGER`, `calculate_preamp`, `_temp_dry_run_notice`, argumen `force` yang tak terpakai) serta jaga posisi scroll preview APO.

## 3. Fitur Diagnostik & Peningkatan yang Ditambahkan
- **`core/apo_diagnostics.py`:** Pemeriksaan read-only status `config.txt`, deteksi konflik `peace.txt`, dan status hook perangkat aktif di registry Windows — lengkap dengan tombol **Check APO Health** dan **Open Device Selector**.
- **Kontrol cepat di UI & Tray:** Macro `Voices / Bass / Treble`, `Loudness Lift (cap 0 dB)`, toggle `Surround: ON/OFF` (juga tersedia di menu System Tray), serta preset `Movie Clarity` dan `Gaming Footsteps`.
- **Manajer profil lagu:** Menambahkan kolom preview kurva dB dan tombol **Apply Now**.
- **Kesiapan GitHub:** `.gitignore`, `.gitattributes`, `config.example.json`, `LICENSE` (MIT), dan workflow CI GitHub Actions (`.github/workflows/ci.yml`).

## 4. Kekurangan yang Masih Tersisa (Keterbatasan Arsitektur Saat Ini)
- Tidak dapat mengaktifkan hook registry Equalizer APO secara otomatis (butuh hak Administrator / TrustedInstaller melalui `DeviceSelector.exe`).
- `Loudness Lift` hanya mengambil kembali redaman preamp hingga batas `0.0 dB` (bukan *dynamic limiter/compressor* sejati seperti Nahimic Volume Stabilizer).
- Belum ada *auto-launch* saat Windows menyala dan belum dipaketkan menjadi `.exe`.

## 5. Potensi Pengembangan Berikutnya
- **Import kurva AutoEQ / Harman** untuk ratusan model headphone populer.
- **Per-app EQ profiles** (otomatis membedakan profil browser, game, dan pemutar musik).
- **Integrasi VST compressor/limiter ringan** di rantai Equalizer APO untuk *Volume Stabilizer* sejati.
- **Toggle Start with Windows** & **packaging `.exe`** (PyInstaller/Nuitka).
- **A/B compare button** untuk membandingkan kurva sebelum/sesudah secara instan.
