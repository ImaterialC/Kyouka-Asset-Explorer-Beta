"""Generate a clean repository map and text code bundle for AI debugging.

This script runs inside GitHub Actions right before rclone syncs files to
Google Drive. Output is written to `_GEMINI_INDEX/` inside the runner
workspace (never committed back to the Git repository).
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path

ROOT = Path(".").resolve()
OUT_DIR = ROOT / "_GEMINI_INDEX"

# Directories to skip when building the tree and code bundle
SKIP_DIRS = {
    ".git",
    "_GEMINI_INDEX",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".idea",
    ".vscode",
}

# File extensions included in 01_ALL_CODE_BUNDLE.txt
TEXT_EXTENSIONS = {
    ".py", ".pyw", ".js", ".jsx", ".ts", ".tsx",
    ".html", ".htm", ".css", ".scss",
    ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg",
    ".md", ".txt", ".rst", ".csv",
    ".bat", ".cmd", ".ps1", ".sh",
    ".sql", ".c", ".h", ".cpp", ".hpp", ".cs", ".java", ".go", ".rs",
    ".ks", ".tjs",
}

SPECIAL_FILENAMES = {
    "Dockerfile",
    "Makefile",
    "requirements.txt",
    ".gitignore",
    ".gdrive-sync-filter",
}

MAX_SINGLE_FILE_BYTES = 200 * 1024        # 200 KB per file
MAX_TOTAL_BUNDLE_BYTES = 5 * 1024 * 1024  # 5 MB total bundle cap


def is_text_candidate(path: Path) -> bool:
    """Return True if a file should be considered for the code bundle."""
    if path.name in SPECIAL_FILENAMES:
        return True
    return path.suffix.lower() in TEXT_EXTENSIONS


def format_size(num_bytes: int) -> str:
    """Format byte count into a human-readable string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def collect_files() -> list[Path]:
    """Walk repository and return sorted list of relevant files."""
    collected: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            collected.append(fpath)
    return collected


def build_tree_lines(files: list[Path]) -> list[str]:
    """Build a readable flat-path listing with sizes."""
    lines: list[str] = []
    for fpath in files:
        rel = fpath.relative_to(ROOT).as_posix()
        try:
            size_str = format_size(fpath.stat().st_size)
        except OSError:
            size_str = "N/A"
        lines.append(f"- {rel} ({size_str})")
    return lines


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    repo_name = os.environ.get("REPO_NAME", ROOT.name)
    branch_name = os.environ.get("BRANCH_NAME", "unknown")
    commit_sha = os.environ.get("COMMIT_SHA", "unknown")[:10]
    commit_msg = os.environ.get("COMMIT_MSG", "").strip()
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    files = collect_files()

    # 1. Write 00_REPO_TREE.txt
    tree_header = [
        f"Repository : {repo_name}",
        f"Branch     : {branch_name}",
        f"Commit     : {commit_sha}",
        f"Message    : {commit_msg or '(none)'}",
        f"Synced At  : {now_utc}",
        f"Total Files: {len(files)}",
        "",
        "=== FILE LIST ===",
    ]
    tree_path = OUT_DIR / "00_REPO_TREE.txt"
    tree_path.write_text(
        "\n".join(tree_header + build_tree_lines(files)) + "\n",
        encoding="utf-8",
    )

    # 2. Write 01_ALL_CODE_BUNDLE.txt
    bundle_parts: list[str] = [
        f"# CODE BUNDLE FOR AI DEBUGGING: {repo_name}",
        f"# Branch: {branch_name} | Commit: {commit_sha} | Synced: {now_utc}",
        "",
    ]
    total_bytes = 0
    bundled_count = 0
    skipped_large: list[str] = []
    skipped_cap = False

    for fpath in files:
        if not is_text_candidate(fpath):
            continue
        rel = fpath.relative_to(ROOT).as_posix()
        try:
            fsize = fpath.stat().st_size
        except OSError:
            continue

        if fsize > MAX_SINGLE_FILE_BYTES:
            skipped_large.append(f"{rel} ({format_size(fsize)})")
            continue

        if total_bytes + fsize > MAX_TOTAL_BUNDLE_BYTES:
            skipped_cap = True
            skipped_large.append(f"{rel} (skipped: total 5 MB bundle cap reached)")
            continue

        try:
            content = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
        except OSError:
            continue

        bundle_parts.append(f"\n{'=' * 78}\nFILE: {rel}\n{'=' * 78}\n")
        bundle_parts.append(content)
        if not content.endswith("\n"):
            bundle_parts.append("\n")

        total_bytes += fsize
        bundled_count += 1

    if skipped_large:
        bundle_parts.append(f"\n{'=' * 78}\nSKIPPED FILES (Attach individually from Drive if needed)\n{'=' * 78}\n")
        for item in skipped_large:
            bundle_parts.append(f"- {item}\n")

    bundle_path = OUT_DIR / "01_ALL_CODE_BUNDLE.txt"
    bundle_path.write_text("".join(bundle_parts), encoding="utf-8")

    print(
        f"[Gemini Index] Generated {tree_path.name} ({len(files)} files) and "
        f"{bundle_path.name} ({bundled_count} text files, {format_size(total_bytes)}, "
        f"cap_hit={skipped_cap})."
    )


if __name__ == "__main__":
    main()
