"""data/manifest.jsonl: one line per document (latest state), with version history."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from mevzuatai.core.models import ManifestEntry


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Manifest:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.entries: dict[str, ManifestEntry] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    e = ManifestEntry.model_validate_json(line)
                    self.entries[e.id] = e

    def get(self, doc_id: str) -> ManifestEntry | None:
        return self.entries.get(doc_id)

    def upsert(self, entry: ManifestEntry) -> None:
        self.entries[entry.id] = entry

    def record_download(
        self, entry: ManifestEntry, content: bytes, raw_root: Path, suffix: str
    ) -> tuple[ManifestEntry, bool]:
        """Store content as a new version if its sha256 changed. Returns (entry, changed)."""
        digest = sha256_bytes(content)
        prev = self.entries.get(entry.id)
        if prev and prev.sha256 == digest:
            # Content unchanged: keep version/history but refresh descriptive metadata.
            raw_path = prev.raw_path
            if not raw_path or not Path(raw_path).exists():
                # Fresh clone or another machine: raw files are not in git. Restore the file
                # under this version instead of recording an identical "new version".
                target = raw_root / entry.id / f"v{prev.version}{suffix}"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                raw_path = str(target)
            entry.sha256, entry.version, entry.raw_path = prev.sha256, prev.version, raw_path
            entry.downloaded_at, entry.history = prev.downloaded_at, prev.history
            entry.meta = {**prev.meta, **entry.meta}
            entry.status, entry.reason = "ok", None
            self.entries[entry.id] = entry
            return entry, False
        version = (prev.version if prev else 0) + 1
        if prev and prev.sha256:
            entry.history = [
                *prev.history,
                {
                    "version": str(prev.version),
                    "sha256": prev.sha256,
                    "raw_path": prev.raw_path or "",
                    "downloaded_at": prev.downloaded_at.isoformat() if prev.downloaded_at else "",
                },
            ]
        target_dir = raw_root / entry.id
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"v{version}{suffix}"
        target.write_bytes(content)
        entry.sha256 = digest
        entry.version = version
        entry.raw_path = str(target)
        entry.downloaded_at = datetime.now(UTC)
        entry.status = "ok"
        entry.reason = None
        self.entries[entry.id] = entry
        return entry, True

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            json.dumps(e.model_dump(mode="json"), ensure_ascii=False)
            for e in sorted(self.entries.values(), key=lambda x: (x.layer, x.id))
        ]
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def summary(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entries.values():
            out[e.status] = out.get(e.status, 0) + 1
        return out
