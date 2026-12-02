"""Read-only shared folder perception for Project Soluna."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ALLOWED_TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".py",
    ".json",
    ".csv",
    ".log",
    ".yaml",
    ".yml",
    ".toml",
    ".html",
    ".css",
    ".js",
    ".ts",
}


@dataclass(frozen=True)
class SharedFileSnippet:
    """A bounded read-only snippet of a file placed in data/shared/."""

    relative_path: str
    size_bytes: int
    content: str
    truncated: bool


class SharedFolderObserver:
    """Safely inspects plain-text files explicitly placed in a shared directory."""

    def __init__(self, shared_dir: Path) -> None:
        self.shared_dir = shared_dir
        self.shared_dir.mkdir(parents=True, exist_ok=True)

    def scan_text_files(
        self,
        max_files: int = 5,
        max_chars_per_file: int = 1800,
    ) -> list[SharedFileSnippet]:
        """Return bounded text snippets of the most recently modified shared files."""
        if not self.shared_dir.exists():
            return []

        candidates: list[Path] = []
        for path in self.shared_dir.rglob("*"):
            if not path.is_file():
                continue
            if any(part.startswith(".") for part in path.relative_to(self.shared_dir).parts):
                continue
            if path.suffix.lower() not in ALLOWED_TEXT_EXTENSIONS:
                continue
            candidates.append(path)

        # Most recently modified first
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        snippets: list[SharedFileSnippet] = []
        for path in candidates[:max_files]:
            try:
                raw = path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if not raw:
                continue
            truncated = len(raw) > max_chars_per_file
            content = raw[:max_chars_per_file] + ("\n... [truncated]" if truncated else "")
            snippets.append(
                SharedFileSnippet(
                    relative_path=path.relative_to(self.shared_dir).as_posix(),
                    size_bytes=path.stat().st_size,
                    content=content,
                    truncated=truncated,
                )
            )
        return snippets
