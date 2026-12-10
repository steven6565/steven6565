"""Build the two transparent portrait assets from the public GitHub avatar.

This is a local, reproducible design treatment, not a generated photograph.
Run from the repository root after installing Pillow and numpy:

    python3 tests/src/make_assets.py

The output is written to assets/id.png and assets/right_pointing.png.
"""

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageChops
import numpy as np, os, math

SRC = 'tests/src/avatar.png'
OUT = 'assets'
os.makedirs(OUT, exist_ok=True)

# ---------- load + cut out dark background (flood fill alpha) ----------
src = Image.open(SRC).convert('RGB').resize((1200,1200), Image.LANCZOS)
# build alpha: remove dark background connected to corners
rgb = src.copy()
a = np.zeros((1200,1200), dtype=np.uint8)
# use ImageMagick-derived alpha at 12% upscaled? do a simple luminance threshold + edge flood in numpy
arr = np.asarray(rgb).astype(np.int16)
lum = (arr[:,:,0]*0.2126 + arr[:,:,1]*0.7152 + arr[:,:,2]*0.0722)
# background is very dark red; subject includes brighter areas
mask = (lum > 26).astype(np.uint8)
# remove isolated specks, keep largest region
from collections import deque
h,w = mask.shape
seen = np.zeros_like(mask, bool)
best = []
for sy,sx in [(2,2),(2,w-3),(h-3,2),(h-3,w-3)]:
    if mask[sy,sx] or seen[sy,sx]: continue
# use connected components via scipy unavailable: flood fill background
bg = np.zeros_like(mask, bool)
q = deque()
for x in range(w):
    for y in (0,h-1):
        if not bg[y,x]:
            bg[y,x]=True; q.append((y,x))
for y in range(h):
    for x in (0,w-1):
        if not bg[y,x]:
            bg[y,x]=True; q.append((y,x))
while q:
    y,x=q.popleft()
    for dy,dx in ((1,0),(-1,0),(0,1),(0,-1)):
        ny,nx=y+dy,x+dx
        if 0<=ny<h and 0<=nx<w and not bg[ny,nx] and lum[ny,nx] < 24:
            bg[ny,nx]=True; q.append((ny,nx))
alpha_bg = np.where(bg, 0, 255).astype(np.uint8)
# soften/feather alpha
alpha_img = Image.fromarray(alpha_bg).filter(ImageFilter.GaussianBlur(1.6))
# combine with subject brightness for soft edge
alpha_arr = np.asarray(alpha_img).astype(np.float32)/255.0
alpha_arr = np.clip(alpha_arr * np.clip((lum-8)/38,0,1), 0, 1)

# ---------- duotone grade ----------
L = np.clip(lum/255.0, 0, 1)
# Lift the low-key source portrait so the face reads on a dark profile card.
L = np.clip((L-0.025)/0.78, 0, 1) ** 0.65
stops = [(0.00,(7,11,22)), (0.18,(13,21,37)), (0.42,(43,60,88)), (0.66,(115,136,164)), (0.86,(210,222,240)), (1.00,(255,255,255))]
out = np.zeros((1200,1200,3), np.float32)
for i in range(len(stops)-1):
    p0,c0=stops[i]; p1,c1=stops[i+1]
    m=(L>=p0)&(L<=p1)
    t=((L[m]-p0)/(p1-p0))[...,None]
    out[m]=np.array(c0)*(1-t)+np.array(c1)*t
# split-tone rims: blue from left, crimson from right
xx = np.linspace(0,1,1200)[None,:,None]
blue = np.array([36,123,255]); crimson=np.array([255,53,79])
rim = np.zeros_like(out)
rim += blue * (np.clip(1-xx*2.1,0,1)**2)
rim += crimson * (np.clip((xx-0.55)*2.3,0,1)**2)
out = np.clip(out + rim*0.16, 0, 255)
# subtle horizontal scanline
yy = np.arange(1200)[:,None]
out *= (1 - 0.035*(yy%4<1))

# ---------- circular holographic plate ----------
S=1200
plate = Image.new('RGBA',(S,S),(0,0,0,0))
# inner dark disc with gradient
disc = Image.new('RGBA',(S,S),(0,0,0,0))
d = ImageDraw.Draw(disc)
d.ellipse((60,60,S-60,S-60), fill=(12,18,32,235))
# radial glow inside disc
glow = Image.new('RGBA',(S,S),(0,0,0,0)); gd=ImageDraw.Draw(glow)
for i in range(30,0,-1):
    r=int((S/2-60)*i/30)
    col=(36,123,255,int(3+10*(1-i/30)))
    gd.ellipse((S/2-r,S/2-r,S/2+r,S/2+r), fill=col)
