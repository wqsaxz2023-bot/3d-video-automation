"""读取卡丁车STEP，逐实体统计几何特征、颜色，并导出STL网格。
用法: python -I 01_extract_parts.py <step> <out_dir>
"""
import sys, os, json, math
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.Quantity import Quantity_Color
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE
from OCP.TopoDS import TopoDS
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_BSplineSurface, GeomAbs_Torus, GeomAbs_Cone

step, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(out, "stl"), exist_ok=True)

doc = TDocStd_Document(TCollection_ExtendedString("doc"))
r = STEPCAFControl_Reader()
r.SetColorMode(True); r.SetNameMode(True); r.SetLayerMode(True)
st = r.ReadFile(step)
assert int(st) == 1, f"read failed {st}"
r.Transfer(doc)
shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
color_tool = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

labels = TDF_LabelSequence()
shape_tool.GetFreeShapes(labels)
root = shape_tool.GetShape_s(labels.Value(1))


def color_of(shape):
    c = Quantity_Color()
    for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
        if color_tool.GetColor(shape, t, c):
            return [round(c.Red(), 3), round(c.Green(), 3), round(c.Blue(), 3)]
    # 退而求其次: 取第一个面颜色
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
            if color_tool.GetColor(ex.Current(), t, c):
                return [round(c.Red(), 3), round(c.Green(), 3), round(c.Blue(), 3)]
        ex.Next()
    return None


parts = []
ex = TopExp_Explorer(root, TopAbs_SOLID)
i = 0
while ex.More():
    s = TopoDS.Solid(ex.Current())
    i += 1
    gp = GProp_GProps(); BRepGProp.VolumeProperties_s(s, gp)
    vol = gp.Mass(); com = gp.CentreOfMass()
    ga = GProp_GProps(); BRepGProp.SurfaceProperties_s(s, ga)
    area = ga.Mass()
    bb = Bnd_Box(); BRepBndLib.Add_s(s, bb)
    _a, _b = bb.CornerMin(), bb.CornerMax(); x0, y0, z0, x1, y1, z1 = _a.X(), _a.Y(), _a.Z(), _b.X(), _b.Y(), _b.Z()
    # 面类型统计
    ftype = {"plane": 0.0, "cyl": 0.0, "bspline": 0.0, "other": 0.0}
    nf = 0
    fe = TopExp_Explorer(s, TopAbs_FACE)
    while fe.More():
        f = TopoDS.Face(fe.Current()); nf += 1
        fa = GProp_GProps(); BRepGProp.SurfaceProperties_s(f, fa)
        t = BRepAdaptor_Surface(f).GetType()
        k = {GeomAbs_Plane: "plane", GeomAbs_Cylinder: "cyl", GeomAbs_BSplineSurface: "bspline"}.get(t, "other")
        ftype[k] += fa.Mass()
        fe.Next()
    thick = 2 * vol / area if area > 0 else 0  # 薄壁件近似壁厚
    # 网格
    BRepMesh_IncrementalMesh(s, 0.5, False, 0.3, True)
    verts, tris = [], []
    fe = TopExp_Explorer(s, TopAbs_FACE)
    while fe.More():
        f = TopoDS.Face(fe.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is not None:
            trsf = loc.Transformation()
            base = len(verts)
            for k in range(1, tri.NbNodes() + 1):
                p = tri.Node(k).Transformed(trsf)
                verts.append((p.X(), p.Y(), p.Z()))
            rev = f.Orientation() == 1
            for k in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(k).Get()
                tris.append((base + a - 1, base + c - 1, base + b - 1) if rev else (base + a - 1, base + b - 1, base + c - 1))
        fe.Next()
    name = f"P{i:03d}"
    with open(os.path.join(out, "stl", name + ".stl"), "wb") as fh:
        import struct
        fh.write(b"\0" * 80); fh.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            fh.write(struct.pack("<12fH", 0, 0, 0, *verts[a], *verts[b], *verts[c], 0))
    parts.append(dict(id=name, volume_cm3=round(vol / 1000, 2), area_cm2=round(area / 100, 1),
                      bbox_mm=[round(x1 - x0, 1), round(y1 - y0, 1), round(z1 - z0, 1)],
                      bbox_min=[round(x0, 1), round(y0, 1), round(z0, 1)],
                      com=[round(com.X(), 1), round(com.Y(), 1), round(com.Z(), 1)],
                      wall_mm=round(thick, 2), faces=nf,
                      face_area_frac={k: round(v / area, 2) for k, v in ftype.items()} if area else {},
                      color=color_of(s), tris=len(tris)))
    print(name, parts[-1]["bbox_mm"], parts[-1]["wall_mm"], parts[-1]["color"], flush=True)
    ex.Next()

with open(os.path.join(out, "parts.json"), "w") as fh:
    json.dump(parts, fh, ensure_ascii=False, indent=1)
print("TOTAL", len(parts))
