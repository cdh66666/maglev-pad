import numpy as np
from PIL import Image, ImageDraw, ImageFilter
S=1024
def globe(rot):
    im=Image.new("RGBA",(S,S),(0,0,0,0)); d=ImageDraw.Draw(im)
    cx=cy=S/2; R=300; tilt=np.radians(20)
    def proj(lat,lon):
        x=np.cos(lat)*np.sin(lon+rot); y=np.sin(lat); z=np.cos(lat)*np.cos(lon+rot)
        y2=y*np.cos(tilt)-z*np.sin(tilt); z2=y*np.sin(tilt)+z*np.cos(tilt)
        return cx+R*x, cy-R*y2, z2
    def line(pts,col):
        for (x1,y1,z1),(x2,y2,z2) in zip(pts[:-1],pts[1:]):
            a=int(255*(0.35+0.65*max(0,(z1+1)/2)))
            d.line([(x1,y1),(x2,y2)],fill=col+(a,),width=4)
    for lat in np.radians(np.arange(-60,61,30)):
        line([proj(lat,l) for l in np.linspace(0,2*np.pi,160)],(60,220,255))
    for lon in np.radians(np.arange(0,180,30)):
        line([proj(t,lon) for t in np.linspace(-np.pi/2,3*np.pi/2,200)],(60,220,255))
    # orbit ring
    pts=[(cx+420*np.cos(t), cy+90*np.sin(t)-40, np.sin(t)) for t in np.linspace(0,2*np.pi,240)]
    line(pts,(255,90,200))
    # satellite
    t=rot*2; d.ellipse([cx+420*np.cos(t)-14, cy+90*np.sin(t)-54, cx+420*np.cos(t)+14, cy+90*np.sin(t)-26], fill=(255,200,240,255))
    rng=np.random.default_rng(1)
    for _ in range(140):
        x,y=rng.uniform(0,S,2); r=rng.uniform(1,3)
        if (x-cx)**2+(y-cy)**2>330**2: d.ellipse([x-r,y-r,x+r,y+r],fill=(200,230,255,int(rng.uniform(80,220))))
    glow=im.filter(ImageFilter.GaussianBlur(14))
    out=Image.alpha_composite(glow,im); out=Image.alpha_composite(out,im)
    return out
globe(0.4).save("holo.png")
import os; os.makedirs("holo_seq",exist_ok=True)
for i in range(48): globe(0.4+i*2*np.pi/48).resize((512,512)).save(f"holo_seq/h{i+1:03d}.png")
print("ok")
