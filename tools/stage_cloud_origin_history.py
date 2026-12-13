"""Stream historic-only asset objects from the Ali host into a local verified CAS."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import NamedTemporaryFile
from threading import Thread
import time

from asset_store import object_path
from common_io import sha256_file
from prepare_cloud_origin_inventory import valid_path


def stage(snapshot: Path, host: str, key: Path, rate: int) -> None:
    history = json.loads((snapshot / "history.json").read_bytes())
    active = json.loads((snapshot / "index.json").read_bytes())
    active_digests = {entry["sha256"] for entry in active["files"].values()}
    objects = snapshot / "upload" / "objects"
    wanted = {}
    for digest, size in history["objects"].items():
        if digest in active_digests:
            continue
        target = object_path(objects, digest)
        if target.exists():
            if target.stat().st_size != size or sha256_file(target) != digest:
                raise ValueError(f"corrupt local object: {digest}")
            continue
        source = history["origin_paths"][digest]
        if not source.startswith("releases/") or not valid_path(source) or source in wanted:
            raise ValueError(f"invalid historic source: {source}")
        wanted[source] = (digest, size, target)
    total = len(wanted)
    if not total:
        print("Historic-only objects already verified locally", flush=True)
        return
    print(f"Staging {total} historic-only objects, {sum(size for _, size, _ in wanted.values())} bytes", flush=True)
    file_list = b"".join(path.encode("utf-8") + b"\0" for path in wanted)
    command = [
        "ssh", "-i", str(key), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ConnectTimeout=10", host,
        "cd /srv/wotb-assets && tar --hard-dereference --null -T - -cf -",
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as source:
        def send_paths() -> None:
            with source.stdin:
                try:
                    source.stdin.write(file_list)
                except BrokenPipeError:
                    pass  # The main thread checks tar and the SSH process status.

        sender = Thread(target=send_paths, daemon=True)
        sender.start()
        start = time.monotonic()
        received = 0
        try:
            with tarfile.open(fileobj=source.stdout, mode="r|") as archive:
                for count, member in enumerate(archive, 1):
                    digest, size, target = wanted.pop(member.name)
                    if not member.isfile() or member.size != size:
                        raise ValueError(f"historic source size or type changed: {member.name}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with NamedTemporaryFile(dir=target.parent, delete=False) as work:
                        temporary = Path(work.name)
                        try:
                            verify = sha256()
                            with archive.extractfile(member) as body:
                                while chunk := body.read(256 * 1024):
                                    verify.update(chunk)
                                    work.write(chunk)
                                    received += len(chunk)
                                    delay = received / rate - (time.monotonic() - start)
                                    if delay > 0:
                                        time.sleep(delay)
                            work.close()
                            if verify.hexdigest() != digest:
                                raise ValueError(f"historic source SHA-256 changed: {member.name}")
                            try:
                                os.link(temporary, target)
                            except FileExistsError:
                                if sha256_file(target) != digest:
                                    raise
                        finally:
                            temporary.unlink(missing_ok=True)
                    if count % 100 == 0 or count == total:
                        print(f"Verified historic objects staged: {count}/{total}", flush=True)
            if source.wait() or wanted:
                raise ValueError(f"incomplete historic transfer: {len(wanted)} missing objects")
        finally:
            if source.poll() is None:
                source.terminate()
            sender.join()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--host", required=True)
    parser.add_argument("--identity", required=True, type=Path)
    parser.add_argument("--mib-per-second", type=int, choices=range(1, 17), default=2)
    args = parser.parse_args()
    stage(args.snapshot, args.host, args.identity, args.mib_per_second * 1024 * 1024)


if __name__ == "__main__":
    main()
