"""Run same-client export jobs for an unstamped asset pack before finalization."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread

from common_io import sha256_file

TOOLS = Path(__file__).resolve().parent


def verify_snapshot(data: Path, snapshot: Path) -> str:
    data = data.resolve(strict=True)
    raw = snapshot.read_bytes()
    manifest = json.loads(raw)
    expected = manifest["files"]
    if manifest.get("schema") != 1 or not isinstance(expected, dict) or not expected:
        raise ValueError("Invalid client snapshot inventory")
    actual = {file.relative_to(data).as_posix() for file in data.rglob("*") if file.is_file()}
    if actual != set(expected):
        raise ValueError(f"Client snapshot file set differs: {sorted(actual ^ set(expected))[:10]}")
    for rel in sorted(actual):
        file = data / rel
        if not file.resolve().is_relative_to(data) or sha256_file(file) != expected[rel]:
            raise ValueError(f"Client snapshot mismatch: {rel}")
    return hashlib.sha256(raw).hexdigest()


class GarageHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_HEAD(self):
        self.send_error(405)

    def do_GET(self):
        if not Path(self.translate_path(self.path)).resolve().is_relative_to((Path(self.directory) / "garage").resolve()):
            self.send_error(404)
            return
        super().do_GET()


def render_garages(frontend: Path, staging: Path, out: Path, log) -> None:
    handler = partial(GarageHandler, directory=str(staging))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(["node", TOOLS / "render_garage_previews.mjs", frontend,
                            f"http://127.0.0.1:{server.server_port}", out],
                           check=True, stdout=log, stderr=subprocess.STDOUT)
        finally:
            server.shutdown()
            thread.join()


def export_assets(pack: Path, data: Path, work: Path, frontend: Path,
                  locales: list[Path], jobs: int) -> None:
    from export_tank_glb import read_tank_table

    if work.is_relative_to(pack) or work.is_relative_to(data):
        raise ValueError("Export workspace must be outside the pack and client")
    work.mkdir(parents=True, exist_ok=False)
    pb = pack / "data/tanks.pb"
    roster = read_tank_table(pb)
    if not roster or {str(key) for key in roster} != {p.parent.name for p in (pack / "glb").glob("*/model.glb")}:
        raise ValueError("Candidate model roster differs from tanks.pb")
    bridge = work / "bridge.json"
    bridge.write_text(json.dumps(roster, sort_keys=True), encoding="utf-8")
    localizations = [arg for path in locales for arg in ("--localizations", path)]
    common = ["--game-data", data]
    picker = [*common, "--bridge", bridge, *localizations]

    def export(name: str) -> None:
        log_path = work / f"{name}.log"
        with log_path.open("w", encoding="utf-8") as log:
            def run(script, dest, *args):
                subprocess.run([sys.executable, "-X", "utf8", TOOLS / script, *args, "--out", dest],
                               check=True, stdout=log, stderr=subprocess.STDOUT,
                               env={**os.environ, "WOTB_CLIENT_SNAPSHOT": "1"})

            out = work / name
            if name == "camouflage":
                full = work / "full"
                run("export_tank_camouflage.py", full, *picker, "--all", "--jobs", str(jobs))
                run("export_tank_camouflage.py", out, *common, "--runtime-from", full)
            elif name == "attachments":
                run("export_tank_attachments.py", out, *picker)
            elif name == "garage":
                stage = work / "render"
                run("export_tank_garage.py", stage / "garage", *common)
                render_garages(frontend, stage, work / "previews", log)
                run("export_tank_garage.py", out, *common, "--preview-dir", work / "previews")
            elif name == "gun-effects":
                run("export_replay_gun_effects.py", out, *common, "--tanks-pb", pb)
            elif name == "models":
                run("export_tank_glb.py", out, *common, "--all", "--pb", pb,
                    "--texture-mode", "semantic", "--jobs", str(jobs))
            else:
                raise ValueError(name)
        print(f"{name} exported: {log_path}", flush=True)

    failures = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {name: pool.submit(export, name)
                 for name in ("models", "camouflage", "attachments", "garage", "gun-effects")}
        for name, task in tasks.items():
            try:
                task.result()
            except subprocess.CalledProcessError:
                failures.append(str(work / f"{name}.log"))
    if failures:
        raise ValueError(f"Failed client exports: {', '.join(failures)}")
