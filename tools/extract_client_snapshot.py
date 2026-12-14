"""Materialize every file under the single versioned Data/ root of a client ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from common_io import atomic_output_dir, sha256_file


def relative_member(rel: str) -> str:
    path = PurePosixPath(rel)
    if (not path.parts or path.is_absolute() or path.as_posix() != rel
            or any(part in ("", "..") or part.endswith((" ", ".")) or "\\" in part or ":" in part
                   or (hasattr(os.path, "isreserved") and os.path.isreserved(part)) for part in path.parts)):
        raise ValueError(f"Unsafe client archive member: {rel!r}")
    return rel


def extract(archive: Path, out: Path) -> None:
    if out.exists():
        raise ValueError(f"Snapshot destination exists: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as client, atomic_output_dir(out) as stage:
        anchors = [m.filename for m in client.infolist()
                   if m.filename.casefold().endswith("data/version.txt.dvpl")
                   and PurePosixPath(m.filename).parent.name.casefold() == "data"]
        if len(anchors) != 1:
            raise ValueError(f"Expected a single client Data root: {anchors}")
        root = anchors[0].rsplit("/", 1)[0] + "/"
        files = {}
        keys = set()
        for entry in client.infolist():
            if entry.is_dir() or not entry.filename.casefold().startswith(root.casefold()):
                continue
            rel = relative_member(entry.filename[len(root):])
            if rel.casefold() in keys:
                raise ValueError(f"Duplicate client member: {rel}")
            keys.add(rel.casefold())
            target = stage / "Data" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with client.open(entry) as source, target.open("xb") as dest:
                while block := source.read(1024 * 1024):
                    digest.update(block)
                    dest.write(block)
            if target.stat().st_size != entry.file_size:
                raise ValueError(f"Truncated file: {rel}")
            files[rel] = digest.hexdigest()
        meta = {"schema": 1, "archive_sha256": sha256_file(archive), "root": root, "files": files}
        (stage / "snapshot.json").write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
    print(f"Extracted {len(files)} Data files, archive SHA-256 {meta['archive_sha256']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    extract(args.zip, args.out)
