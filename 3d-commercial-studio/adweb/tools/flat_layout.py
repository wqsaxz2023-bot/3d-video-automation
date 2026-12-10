"""台面平铺用的刚体变换：对 mesh.json 静止形态（原网格，未解算）的每件衣物做主成分分析，
最长轴 → X、最短轴（衣物平面法线）→ Y（向上）、右手系；平移使质心在原点、最低点 y=0。只旋转平移，不改形状。
用法：<含 numpy 的 Python> -I flat_layout.py <garments 目录>   输出 <目录>/flat_layout.json
"""
import sys, json
import numpy as np
D = sys.argv[1]
mj = json.load(open(f"{D}/mesh.json"))
rest = np.array(mj["rest"], np.float64).reshape(-1, 3)
vg = np.array(mj["vertGarment"])
out = []
for g in range(4):
    P = rest[vg == g]; c = P.mean(0)
    w, V = np.linalg.eigh(np.cov((P - c).T))          # 升序
    ex, en = V[:, 2], V[:, 0]
    ez = np.cross(ex, en)
    R = np.stack([ex, en, ez])                           # 行 = 新坐标轴
    Q = (P - c) @ R.T
    up = 1.0
    out.append({"garment": mj["garments"][g], "R": R.round(6).tolist(), "c": c.round(6).tolist(), "yMin": float(Q[:, 1].min()),
                "extent_m": (Q.max(0) - Q.min(0)).round(4).tolist(), "eig": w.round(7).tolist()})
    print(g, mj["garments"][g], "extent xyz(m)", (Q.max(0) - Q.min(0)).round(4), "det", round(float(np.linalg.det(R)), 3))
json.dump(out, open(f"{D}/flat_layout.json", "w"), ensure_ascii=False, indent=1)
