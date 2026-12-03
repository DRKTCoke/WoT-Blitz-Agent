"""Client Skyobject FlowMap preset and GLB texture contract."""

import io
import pathlib
import struct
import sys

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from export_map_glb import GlbBuilder, _build_material, material_flowmap, textured_flowmap  # noqa: E402


def _scalar(value):
    return {"$bytes": (b"\x00\x01\x00\x00\x00" + struct.pack("<f", value)).hex()}


def test_flowmap_requires_enabled_preset_and_reads_signed_parameters():
    material = {
        "textures": {"flowmap": "sky/flowmap.tex"},
        "properties": {"flowAnimSpeed": _scalar(-0.125), "flowAnimOffset": _scalar(0.5)},
    }
    assert material_flowmap(material) is None
    material["presets"] = {"FlowMap": True}
    assert material_flowmap(material) == ("sky/flowmap.tex", -0.125, 0.5)
    material["properties"] = {}
    assert material_flowmap(material) == ("sky/flowmap.tex", 0.0, 0.0)
    material["properties"] = {"flowAnimSpeed": _scalar(float("nan"))}
    assert material_flowmap(material) is None


def test_sky_flowmap_is_embedded_losslessly_with_albedo_row_order():
    image = Image.new("RGB", (1, 2))
    image.putdata([(170, 10, 0), (20, 130, 255)])
    pack = GlbBuilder()
    sky_flow = ("sky/flowmap.tex", -0.125, 0.5)
    sky = _build_material(pack, None, "sky.tex", {}, image, False,
                          sky=True, flow=sky_flow, flow_img=image)
    extra = pack.materials[sky]["extras"]
    assert extra["sky"] is True
    assert extra["skyFlow"] == {"texture": 0, "speed": -0.125, "offset": 0.5}
    assert pack.images[0]["mimeType"] == "image/png"
    view = pack.buffer_views[pack.images[0]["bufferView"]]
    start = view["byteOffset"]
    with Image.open(io.BytesIO(pack.buffer[start:start + view["byteLength"]])) as embedded:
        assert embedded.getpixel((0, 0)) == (20, 130, 255)
        assert embedded.getpixel((0, 1)) == (170, 10, 0)

    fallback = _build_material(pack, None, "sky.tex", {}, image, False, sky=True, flow=sky_flow)
    assert pack.materials[fallback]["extras"] == {"sky": True}


def test_textured_surfaces_follow_forward_presets():
    material = {
        "fxName": "~res:/Materials/Textured.material",
        "textures": {"flowmap": "river/flowmap.tex"},
        "presets": {"FlowMap": True},
    }
    flow = textured_flowmap(material)
    assert flow == ("river/flowmap.tex", 0.0, 0.0)
    for disabling_preset in ("Outland", "MeshPaint"):
        material["presets"][disabling_preset] = True
        assert textured_flowmap(material) is None
        material["presets"].pop(disabling_preset)
    material["fxName"] = "~res:/Materials/Skyobject.material"
    assert textured_flowmap(material) is None
    image = Image.new("RGBA", (1, 1), (150, 60, 40, 128))
    pack = GlbBuilder()
    layer = _build_material(pack, None, "river.tex", {}, image, False, animated_alpha_blend=True,
                            shift_anim=(0.2, -0.1), flow=flow, flow_img=image)
    assert pack.materials[layer]["alphaMode"] == "BLEND"
    assert pack.materials[layer]["extras"]["surfaceFlow"]["texture"] == 0
    assert pack.materials[layer]["extras"]["tex0ShiftPerSecond"] == [0.2, -0.1]


if __name__ == "__main__":
    test_flowmap_requires_enabled_preset_and_reads_signed_parameters()
    test_sky_flowmap_is_embedded_losslessly_with_albedo_row_order()
    test_textured_surfaces_follow_forward_presets()
    print("3 flowmap tests passed")
