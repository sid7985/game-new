"""
Generate the 4 starter audio files for AI GameForge.

Built from raw Python (wave + numpy) so they are:
  - tiny (a few KB each)
  - deterministic (same bytes every run)
  - 100% original / CC0-equivalent (no third-party download)
  - valid 16-bit PCM .wav (loads in Three.js Audio AND Godot 4)

Run:  python /app/backend/godot_generator/gen_audio.py
"""

from __future__ import annotations
import math
import shutil
import struct
import wave
from pathlib import Path
from typing import List, Tuple

BACKEND_DIR = Path(__file__).parent.parent / "godot_assets" / "audio"
FRONTEND_DIR = Path("/app/frontend/public/assets/audio")
BACKEND_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_RATE = 22050


def _sine(freq: float, t: float) -> float:
    return math.sin(2 * math.pi * freq * t)


def _adsr(t: float, dur: float,
          a: float = 0.01, d: float = 0.05, s: float = 0.4, r: float = 0.1) -> float:
    """Simple ADSR envelope. All times in seconds."""
    if t < a:
        return t / a
    if t < a + d:
        return 1.0 - (1.0 - s) * ((t - a) / d)
    if t < dur - r:
        return s
    if t < dur:
        return s * (1.0 - (t - (dur - r)) / r)
    return 0.0


def _write_wav(path: Path, samples: List[float]) -> None:
    """Write a list of [-1..1] mono samples as 16-bit PCM .wav."""
    data = b"".join(
        struct.pack("<h", max(-32768, min(32767, int(round(s * 28000)))))
        for s in samples
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(data)


def gen_jump() -> List[float]:
    """A short upward chirp: 220 Hz -> 660 Hz over 200 ms."""
    dur = 0.2
    n = int(dur * SAMPLE_RATE)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 220 + (660 - 220) * (t / dur)
        out.append(_sine(freq, t) * _adsr(t, dur, a=0.005, d=0.03, s=0.6, r=0.08) * 0.7)
    return out


def gen_coin() -> List[float]:
    """Two-note arpeggio (E5 + G5) -- classic coin sound."""
    notes = [(659.25, 0.08), (783.99, 0.12)]
    out = []
    t_total = 0.0
    for freq, dur in notes:
        n = int(dur * SAMPLE_RATE)
        for i in range(n):
            t = i / SAMPLE_RATE
            out.append(_sine(freq, t) * _adsr(t, dur, a=0.005, d=0.02, s=0.7, r=0.06) * 0.6)
        t_total += dur
    return out


def gen_explosion() -> List[float]:
    """Lo-fi noise burst with a low rumble."""
    import random
    random.seed(42)  # determinism
    dur = 0.6
    n = int(dur * SAMPLE_RATE)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        noise = (random.random() * 2 - 1) * 0.8
        rumble = _sine(60, t) * 0.5 + _sine(120, t) * 0.25
        env = _adsr(t, dur, a=0.005, d=0.1, s=0.5, r=0.4)
        out.append((noise * 0.6 + rumble * 0.4) * env)
    return out


def gen_music_loop() -> List[float]:
    """A short 4-note loop (~2 s) -- C4, E4, G4, B4 with a soft envelope."""
    notes = [261.63, 329.63, 392.00, 493.88]
    note_dur = 0.45
    out = []
    for f in notes:
        n = int(note_dur * SAMPLE_RATE)
        for i in range(n):
            t = i / SAMPLE_RATE
            # square-ish via sine + half-amplitude 2nd harmonic
            s = _sine(f, t) * 0.45 + _sine(f * 2, t) * 0.15
            env = _adsr(t, note_dur, a=0.02, d=0.1, s=0.6, r=0.1)
            out.append(s * env * 0.55)
    return out


BUILDERS: List[Tuple[str, callable]] = [
    ("jump.wav", gen_jump),
    ("coin_pickup.wav", gen_coin),
    ("explosion.wav", gen_explosion),
    ("background_music.wav", gen_music_loop),
]


def main() -> None:
    print(f"Backend audio dir : {BACKEND_DIR}")
    print(f"Frontend audio dir: {FRONTEND_DIR}\n")
    for name, builder in BUILDERS:
        samples = builder()
        out = BACKEND_DIR / name
        _write_wav(out, samples)
        shutil.copyfile(out, FRONTEND_DIR / name)
        print(f"  + {name:<24}  {out.stat().st_size / 1024:6.1f} KB  ({len(samples)} samples)")
    print("\nDone.")


if __name__ == "__main__":
    main()
