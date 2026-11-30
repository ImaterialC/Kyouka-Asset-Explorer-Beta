# PAE Studio — Princess Connect! Re:Dive Asset Extractor

Tool desktop (**GUI** + **CLI**) untuk mengunduh, menjelajahi manifest CDN, mengekstrak, dan mengonversi aset **Princess Connect! Re:Dive** tanpa perlu mengedit kode Python secara manual.

---

## Cara Menjalankan (1 Klik — Paling Mudah)

### Persyaratan Python (Penting!)
* **Disarankan: Python 3.12 atau 3.13** ([python.org](https://www.python.org/downloads/) — centang **Add Python to PATH** saat instalasi).
* **Catatan untuk pengguna Python 3.15+:** Paket `UnityPy` dan `lz4` belum menyediakan *prebuilt wheel* Windows untuk Python 3.15, sehingga `pip` akan mencoba mengompilasi ekstensi C++ (butuh *Microsoft C++ Build Tools*).
  * Jika Anda memiliki **Python 3.12/3.13** terpasang di samping 3.15, `run_gui.bat` akan **otomatis memilih Python 3.12/3.13**.
  * Jika hanya ada Python 3.15, `run_gui.bat` tetap membuka **PAE Studio GUI** dalam mode *Download Mentah + Browser Manifest + Glosarium + Konverter Audio/Video*.

### Windows
1. **Klik dua kali `run_gui.bat`**.
   - Script otomatis memilih versi Python yang kompatibel, memasang dependensi, lalu membuka jendela **PAE Studio GUI**.
   - *(Opsional)* Klik dua kali `run_cli.bat` jika ingin memakai menu terminal.

### Linux / macOS
```bash
chmod +x run_gui.sh
./run_gui.sh
```

### Menjalankan Langsung lewat Python
```bash
python -m pip install -r requirements.txt

# Membuka Desktop GUI (default)
python priconne_asset_extractor.py
# atau langsung:
python pae_gui.py

# Membuka menu interaktif di terminal
python priconne_asset_extractor.py --cli
```

---

## Fitur Utama PAE Studio

| Tab / Fitur | Fungsi |
| :--- | :--- |
| **1. Download & Preset** | 12 preset siap pakai berbasis glosarium CDN (`storydata`, `hatsune`, `shiori`, `still`, `bg`, `v/` voice, `b/` BGM, `s/` SE, `m/` video, `spine`, `room`/`mypage`, atau filter kustom), toggle **Pencarian Biasa (tanpa Regex)** vs **Regex**, **Preview jumlah & ukuran (MB/GB)** sebelum mengunduh, progress bar live, log berwarna, dan tombol **Berhenti / Cancel**. |
| **2. Jelajah Manifest CDN** | Memuat seluruh daftar manifest langsung dari CDN beserta penjelasan kategori dari glosarium, fitur pencarian instan, **Lihat Isi Manifest** (pop-up daftar file), dan download manifest terpilih. |
| **3. Konverter Lokal (Offline)** | Mengonversi file mentah `.unity3d`, `.awb`, dan `.usm` yang sudah ada di disk **tanpa internet** (pilih file atau satu folder sekaligus). |
| **4. Glosarium & Decoder ID** | Kamus lengkap prefix CDN (`a/`, `m/`, `v/`, `b/`, `s/`) dan codename developer Cygames, plus **Decoder Instan** untuk nama file/path, **Story ID 7-digit**, dan **Unit ID 6-digit**. |
| **5. Retry File Gagal** | Menampilkan semua file yang gagal diunduh (`failed_tasks.json`) beserta pesan error-nya dan tombol **Retry Semua**. |
| **6. Spine `.skel` Builder** | Input 6-digit Unit ID (dengan info decoder otomatis), tombol **1-klik Download Aset Spine Wajib** (`000000` + `common` + unit), lalu **Rakit `.skel`** (`master.db` diunduh otomatis). |
| **7. Pengaturan (`pae_config.json`)** | Atur **Folder Output**, path `vgmstream-cli.exe` / `UsmToolkit.exe` (dengan file picker & auto-detect PATH), mode file lama (`skip` / `skip_any` / `redownload`), saklar konversi per tipe, format gambar (`.png`/`.webp`/`.jpg`), jumlah worker, timeout, retry, dan TruthVersion. |

---

## Konverter Eksternal Opsional (Audio & Video)

Untuk gambar (`.unity3d` -> `.png`/`.webp`), dialog (`storydata` -> `.json`), dan teks/Spine (`.txt`/`.cysp`), **tidak perlu tool tambahan** (semuanya bawaan Python/UnityPy).

Jika Anda ingin mengonversi **Audio (`.awb` -> `.wav`)** atau **Video (`.usm` -> `.mp4`)**:
1. Unduh [UsmToolkit](https://github.com/Rikux3/UsmToolkit/releases) dan ekstrak ke folder `usmtoolkit/` di root repo (atau pilih lokasi executable-nya lewat tab **Pengaturan** di GUI):
   - Audio: `usmtoolkit/vgmstream/vgmstream-cli.exe`
   - Video: `usmtoolkit/UsmToolkit.exe`
2. Indikator status di pojok kanan atas GUI akan otomatis berubah menjadi hijau (**OK**) saat tool terdeteksi.

---

## Mode CLI Otomatis (Non-Interaktif)

```bash
# Download mentah storydata tanpa konversi, skip file lama
python priconne_asset_extractor.py --manifest story --bundle storydata --mode skip --no-convert

# Pencarian literal biasa (tanpa regex) ke folder output khusus
python priconne_asset_extractor.py --manifest bg --bundle still_unit_1001 --literal --output ./hasil --convert

# Ulangi file yang gagal dari sesi sebelumnya
python priconne_asset_extractor.py --retry-failed

# Decode nama aset atau Story/Unit ID lewat glosarium
python priconne_asset_extractor.py --explain a/storydata_storydata_5001001.unity3d
```

---

## Penggunaan via Python API (`example.py`)

API `Dataminer` tetap kompatibel penuh dengan `example.py`:

```python
from src import Dataminer, RuntimeSettings, DownloadMode

settings = RuntimeSettings(
    download_mode=DownloadMode.SKIP.value,
    enable_convert=False,
    output_dir="./downloads",
    max_workers=4,
)
dm = Dataminer(settings=settings)
dm.datamine(manifest_filter="bg", assetbundle_filter="still", file_filter="")
```
