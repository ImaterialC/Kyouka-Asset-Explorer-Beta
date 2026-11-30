#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/cli.py
==========
Interactive user-friendly CLI for Princess Connect Asset Extractor (PAE).
Eliminates manual script editing, integrates the Cygames asset glossary,
provides upfront download/converter configuration, dry-run previews,
and failed-download retries.
"""

from __future__ import annotations

import argparse
import sys

from .config import Config, DownloadMode, RuntimeSettings, SETTINGS_PATH
from .dataminer import DataminePreview, Dataminer, DatamineSummary
from .glossary import (
    ASSET_GLOSSARY,
    decode_unit_id,
    explain_asset_name,
    explain_manifest_name,
    search_glossary,
)

PRESETS: list[dict[str, str]] = [
    {
        "label": "Story / Dialog Visual Novel (storydata -> .json)",
        "manifest_filter": "story",
        "assetbundle_filter": "storydata",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Script dialog cerita ADV (target utama terjemahan).",
    },
    {
        "label": "Story Event Bulanan (hatsune)",
        "manifest_filter": "hatsune",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Aset Story Event bulanan (codename Cygames: hatsune).",
    },
    {
        "label": "Side Stories / Arsip Event Permanen (shiori)",
        "manifest_filter": "shiori",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Aset Side Story permanen (codename Cygames: shiori).",
    },
    {
        "label": "Ilustrasi CG Story & Bond (still)",
        "manifest_filter": "bg",
        "assetbundle_filter": "still",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Ilustrasi full-screen (CG) untuk cerita & bond karakter.",
    },
    {
        "label": "Background Cerita & Menu (bg)",
        "manifest_filter": "bg",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Semua latar belakang visual novel (bg_adv) dan UI.",
    },
    {
        "label": "Character Voice Audio (v/ - vo_*)",
        "manifest_filter": "sound",
        "assetbundle_filter": "",
        "file_filter": r"vo_",
        "cdn": "v/",
        "desc": "Suara dialog cerita & karakter (.acb/.awb).",
    },
    {
        "label": "Background Music / BGM (b/ - bgm_*)",
        "manifest_filter": "sound",
        "assetbundle_filter": "",
        "file_filter": r"bgm_",
        "cdn": "b/",
        "desc": "Musik latar game (.acb/.awb).",
    },
    {
        "label": "Sound Effects / SE (s/ - se_*)",
        "manifest_filter": "sound",
        "assetbundle_filter": "",
        "file_filter": r"se_",
        "cdn": "s/",
        "desc": "Efek suara UI, battle, dan ambien (.acb/.awb).",
    },
    {
        "label": "Video Cutscene / Union Burst (m/ - .usm)",
        "manifest_filter": "movie",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "m/",
        "desc": "Video anime & cutscene Criware (.usm). Subtitle ada di bundle a/.",
    },
    {
        "label": "Spine2D Chibi Animation Rig (spine)",
        "manifest_filter": "spine",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Model tulang 2D chibi (.cysp/.atlas/.png) untuk battle & Guildhouse.",
    },
    {
        "label": "Guildhouse / Furnitur (room) & MyPage (mypage)",
        "manifest_filter": r"room|mypage",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "a/",
        "desc": "Aset Guildhouse (room) dan layar Home (mypage).",
    },
    {
        "label": "Filter Kustom (isi regex sendiri)",
        "manifest_filter": "__CUSTOM__",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "*",
        "desc": "Masukkan manifest_filter, assetbundle_filter, dan file_filter manual.",
    },
]


def _format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(num_bytes)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{num_bytes} B"


def _ask_yes_no(prompt: str, default: bool) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        ans = input(f"{prompt} [{hint}]: ").strip().lower()
        if not ans:
            return default
        if ans in {"y", "yes", "ya"}:
            return True
        if ans in {"n", "no", "tidak"}:
            return False
        print("  Masukkan 'y' atau 'n'.")


def _tool_status(path_exists: bool) -> str:
    return "TERSEDIA" if path_exists else "TIDAK DITEMUKAN"


def _print_settings_banner(settings: RuntimeSettings) -> None:
    mode_desc = {
        DownloadMode.SKIP: "SKIP jika ukuran cocok (unduh ulang otomatis jika korup)",
        DownloadMode.SKIP_ANY: "SKIP semua file yang sudah ada (tercepat)",
        DownloadMode.REDOWNLOAD: "DOWNLOAD ULANG & timpa semua file",
    }[settings.mode]

    if not settings.enable_convert:
        conv_desc = "OFF (hanya download file mentah)"
    else:
        enabled: list[str] = []
        if settings.convert_images:
            enabled.append(f"Image({settings.image_format})")
        if settings.convert_storydata:
            enabled.append("Storydata(.json)")
        if settings.convert_text:
            enabled.append("Text(.txt/.cysp)")
        if settings.convert_audio:
            enabled.append("Audio(.wav)")
        if settings.convert_video:
            enabled.append("Video(.mp4)")
        conv_desc = "ON -> " + (", ".join(enabled) if enabled else "tidak ada tipe aktif")

    ver_desc = str(settings.version) if settings.version else "Auto-detect terbaru"
    print("\n------------------------------------------------------------")
    print("  PENGATURAN AKTIF (pae_config.json)")
    print("------------------------------------------------------------")
    print(f"  Folder Output  : {settings.resolve_output_dir().resolve()}")
    print(f"  Mode File Lama : {mode_desc}")
    print(f"  Converter      : {conv_desc}")
    print(
        f"  Stabilitas     : workers={settings.max_workers}, "
        f"timeout={settings.connect_timeout}s/{settings.read_timeout}s, "
        f"retry={settings.max_retries}x"
    )
    print(f"  TruthVersion   : {ver_desc}")
    print("------------------------------------------------------------")


def configure_settings_wizard(settings: RuntimeSettings) -> RuntimeSettings:
    print("\n================ PENGATURAN AWAL PAE ================")

    out_in = input(f"\n[0] Folder output hasil download [{settings.output_dir}]: ").strip()
    if out_in:
        settings.output_dir = out_in

    print("\n[1] Penanganan file yang sudah pernah di-download:")
    print("    (1) Skip jika file sudah ada & ukurannya cocok (unduh ulang jika korup) [Disarankan]")
    print("    (2) Skip semua file yang sudah ada tanpa cek ukuran (tercepat)")
    print("    (3) Download ulang & timpa semua file (Redownload)")
    mode_map = {
        "1": DownloadMode.SKIP.value,
        "2": DownloadMode.SKIP_ANY.value,
        "3": DownloadMode.REDOWNLOAD.value,
    }
    rev_map = {v: k for k, v in mode_map.items()}
    cur_mode_key = rev_map.get(settings.download_mode, "1")
    choice = input(f"    Pilih [1-3, default {cur_mode_key}]: ").strip() or cur_mode_key
    settings.download_mode = mode_map.get(choice, DownloadMode.SKIP.value)

    print("\n[2] Pengaturan Converter (tidak otomatis kecuali diaktifkan):")
    settings.enable_convert = _ask_yes_no(
        "    Aktifkan konversi otomatis setelah download selesai?",
        settings.enable_convert,
    )
    if settings.enable_convert:
        vgm_ok = settings.resolve_vgmstream_path() is not None
        usm_ok = settings.resolve_usmtoolkit_path() is not None
        settings.convert_images = _ask_yes_no(
            f"      - Convert Gambar Unity (.unity3d -> {settings.image_format})?",
            settings.convert_images,
        )
        if settings.convert_images:
            fmt = (
                input(f"        Format gambar (.png / .webp) [{settings.image_format}]: ").strip()
                or settings.image_format
            )
            if not fmt.startswith("."):
                fmt = "." + fmt
            settings.image_format = fmt
            Config.image_format = fmt
        settings.convert_storydata = _ask_yes_no(
            "      - Convert Storydata Dialog (.unity3d -> .json)?",
            settings.convert_storydata,
        )
        settings.convert_text = _ask_yes_no(
            "      - Extract Text / Spine .cysp (.unity3d -> .txt/.cysp)?",
            settings.convert_text,
        )
        settings.convert_audio = _ask_yes_no(
            f"      - Convert Audio (.awb -> .wav) [vgmstream: {_tool_status(vgm_ok)}]?",
            settings.convert_audio,
        )
        settings.convert_video = _ask_yes_no(
            f"      - Convert Video (.usm -> .mp4) [UsmToolkit: {_tool_status(usm_ok)}]?",
            settings.convert_video,
        )

    print("\n[3] Pengaturan Stabilitas (anti-freeze & anti-crash):")
    w_in = input(
        f"    Jumlah thread download paralel (1=paling aman, disarankan 2-4) [{settings.max_workers}]: "
    ).strip()
    if w_in.isdigit():
        settings.max_workers = max(1, min(12, int(w_in)))

    t_in = input(f"    Read timeout per file dalam detik [{settings.read_timeout}]: ").strip()
    if t_in.isdigit():
        settings.read_timeout = max(5, int(t_in))

    r_in = input(f"    Jumlah percobaan ulang (retry) saat gagal [{settings.max_retries}]: ").strip()
    if r_in.isdigit():
        settings.max_retries = max(0, min(10, int(r_in)))

    v_hint = str(settings.version) if settings.version else "auto"
    v_in = input(
        f"    TruthVersion manual (ketik angka atau 'auto' untuk deteksi otomatis) [{v_hint}]: "
    ).strip()
    if v_in.lower() == "auto":
        settings.version = None
    elif v_in.isdigit():
        settings.version = int(v_in)

    settings.save()
    print(f"\n[OK] Pengaturan disimpan ke {SETTINGS_PATH.resolve()}.")
    return settings


def _print_summary(summary: DatamineSummary) -> None:
    print("\n================ RINGKASAN PROSES ================")
    print(f"  Total Target      : {summary.total_targets}")
    print(f"  Download Berhasil : {summary.downloaded}")
    print(f"  Download Dilewati : {summary.skipped}")
    print(f"  Download Gagal    : {summary.failed_downloads}")
    if summary.converted or summary.skipped_convert or summary.failed_converts:
        print(f"  Konversi Berhasil : {summary.converted}")
        print(f"  Konversi Dilewati : {summary.skipped_convert}")
        print(f"  Konversi Gagal    : {summary.failed_converts}")
    if summary.cancelled:
        print("  Status            : Dihentikan oleh pengguna (Ctrl+C)")
    if summary.failed_downloads > 0:
        print("  Info              : File gagal dicatat di 'failed_tasks.json' (gunakan menu Retry).")
    print("==================================================")


def _confirm_and_run(
    dm: Dataminer,
    settings: RuntimeSettings,
    *,
    manifest_filter: str,
    assetbundle_filter: str,
    file_filter: str,
    literal: bool = False,
) -> None:
    print("\nMemeriksa manifest & menghitung target file (preview)...")
    preview: DataminePreview = dm.preview_targets(
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
        literal=literal,
        settings=settings,
    )

    print(f"\nManifest cocok ({len(preview.matched_manifests)}):")
    for mname in preview.matched_manifests[:12]:
        print(f"  - {mname:<32} | {explain_manifest_name(mname)}")
    if len(preview.matched_manifests) > 12:
        print(f"  ... dan {len(preview.matched_manifests) - 12} manifest lainnya.")

    print(
        f"\nTotal file cocok : {preview.total_files} "
        f"(Bundle: {len(preview.bundles)}, Audio: {len(preview.sounds)}, Video: {len(preview.movies)})"
    )
    print(f"Estimasi ukuran  : {_format_bytes(preview.total_bytes)}")

    if preview.total_files == 0:
        print("Tidak ada file yang cocok dengan filter tersebut.")
        return

    sample_names = (
        [b.name for b in preview.bundles[:5]]
        + [s.name for s in preview.sounds[:5]]
        + [m.name for m in preview.movies[:5]]
    )[:6]
    print("Contoh file:")
    for name in sample_names:
        print(f"  * {name}")

    if not _ask_yes_no("\nLanjutkan proses download dengan pengaturan aktif?", True):
        print("Dibatalkan.")
        return

    summary = dm.datamine(
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
        literal=literal,
        settings=settings,
        preview=preview,
    )
    _print_summary(summary)


def _preset_download_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\n================ PILIH TARGET DOWNLOAD ================")
    for idx, preset in enumerate(PRESETS, start=1):
        print(f"  [{idx:>2}] [{preset['cdn']:<2}] {preset['label']}")
        print(f"            {preset['desc']}")
    print("  [ 0] Kembali")

    raw = input("\nPilih nomor [0-12]: ").strip()
    if raw == "0" or not raw:
        return
    if not raw.isdigit() or not (1 <= int(raw) <= len(PRESETS)):
        print("Pilihan tidak valid.")
        return

    selected = PRESETS[int(raw) - 1]
    if selected["manifest_filter"] == "__CUSTOM__":
        print("\nTips: Gunakan regex Python atau biarkan kosong untuk mengambil semua.")
        print("      Contoh manifest: bg, story, hatsune, shiori, spine, sound, movie")
        manifest_filter = input("  manifest_filter    : ").strip()
        assetbundle_filter = input("  assetbundle_filter : ").strip()
        file_filter = input("  file_filter        : ").strip()
    else:
        manifest_filter = selected["manifest_filter"]
        assetbundle_filter = selected["assetbundle_filter"]
        file_filter = selected["file_filter"]
        extra = input(
            "Filter tambahan opsional (misal ID karakter 1001, ID story, atau kosongkan): "
        ).strip()
        if extra:
            if selected["cdn"] in ("v/", "b/", "s/", "m/"):
                file_filter = f"{file_filter}.*{extra}" if file_filter else extra
            else:
                assetbundle_filter = (
                    f"{assetbundle_filter}.*{extra}" if assetbundle_filter else extra
                )

    _confirm_and_run(
        dm,
        settings,
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
    )


def _browse_manifests_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\nMengambil daftar manifest dari CDN...")
    manifests = dm.list_available_manifests(settings=settings)
    if not manifests:
        print("Tidak ada manifest ditemukan.")
        return

    kw = input("Filter nama manifest (kosongkan untuk tampilkan semua): ").strip().lower()
    filtered = [m for m in manifests if not kw or kw in m.name.lower()]
    if not filtered:
        print(f"Tidak ada manifest yang cocok dengan '{kw}'.")
        return

    print(f"\nDaftar Manifest ({len(filtered)} ditemukan):")
    for idx, manifest in enumerate(filtered, start=1):
        desc = explain_manifest_name(manifest.name)
        print(f"  [{idx:>3}] {manifest.name:<34} | {desc}")

    pick = input("\nPilih nomor manifest untuk di-download (atau 0 untuk batal): ").strip()
    if not pick.isdigit() or int(pick) == 0:
        return
    pos = int(pick) - 1
    if not (0 <= pos < len(filtered)):
        print("Nomor di luar jangkauan.")
        return

    chosen = filtered[pos]
    print(f"\nTerpilih: {chosen.name} ({explain_manifest_name(chosen.name)})")
    if chosen.name in ("soundmanifest", "movie2manifest"):
        bundle_filter = ""
        file_filter = input("file_filter opsional (regex, kosong = semua): ").strip()
    else:
        bundle_filter = input("assetbundle_filter opsional (regex, kosong = semua): ").strip()
        file_filter = input("file_filter opsional saat extract (regex, kosong = semua): ").strip()

    _confirm_and_run(
        dm,
        settings,
        manifest_filter=f"^{chosen.name}$",
        assetbundle_filter=bundle_filter,
        file_filter=file_filter,
    )


def _glossary_menu() -> None:
    while True:
        print("\n=========== GLOSARIUM & DECODER ASET CYGAMES ===========")
        print("  [1] Peta Folder CDN Utama (a/, m/, v/, b/, s/)")
        print("  [2] Daftar Lengkap Codename Developer (hatsune, shiori, dll.)")
        print("  [3] Cari Istilah di Glosarium")
        print("  [4] Decode Nama File / Path / Story ID (7 digit) / Unit ID (6 digit)")
        print("  [0] Kembali")
        sub = input("Pilih [0-4]: ").strip()

        if sub == "0" or not sub:
            return
        if sub == "1":
            print("\nPeta Folder CDN:")
            for term in ASSET_GLOSSARY:
                if term.scope == "CDN Path":
                    print(f"  {term.code:<6} | {term.meaning}")
                    print(f"         -> {term.notes}")
        elif sub == "2":
            print("\nDaftar Codename & Istilah:")
            for term in ASSET_GLOSSARY:
                print(f"  [{term.scope:<10}] {term.code:<16} -> {term.meaning}")
                print(f"               {term.notes}")
        elif sub == "3":
            kw = input("Kata kunci pencarian: ").strip()
            results = search_glossary(kw)
            if not results:
                print("  Tidak ada istilah yang cocok.")
            for term in results:
                print(f"  [{term.scope}] {term.code}: {term.meaning}")
                print(f"      {term.notes}")
        elif sub == "4":
            target = input("Masukkan path aset / nama tabel / ID numerik: ").strip()
            if target:
                for line in explain_asset_name(target):
                    print(f"  * {line}")
        else:
            print("Pilihan tidak valid.")


def _skel_builder_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\n=========== RAKIT SPINE .SKEL DARI .CYSP ===========")
    uid_str = input("Masukkan 6-digit Unit ID (contoh: 100111, atau 0 untuk batal): ").strip()
    if not uid_str or uid_str == "0":
        return
    if not uid_str.isdigit() or len(uid_str) != 6:
        print("Unit ID harus berupa angka 6 digit.")
        return
    print(f"Info Unit: {decode_unit_id(uid_str)}")
    if _ask_yes_no("Download aset Spine wajib (000000 + common + unit) terlebih dahulu?", False):
        summary = dm.download_spine_dependencies(int(uid_str), settings=settings)
        _print_summary(summary)
    try:
        dm.get_skel(int(uid_str))
    except Exception as exc:
        print(f"[ERROR] Gagal merakit .skel: {exc}")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Princess Connect Asset Extractor (PAE Studio) - GUI & CLI Mode"
    )
    parser.add_argument("--gui", action="store_true", help="Buka antarmuka Desktop GUI (default)")
    parser.add_argument("--cli", action="store_true", help="Buka menu interaktif di terminal")
    parser.add_argument("--manifest", help="Filter untuk nama manifest")
    parser.add_argument("--bundle", default="", help="Filter untuk assetbundle")
    parser.add_argument("--file", default="", help="Filter untuk file di dalam bundle/audio/video")
    parser.add_argument(
        "--literal",
        action="store_true",
        help="Gunakan pencarian literal biasa (bukan regex)",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in DownloadMode],
        help="Mode file yang sudah ada: skip, skip_any, atau redownload",
    )
    parser.add_argument(
        "--convert",
        action="store_true",
        help="Aktifkan konversi untuk run CLI ini",
    )
    parser.add_argument(
        "--no-convert",
        action="store_true",
        help="Matikan konversi (download file mentah saja)",
    )
    parser.add_argument("--workers", type=int, help="Jumlah thread download paralel")
    parser.add_argument("--version", type=int, help="Override TruthVersion secara manual")
    parser.add_argument("--output", help="Folder output hasil download")
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Ulangi file yang gagal dari failed_tasks.json",
    )
    parser.add_argument(
        "--explain",
        help="Jelaskan nama aset / codename / Story ID / Unit ID menggunakan glosarium lalu keluar",
    )
    return parser


def _run_noninteractive(args: argparse.Namespace, settings: RuntimeSettings) -> int:
    if args.explain:
        for line in explain_asset_name(args.explain):
            print(line)
        return 0

    if args.mode:
        settings.download_mode = args.mode
    if args.convert:
        settings.enable_convert = True
    if args.no_convert:
        settings.enable_convert = False
    if args.workers:
        settings.max_workers = max(1, min(12, args.workers))
    if args.version:
        settings.version = args.version
    if args.output:
        settings.output_dir = args.output

    dm = Dataminer(version=settings.version, settings=settings)

    if args.retry_failed:
        summary = dm.retry_failed(settings=settings)
        _print_summary(summary)
        return 0 if summary.failed_downloads == 0 else 1

    if args.manifest is not None:
        summary = dm.datamine(
            manifest_filter=args.manifest,
            assetbundle_filter=args.bundle,
            file_filter=args.file,
            literal=args.literal,
            settings=settings,
        )
        _print_summary(summary)
        return 0 if summary.failed_downloads == 0 else 1

    return 0


def run_interactive() -> None:
    print("============================================================")
    print("   Princess Connect! Re:Dive Asset Extractor (PAE CLI)")
    print("   Tips: Jalankan 'python pae_gui.py' untuk membuka GUI.")
    print("============================================================")

    first_run = not SETTINGS_PATH.exists()
    settings = RuntimeSettings.load()
    if first_run:
        print("\nKonfigurasi awal belum ditemukan. Silakan atur preferensi Anda terlebih dahulu.")
        settings = configure_settings_wizard(settings)

    dm: Dataminer | None = None

    def get_dm() -> Dataminer:
        nonlocal dm
        if dm is None or (settings.version is not None and dm.version != settings.version):
            dm = Dataminer(version=settings.version, settings=settings)
        else:
            dm.settings = settings
        return dm

    while True:
        _print_settings_banner(settings)
        failed_count = len(Dataminer.load_failed_records())
        retry_badge = f" ({failed_count} file)" if failed_count else ""

        print("  [1] Download Cepat dengan Preset (Glosarium CDN)")
        print("  [2] Jelajahi Daftar Manifest CDN (dengan Penjelasan)")
        print("  [3] Ubah Pengaturan Awal (Skip/Redownload, Converter, Stabilitas)")
        print("  [4] Buka Glosarium & Decoder Aset Cygames")
        print(f"  [5] Retry File yang Gagal Sebelumnya{retry_badge}")
        print("  [6] Rakit Spine .skel dari .cysp (Unit ID)")
        print("  [0] Keluar")

        try:
            choice = input("\nPilih menu [0-6]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nKeluar.")
            return

        if choice == "0":
            print("Sampai jumpa!")
            return
        if choice == "1":
            try:
                _preset_download_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] Terjadi kesalahan: {exc}")
        elif choice == "2":
            try:
                _browse_manifests_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] Terjadi kesalahan: {exc}")
        elif choice == "3":
            settings = configure_settings_wizard(settings)
            if dm is not None:
                dm.settings = settings
        elif choice == "4":
            _glossary_menu()
        elif choice == "5":
            if failed_count == 0:
                print("\nTidak ada daftar file gagal (failed_tasks.json kosong).")
            else:
                try:
                    summary = get_dm().retry_failed(settings=settings)
                    _print_summary(summary)
                except Exception as exc:
                    print(f"[ERROR] Gagal menjalankan retry: {exc}")
        elif choice == "6":
            try:
                _skel_builder_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] Terjadi kesalahan: {exc}")
        else:
            print("Pilihan tidak dikenali. Masukkan angka 0-6.")


def main(argv: list[str] | None = None) -> None:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    settings = RuntimeSettings.load()

    if args.explain or args.retry_failed or args.manifest is not None:
        code = _run_noninteractive(args, settings)
        sys.exit(code)

    run_interactive()


if __name__ == "__main__":
    main()
