"""Prepare an immutable Seafile upload tree and its private gateway index."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import asset_release
from asset_store import object_path
from common_io import sha256_file


def prepare(packs: list[Path], default: str, out: Path, *, content_addressed: bool = False) -> None:
    releases = {}
    for pack in packs:
        if out.is_relative_to(pack):
            raise ValueError("output must be outside every source release")
        version = asset_release.verify_dataset(pack, full=True)
        dataset = version["dataset_id"]
        if dataset in releases or version["status"] == "revoked":
            raise ValueError(f"duplicate or revoked dataset: {dataset}")
        releases[dataset] = (pack, asset_release.catalog_entry(version))
    if default not in releases:
        raise ValueError("default dataset is absent from the supplied releases")

    # Reserve the destination before constructing the snapshot. A failed build
    # never leaves a publishable index or collides with an existing snapshot.
    out.mkdir()
    with TemporaryDirectory(dir=out.parent, prefix=".cloud-snapshot-") as temp:
        stage = Path(temp)
        files = {}

        def stage_file(source: Path, key: str, digest: str) -> None:
            upload = stage / "upload"
            dest = object_path(upload / "objects", digest) if content_addressed else upload / key
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.link(source, dest)
            files[key] = {"bytes": source.stat().st_size, "sha256": digest}

        for dataset, (pack, _) in releases.items():
            entries = {}
            for entry in asset_release.load_manifest(pack)["files"]:
                rel = entry["path"]
                if asset_release.is_non_content(rel) or any(
                    part in {"", ".", ".."} or not part.isprintable() for part in rel.split("/")
                ):
                    raise ValueError(f"unsupported manifest path: {rel!r}")
                entries[rel] = entry["sha256"]
            if "index.json" not in entries:
                raise ValueError(f"dataset has no index.json: {dataset}")
            for meta in sorted(asset_release.NON_CONTENT_FILES):
                if (pack / meta).is_file():
                    entries[meta] = sha256_file(pack / meta)
            for rel, digest in entries.items():
                source = pack / rel
                if source.resolve() != source:
                    raise ValueError(f"release file must not traverse a symlink: {source}")
                stage_file(source, f"v/{dataset}/{rel}", digest)

        datasets = [entry for _, entry in releases.values()]
        datasets.sort(key=lambda item: item.get("variant") or "")
        datasets.sort(key=lambda item: asset_release.version_sort_key(item["game_version"]), reverse=True)
        catalog = stage / "versions.json"
        asset_release.write_json(catalog, {
            "schema": asset_release.CATALOG_SCHEMA, "updated": asset_release.now_utc(),
            "default": default, "datasets": datasets,
        })
        stage_file(catalog, "versions.json", sha256_file(catalog))
        index = {"schema": 2 if content_addressed else 1, "default": default, "files": files}
        asset_release.write_json(stage / "index.json", index)
        (stage / "upload").rename(out / "upload")
        (stage / "index.json").rename(out / "index.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", action="append", type=Path, required=True)
    parser.add_argument("--default", required=True)
    parser.add_argument("--out", type=Path, required=True, help="new directory on the source volume")
    parser.add_argument("--content-addressed", action="store_true", help="stage one object per SHA-256")
    args = parser.parse_args()
    try:
        prepare([pack.resolve() for pack in args.pack], args.default, args.out.resolve(),
                content_addressed=args.content_addressed)
    except (OSError, ValueError, asset_release.ReleaseError) as exc:
        print(f"cloud snapshot: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
