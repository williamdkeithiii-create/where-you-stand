import sys, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter
F="/home/user/wysbrand/fonts/"; OUT="/home/user/wysbrand/out/"
def font(n,s): return ImageFont.truetype(F+n,s)
S=4  # supersample
def hexc(h): h=h.lstrip('#'); return tuple(int(h[i:i+2],16) for i in (0,2,4))
BLACK=hexc('0D0D0D'); BLK2=hexc('1A1A1A'); ORANGE=hexc('D4611A'); BEIGE=hexc('E8C9A0'); SAND=hexc('C9A47C'); OFF=hexc('FAF8F5'); BRONZE=hexc('A0683A')
NAVY=hexc('0b0f14'); MINT=hexc('2ee59d'); SLATE=hexc('3a4654'); INK=hexc('e6edf3'); DIM=hexc('8a919c')

# ---------- marks (drawn on a square canvas of size n, returns RGBA) ----------
def mark_A(n, dot=ORANGE, line=BEIGE, bg=None):
    im=Image.new('RGBA',(n*S,n*S),bg+(255,) if bg else (0,0,0,0)); d=ImageDraw.Draw(im); N=n*S
    r=N*0.17; cx=N/2; ly=N*0.66; lw=N*0.075
    d.rounded_rectangle([N*0.17,ly,N*0.83,ly+lw],radius=lw/2,fill=line)
    cy=ly-r+N*0.004
    d.ellipse([cx-r,cy-r,cx+r,cy+r],fill=dot)
    return im.resize((n,n),Image.LANCZOS)

def mark_B(n, base=SLATE, lit=MINT, bg=None, rows=3):
    im=Image.new('RGBA',(n*S,n*S),bg+(255,) if bg else (0,0,0,0)); d=ImageDraw.Draw(im); N=n*S
    cx=N/2; cy=N*0.66; R0=N*0.21; R1=N*0.39; dr=N*0.036
    for i in range(rows):
        R=R0+(R1-R0)*i/(rows-1); k=int(math.pi*R/(dr*2.9))+1
        for j in range(k):
            a=math.pi*(j/(k-1)); x=cx-R*math.cos(a); y=cy-R*math.sin(a)
            d.ellipse([x-dr,y-dr,x+dr,y+dr],fill=base)
    r=N*0.07; y=cy-r*0.2
    d.ellipse([cx-r,y-r,cx+r,y+r],fill=lit)
    return im.resize((n,n),Image.LANCZOS)

def mark_C(n, bubble=OFF, check=ORANGE, bg=None):
    im=Image.new('RGBA',(n*S,n*S),bg+(255,) if bg else (0,0,0,0)); d=ImageDraw.Draw(im); N=n*S
    x0,y0,x1,y1=N*0.16,N*0.18,N*0.84,N*0.70
    d.rounded_rectangle([x0,y0,x1,y1],radius=N*0.13,fill=bubble)
    d.polygon([(N*0.30,y1-2),(N*0.46,y1-2),(N*0.27,N*0.86)],fill=bubble)
    w=N*0.075
    pts=[(N*0.33,N*0.45),(N*0.45,N*0.57),(N*0.68,N*0.32)]
    d.line(pts,fill=check,width=int(w),joint='curve')
    for p in (pts[0],pts[2]): d.ellipse([p[0]-w/2,p[1]-w/2,p[0]+w/2,p[1]+w/2],fill=check)
    return im.resize((n,n),Image.LANCZOS)

# ---------- app icons 1024 ----------
def icon(kind):
    n=1024
    if kind=='A':
        bg=Image.new('RGB',(n,n),BLACK); m=mark_A(n)
    elif kind=='B':
        bg=Image.new('RGB',(n,n),NAVY); m=mark_B(n,base=hexc('33404d'))
    else:
        bg=Image.new('RGB',(n,n),BLACK); m=mark_C(n)
    bg.paste(m,(0,0),m); return bg

def rounded(im,rad=0.2237):
    n=im.size[0]; mask=Image.new('L',(n*S,n*S),0); ImageDraw.Draw(mask).rounded_rectangle([0,0,n*S-1,n*S-1],radius=n*S*rad,fill=255)
    mask=mask.resize((n,n),Image.LANCZOS); o=Image.new('RGBA',(n,n),(0,0,0,0)); o.paste(im,(0,0),mask); return o

def text_w(d,t,f): b=d.textbbox((0,0),t,font=f); return b[2]-b[0], b[3]-b[1], b

