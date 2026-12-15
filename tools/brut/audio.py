import numpy as np, json
from scipy.signal import butter, sosfilt
from scipy.io import wavfile
sp=json.load(open('shots.json')); sr=48000; D=sp['duration']; n=int(D*sr); out=np.zeros(n); rng=np.random.default_rng(3)
def bp(x,lo,hi): return sosfilt(butter(2,[lo,hi],'band',fs=sr,output='sos'),x)
def hp(x,f): return sosfilt(butter(2,f,'high',fs=sr,output='sos'),x)
bpm=120; beat=60/bpm
def add(i0,y):
    i1=min(n,i0+len(y)); out[i0:i1]+=y[:i1-i0]
# kick + hats, sparse in the intro, full from 4.3 s, cut at the end card
for b in range(int(D/beat)):
    t=b*beat
    if t>=13.0: break
    L=int(.35*sr); tt=np.arange(L)/sr
    if t>=4.3 or b%2==0:
        add(int(t*sr), .55*np.sin(2*np.pi*(48+90*np.exp(-tt*28))*tt)*np.exp(-tt*9))
    if t>=4.3:
        L2=int(.05*sr); add(int((t+beat/2)*sr), .12*hp(rng.standard_normal(L2),7000)*np.exp(-np.arange(L2)/sr*80))
# glitch burst on every cut
for s in sp['shots']:
    L=int(.12*sr); x=rng.standard_normal(L)*np.sign(np.sin(2*np.pi*55*np.arange(L)/sr))
    add(int(s['at']*sr), .22*bp(x,600,5000)*np.exp(-np.arange(L)/sr*18))
# tape hiss under the VHS shot
vs=[s for s in sp['shots'] if s['kind']=='vhs'][0]['at']; L=int(1.3*sr)
add(int(vs*sr), .05*hp(rng.standard_normal(L),2500))
# low drone + end hit
tt=np.arange(n)/sr; out+=.05*np.sin(2*np.pi*41.2*tt)*(tt<13)
i0=int(13.0*sr); L=n-i0; t2=np.arange(L)/sr
out[i0:]+=.5*np.sin(2*np.pi*(40+60*np.exp(-t2*15))*t2)*np.exp(-t2*2.2)
out/=np.abs(out).max(); out*=.89
wavfile.write('audio.wav',sr,np.stack([out,out],1).astype(np.float32))
