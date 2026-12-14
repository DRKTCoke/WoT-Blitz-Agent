"""Resolve the client's forward shader and effective defines for the highest quality."""

from functools import cache
from pathlib import Path, PurePosixPath

from dlc_packs import client_path
from wotb_sc2 import decode_dvpl


@cache
def ultra_material(game: Path, reference: str) -> dict:
    import yaml

    seen = set()
    while reference not in seen:
        seen.add(reference)
        rel = PurePosixPath(reference.removeprefix("~res:/"))
        if rel.is_absolute() or ".." in rel.parts or not rel.parts or ":" in rel.parts[0]:
            raise ValueError(f"Invalid client material reference: {reference!r}")
        path = client_path(game, rel)
        if path.is_file():
            payload = path.read_bytes()
        else:
            path = client_path(game, rel.with_suffix(rel.suffix + ".dvpl"))
            payload = decode_dvpl(path.read_bytes())
        definition = yaml.safe_load(payload)
        if "MaterialTemplate" not in definition:
            return definition["Material"]
        variants = definition["MaterialTemplate"]
        selected = variants.get("ULTRA") or variants.get("ULTRA_HIGH")
        if not selected:
            raise ValueError(f"Client material has no highest-quality variant: {reference!r}")
        reference = selected
    raise ValueError(f"Circular client material template: {reference!r}")


def forward_material(game: Path, desc: dict) -> tuple[str, set[str]]:
    reference = desc.get("fxName")
    if not reference:
        raise ValueError(f"Client material {desc.get('materialName')!r} has no shader reference")
    material = ultra_material(game, reference)
    forward = (material.get("Passes") or {}).get("Forward") or {}
    shader = (forward.get("Shader") or material["Shader"]).rsplit("/", 1)[-1]
    defines = {name for name, value in (desc.get("flags") or {}).items() if value}
    presets = material.get("Presets") or {}
    enabled = [presets[name] for name, value in (desc.get("presets") or {}).items()
               if value and name in presets]
    preset_forward = [(layer.get("Passes") or {}).get("Forward") or {} for layer in enabled]
    for layer in (material, *enabled, forward, *preset_forward):
        defines.update(name for name in layer.get("UniqueDefines", ()) if isinstance(name, str))
    for layer in (material, *enabled, forward, *preset_forward):
        defines.difference_update(name for name in layer.get("IgnoreDefines", ()) if isinstance(name, str))
    return shader, defines
