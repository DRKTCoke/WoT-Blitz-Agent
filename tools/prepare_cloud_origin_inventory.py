"""Freeze a content-addressed cloud migration plan from the asset origin metadata tar."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile

import asset_release
from asset_store import object_path


def valid_path(path: str) -> bool:
    return "\\" not in path and all(
        part not in {"", ".", ".."} and part.isprintable() for part in path.split("/")
    )


def prepare(archive: tarfile.TarFile, output: Path) -> dict:
    members = {}
    for member in archive:
        if member.name in members or not valid_path(member.name):
            raise ValueError(f"duplicate or invalid origin archive path: {member.name!r}")
        members[member.name] = member

    def read(path: str) -> bytes:
        member = members[path]
        if member.islnk():
            member = members[member.linkname]
        if not member.isfile():
            raise ValueError(f"origin metadata must be a regular file: {path}")
        with archive.extractfile(member) as handle:
            return handle.read()

    files = {}
    remote_sources = {}
    archive_sources = {}
    stored = {}

    def add(path: str, identity: dict, *, public: bool) -> None:
        digest, size = identity["sha256"], identity["bytes"]
        if type(size) is not int or size < 0 or not valid_path(path):
            raise ValueError(f"invalid object entry: {path}")
        object_path(output, digest)  # Validate the digest with the asset-store contract.
        if stored.setdefault(digest, size) != size:
            raise ValueError(f"conflicting object sizes: {digest}")
        if public:
            if path in files:
                raise ValueError(f"duplicate route: {path}")
            files[path] = identity
            remote_sources.setdefault(digest, path)

    def add_metadata(path: str, payload: bytes, *, public: bool) -> None:
        digest = sha256(payload).hexdigest()
        add(path, {"sha256": digest, "bytes": len(payload)}, public=public)
        destination = object_path(output / "upload" / "objects", digest)
        if not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)

    catalog_raw = read("versions.json")
    catalog = json.loads(catalog_raw)
    live = {row["id"]: row for row in catalog["datasets"]}
    default = catalog["default"]
    if catalog["schema"] != 1 or len(live) != len(catalog["datasets"]) or default not in live:
        raise ValueError("invalid origin catalog")
    if not members["current"].issym() or members["current"].linkname != f"datasets/{default}":
        raise ValueError("origin current link disagrees with default")

    aliases = {}
    for path, member in members.items():
        if not path.startswith("datasets/") or not member.issym():
            continue
        dataset = path.removeprefix("datasets/")
        asset_release.validate_dataset_id(dataset)
        if dataset in live:
            if member.linkname != f"../releases/{live[dataset]['release']}":
                raise ValueError(f"origin dataset link disagrees with catalog: {dataset}")
        elif member.linkname in live:
            aliases[dataset] = member.linkname
        else:
            raise ValueError(f"unresolved origin dataset link: {dataset}")

    releases = {}
    seen_live = set()
    for path in sorted(members):
        if not path.startswith("releases/") or not path.endswith("/manifest.json"):
            continue
        directory = path.removesuffix("/manifest.json")
        release = directory.removeprefix("releases/")
        manifest_raw, version_raw = read(path), read(directory + "/version.json")
        manifest, version = json.loads(manifest_raw), json.loads(version_raw)
        digest = sha256(manifest_raw).hexdigest()
        if manifest["version"] != 1 or version["schema"] != 1 or version["manifest_sha256"] != digest:
            raise ValueError(f"manifest identity mismatch: {release}")
        dataset = version["dataset_id"]
        asset_release.validate_dataset_id(dataset)
        row = live.get(dataset)
        public = bool(row and row["release"] == release)
        if public:
            if row["manifest_sha256"] != digest or version["release"] != release:
                raise ValueError(f"published release identity mismatch: {release}")
            if not members[f"datasets/{dataset}"].issym():
                raise ValueError(f"published dataset link is missing: {dataset}")
            seen_live.add(dataset)
        prefix = f"v/{dataset}" if public else f"archive/{release}"
        paths = set()
        for entry in manifest["files"]:
            rel = entry["path"]
            if rel in paths or asset_release.is_non_content(rel):
                raise ValueError(f"duplicate or reserved manifest path: {release}/{rel}")
            paths.add(rel)
            add(f"{prefix}/{rel}", {"sha256": entry["sha256"], "bytes": entry["bytes"]}, public=public)
            archive_sources.setdefault(entry["sha256"], f"{directory}/{rel}")
        metadata = {"manifest.json": manifest_raw, "version.json": version_raw}
        if directory + "/delta.json" in members:
            metadata["delta.json"] = read(directory + "/delta.json")
        for name, payload in metadata.items():
            add_metadata(f"{prefix}/{name}", payload, public=public)
        releases[release] = {name: sha256(raw).hexdigest() for name, raw in metadata.items()}
    if seen_live != set(live):
        raise ValueError(f"missing active release manifests: {sorted(set(live) - seen_live)}")

    add_metadata("versions.json", catalog_raw, public=True)
    for path, member in members.items():
        if path.startswith("diffs/") and not member.isdir():
            add_metadata(path, read(path), public=True)
    if "diffs/index.json" not in files:
        raise ValueError("missing compatibility diff index")

    index = {"schema": 2, "default": default, "aliases": aliases, "files": files}
    asset_release.write_json(output / "history.json", {
        "releases": releases, "objects": stored, "origin_paths": archive_sources,
    })
    asset_release.write_json(output / "sources.json", remote_sources)
    asset_release.write_json(output / "index.json", index)
    return {"releases": len(releases), "routes": len(files), "objects": len(stored), "bytes": sum(stored.values())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    with tarfile.open(args.archive, "r:gz") as archive:
        print(json.dumps(prepare(archive, args.out)))


if __name__ == "__main__":
    main()
