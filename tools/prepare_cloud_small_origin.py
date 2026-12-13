"""Stage the JSON/Protobuf objects for the same public snapshot on the asset server."""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import tempfile


SMALL_SUFFIXES = {".json", ".pb"}
DIGEST = re.compile(r"[0-9a-f]{64}")


def inventory(snapshot):
    objects = {}
    for path, entry in json.loads(snapshot.read_bytes())["files"].items():
        if PurePosixPath(path).suffix not in SMALL_SUFFIXES:
            continue
        digest = entry["sha256"]
        item = objects.setdefault(digest, {"bytes": entry["bytes"], "paths": []})
        if item["bytes"] != entry["bytes"]:
            raise ValueError(f"Inconsistent length for {digest}")
        item["paths"].append(path)
    return objects


def same(data, digest, item):
    return len(data) == item["bytes"] and sha256(data).hexdigest() == digest


def from_files(paths, digest, item):
    for path in paths:
        try:
            if path.stat().st_size == item["bytes"]:
                data = path.read_bytes()
                if same(data, digest, item):
                    return data
        except FileNotFoundError:
            continue
    return None


def checked_paths(item):
    for logical in item["paths"]:
        if (not logical or "\\" in logical or any(part in ("", ".", "..") for part in logical.split("/"))
                or PurePosixPath(logical).suffix not in SMALL_SUFFIXES):
            raise ValueError(f"Unexpected small asset path: {logical!r}")
        yield logical


def write_object(dest, data):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".small-", delete=False) as temp:
        staging = Path(temp.name)
        try:
            temp.write(gzip.compress(data, compresslevel=6, mtime=0))
            temp.close()
            staging.chmod(0o644)
            staging.replace(dest)
        finally:
            staging.unlink(missing_ok=True)


def install(args, objects):
    missing = {}
    target = args.root / "diffs/input-objects/v1"
    for digest, item in objects.items():
        dest = target / digest[:2] / f"{digest}.gz"
        if dest.is_file():
            with gzip.open(dest, "rb") as source:
                if not same(source.read(item["bytes"] + 1), digest, item):
                    raise ValueError(f"Existing asset server object differs from manifest: {digest}")
            continue
        candidates = [args.root / "objects" / digest[:2] / digest]
        if args.provided:
            supplied = args.provided / digest[:2] / f"{digest}.gz"
            if supplied.is_file():
                with gzip.open(supplied, "rb") as source:
                    supplied_data = source.read(item["bytes"] + 1)
                if not same(supplied_data, digest, item):
                    raise ValueError(f"Supplied small asset differs from manifest: {digest}")
            else:
                supplied_data = None
        else:
            supplied_data = None
        for path in checked_paths(item):
            candidates.append(args.root / ("datasets/" + path[2:] if path.startswith("v/") else path))
        data = supplied_data if supplied_data is not None else from_files(candidates, digest, item)
        if data is None:
            missing[digest] = item
            continue
        write_object(dest, data)
    args.missing.write_text(json.dumps(missing, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Asset server verified {len(objects) - len(missing)}/{len(objects)} small objects; "
          f"{sum(item['bytes'] for item in missing.values())} uncompressed bytes to seed", flush=True)


def seed(args, objects):
    for digest, item in objects.items():
        dest = args.out / digest[:2] / f"{digest}.gz"
        if dest.exists():
            with gzip.open(dest, "rb") as source:
                if same(source.read(item["bytes"] + 1), digest, item):
                    continue
            raise ValueError(f"Existing seed is invalid: {digest}")
        data = from_files([args.objects / digest[:2] / digest], digest, item)
        if data is None:
            raise ValueError(f"Missing or invalid snapshot object: {digest}")
        write_object(dest, data)
    print(f"Prepared {len(objects)} small objects", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="action", required=True)
    plan = cmds.add_parser("plan")
    plan.add_argument("--snapshot", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    remote = cmds.add_parser("install")
    remote.add_argument("--inventory", type=Path, required=True)
    remote.add_argument("--root", type=Path, required=True)
    remote.add_argument("--missing", type=Path, required=True)
    remote.add_argument("--provided", type=Path)
    local = cmds.add_parser("seed")
    local.add_argument("--inventory", type=Path, required=True)
    local.add_argument("--objects", type=Path, required=True)
    local.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "plan":
        result = inventory(args.snapshot)
        args.out.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{len(result)} small objects; {sum(item['bytes'] for item in result.values())} uncompressed bytes", flush=True)
    else:
        objects = json.loads(args.inventory.read_bytes())
        if any(not DIGEST.fullmatch(digest) or type(item["bytes"]) is not int or item["bytes"] < 0
               for digest, item in objects.items()):
            raise ValueError("Invalid small-asset inventory")
        (install if args.action == "install" else seed)(args, objects)


if __name__ == "__main__":
    main()
