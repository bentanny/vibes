"""Loudness-normalise and peak-limit the cleaned files for comfortable listening."""
import numpy as np, soundfile as sf, pyloudnorm as pyln
from scipy.ndimage import minimum_filter1d, uniform_filter1d

SR = 48000


def limiter(y, ceiling=0.95, attack_ms=5.0, release_ms=120.0):
    """Look-ahead limiter: smooth the required gain reduction, then apply it."""
    a = max(1, int(attack_ms / 1000 * SR))
    r = max(1, int(release_ms / 1000 * SR))
    need = np.minimum(1.0, ceiling / (np.abs(y) + 1e-9))
    g = minimum_filter1d(need, size=2 * a + 1, mode='nearest')   # look-ahead
    g = np.minimum(g, uniform_filter1d(g, r, mode='nearest'))    # smooth release
    g = uniform_filter1d(g, a, mode='nearest')
    return y * g


def finalize(src, dst, lufs=-16.0):
    y, sr = sf.read(src)
    assert sr == SR
    meter = pyln.Meter(SR)
    y = y * 10 ** ((lufs - meter.integrated_loudness(y)) / 20.0)
    y = limiter(y)
    sf.write(dst, y.astype(np.float32), SR)
    print(f'{dst}: {meter.integrated_loudness(y):.1f} LUFS  peak {np.abs(y).max():.3f}')


if __name__ == '__main__':
    for v in ['v1_gentle', 'v2_balanced', 'v3_aggressive']:
        finalize(f'{v}.wav', f'final_{v}.wav')
