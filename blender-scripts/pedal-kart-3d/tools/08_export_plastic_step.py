"""把识别为塑料件的实体逐个导出为独立STEP（保持原坐标，便于后续改模/详细设计）。
python -I 08_export_plastic_step.py <原STEP> <零件处理清单.csv> <输出目录>
"""
import sys, os, csv
from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID
from OCP.Interface import Interface_Static

step, bom, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
names = {}
for r in csv.DictReader(open(bom, encoding="utf-8-sig")):
    if r["类别"] != "塑料": continue
    for t in r["编号"].replace("~", "/").split("/"):
        names[t] = (r["名称(识别)"].split("(")[0], r["脚踏款处理"])
rd = STEPControl_Reader(); assert int(rd.ReadFile(step)) == 1; rd.TransferRoots(); shape = rd.OneShape()
ex = TopExp_Explorer(shape, TopAbs_SOLID); i = 0; n = 0
while ex.More():
    i += 1; pid = f"P{i:03d}"
    if pid in names:
        nm, act = names[pid]
        w = STEPControl_Writer(); Interface_Static.SetCVal_s("write.step.unit", "MM")
        w.Transfer(ex.Current(), STEPControl_AsIs)
        fn = f"{pid}_{nm}_[{act}].stp".replace("/", "-")
        w.Write(os.path.join(out, fn)); n += 1
    ex.Next()
print("exported", n)
