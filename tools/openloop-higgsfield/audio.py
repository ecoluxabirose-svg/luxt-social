import numpy as np, json
from scipy.signal import butter, sosfilt
from scipy.io import wavfile
ep=json.load(open('episode.json')); sr=48000; D=ep['duration']; n=int(D*sr); t=np.arange(n)/sr
rng=np.random.default_rng(7); out=np.zeros(n)
def bp(x,lo,hi): return sosfilt(butter(2,[lo,hi],'band',fs=sr,output='sos'),x)
def lp(x,f): return sosfilt(butter(2,f,'low',fs=sr,output='sos'),x)
# room tone
out+=lp(rng.standard_normal(n),400)*0.006
RING=1.4; BUZZ=.75; end=ep['end_at']
k=0
while k*RING<end:
    s=k*RING; i0=int(s*sr); L=int(BUZZ*sr); i1=min(n,i0+L); tt=np.arange(i1-i0)/sr
    env=np.minimum(1,tt/.02)*np.minimum(1,(BUZZ-tt)/.04)
    motor=np.sign(np.sin(2*np.pi*172*tt))*0.5+np.sin(2*np.pi*172*tt)*0.5
    motor=lp(motor,900)*(0.75+0.25*np.sin(2*np.pi*26*tt))
    rattle=bp(rng.standard_normal(i1-i0),1800,4200)*(0.5+0.5*np.sign(np.sin(2*np.pi*86*tt)))
    g=0.0
    out[i0:i1]+=g*env*(motor+0.25*rattle)
    if s<ep['loop_end']:
        L2=int(.05*sr); tk=np.arange(L2)/sr
        pass
    k+=1
# heartbeat accelerating to the freeze, then silence
tb=0.25; iv=1.0
while tb<ep['loop_end']-.1:
    for off,g in ((0,.30),(.16,.2)):
        i0=int((tb+off)*sr); L=int(.25*sr); tt=np.arange(L)/sr
        if i0+L<n: out[i0:i0+L]+=g*np.sin(2*np.pi*(52+20*np.exp(-tt*30))*tt)*np.exp(-tt*16)
    iv=max(.34, iv*0.86); tb+=iv
# rising tension tone 2.5 -> loop_end
i0=int(2.5*sr); i1=int(ep['loop_end']*sr); tt=np.arange(i1-i0)/sr; T=tt[-1]
f=220+260*(tt/T)**2; ph=2*np.pi*np.cumsum(f)/sr
out[i0:i1]+=0.035*(tt/T)**1.5*(np.sin(ph)+0.4*np.sin(2*ph))
# hard silence at the freeze
s0=int((ep['loop_end']-.02)*sr); s1=int((ep['loop_end']+.42)*sr); out[s0:s1]*=0
# the press: glass tap + low thump
i0=int(ep['loop_end']*sr); L=int(.5*sr); tt=np.arange(L)/sr
L=int(2.5*sr); tt=np.arange(L)/sr; nz=rng.standard_normal(L)
out[i0:i0+L]+=0.9*np.sin(2*np.pi*(38+90*np.exp(-tt*18))*tt)*np.exp(-tt*2.5)+0.35*bp(nz,1500,9000)*np.exp(-tt*30)+0.25*bp(nz,200,1800)*np.exp(-tt*3)
# whooshes
def whoosh(at,dur,up=True,g=.18):
    i0=int(at*sr); L=int(dur*sr); x=rng.standard_normal(L); tt=np.arange(L)/sr
    f=np.linspace(300,3000,L) if up else np.linspace(3000,300,L)
    y=np.zeros(L); seg=2400
    for a in range(0,L,seg):
        b=min(L,a+seg); fc=f[a]; y[a:b]=bp(x[a:b],fc*0.6,min(fc*1.6,sr/2-100))
    env=np.sin(np.pi*tt/dur)**2
    out[i0:i0+L]+=g*y*env
wl=[l for l in ep['lines'] if l.get('wire')][0]['at']
whoosh(wl-.35,.5,True); whoosh(wl+2.25,.45,False,.12); whoosh(end-.4,.55,True,.14)
# soft hit on each text line
for l in ep['lines']:
    i0=int(l['at']*sr); L=int(.6*sr); tt=np.arange(L)/sr
    out[i0:i0+L]+=0.07*np.sin(2*np.pi*98*tt)*np.exp(-tt*7)
# end chime
i0=int(end*sr); L=n-i0; tt=np.arange(L)/sr
out[i0:]+=0.09*(np.sin(2*np.pi*523.25*tt)+0.5*np.sin(2*np.pi*784*tt)+0.25*np.sin(2*np.pi*1046.5*tt))*np.exp(-tt*1.6)
out/=max(1e-9,np.abs(out).max()); out*=0.89
wavfile.write('sfx.wav',sr,np.stack([out,out],1).astype(np.float32))
print('ok',D)
