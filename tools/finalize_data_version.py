#!/usr/bin/env python3
"""Complete an unstamped dataset with same-client UI, track damage and viewer assets."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from glb_buffer_views import track_scene  # noqa: E402
from asset_completeness import VIEWER, check_modules, content_id, require_finalized  # noqa: E402
from export_client_assets import export_assets, verify_snapshot  # noqa: E402
from camouflage_pack import export_files, inventory_files, read_json, validate_version  # noqa: E402
from check_asset_coverage import authored_track_absences, require_coverage  # noqa: E402
from export_ui_elements import client_version  # noqa: E402
from pack_incremental import overlay_bytes, overlay_file, sha256_file, sync_tree  # noqa: E402

def run(*arguments: str | Path) -> None:
    subprocess.run([sys.executable, "-X", "utf8", *map(str, arguments)], check=True)


def export_bases(pack: Path, data: Path) -> None:
    from export_map_bases import extract_map

    maps = {row["key"] for row in read_json(pack / "index.json")["maps"].values()}
    root = (data / "3d/Maps").resolve()
    parsed = {}
    for key in sorted(maps):
        if not key or Path(key).name != key or key in {".", ".."}:
            raise ValueError(f"Invalid map key: {key}")
        terrain = read_json(pack / "map" / key / "terrain.json")
        scene = (root / (terrain["sc2"] + ".dvpl")).resolve()
        if not scene.is_relative_to(root) or terrain["key"] not in maps:
            raise ValueError(f"Invalid map scene for {key}")
        if terrain["key"] != key:
            canonical = read_json(pack / "map" / terrain["key"] / "terrain.json")
            if any(terrain[field] != canonical[field] for field in ("space", "sc2")):
                raise ValueError(f"Map variant {key} references a different scene")
        if scene not in parsed:
            parsed[scene] = extract_map(scene.read_bytes(), terrain["space"])
        bases = parsed[scene]
        overlay_bytes(pack, f"map/{key}/bases.json",
                      (json.dumps(bases, ensure_ascii=False, indent=1) + "\n").encode())


def seal(pack: Path, version: dict) -> None:
    version.pop("finalized", None)

    def refresh():
        overlay_bytes(pack, "data/data_version.json", (json.dumps(version, ensure_ascii=False, indent=1) + "\n").encode())
        run(TOOLS.parent / "scripts/export_asset_pack.py", "--out", pack, "--data", pack / "data", "--refresh-manifest")
        return read_json(pack / "manifest.json")

    manifest = refresh()
    check_modules(pack, manifest)
    version["finalized"] = {"schema": 1, "files_sha256": content_id(manifest)}
    require_finalized(pack, refresh())


def required_viewer_exports(plan: dict) -> set[str]:
    changed = {path.casefold() for row in plan["planes"].values() for kind in ("added", "changed", "removed")
               for path in row.get("files", {}).get(kind, [])}
    required = set()
    if any(path.startswith(("materials/", "materials.custom/")) for path in changed):
        return set(VIEWER)
    if any(path.startswith(("3d/maps/hangar", "3d/maps/00_shared_content/hangar_customization/",
                            "3d/configs/presets/hangars/")) for path in changed):
        required.add("garage")
    if any("camouflage" in path.casefold() for path in changed):
        required.add("camouflage")
    if any(path.startswith(("3d/tanks/customization/", "3d/tanks/animations/", "3d/customization.yaml",
                            "3d/fx/", "gfx/particles/", "strings/", "xml/item_defs/vehicles/"))
           for path in changed):
        required.update(("camouflage", "attachments"))
    if any({"vehicle-model", "vehicle-textures", "vehicle-xml"} & set(row["kinds"])
           for row in plan.get("tanks", {}).values()):
        required.update(("camouflage", "attachments"))
    return required


def finalize(args: argparse.Namespace) -> None:
    pack = args.pack.resolve()
    data = args.game_data.resolve()
    if (pack / "version.json").exists() or not (pack / "data/tanks.pb").is_file():
        raise ValueError("Expected an unstamped candidate with data/tanks.pb")
    os.environ["WOTB_CLIENT_SNAPSHOT"] = "1"
    version = read_json(pack / "data/data_version.json")
    actual_build = client_version(data)
    if not actual_build or version.get("game_version") not in (actual_build, *actual_build.split()):
        raise ValueError(f"Client snapshot {actual_build!r} differs from the candidate's game version")
    pinned = version.get("client_build")
    if pinned and pinned != actual_build:
        raise ValueError(f"Client snapshot {actual_build!r} differs from pin {pinned!r}")
    version["client_build"] = actual_build
    version.pop("client_snapshot_sha256", None)
    viewer_dirs = {name: getattr(args, f"{name}_dir") for name in VIEWER}
    work = args.export_all
    if work:
        if not args.frontend or not args.snapshot:
            raise ValueError("--export-all requires --frontend and --snapshot")
        if any(viewer_dirs.values()):
            raise ValueError("Cannot mix automatic exports with manual viewer inputs")
        version["client_snapshot_sha256"] = verify_snapshot(data, args.snapshot)
        work = work.resolve()
        viewer_dirs = {name: work / name for name in VIEWER}
    if plan_sha := version.get("source_plan_sha256"):
        if not args.plan or sha256_file(args.plan) != plan_sha:
            raise ValueError("Provide the exact strict plan used by apply_data_version.py")
        plan = read_json(args.plan)
        planned_source = Path(plan["new"])
        if planned_source.is_dir() and planned_source.resolve() != data:
            raise ValueError(f"Client snapshot differs from the planned Data root: {planned_source}")
        from plan_data_version import digest_dir, source_digest

        if not plan.get("strict_source_sha256") or source_digest(digest_dir(data)) != plan["strict_source_sha256"]:
            raise ValueError("Rebuild the strict plan with the exact materialized --new Data directory")
        if plan["planes"].get("maps-deferred"):
            raise ValueError("Cannot publish a candidate with deferred map changes")
        required = required_viewer_exports(plan)
        missing = [f"--{name}-dir" for name in sorted(required) if not viewer_dirs[name]]
        if missing:
            raise ValueError(f"Source assets changed and require new exports: {', '.join(missing)}")
    if work:
        export_assets(pack, data, work, args.frontend, args.localizations, args.jobs)
    elif not version.get("source_plan_sha256"):
        raise ValueError("Use --export-all for a full candidate, or supply a strict incremental plan")
    install_assets(pack, data, version, work, args.jobs, viewer_dirs)


def install_assets(pack: Path, data: Path, version: dict, work: Path | None, jobs: int, viewer_dirs: dict) -> None:
    if (pack / "version.json").exists():
        raise ValueError("Cannot finalize a stamped release")
    sources = {}
    for name in VIEWER:
        source = viewer_dirs.get(name) or pack / name
        source = source.resolve()
        validate_version(read_json(source / "index.json"), version, name)
        if name == "camouflage":
            export_files(source)
            if read_json(source / "index.json").get("profile") != "runtime":
                raise ValueError("Expected --runtime-from output for camouflage")
        else:
            inventory_files(source, name)
        if source != pack / name:
            if source.is_relative_to(pack) or pack.is_relative_to(source):
                raise ValueError(f"Overlapping viewer source and pack directories: {name}")
            sources[name] = source

    with tempfile.TemporaryDirectory(prefix=".finalize-", dir=pack.parent) as temp:
        stage = Path(temp)
        ui = stage / "ui"
        models = (work or stage) / "models"
        run(TOOLS / "export_ui_elements.py", "--all", "--data-root", data, "--out", ui)
        if not work:
            run(TOOLS / "export_tank_glb.py", "--track-damage-only", "--all", "--game-data", data,
                "--pb", pack / "data/tanks.pb", "--out", models, "--jobs", str(jobs))
            run(TOOLS / "export_replay_gun_effects.py", "--game-data", data, "--tanks-pb", pack / "data/tanks.pb",
                "--out", stage / "gun-effects")
        sync_tree(pack, "gun-effects", (work or stage) / "gun-effects")
        export_bases(pack, data)
        status = models / "_export_status.json"
        rows = read_json(status)["results"]
        absent = authored_track_absences(status)
        roster = {path.parent.name for path in (pack / "glb").glob("*/model.glb")}
        if {str(row["tank_id"]) for row in rows} != roster:
            raise ValueError("Tank roster differs between the GLBs and the same-client track export")
        if work:
            for tank in sorted(roster):
                for file in ("model.glb", "collision.glb", "phase.json"):
                    overlay_file(pack, f"glb/{tank}/{file}", models / tank / file)
        missing_phases = sorted(tank for tank in roster if not (pack / "glb" / tank / "phase.json").is_file())
        if missing_phases:
            raise ValueError(f"Missing same-model camo phases: {missing_phases}")
        for tank in sorted(roster):
            relative = f"glb/{tank}/track_damage.glb"
            embedded, scene = track_scene(pack / "glb" / tank / "model.glb")
            if embedded and (scene is None) != (tank in absent):
                raise ValueError(f"Embedded track damage differs from client coverage: {tank}")
            if embedded or tank in absent:
                (pack / relative).unlink(missing_ok=True)
            else:
                overlay_file(pack, relative, models / tank / "track_damage.glb")
        for group, result in read_json(ui / "_export_status.json")["groups"].items():
            sync_tree(pack, f"ui/{group}", ui / group)
            expected = {row["out"]: row["sha256"] for row in result["entries"]}
            actual = {file.relative_to(pack / "ui").as_posix(): sha256_file(file)
                      for file in (pack / "ui" / group).rglob("*") if file.is_file()}
            if not expected or expected != actual:
                raise ValueError(f"Installed UI group differs from client export: {group}")
        require_coverage(pack / "glb", pack / "ui", absent)
        for name, source in sources.items():
            sync_tree(pack, name, source)
        if absent:
            version["no_authored_track_damage"] = sorted(absent)
        else:
            version.pop("no_authored_track_damage", None)
        seal(pack, version)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--game-data", type=Path, required=True)
    parser.add_argument("--plan", type=Path, help="Strict source plan used by the incremental apply")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--export-all", type=Path, metavar="NEW_WORK_DIR", help="Rebuild client assets from the full snapshot")
    parser.add_argument("--snapshot", type=Path, help="Full Data SHA-256 inventory from extract_client_snapshot.py")
    parser.add_argument("--frontend", type=Path, help="WotbTools frontend directory for garage previews")
    parser.add_argument("--localizations", type=Path, action="append", default=[])
    for namespace in VIEWER:
        parser.add_argument(f"--{namespace}-dir", type=Path, help="New same-client namespace export")
    args = parser.parse_args()
    try:
        finalize(args)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
