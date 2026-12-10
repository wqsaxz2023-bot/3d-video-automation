import io, sys
sys.path.insert(0, 'tools')
import capture as C
import numpy as np
from PIL import Image
k = sys.argv[1]; probes = [int(x) for x in sys.argv[2].split(',')]
w, h = 1080, 1920
s = C.Session(k, w, h, 2)
img = lambda: np.asarray(Image.open(io.BytesIO(s.shot_bytes())).convert('RGB')).astype(int)
try:
    ref = {}
    for i in probes:
        s.frame((i + 677) % 1350); s.frame(i); ref[i] = img()
    for name, seq in [('rev', sorted(probes, reverse=True)), ('fwd', sorted(probes)), ('rev2', sorted(probes, reverse=True))]:
        for i in seq:
            s.frame(i); a = img(); d = np.abs(a - ref[i]).max(axis=2); ys, xs = np.nonzero(d)
            if len(ys):
                print(name, i, 'ndiff', len(ys), 'max', d.max(), 'bbox', (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), 'sample', [(int(x), int(y), a[y, x].tolist(), ref[i][y, x].tolist()) for x, y in list(zip(xs, ys))[:3]])
                s.frame(i); b = img(); print('   re-render same frame: diff vs first', int(np.abs(b - a).max()), 'vs ref', int(np.abs(b - ref[i]).max()))
            else: print(name, i, 'identical')
finally:
    s.close()
