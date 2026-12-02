from __future__ import annotations

import re
from abc import abstractmethod
from typing import Generic, TypeVar

from ..protocols import File

T = TypeVar("T", bound=File)


def parse_exclude_terms(except_filter: str) -> tuple[str, ...]:
    """Parse comma-separated exclusion keywords as case-insensitive plain text."""
    terms: list[str] = []
    seen: set[str] = set()
    for raw_term in (except_filter or "").split(","):
        term = raw_term.strip().casefold()
        if term and term not in seen:
            terms.append(term)
            seen.add(term)
    return tuple(terms)


def exclude_files_by_terms(
    files: list[T], terms: tuple[str, ...]
) -> tuple[list[T], int]:
    """Return downloadable files whose names contain none of the exclusion terms."""
    if not terms:
        return list(files), 0

    included: list[T] = []
    excluded_count = 0
    for file in files:
        name = str(getattr(file, "name", "")).casefold()
        if any(term in name for term in terms):
            excluded_count += 1
        else:
            included.append(file)
    return included, excluded_count


def cdn_root_from_path(path_value: object) -> str:
    """Return a recognised original CDN root such as a/ or v/."""
    as_posix = getattr(path_value, "as_posix", None)
    candidate = str(as_posix() if callable(as_posix) else path_value or "")
    candidate = candidate.replace("\\", "/").strip().casefold()
    while candidate.startswith("./"):
        candidate = candidate[2:]
    candidate = candidate.lstrip("/")
    root = candidate.split("/", 1)[0]
    return f"{root}/" if root in {"a", "v", "b", "s", "m"} else ""


def filter_files_by_cdn_path(files: list[T], path_filter: str = "*") -> list[T]:
    """Filter by one or more original CDN roots, never by local output paths."""
    raw_filter = str(path_filter or "*").strip().replace("\\", "/").casefold()
    prefixes: list[str] = []
    for raw_prefix in re.split(r"[|,;]", raw_filter):
        prefix = raw_prefix.strip().lstrip("/")
        if not prefix:
            continue
        if prefix == "*":
            return list(files)
        if not prefix.endswith("/"):
            prefix += "/"
        if prefix not in prefixes:
            prefixes.append(prefix)
    if not prefixes:
        return list(files)

    selected: list[T] = []
    for file in files:
        raw_path = getattr(file, "raw_path", None)
        if raw_path is None:
            raw_path = getattr(file, "_path", None)
        root = cdn_root_from_path(raw_path) if raw_path is not None else ""
        if root and root in prefixes:
            selected.append(file)
    return selected


def compile_filter(pattern: str, *, literal: bool = False) -> re.Pattern[str] | None:
    """Compile a user filter pattern safely, supporting literal or regex mode."""
    if not pattern:
        return None
    if literal:
        return re.compile(re.escape(pattern), re.IGNORECASE)
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression filter ('{pattern}'): {exc}") from exc


class FileContainer(Generic[T]):

    _files: list[T] | None = None

    @abstractmethod
    def _read(self) -> list[T]:
        ...

    @property
    def files(self) -> list[T]:
        if self._files is None:
            self._files = self._read()
        return self._files

    def get_file(self, match: str = "", *, literal: bool = False) -> T | None:
        regex = compile_filter(match, literal=literal)
        for file in self.files:
            if regex is None or regex.search(file.name):
                return file
        return None

    def get_files(self, match: str = "", *, literal: bool = False) -> list[T]:
        regex = compile_filter(match, literal=literal)
        if regex is None:
            return list(self.files)
        return [file for file in self.files if regex.search(file.name)]
