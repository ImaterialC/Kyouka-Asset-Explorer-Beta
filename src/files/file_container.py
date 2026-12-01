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
