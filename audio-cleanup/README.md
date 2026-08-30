# Background-talker recovery

Tooling for the case where a recording contains a quiet, continuous talker in the
background buried under loud, close-up noise (kids, clatter, handling).

The usual "noise reduction" tools are the wrong shape for this: they assume the
loud thing is the signal. Here the loud thing is what you want *gone*, and the
target sits a few dB above the noise floor.

## Approach

`pipeline.py` works on the mono sum in the STFT domain, in four stages:

1. **Floor-referenced downward expansion.** Per frequency bin, track a slow
   percentile floor (25th, over a 4 s window). The distant talker lives near that
   floor; the foreground sits 15-20 dB above it. Anything above `thresh` dB over
   the local floor is pushed back toward it at `ratio`. Because the reference is
   per-bin and slow, this ducks the foreground without gating the bed.
2. **Reverb-tail subtraction.** A decaying peak-hold estimate of each bin's tail
   is subtracted. Peak-hold (not an accumulating sum) keeps the estimate bounded
   by the signal that produced it, so quiet passages are left alone.
3. **Intelligibility EQ.** -24 dB/oct below 110 Hz, -4 dB around 300 Hz (mud),
   +6..9 dB around 2.6 kHz (consonants), gentle rolloff above 7.5 kHz.
4. **Slow AGC**, then `finalize.py` normalises to -16 LUFS through a look-ahead
   limiter.

Gain is smoothed across ~3 bins and ~60 ms before it is applied, and clamped to
`max_cut`, so no band is ever gated to silence — that is what keeps it from
warbling.

## Usage

    python3 pipeline.py      # writes v1_gentle / v2_balanced / v3_aggressive .wav
    python3 finalize.py      # loudness-normalise + limit
    python3 verify.py        # per-band dynamic range and quiet-vs-loud balance

Input is expected at `src.wav`, 48 kHz.

## Measured effect on the sample recording

| | per-band p95-p10 | quiet-frame vs loud-frame balance |
|---|---|---|
| original | 17-19 dB | -12.0 dB |
| gentle | 11-12 dB | -5.3 dB |
| balanced | 10-11 dB | -4.3 dB |
| aggressive | 10-11 dB | -4.4 dB |

Balanced and aggressive have converged — past that point the expander is
flattening the target along with the foreground, so there is nothing further to
win with this technique.

## Limits

Both sources are speech in one reverberant room, and the stereo pair carries no
usable spatial cue (side channel 9 dB down, L/R coherence collapsing above
400 Hz), so there is no spatial or timbral axis to separate them on — only level
and continuity. This raises the background talker's *audibility*; it will not
make them clean, and it cannot recover words that the foreground fully masked.
A speaker-separation model would be the next step and needs network access to
model weights.
