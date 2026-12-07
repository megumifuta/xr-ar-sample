"""サンプル用の3Dモデル（model.glb）をつくるスクリプト。

「入力 → 処理 → 出力」の3段階を、箱の組み合わせで表した概念モデル。
単位はメートル。全体の幅は約40cmで、机の上に置く大きさにしている。
実行： python make_model.py
"""
import json
import struct
import numpy as np

# 色（スライドと同じ配色）
BLUE, NAVY, GRAY, LIGHT, _ = "005AFF", "003399", "4A5560", "E6E9EC", "F6AA00"

BASE_TOP = 0.008   # 台の上面の高さ
MID = BASE_TOP + 0.065  # 板の中心の高さ

boxes = []  # (中心xyz, 大きさxyz, 色)
boxes.append(((0, BASE_TOP / 2, 0), (0.40, BASE_TOP, 0.17), LIGHT))            # 台

for i in range(3):                                                             # 入力：3枚の板（画像）
    boxes.append(((-0.165 + i * 0.018, MID, 0), (0.008, 0.11, 0.11), NAVY))

stages = [(-0.085, 0.020, 0.090), (-0.035, 0.030, 0.070), (0.020, 0.040, 0.050), (0.075, 0.050, 0.032)]
for x, depth, side in stages:                                                  # 処理：だんだん小さく、厚くなる層
    boxes.append(((x, MID, 0), (depth, side, side), BLUE))

scores = [0.020, 0.085, 0.035, 0.015]                                          # 出力：4本の棒（1本だけ高い）
for k, h in enumerate(scores):
    z = (k - 1.5) * 0.030
    boxes.append(((0.155, BASE_TOP + h / 2, z), (0.022, h, 0.022), NAVY if h == max(scores) else GRAY))

# ---- ここから下は GLB ファイルへの書き出し ----
FACES = [  # 法線, 4頂点（単位立方体の符号）
    ((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
    ((-1, 0, 0), [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)]),
    ((0, 1, 0), [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)]),
    ((0, -1, 0), [(-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)]),
    ((0, 0, 1), [(1, -1, 1), (1, 1, 1), (-1, 1, 1), (-1, -1, 1)]),
    ((0, 0, -1), [(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)]),
]


def linear(hex_color):
    out = []
    for i in (0, 2, 4):
        c = int(hex_color[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out + [1.0]


groups = {}
for center, size, color in boxes:
    pos, nor, idx = groups.setdefault(color, ([], [], []))
    for normal, corners in FACES:
        base = len(pos)
        for c in corners:
            pos.append([center[a] + c[a] * size[a] / 2 for a in range(3)])
            nor.append(list(normal))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]

blob = b""
views, accessors, materials, prims = [], [], [], []


def add(data, target, comp, kind, minmax=False):
    global blob
    raw = data.tobytes()
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
    acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(data), "type": kind}
    if minmax:
        acc["min"], acc["max"] = data.min(axis=0).tolist(), data.max(axis=0).tolist()
    accessors.append(acc)
    blob += raw + b"\x00" * ((4 - len(raw) % 4) % 4)
    return len(accessors) - 1


for color, (pos, nor, idx) in groups.items():
    p = add(np.array(pos, dtype=np.float32), 34962, 5126, "VEC3", True)
    n = add(np.array(nor, dtype=np.float32), 34962, 5126, "VEC3")
    i = add(np.array(idx, dtype=np.uint16), 34963, 5123, "SCALAR")
    materials.append({"name": color, "pbrMetallicRoughness": {"baseColorFactor": linear(color), "metallicFactor": 0.0, "roughnessFactor": 0.6}})
    prims.append({"attributes": {"POSITION": p, "NORMAL": n}, "indices": i, "material": len(materials) - 1})

gltf = {
    "asset": {"version": "2.0", "generator": "make_model.py"},
    "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "sample"}],
    "meshes": [{"primitives": prims}], "materials": materials,
    "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accessors,
}
js = json.dumps(gltf, separators=(",", ":")).encode("utf8")
js += b" " * ((4 - len(js) % 4) % 4)
with open("model.glb", "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(blob)))
    f.write(struct.pack("<I4s", len(js), b"JSON") + js)
    f.write(struct.pack("<I4s", len(blob), b"BIN\x00") + blob)
print("model.glb を書き出しました：", 12 + 16 + len(js) + len(blob), "バイト、箱", len(boxes), "個")

# ---- iPhone用（model.usdz）の書き出し。iPhoneのARは USDZ 形式を使う ----
import zipfile

lines = ['#usda 1.0', '(', '    defaultPrim = "Root"', '    metersPerUnit = 1', '    upAxis = "Y"', ')', '',
         'def Xform "Root"', '{']
for k, (color, (pos, nor, idx)) in enumerate(groups.items()):
    fmt = lambda vs: ", ".join("(%.5f, %.5f, %.5f)" % tuple(v) for v in vs)
    lines += [
        '    def Mesh "mesh%d"' % k, '    {',
        '        int[] faceVertexCounts = [%s]' % ", ".join(["3"] * (len(idx) // 3)),
        '        int[] faceVertexIndices = [%s]' % ", ".join(map(str, idx)),
        '        normal3f[] normals = [%s] (' % fmt(nor), '            interpolation = "vertex"', '        )',
        '        point3f[] points = [%s]' % fmt(pos),
        '        rel material:binding = </Root/Materials/mat%d>' % k,
        '        uniform token subdivisionScheme = "none"', '    }', '']
lines += ['    def Scope "Materials"', '    {']
for k, color in enumerate(groups):
    r, g, b, _a = linear(color)
    lines += [
        '        def Material "mat%d"' % k, '        {',
        '            token outputs:surface.connect = </Root/Materials/mat%d/surface.outputs:surface>' % k,
        '            def Shader "surface"', '            {',
        '                uniform token info:id = "UsdPreviewSurface"',
        '                color3f inputs:diffuseColor = (%.5f, %.5f, %.5f)' % (r, g, b),
        '                float inputs:metallic = 0', '                float inputs:roughness = 0.6',
        '                token outputs:surface', '            }', '        }', '']
lines += ['    }', '}', '']
usda = "\n".join(lines).encode("utf8")

name = "model.usda"
info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
pad = (64 - (30 + len(name) + 4) % 64) % 64          # 中身の開始位置を64バイト境界にそろえる（USDZの決まり）
info.extra = struct.pack("<HH", 0x1986, pad) + b"\x00" * pad
with zipfile.ZipFile("model.usdz", "w", zipfile.ZIP_STORED) as z:
    z.writestr(info, usda)
print("model.usdz を書き出しました：", len(usda), "バイト")
