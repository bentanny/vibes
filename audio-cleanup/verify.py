import numpy as np, soundfile as sf
from scipy.signal import stft
files=['src.wav','v1_gentle.wav','v2_balanced.wav','v3_aggressive.wav']
print(f"{'file':18s} {'LRA-ish p95-p10 (dB) by band':>10s}")
for fn in files:
    x,sr=sf.read(fn,always_2d=True); m=x.mean(1)
    f,t,Z=stft(m,sr,nperseg=1024,noverlap=512); S=np.abs(Z)
    out=[]
    for lo,hi in [(150,400),(400,900),(900,2000),(2000,4000)]:
        sel=(f>=lo)&(f<hi); e=20*np.log10(S[sel].sum(0)+1e-12)
        out.append(np.percentile(e,95)-np.percentile(e,10))
    tot=20*np.log10(S.sum(0)+1e-12)
    print(f"{fn:18s} " + " ".join(f"{v:5.1f}" for v in out) + f"   overall {np.percentile(tot,95)-np.percentile(tot,10):5.1f}")
# how much did the quiet frames get lifted relative to loud ones?
ref,_=sf.read('src.wav',always_2d=True); ref=ref.mean(1)
_,_,Zr=stft(ref,48000,nperseg=1024,noverlap=512); er=20*np.log10(np.abs(Zr).sum(0)+1e-12)
quiet=er<np.percentile(er,25); loud=er>np.percentile(er,90)
print('\nquiet-frame vs loud-frame balance (higher = background more forward):')
for fn in files:
    x,_=sf.read(fn,always_2d=True); m=x.mean(1)
    _,_,Z=stft(m,48000,nperseg=1024,noverlap=512); e=20*np.log10(np.abs(Z).sum(0)+1e-12)
    n=min(len(e),len(er))
    print(f"  {fn:18s} {e[:n][quiet[:n]].mean()-e[:n][loud[:n]].mean():6.1f} dB")
