"""Checkpoint file sebelum edit: /diff dan /undo."""

import difflib
import hashlib
import json
import shutil
import time
from pathlib import Path

from .config import data_dir


class Checkpoint:
    def __init__(self, project: Path):
        self.project = project.resolve()
        key = hashlib.sha1(str(self.project).encode()).hexdigest()[:12]
        self.dir = data_dir() / "checkpoints" / key
        self.meta_file = self.dir / "meta.json"
        self.files = {}          # rel -> ada sebelumnya?
        self.created = None
        self._load()

    def _load(self):
        if self.meta_file.exists():
            try:
                data = json.loads(self.meta_file.read_text())
                self.files = data.get("files", {})
                self.created = data.get("created")
            except (ValueError, OSError):
                pass

    def _save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.meta_file.write_text(json.dumps(
            {"files": self.files, "created": self.created}))

    def snapshot(self, path: Path):
        """Simpan keadaan file sebelum diubah (sekali per checkpoint)."""
        try:
            rel = str(path.resolve().relative_to(self.project))
        except ValueError:
            return
        if rel in self.files:
            return
        if not self.files:
            self.created = time.time()
        backup = self.dir / "files" / rel
        if path.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
            self.files[rel] = True
        else:
            self.files[rel] = False
        self._save()

    def diff(self) -> str:
        if not self.files:
            return "Belum ada perubahan sejak checkpoint."
        out = []
        for rel, existed in sorted(self.files.items()):
            current = self.project / rel
            old_text = ""
            if existed:
                backup = self.dir / "files" / rel
                if backup.exists():
                    old_text = backup.read_text(encoding="utf-8", errors="ignore")
            new_text = ""
            if current.exists():
                new_text = current.read_text(encoding="utf-8", errors="ignore")
            if old_text == new_text:
                continue
            out.extend(difflib.unified_diff(
                old_text.splitlines(), new_text.splitlines(),
                fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm=""))
        return "\n".join(out) or "Tidak ada perbedaan dari checkpoint."

    def undo(self) -> str:
        if not self.files:
            return "Tidak ada checkpoint untuk di-undo."
        restored = []
        for rel, existed in self.files.items():
            current = self.project / rel
            if existed:
                backup = self.dir / "files" / rel
                current.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup, current)
            elif current.exists():
                current.unlink()
            restored.append(rel)
        shutil.rmtree(self.dir, ignore_errors=True)
        self.files = {}
        self.created = None
        return "Dikembalikan ke checkpoint: " + ", ".join(sorted(restored))

    def clear(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        self.files = {}
        self.created = None