# ---------- logo lockups ----------
def lockup(kind, w=1600, h=520):
    if kind=='A':
        bgc=BLACK; im=Image.new('RGB',(w,h),bgc); d=ImageDraw.Draw(im)
        m=mark_A(300); im.paste(m,(90,(h-300)//2-10),m)
        f=font('BarlowCondensed-800.ttf',150)
        d.text((420,120),"WHERE YOU",font=f,fill=OFF); d.text((420,255),"STAND",font=f,fill=ORANGE)
        d.text((424,430),"A CURRENT HUE PRODUCT",font=font('SpaceGrotesk-500.ttf',30),fill=SAND)
    elif kind=='B':
        bgc=NAVY; im=Image.new('RGB',(w,h),bgc); d=ImageDraw.Draw(im)
        m=mark_B(320,base=hexc('3a4654')); im.paste(m,(80,(h-320)//2-20),m)
        f=font('IBMPlexSans-700.ttf',118)
        d.text((430,150),"Where You Stand",font=f,fill=INK)
        d.text((436,330),"A Current Hue product",font=font('IBMPlexSans-500.ttf',34),fill=DIM)
    else:
        bgc=OFF; im=Image.new('RGB',(w,h),bgc); d=ImageDraw.Draw(im)
        m=mark_C(300,bubble=BLACK); im.paste(m,(90,(h-300)//2-10),m)
        f=font('PlayfairDisplay-900.ttf',128)
        d.text((420,120),"Where You",font=f,fill=BLACK); d.text((420,260),"Stand",font=f,fill=BLACK)
        tw,_,_=text_w(d,"Stand",f); d.text((420+tw+8,260),".",font=f,fill=ORANGE)
        d.text((424,440),"A CURRENT HUE PRODUCT",font=font('SpaceGrotesk-500.ttf',30),fill=BRONZE)
    import PIL.ImageChops as C
    bb=C.difference(im,Image.new('RGB',im.size,bgc)).getbbox()
    return im.crop((0,0,min(w,bb[2]+90),h))

NAMES={'A':'The Stand','B':'The Lit Seat','C':'Said to Done'}
TAG={'A':'Every rep, on the record.','B':'Grades, not sides.','C':'What they said. What they did.'}
PAL={'A':[('#0D0D0D','Deep Black'),('#D4611A','Burnt Orange'),('#E8C9A0','Beige'),('#FAF8F5','Off-White')],
     'B':[('#0b0f14','Navy Black'),('#2ee59d','Mint'),('#3a4654','Slate'),('#e6edf3','Ink')],
     'C':[('#FAF8F5','Off-White'),('#0D0D0D','Deep Black'),('#D4611A','Burnt Orange'),('#A0683A','Bronze')]}
FONTS={'A':'Barlow Condensed ExtraBold + Space Grotesk','B':'IBM Plex Sans (the font the site uses now)','C':'Playfair Display Black + Space Grotesk'}

def board(kind):
    W,H=2000,1500; bg=hexc('f2efe9'); im=Image.new('RGB',(W,H),bg); d=ImageDraw.Draw(im)
    hf=font('SpaceGrotesk-700.ttf',44); sf=font('SpaceGrotesk-500.ttf',30)
    d.text((80,60),f"Direction {kind}: {NAMES[kind]}",font=hf,fill=BLACK)
    d.text((80,120),f'Tagline: "{TAG[kind]}"',font=sf,fill=hexc('4a2e1a'))
    lk=lockup(kind); sc=min(1200/lk.size[0],390/lk.size[1]); lk=lk.resize((int(lk.size[0]*sc),int(lk.size[1]*sc)),Image.LANCZOS); im.paste(lk,(80,190))
    ic=rounded(icon(kind)).resize((560,560),Image.LANCZOS); im.paste(ic,(1360,190),ic)
    d.text((1360,770),"App icon (1024 px)",font=sf,fill=hexc('555555'))
    # small sizes
    y=860; d.text((80,y),"Icon at real phone sizes",font=sf,fill=hexc('555555'))
    x=80
    for s in (120,60,40):
        ic2=rounded(icon(kind)).resize((s,s),Image.LANCZOS); im.paste(ic2,(x,y+60+(120-s)),ic2); x+=s+40
    # home screen strip
    strip=Image.new('RGB',(820,250),hexc('20242b')); sd=ImageDraw.Draw(strip)
    xs=30
    for i in range(5):
        if i==2: ic3=rounded(icon(kind)).resize((150,150),Image.LANCZOS); strip.paste(ic3,(xs,30),ic3); sd.text((xs+75,205),"Where You…",font=font('IBMPlexSans-500.ttf',22),fill=(255,255,255),anchor='mm')
        else: sd.rounded_rectangle([xs,30,xs+150,180],radius=34,fill=[hexc('5b6b7a'),hexc('7a5b5b'),None,hexc('5b7a62'),hexc('6b5b7a')][i])
        xs+=158
    im.paste(strip,(440,y+50))
    # palette + fonts
    y=1180; d.text((80,y),"Colors",font=sf,fill=hexc('555555')); x=80
    for hx,nm in PAL[kind]:
        d.rounded_rectangle([x,y+50,x+120,y+170],radius=16,fill=hexc(hx),outline=hexc('cccccc'))
        d.text((x,y+180),nm,font=font('SpaceGrotesk-500.ttf',22),fill=hexc('333333')); x+=160
    d.text((800,y),"Type",font=sf,fill=hexc('555555')); d.text((800,y+50),FONTS[kind],font=font('SpaceGrotesk-500.ttf',28),fill=BLACK)
    return im

for k in 'ABC':
    icon(k).save(OUT+f"WYS_{k}_app-icon_1024.png")
    lockup(k).save(OUT+f"WYS_{k}_logo.png")
    board(k).save(OUT+f"WYS_direction-{k}_board.png")
# current icon vs three
cur=Image.open('/home/user/wys/repo/icons/icon-512.png').convert('RGB').resize((1024,1024))
W=4*300+5*40; im=Image.new('RGB',(W,420),hexc('f2efe9')); d=ImageDraw.Draw(im); x=40
for lab,ic in [("Now",cur),("A",icon('A')),("B",icon('B')),("C",icon('C'))]:
    r=rounded(ic).resize((300,300),Image.LANCZOS); im.paste(r,(x,40),r); d.text((x+150,380),lab,font=font('SpaceGrotesk-700.ttf',34),fill=BLACK,anchor='mm'); x+=340
im.save(OUT+"WYS_icons_side-by-side.png")
print("done")
