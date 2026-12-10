#!/usr/bin/env python3
"""分析用：把参考主图里的文字抹掉（归一化卷积补背景）→ build/ref_bg_only.png，供 bg_diff.py 逐格比色。"""
from PIL import Image, ImageFilter
import numpy as np
def box1(x, r, ax):
    x = np.swapaxes(x, 0, ax); p = np.pad(x, ((r+1, r),) + ((0, 0),)*(x.ndim-1), mode='edge')
    c = np.cumsum(p, 0); y = (c[2*r+1:] - c[:-2*r-1]) / (2*r+1); return np.swapaxes(y, 0, ax)
def blur(x, r):
    for _ in range(3): x = box1(box1(x, r, 0), r, 1)
    return x
im=Image.open('reference/主图参考_1265.png'); a=np.asarray(im).astype(float)
lum=a.mean(2)
m=np.zeros(lum.shape,bool)
m|=lum<150
m|=((a[:,:,0]-a[:,:,2])>8)&(np.arange(1265)[None,:]<640)
m|=(a[:,:,2]<170)&(a[:,:,0]>200)
m[1110:]=True
m=np.asarray(Image.fromarray((m*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)))>0
w=(~m).astype(float); acc=a*w[...,None]; out=a.copy()
for r in [3,6,12,24,48,96]:
    A=blur(acc,r); W=blur(w,r); fill=A/np.maximum(W,1e-6)[...,None]
    sel=m&(W>0.05); out[sel]=fill[sel]; acc[sel]=fill[sel]; w=np.where(sel,1.0,w); m=m&~sel
o=np.clip(out,0,255).astype(np.uint8)
Image.fromarray(o).save('build/ref_bg_only.png')
c=(o.astype(float)-200)*3+128; Image.fromarray(np.clip(c,0,255).astype(np.uint8)).resize((800,800)).save('build/ref_bg_only_contrast.png')
