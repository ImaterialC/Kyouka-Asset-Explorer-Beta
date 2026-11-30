# Princess Connect Asset Extractor (PAE)

Tool untuk mengunduh, mengekstrak, dan mengonversi aset dari **Princess Connect! Re:Dive** dengan antarmuka interaktif, glosarium codename Cygames, pengaturan konversi di awal, serta mesin unduh anti-freeze.

## Fitur Utama

- **Menu Interaktif (Tanpa Edit Script)**
  - Jalankan `python priconne_asset_extractor.py` untuk membuka wizard & menu interaktif.
  - Dilengkapi preset siap pakai berbasis glosarium CDN (`storydata`, `hatsune`, `shiori`, `still`, `bg`, `v/` voice, `b/` BGM, `s/` SE, `m/` video, `spine`, `room`, `mypage`, atau regex kustom).
  - Fitur **Jelajahi Manifest CDN** menampilkan nama manifest asli beserta penjelasan artinya sebelum mengunduh.
  - Fitur **Preview / Dry-Run** menampilkan jumlah file cocok dan estimasi ukuran unduhan sebelum mulai.

- **Glosarium & Decoder Aset (`src/glossary.py`)**
  - Peta folder CDN (`a/`, `m/`, `v/`, `b/`, `s/`) dan codename developer (`hatsune`, `shiori`, `storydata`, `still`, `room`, `mypage`, `tower`, `clan_battle`, dll.).
  - Decoder otomatis untuk **Story ID 7-digit** dan **Unit ID 6-digit**.

- **Pengaturan Awal & Kontrol Konversi (`pae_config.json`)**
  - Konversi **tidak lagi berjalan otomatis** secara paksa; Anda dapat memilih di awal apakah hanya mengunduh file mentah atau mengonversi tipe tertentu saja:
    - `.unity3d` -> `.png` / `.webp` (Texture2D & Sprite)
    - `storydata` -> `.json`
    - TextAsset / `.cysp` -> `.txt` / `.cysp`
    - `.awb` -> `.wav` (butuh `vgmstream-cli`)
    - `.usm` -> `.mp4` (butuh `UsmToolkit`, **OFF secara default**)

- **Opsi Skip / Download Ulang**
  - `skip` *(disarankan)*: Lewati jika file sudah ada dan ukurannya cocok dengan manifest; unduh ulang otomatis jika korup/terpotong.
  - `skip_any`: Lewati semua file non-kosong yang sudah ada (tercepat).
  - `redownload`: Paksa unduh ulang dan timpa file lama (beserta hasil konversi jika konversi aktif).

- **Perbaikan Stabilitas (Anti-Freeze & Anti-Crash)**
  - Mengganti `urlretrieve` tanpa timeout dengan `RobustDownloader` (`requests.Session` + timeout eksplisit + auto-retry *exponential backoff* + penulisan atomik `.part`).
  - Mengganti pipeline `multiprocessing.Pool` yang sering memicu deadlock/OOM saat mem-pickle gambar PIL dengan pipeline 2 tahap (*bounded* `ThreadPoolExecutor` untuk I/O + ekstraksi per-bundle dengan pelepasan memori langsung).
  - Isolasi error per-file: 1 file gagal/korup tidak lagi mematikan seluruh proses.
  - File gagal otomatis dicatat ke `failed_tasks.json` agar dapat diulang lewat menu **Retry File yang Gagal**.

## Instalasi

```bash
python -m pip install -r requirements.txt
```

### Opsional (Hanya jika ingin konversi Audio / Video)

[UsmToolkit](https://github.com/Rikux3/UsmToolkit) (Windows): ekstrak ke folder `usmtoolkit/` di root proyek (atau sesuaikan path di `src/config.py`).

- Audio (`.awb` -> `.wav`): `usmtoolkit/vgmstream/vgmstream-cli.exe`
- Video (`.usm` -> `.mp4`): `usmtoolkit/UsmToolkit.exe`

### Opsional (Hanya untuk merakit Spine `.skel`)

[master.db](https://github.com/lskyset/nozomi-cb-data/blob/main/master.db) akan diunduh otomatis saat menjalankan fitur rakit `.skel`.

## Cara Pakai

### 1. Mode Interaktif (Disarankan)

```bash
python priconne_asset_extractor.py
```

### 2. Mode Argumen CLI (Non-Interaktif)

```bash
# Download mentah storydata tanpa konversi, skip file lama
python priconne_asset_extractor.py --manifest story --bundle storydata --mode skip --no-convert

# Download & konversi CG ilustrasi, paksa unduh ulang
python priconne_asset_extractor.py --manifest bg --bundle still_unit_1001 --mode redownload --convert

# Ulangi file yang gagal dari sesi sebelumnya
python priconne_asset_extractor.py --retry-failed

# Decode nama aset atau Story/Unit ID lewat glosarium
python priconne_asset_extractor.py --explain a/storydata_storydata_5001001.unity3d
```

### 3. Penggunaan via Python API (`example.py`)

API `Dataminer` tetap kompatibel dengan `example.py`:

```python
from src import Dataminer, RuntimeSettings, DownloadMode

settings = RuntimeSettings(
    download_mode=DownloadMode.SKIP.value,
    enable_convert=False,  # download file mentah saja
    max_workers=4,
)
dm = Dataminer(settings=settings)
dm.datamine(manifest_filter="bg", assetbundle_filter="still", file_filter="")
```
