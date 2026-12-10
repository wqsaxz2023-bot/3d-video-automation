import io, sys, json
sys.path.insert(0, 'tools')
import capture as C
import numpy as np
from PIL import Image
k = sys.argv[1]; f = int(sys.argv[2]); prevs = [int(x) for x in sys.argv[3].split(',')]; size = sys.argv[4] if len(sys.argv) > 4 else '1080x1920'
w, h = C.parse_size(size)
s = C.Session(k, w, h, 2)
try:
    ims = []
    for p in prevs + prevs:
        s.frame(p); s.frame(f); ims.append(np.asarray(Image.open(io.BytesIO(s.shot_bytes())).convert('RGB')).astype(int))
    ref = ims[0]
    for p, im in zip(prevs + prevs, ims):
        d = np.abs(im - ref).max(axis=2); ys, xs = np.nonzero(d)
        print('prev', p, 'ndiff', len(ys), 'max', d.max(), 'bbox', (xs.min(), ys.min(), xs.max(), ys.max()) if len(ys) else None)
    # same frame twice in a row
    s.frame(f); a = np.asarray(Image.open(io.BytesIO(s.shot_bytes())).convert('RGB')).astype(int)
    s.frame(f); b = np.asarray(Image.open(io.BytesIO(s.shot_bytes())).convert('RGB')).astype(int)
    print('repeat same frame diff', np.abs(a - b).max(), 'vs ref', np.abs(a - ref).max(), int((np.abs(a - ref).max(axis=2) > 0).sum()))
finally:
    s.close()
