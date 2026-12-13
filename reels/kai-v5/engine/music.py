import numpy as np, json, sys
from scipy.signal import butter, sosfilt
from scipy.io import wavfile
sr=44100
cfg=json.load(open(sys.argv[1]))['CFG'] if len(sys.argv)>1 else None
cues=cfg['cues'] if cfg else {"s1":0,"s2":1.3,"s3":4.6,"s4":6.6,"s5":10.6,"s6":13.4,"end":14.8}
dur=cues['end']+0.3; N=int(dur*sr); out=np.zeros((N,2))
rng=np.random.default_rng(3)
def add(sig,t,gain=1.0,pan=0.0):
    i=int(t*sr); j=min(N,i+len(sig)); 
    if i>=N: return
    l=np.sqrt((1-pan)/2); r=np.sqrt((1+pan)/2)
    out[i:j,0]+=sig[:j-i]*gain*l*1.41; out[i:j,1]+=sig[:j-i]*gain*r*1.41
def env(n,a,d):
    t=np.arange(n)/sr; return np.minimum(1,t/max(a,1e-4))*np.exp(-t/d)
def kick():
    n=int(.4*sr); t=np.arange(n)/sr; f=45+90*np.exp(-t*28); ph=2*np.pi*np.cumsum(f)/sr
    return np.sin(ph)*env(n,.002,.16)
def bp(x,lo,hi): return sosfilt(butter(2,[lo,hi],btype='band',fs=sr,output='sos'),x)
def hp(x,f): return sosfilt(butter(2,f,btype='high',fs=sr,output='sos'),x)
def lp(x,f): return sosfilt(butter(2,f,btype='low',fs=sr,output='sos'),x)
def clap():
    n=int(.25*sr); x=bp(rng.standard_normal(n),900,4000)*env(n,.001,.07); return x*0.8
def hat():
    n=int(.06*sr); return hp(rng.standard_normal(n),7000)*env(n,.0005,.018)*0.5
def saw(f,n):
    t=np.arange(n)/sr; return 2*((t*f)%1)-1
def note(f,len_s,g=1,cut=900):
    n=int(len_s*sr); x=(saw(f,n)+saw(f*1.005,n))*0.5; x=lp(x,cut)*env(n,.005,len_s*0.6); return x*g
def pad(fs,len_s):
    n=int(len_s*sr); t=np.arange(n)/sr; x=sum(np.sin(2*np.pi*f*t)+0.3*np.sin(4*np.pi*f*t) for f in fs)/len(fs)
    e=np.minimum(1,t/0.25)*np.minimum(1,(len_s-t)/0.3); return x*e*0.18
def whoosh(len_s=0.6,rise=True):
    n=int(len_s*sr); x=rng.standard_normal(n); out_=np.zeros(n); 
    segs=12
    for k in range(segs):
        a=k*n//segs; b=(k+1)*n//segs; fc=(400+3600*(k/segs)) if rise else (4000-3600*(k/segs))
        out_[a:b]=bp(x[a:b],fc*0.7,fc*1.3)
    t=np.arange(n)/len_s/sr; e=np.sin(np.pi*np.clip(t,0,1))**2; return out_*e*0.5
def boom():
    n=int(1.2*sr); t=np.arange(n)/sr; return np.sin(2*np.pi*(38+30*np.exp(-t*6))*t)*env(n,.005,.45)*1.1
bpm=124; beat=60/bpm
# progression Am F C G (A minor, uplifting)
roots=[110.0,87.31,130.81,98.0]; chords=[[220,261.63,329.63],[174.61,220,261.63],[261.63,329.63,392],[196,246.94,293.66]]
t=0.0; bar=0
while t<dur-0.2:
    ci=bar%4
    in_wipe = cues['s3']<=t<cues['s4']
    add(pad(chords[ci],beat*4),t,0.9 if not in_wipe else 0.4)
    for b in range(4):
        tb=t+b*beat
        if tb>=dur-0.2: break
        wipe = cues['s3']<=tb<cues['s4']
        if not wipe:
            add(kick(),tb,0.9)
            if b%2==1: add(clap(),tb,0.55)
            for h in (0,0.5): add(hat(),tb+h*beat,0.35,pan=0.3 if h else -0.3)
            add(note(roots[ci],beat*0.45,0.5),tb); add(note(roots[ci],beat*0.4,0.35),tb+beat/2)
    t+=beat*4; bar+=1
# SFX at cues
add(boom(),cues['s1'],0.9); add(whoosh(0.5,False),0.0,0.6)
for k in ('s2','s4','s5'): add(whoosh(0.55,True),max(0,cues[k]-0.45),0.55)
add(boom(),cues['s3'],1.0); add(lp(rng.standard_normal(int(1.6*sr)),900)*env(int(1.6*sr),.3,.6)*0.6,cues['s3'],0.8)
add(whoosh(0.8,True),max(0,cues['s6']-0.75),0.7); add(boom(),cues['s6'],0.9)
# master: fade out, normalize to modest level (bed sits under VO)
fo=int(0.5*sr); out[-fo:]*=np.linspace(1,0,fo)[:,None]
out=np.tanh(out*1.2); out=out/np.max(np.abs(out))*0.5
wavfile.write("bed.wav",sr,(out*32767).astype(np.int16)); print("bed ok",dur)
