"""Pull a quiet, continuous background talker out from under loud close-up noise.

The recording is a single reverberant room: a distant talker sits just above the
noise floor while kids and clatter sit 15-20 dB above it in every band.  There is
no usable stereo cue (side channel is 9 dB down, coherence collapses above 400 Hz),
so everything here works on the mono sum in the STFT domain.

Four stages:
  1. floor-referenced downward expansion  - push loud bursts back toward the local
     per-band floor, where the distant talker lives
  2. reverb-tail subtraction              - the far talker is smeared by the room
  3. intelligibility EQ                   - drop rumble/mud, lift consonants
  4. slow AGC + loudness normalise        - park the quiet bed at an audible level
"""
import numpy as np, soundfile as sf
from scipy.signal import stft, istft
from scipy.ndimage import percentile_filter, uniform_filter1d

SR, NFFT, HOP = 48000, 2048, 512
FPS = SR / HOP


def _stft(x):
    return stft(x, SR, nperseg=NFFT, noverlap=NFFT - HOP, boundary='zeros')


def _istft(Z, n):
    return istft(Z, SR, nperseg=NFFT, noverlap=NFFT - HOP, boundary=True)[1][:n]


def smooth_gain(g_db, smooth_hz, smooth_ms):
    nf = max(1, int(round(smooth_hz / (SR / NFFT))))
    nt = max(1, int(round(smooth_ms / 1000 * FPS)))
    g_db = uniform_filter1d(g_db, nf, axis=0, mode='nearest')
    return uniform_filter1d(g_db, nt, axis=1, mode='nearest')


def duck_foreground(mag_db, ratio, thresh_db, floor_sec, floor_pct):
    """Downward expansion referenced to a slow per-bin percentile floor."""
    win = max(3, int(round(floor_sec * FPS)) | 1)
    fl = percentile_filter(mag_db, percentile=floor_pct, size=(1, win), mode='nearest')
    excess = mag_db - fl - thresh_db
    return np.where(excess > 0, -excess * (1.0 - 1.0 / ratio), 0.0)


def dereverb(mag, rt60=0.5, strength=0.7):
    """Subtract a decaying peak-hold estimate of each bin's reverb tail.

    The tail at frame t is what the recent peak in that bin has decayed to.
    Peak-hold (rather than an accumulating sum) keeps the estimate bounded by
    the signal that actually produced it, so quiet passages are left alone.
    """
    alpha = float(np.exp(-3.0 * np.log(10) / (rt60 * FPS)))
    tail = np.zeros_like(mag)
    hold = np.zeros(mag.shape[0])
    for t in range(mag.shape[1]):
        tail[:, t] = alpha * hold
        hold = np.maximum(alpha * hold, mag[:, t])
    est = np.maximum(mag - strength * tail, 0.15 * mag)
    return 20 * np.log10((est + 1e-12) / (mag + 1e-12))


def eq_curve(f, hp=110.0, mud_db=-4.0, presence_db=7.0):
    g = np.zeros_like(f)
    g += 24.0 * np.log2(np.maximum(f, 20.0) / hp).clip(max=0)       # high-pass skirt
    g += mud_db * np.exp(-0.5 * ((np.log2(np.maximum(f, 20) / 300)) / 0.7) ** 2)
    g += presence_db * np.exp(-0.5 * ((np.log2(np.maximum(f, 20) / 2600)) / 0.85) ** 2)
    g += -12.0 * np.log2(np.maximum(f, 20) / 7500).clip(min=0)      # low-pass skirt
    return g


def agc(y, target_db=-18.0, win_sec=1.5, max_gain_db=38.0):
    w = int(win_sec * SR)
    env = np.sqrt(uniform_filter1d(y.astype(np.float64) ** 2, w, mode='nearest') + 1e-12)
    g_db = np.clip(target_db - 20 * np.log10(env + 1e-12), -6.0, max_gain_db)
    g_db = uniform_filter1d(g_db, int(0.4 * SR), mode='nearest')
    return y * 10 ** (g_db / 20.0)


def limit(y, ceiling=0.89):
    peak = np.abs(y).max()
    if peak > ceiling:
        y = np.tanh(y / peak * 1.6) / np.tanh(1.6) * ceiling
    return y


def run(src, dst, *, ratio, thresh, floor_sec=4.0, floor_pct=25,
        derev=0.7, presence=7.0, target=-18.0, max_cut=30.0, agc_on=True):
    x, sr = sf.read(src, always_2d=True)
    assert sr == SR
    mono = x.mean(1)
    f, _, Z = _stft(mono)
    mag = np.abs(Z)
    mag_db = 20 * np.log10(mag + 1e-12)

    g = duck_foreground(mag_db, ratio, thresh, floor_sec, floor_pct)
    if derev > 0:
        g += dereverb(mag, strength=derev)
    g = np.maximum(g, -max_cut)               # never gate a band to silence
    g = smooth_gain(g, smooth_hz=3, smooth_ms=60)
    g += eq_curve(f, presence_db=presence)[:, None]

    y = _istft(Z * 10 ** (g / 20.0), len(mono))
    if agc_on:
        y = agc(y, target_db=target)
    y = limit(y)
    sf.write(dst, y.astype(np.float32), SR)
    rms = 20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-12)
    print(f'{dst}: rms {rms:.1f} dBFS  peak {np.abs(y).max():.2f}')


if __name__ == '__main__':
    run('src.wav', 'v1_gentle.wav',     ratio=3.0,  thresh=6, derev=0.35, presence=6, max_cut=18)
    run('src.wav', 'v2_balanced.wav',   ratio=6.0,  thresh=4, derev=0.55, presence=7, max_cut=26)
    run('src.wav', 'v3_aggressive.wav', ratio=12.0, thresh=2, derev=0.70, presence=9, max_cut=34)
