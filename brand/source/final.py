import sys, math, json, os
sys.path.insert(0,'/home/user/wysbrand/scripts')
from PIL import Image, ImageDraw
import importlib.util
spec=importlib.util.spec_from_file_location('dr','/home/user/wysbrand/scripts/draw.py')
src=open('/home/user/wysbrand/scripts/draw.py').read().split("\nfor k in 'ABC'")[0]
g={}; exec(src,g)
font=g['font']; hexc=g['hexc']; S=4
BG=hexc('0e1117'); MINT=hexc('2ee59d'); SL=hexc('3a4654'); INK=hexc('e6edf3'); DIM=hexc('8a919c'); LINK=hexc('58a6ff')
O='/mnt/project-files/where-you-stand-brand/final/'
for d in ('ios/AppIcon.appiconset','web','logo','social'): os.makedirs(O+d,exist_ok=True)

def mark(n, scale=1.0, small=False, base=SL):
    N=n*S; im=Image.new('RGBA',(N,N),(0,0,0,0)); d=ImageDraw.Draw(im)
    cx=N/2; cy=N*(0.5+0.16*scale)
    if small:   # 2 rows, bigger dots, reads at 16-48 px
        rows=[0.25,0.40]; dr=N*0.055*scale; gap=3.0; rl=N*0.10*scale
    else:
        rows=[0.21,0.30,0.39]; dr=N*0.036*scale; gap=2.9; rl=N*0.07*scale
    for rr in rows:
        R=N*rr*scale; k=int(math.pi*R/(dr*gap))+1
        for j in range(k):
            a=math.pi*j/(k-1); x=cx-R*math.cos(a); y=cy-R*math.sin(a)
            d.ellipse([x-dr,y-dr,x+dr,y+dr],fill=base)
    y=cy-rl*0.2; d.ellipse([cx-rl,y-rl,cx+rl,y+rl],fill=MINT)
    return im.resize((n,n),Image.LANCZOS)

def icon(n, scale=1.0, bg=BG):
    small = n<=64
    im=Image.new('RGB',(n,n),bg); m=mark(n,scale,small); im.paste(m,(0,0),m); return im

# iOS set (square, opaque; iOS rounds the corners)
sizes=[20,29,40,58,60,76,80,87,120,152,167,180,1024]
for s in sizes: icon(s).save(O+f'ios/AppIcon.appiconset/icon-{s}.png')
spec=[('iphone','20x20','2x',40),('iphone','20x20','3x',60),('iphone','29x29','2x',58),('iphone','29x29','3x',87),
 ('iphone','40x40','2x',80),('iphone','40x40','3x',120),('iphone','60x60','2x',120),('iphone','60x60','3x',180),
 ('ipad','20x20','1x',20),('ipad','20x20','2x',40),('ipad','29x29','1x',29),('ipad','29x29','2x',58),('ipad','40x40','1x',40),
 ('ipad','40x40','2x',80),('ipad','76x76','1x',76),('ipad','76x76','2x',152),('ipad','83.5x83.5','2x',167),('ios-marketing','1024x1024','1x',1024)]
json.dump({'images':[{'idiom':i,'size':sz,'scale':sc,'filename':f'icon-{px}.png'} for i,sz,sc,px in spec],'info':{'author':'xcode','version':1}},open(O+'ios/AppIcon.appiconset/Contents.json','w'),indent=2)

# web icons
W=O+'web/'
icon(32).save(W+'favicon-32.png'); icon(180).save(W+'apple-touch-icon.png')
icon(192).save(W+'icon-192.png'); icon(512).save(W+'icon-512.png')
icon(512,scale=0.78).save(W+'maskable-512.png')
imgs=[icon(s) for s in (16,32,48)]; imgs[2].save(W+'favicon.ico',sizes=[(16,16),(32,32),(48,48)],append_images=imgs[:2])
# svg mark for header
def svg():
    out=[]; cx=50; cy=66
    for rr in (21,30,39):
        dr=3.6; k=int(math.pi*rr/(dr*2.9))+1
        for j in range(k):
            a=math.pi*j/(k-1); out.append(f'<circle cx="{cx-rr*math.cos(a):.1f}" cy="{cy-rr*math.sin(a):.1f}" r="3.6" fill="#3a4654"/>')
    out.append(f'<circle cx="50" cy="{66-1.4:.1f}" r="7" fill="#2ee59d"/>')
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'+''.join(out)+'</svg>'
open(O+'logo/mark.svg','w').write(svg())

# logos
mark(1024).save(O+'logo/mark-transparent.png')
def lockup(bg, title, sub):
    w,h=1700,520; im=Image.new('RGB',(w,h),bg); d=ImageDraw.Draw(im)
    m=mark(340); im.paste(m,(70,70),m)
    d.text((440,120),"Where You Stand",font=font('IBMPlexSans-700.ttf',118),fill=title)
    d.text((446,300),"Grades, not sides.",font=font('IBMPlexSans-500.ttf',52),fill=sub)
    d.text((446,380),"A Current Hue product",font=font('IBMPlexSans-500.ttf',30),fill=sub)
    return im
lockup(BG,INK,DIM).save(O+'logo/logo-dark.png')
lockup(hexc('f6f8fa'),hexc('14181f'),hexc('57606a')).save(O+'logo/logo-light.png')

# social avatar (square, safe in a circle crop)
icon(1024,scale=0.85).save(O+'social/avatar-1024.png'); icon(400,scale=0.85).save(O+'social/avatar-400.png')

# share card 1200x630
im=Image.new('RGB',(1200,630),BG); d=ImageDraw.Draw(im)
m=mark(380); im.paste(m,(50,110),m)
d.text((452,175),"Where You Stand",font=font('IBMPlexSans-700.ttf',76),fill=INK)
d.text((454,275),"Grades, not sides.",font=font('IBMPlexSans-500.ttf',44),fill=MINT)
d.text((454,360),"Live votes, attendance and grades",font=font('IBMPlexSans-500.ttf',30),fill=DIM)
d.text((454,402),"for your ZIP. Free and nonpartisan.",font=font('IBMPlexSans-500.ttf',30),fill=DIM)
d.text((454,470),"whereyoustand.app",font=font('IBMPlexSans-700.ttf',32),fill=LINK)
im.save(W+'share.png'); im.save(O+'social/share-1200x630.png')

# preview sheet
pv=Image.new('RGB',(1400,560),hexc('20242b')); x=40
for s in (180,120,60,40,32,16):
    ic=g['rounded'](icon(s)) if s>=40 else icon(s); pv.paste(ic,(x,60),ic if ic.mode=='RGBA' else None); x+=s+40
pv.paste(im.resize((600,315)),(40,230)); mk=Image.open(W+'maskable-512.png').resize((240,240)); c=Image.new('L',(240,240),0); ImageDraw.Draw(c).ellipse([0,0,239,239],fill=255); pv.paste(mk,(700,240),c)
pv.save('/home/user/wysbrand/out/final_preview.png')
print('ok')