glow = glow.filter(ImageFilter.GaussianBlur(40))
disc = Image.alpha_composite(disc, glow)
# subject
subj = Image.fromarray(out.clip(0,255).astype(np.uint8)).convert('RGBA')
al = Image.fromarray((alpha_arr*255).astype(np.uint8))
subj.putalpha(al)
# place subject (scale to fill disc, crop square)
subj = subj.resize((S-120,S-120), Image.LANCZOS)
subj_layer = Image.new('RGBA',(S,S),(0,0,0,0))
subj_layer.paste(subj,(60,60))
plate = Image.alpha_composite(disc, subj_layer)
# circular alpha mask with soft edge
mask = Image.new('L',(S*2,S*2),0)
md=ImageDraw.Draw(mask); md.ellipse((40,40,S*2-40,S*2-40), fill=255)
mask=mask.resize((S,S), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
plate.putalpha(ImageChops.multiply(plate.getchannel('A'), mask))
# thin inner ring highlight
ring = Image.new('RGBA',(S,S),(0,0,0,0)); rd=ImageDraw.Draw(ring)
rd.ellipse((58,58,S-58,S-58), outline=(150,190,255,80), width=3)
rd.arc((58,58,S-58,S-58), 200, 330, fill=(255,90,110,120), width=4)
plate = Image.alpha_composite(plate, ring.filter(ImageFilter.GaussianBlur(0.4)))

# id.png : 1000x1200 canvas, orb bottom
idc = Image.new('RGBA',(1000,1200),(0,0,0,0))
orb = plate.resize((920,920), Image.LANCZOS)
idc.alpha_composite(orb,(40,250))
# soft under-glow
ug = Image.new('RGBA',(1000,1200),(0,0,0,0)); ud=ImageDraw.Draw(ug)
ud.ellipse((170,1010,830,1140), fill=(36,123,255,26))
ug=ug.filter(ImageFilter.GaussianBlur(30)); idc=Image.alpha_composite(ug,idc)
idc.save(f'{OUT}/id.png', optimize=True)
print('id.png', idc.size, idc.getchannel('A').getextrema(), os.path.getsize(f'{OUT}/id.png'))

# ---------- right_pointing.png : orb + designed signal arrow ----------
W,H=1300,1000
canvas = Image.new('RGBA',(W*2,H*2),(0,0,0,0))
dr = ImageDraw.Draw(canvas)
# arrow shaft gradient
for i in range(0,620):
    x=620+i
    t=i/620
    col=(int(36*(1-t)+255*t), int(123*(1-t)+53*t), int(255*(1-t)+79*t), 235)
    dr.line((x*2,500*2,x*2,516*2), fill=col, width=8)
# three chevrons
for j,(cx,alpha) in enumerate([(760,70),(880,120),(1000,180)]):
    pts=[(cx,380),(cx+90,508),(cx,636)]
    dr.line([(p[0]*2,p[1]*2) for p in pts], fill=(36,123,255,alpha), width=10, joint='curve')
# arrowhead
pts=[(1120,330),(1290,508),(1120,686),(1168,508)]
dr.polygon([(p[0]*2,p[1]*2) for p in pts], fill=(255,53,79,245))
# highlight on arrowhead
dr.polygon([(1120*2,330*2),(1190*2,470*2),(1168*2,508*2)], fill=(255,140,155,200))
# tiny particles
import random
random.seed(7)
for i in range(45):
    x=random.randint(680,1260); y=random.randint(300,720); r=random.randint(1,4)
    c=random.choice([(36,123,255),(255,53,79),(248,250,252)])
    dr.ellipse(((x-r)*2,(y-r)*2,(x+r)*2,(y+r)*2), fill=c+(random.randint(40,150),))
canvas=canvas.resize((W,H), Image.LANCZOS)
orb2 = plate.resize((820,820), Image.LANCZOS)
canvas.alpha_composite(orb2,(30,90))
# connector arc from orb to arrow
dr2=ImageDraw.Draw(canvas)
dr2.arc((470,270,760,730), -55, 55, fill=(140,180,255,90), width=2)
canvas.save(f'{OUT}/right_pointing.png', optimize=True)
print('right_pointing.png', canvas.size, canvas.getchannel('A').getextrema(), os.path.getsize(f'{OUT}/right_pointing.png'))

# Store both portraits as 256-colour indexed PNGs. The artwork is duotone, so
# the palette is visually lossless at display size and keeps every SVG light.
for _name in ('id.png', 'right_pointing.png'):
    _path = f'{OUT}/{_name}'
    _im = Image.open(_path).convert('RGBA')
    _im.quantize(colors=256, method=Image.FASTOCTREE).save(_path, optimize=True, compress_level=9)
    print(_name, 'optimized', os.path.getsize(_path), 'bytes')
