from __future__ import annotations

import re
from abc import abstractmethod
from typing import Generic, TypeVar

from ..protocols import File

T = TypeVar("T", bound=File)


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
