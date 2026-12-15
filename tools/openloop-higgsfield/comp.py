import os, sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
W,H,FPS=1080,1920,30; D=20.6; IMPACT=7.0; END=17.6
IV=(242,240,235); RED=(255,74,61)
IB='/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf'; IS='/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf'
NI='/home/claude/wrapped/fonts/Newsreader-500i.ttf'; MONO='/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
F=lambda p,s: ImageFont.truetype(p,s)
LINES=[(7.5,"Your attention","just got grabbed."),(10.0,"By a bullet and a melon","that don't exist."),
       (12.5,"Seven seconds. You stayed.","Your customers can too."),(15.0,"We build sites","that hold attention like this.")]
wm=Image.open('luxt-wordmark-ivory.png').convert('RGBA'); s=520/wm.width; wm=wm.resize((520,int(wm.height*s)))
# top shade so text reads
shade=np.ones((H,1,1),np.float32); e=760; shade[:e,0,0]=np.linspace(.35,1,e)**1.3
def fit(d,txt,path,size,maxw=900):
    f=F(path,size)
    while d.textlength(txt,font=f)>maxw: size-=4; f=F(path,size)
    return f
def ctext(d,y,txt,f,fill,alpha=255):
    w=d.textlength(txt,font=f); d.text(((W-w)/2,y),txt,font=f,fill=fill+(alpha,))
only=os.environ.get('STILLS'); idx=[int(float(x)*FPS) for x in only.split(',')] if only else range(int(D*FPS))
os.makedirs('out',exist_ok=True)
for i in idx:
    t=i/FPS; base=cv2.imread(f'base/f{min(i+1,618):05d}.jpg')
    # slow push on the held end + small shake at impact
    z=1+0.035*max(0,t-12.8)/4.8; sh=8*np.exp(-(t-IMPACT)*10)*np.sin(t*90) if t>=IMPACT else 0
    M=cv2.getRotationMatrix2D((W/2,H*.55),0,z); M[0,2]+=sh; M[1,2]+=sh*.6
    img=cv2.warpAffine(base,M,(W,H),borderMode=cv2.BORDER_REFLECT)
    img=(img.astype(np.float32)*shade).astype(np.uint8)
    if IMPACT<=t<IMPACT+0.08: img=cv2.addWeighted(img,.4,np.full_like(img,255),.6,0)  # flash
    pil=Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB)).convert('RGBA'); ov=Image.new('RGBA',(W,H)); d=ImageDraw.Draw(ov)
    # watching chip
    wt=f"watching {t:.1f}s"; f=F(MONO,30); tw=d.textlength(wt,font=f); x=(W-tw)/2+12
    d.ellipse([x-30,112,x-16,126],fill=RED+(255,)); d.text((x,104),wt,font=f,fill=IV+(200,))
    if t<IMPACT+0.4:
        a=int(255*min(1,max(0,(IMPACT+0.4-t)/0.4)))
        rem=max(0.0,IMPACT-t); col=RED if rem<=2 else IV
        ctext(d,190,"UNTIL IMPACT",F(MONO,30),IV,int(a*.75))
        ctext(d,240,f"{rem:05.2f}",F(MONO,150),col,a)
    cur=None
    for L in LINES:
        if t>=L[0]: cur=L
    if cur and t<END:
        a=min(1,(t-cur[0])/0.3); dy=int((1-a)*24)
        ctext(d,210+dy,cur[1],fit(d,cur[1],IS,52),IV,int(230*a))
        ctext(d,290+dy,cur[2],fit(d,cur[2],NI,120),RED if cur[0]==7.5 else IV,int(255*a))
    for (x0,y0,dx,dy) in [(60,90,1,1),(W-60,90,-1,1),(60,H-300,1,-1),(W-60,H-300,-1,-1)]:
        d.line([x0,y0,x0+36*dx,y0],fill=IV+(140,),width=2); d.line([x0,y0,x0,y0+36*dy],fill=IV+(140,),width=2)
    pil=Image.alpha_composite(pil,ov)
    if t>=END:
        e=min(1,(t-END)/0.45); card=Image.new('RGBA',(W,H),(7,6,15,int(255*e))); cd=ImageDraw.Draw(card)
        card.alpha_composite(Image.fromarray((np.array(wm)*[1,1,1,e]).astype(np.uint8)),((W-wm.width)//2,820))
        f=F(IS,42); cta="Comment BLUEPRINT"; tw=cd.textlength(cta,font=f); x0=(W-tw)/2-46
        cd.rounded_rectangle([x0,1040,x0+tw+92,1132],radius=46,outline=IV+(int(255*e),),width=3); cd.text(((W-tw)/2,1062),cta,font=f,fill=IV+(int(255*e),))
        pil=Image.alpha_composite(pil,card)
    pil.convert('RGB').save(f'out/f{i:05d}.jpg',quality=92)
