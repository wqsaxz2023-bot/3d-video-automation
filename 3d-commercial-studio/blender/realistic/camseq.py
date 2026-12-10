"""由写实版配置里的运镜（push 或 shots.<name>）生成逐帧 photo cam 序列（JSON），供 render.py --camseq 使用。
缓动与 src/shared/timeline.ts 的 ease 相同（inOut = smoothstep 三次、out = 1-(1-u)^3、linear）。

  python3 blender/realistic/camseq.py library/scenes/realistic/room-a_realistic-v1.json push > build/realistic/push_cams.json
"""
import json, sys

EASE = {
    "linear": lambda u: u,
    "inOut": lambda u: u * u * (3 - 2 * u),
    "out": lambda u: 1 - (1 - u) ** 3,
    "in": lambda u: u ** 3,
}


def lerp(a, b, e): return a + (b - a) * e


def lerp_cam(a, b, e):
    c = dict(a)
    for k in ("pos", "target", "focus"):
        if k in a and k in b: c[k] = [lerp(x, y, e) for x, y in zip(a[k], b[k])]
    for k in ("focal", "shiftX", "shiftY", "fstop"):
        if k in a or k in b: c[k] = lerp(a.get(k, 0.0), b.get(k, 0.0), e)
    return c


def seq(move, n):
    ez = EASE[move.get("ease", "inOut")]
    return [lerp_cam(move["from"], move.get("to", move["from"]), ez(i / max(1, n - 1))) for i in range(n)]


if __name__ == "__main__":
    cfg = json.load(open(sys.argv[1])); name = sys.argv[2]
    move = cfg["push"] if name == "push" else cfg["shots"][name]
    dur = float(sys.argv[3]) if len(sys.argv) > 3 else move.get("duration", 6.0)
    fps = int(sys.argv[4]) if len(sys.argv) > 4 else cfg.get("push", {}).get("fps", 30)
    json.dump(seq(move, round(dur * fps)), sys.stdout)
