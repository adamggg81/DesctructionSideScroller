"""Background music: a 16-bit-console style underground theme, synthesized in code.

No audio files ship with the game. The score below is rendered once into a WAV in
.cache/music/ and then loaded from there on later runs. The cache file's name holds a hash
of this module's source, so editing the score or the instruments re-renders it next launch.
The first render runs in a background thread, so the game starts at once and the music
fades in a few seconds later.

The sound aims at a Super Nintendo cartridge: small wavetable "samples" (string ensemble,
trumpet, pizzicato bass, timpani), a low sample rate, and the console's signature echo
with a darkening feedback filter.

Pure Python (no numpy), so the hot loops work on whole lists with map() and slices.
"""

import hashlib
import math
import random
import threading
import wave
from array import array
from itertools import repeat
from operator import add, mul
from pathlib import Path

import pygame

from .settings import MUSIC_FADE_IN, MUSIC_FADE_OUT, MUSIC_VOLUME

RATE = 22050
TEMPO = 85                      # beats per minute
BEAT = 60 / TEMPO
BARS = 16
BEATS_PER_BAR = 4
LOOP_SECONDS = BARS * BEATS_PER_BAR * BEAT

ECHO_DELAY_L = 0.230            # s; left and right differ a little for stereo width
ECHO_DELAY_R = 0.290
ECHO_FEEDBACK = 0.42
ECHO_MIX = 0.38

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "music"

TABLE_SIZE = 2048
MASK = TABLE_SIZE - 1
BLOCK = 32                      # samples per control-rate step (envelopes, vibrato)

# ===================================================================== score
# MIDI note numbers: 60 = middle C. The key is D minor.
# One chord per bar for the string ensemble, as a list of notes held the whole bar.
CHORDS = [
    [50, 57, 62, 65],           # 1  Dm         A section: line cliche over a D pedal
    [50, 57, 61, 65],           # 2  Dm(maj7)
    [50, 57, 60, 65],           # 3  Dm7
    [50, 57, 59, 65],           # 4  Dm6
    [46, 53, 62, 65],           # 5  Bb         trumpet call
    [43, 50, 58, 62],           # 6  Gm
    [51, 58, 63, 67],           # 7  Eb         (Neapolitan colour)
    [45, 52, 61, 64],           # 8  A
    [50, 57, 62, 65],           # 9  Dm         B section: main theme
    [46, 58, 62, 65],           # 10 Bb
    [43, 55, 58, 62],           # 11 Gm
    [45, 57, 61, 64],           # 12 A
    [43, 55, 58, 62, 70],       # 13 Gm
    [51, 55, 58, 63, 67],       # 14 Eb
    [45, 55, 61, 64, 70],       # 15 A7(b9)
    [45, 52, 57, 61, 64],       # 16 A
]
# Bass root per bar (pizzicato), low register.
ROOTS = [38, 38, 38, 38, 34, 31, 39, 33, 38, 34, 31, 33, 31, 39, 33, 33]
# Pizzicato pattern within a bar: (beat, semitones above the root).
PIZZ_PATTERN = [(0, 0), (1.5, 0), (2, 7), (3, 12), (3.5, 7)]

# Trumpet lines: (bar 1-16, beat in bar, beats long, note). Two trumpets.
TRUMPET_1 = [
    # bars 5-8: a distant call
    (5, 2, 0.5, 65), (5, 2.5, 0.5, 65), (5, 3, 1, 70),
    (6, 0, 2, 69), (6, 2, 2, 67),
    (7, 2, 0.5, 67), (7, 2.5, 0.5, 67), (7, 3, 1, 75),
    (8, 0, 1, 74), (8, 1, 3, 73),
    # bars 9-16: the theme
    (9, 0, 1.5, 74), (9, 1.5, 0.5, 69), (9, 2, 1, 74), (9, 3, 1, 76),
    (10, 0, 2, 77), (10, 2, 1, 76), (10, 3, 1, 74),
    (11, 0, 1.5, 74), (11, 1.5, 0.5, 70), (11, 2, 2, 67),
    (12, 0, 3, 69), (12, 3, 1, 73),
    (13, 0, 1.5, 74), (13, 1.5, 0.5, 70), (13, 2, 1, 74), (13, 3, 1, 79),
    (14, 0, 2, 79), (14, 2, 1, 77), (14, 3, 1, 75),
    (15, 0, 1, 74), (15, 1, 1, 73), (15, 2, 1, 70), (15, 3, 1, 67),
    (16, 0, 4, 69),
]
TRUMPET_2 = [   # harmony, a third or sixth under the theme's second half
    (13, 0, 2, 70), (13, 2, 2, 74),
    (14, 0, 2, 75), (14, 2, 1, 74), (14, 3, 1, 70),
    (15, 0, 2, 70), (15, 2, 2, 64),
    (16, 0, 4, 64),
]
# Timpani: (bar, beat, note). A roll leads back into bar 1.
TIMPANI = [(1, 0, 38), (5, 0, 34), (9, 0, 38), (12, 0, 33), (13, 0, 31)]
TIMPANI_ROLL = (16, 2, 2, 33)   # bar, start beat, beats long, note
DRIPS = 9                       # water drips scattered over the quiet first half


# ================================================================ synthesis
def midi_hz(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _table(harmonics: list[float]) -> list[float]:
    """One cycle of a waveform from harmonic amplitudes, normalised to peak 1."""
    two_pi = 2 * math.pi / TABLE_SIZE
    wave_ = [sum(a * math.sin(two_pi * i * (h + 1)) for h, a in enumerate(harmonics) if a)
             for i in range(TABLE_SIZE)]
    peak = max(abs(v) for v in wave_)
    return [v / peak for v in wave_]


SAW = _table([1 / n for n in range(1, 13)])                                  # strings
BRASS_DARK = _table([1, 0.55, 0.3, 0.16, 0.08, 0.04])                        # trumpet, soft
BRASS_BRIGHT = _table([1, 0.95, 0.85, 0.72, 0.58, 0.45, 0.33, 0.24, 0.16])  # trumpet, blaring
PLUCK = _table([1, 0.5, 0.22, 0.1, 0.05])                                    # pizzicato
SINE = _table([1])


def _envelope(n: int, attack: float, decay: float, sustain: float, release_at: int, release: float):
    """Amplitude at sample i: ADSR in seconds; release starts at sample release_at."""
    a, d, r = max(attack * RATE, 1), max(decay * RATE, 1), max(release * RATE, 1)

    def held(i: int) -> float:
        if i < a:
            return i / a
        if i < a + d:
            return 1 - (1 - sustain) * (i - a) / d
        return sustain

    lifted = held(release_at)   # release starts from wherever the note had got to

    def amp(i: int) -> float:
        if i < release_at:
            return held(i)
        return lifted * max(0.0, 1 - (i - release_at) / r)

    return amp


def _osc(tables, freq: float, n: int, amp, vibrato=None, blend=None, phase: float = 0.0) -> list[float]:
    """Wavetable oscillator. amp(i) and vibrato(i) (in cents) are read once per BLOCK and
    interpolated between. With two tables, blend(i) crossfades from the first to the second."""
    base_inc = freq * TABLE_SIZE / RATE
    out: list[float] = []
    t0 = tables[0]
    t1 = tables[1] if len(tables) > 1 else None
    a_now = amp(0)
    for start in range(0, n, BLOCK):
        size = min(BLOCK, n - start)
        a_next = amp(start + size)
        da = (a_next - a_now) / size
        inc = base_inc * (2 ** (vibrato(start) / 1200) if vibrato else 1)
        if t1 is None:
            out += [(a_now + da * k) * t0[int(phase + inc * k) & MASK] for k in range(size)]
        else:
            b = blend(start)
            w0, w1 = 1 - b, b
            idx = [int(phase + inc * k) & MASK for k in range(size)]
            out += [(a_now + da * k) * (w0 * t0[j] + w1 * t1[j]) for k, j in enumerate(idx)]
        phase = (phase + inc * size) % TABLE_SIZE
        a_now = a_next
    return out


def _vibrato(depth_cents: float, rate: float, delay: float = 0.0, fade: float = 0.3):
    def cents(i: int) -> float:
        t = i / RATE - delay
        if t <= 0:
            return 0.0
        return depth_cents * min(1.0, t / fade) * math.sin(2 * math.pi * rate * t)
    return cents


def strings(note: int, beats: float, rng: random.Random) -> list[float]:
    """Ensemble: three detuned saws, each with its own lazy vibrato. Slow bow attack."""
    held = int(beats * BEAT * RATE)
    n = held + int(0.5 * RATE)
    env = _envelope(n, 0.35, 0.4, 0.8, held, 0.5)
    out = [0.0] * n
    for detune in (-7, 0, 6):
        voice = _osc([SAW], midi_hz(note + detune / 100), n, env,
                     _vibrato(9, 4.6 + rng.random() * 1.2, 0.2, 0.6), phase=rng.random() * TABLE_SIZE)
        out = list(map(add, out, voice))
    return out


def trumpet(note: int, beats: float) -> list[float]:
    """Brass: quick attack that blooms from dark to bright, then settles; delayed vibrato."""
    held = int(beats * BEAT * RATE * 0.92)   # a little gap between notes, so repeats re-tongue
    n = held + int(0.12 * RATE)
    env = _envelope(n, 0.035, 0.25, 0.75, held, 0.12)
    bloom, settle = 0.06 * RATE, 0.4 * RATE

    def blend(i: int) -> float:
        if i < bloom:
            return 0.2 + 0.8 * i / bloom
        return max(0.55, 1 - 0.45 * (i - bloom) / settle)

    return _osc([BRASS_DARK, BRASS_BRIGHT], midi_hz(note), n, env, _vibrato(14, 5.5, 0.28, 0.3), blend)


def pizzicato(note: int) -> list[float]:
    n = int(0.55 * RATE)
    return _osc([PLUCK], midi_hz(note), n, _envelope(n, 0.004, 0.5, 0.0, n, 0.01))


def timpani(note: int, rng: random.Random, gain: float = 1.0) -> list[float]:
    """Low sine that drops slightly in pitch, plus a soft mallet thump of noise."""
    n = int(1.6 * RATE)
    tone = _osc([SINE], midi_hz(note), n, _envelope(n, 0.003, 1.5, 0.0, n, 0.01),
                lambda i: 40 * math.exp(-i / (0.05 * RATE)))
    overtone = _osc([SINE], midi_hz(note) * 1.5, n, _envelope(n, 0.003, 0.5, 0.0, n, 0.01))
    noise_len = int(0.05 * RATE)
    thump, last = [], 0.0
    for i in range(noise_len):   # low-passed noise
        last += 0.25 * (rng.uniform(-1, 1) - last)
        thump.append(last * (1 - i / noise_len) * 1.5)
    out = [gain * (t + 0.3 * o) for t, o in zip(tone, overtone)]
    out[:noise_len] = map(add, out[:noise_len], (gain * v for v in thump))
    return out


def drip(rng: random.Random) -> list[float]:
    """A water drop in the cave: a short sine that sweeps up in pitch."""
    n = int(0.12 * RATE)
    start_note = rng.uniform(86, 92)
    return _osc([SINE], midi_hz(start_note), n, _envelope(n, 0.002, 0.11, 0.0, n, 0.01),
                lambda i: 1500 * i / n)


# =================================================================== mixing
def _place(buf: list[float], sound: list[float], start_sec: float, gain: float):
    """Add a sound into the loop at a time, wrapping its tail around to the start."""
    length = len(buf)
    pos = int(start_sec * RATE) % length
    sound = [v * gain for v in sound] if gain != 1 else sound
    while sound:
        room = length - pos
        chunk, sound = sound[:room], sound[room:]
        buf[pos:pos + len(chunk)] = map(add, buf[pos:pos + len(chunk)], chunk)
        pos = 0


def _at(bar: int, beat: float) -> float:
    return ((bar - 1) * BEATS_PER_BAR + beat) * BEAT


def _echo(dry: list[float], delay_sec: float) -> list[float]:
    """The SNES-style echo: a feedback delay whose repeats get darker each time round
    (a two-tap average stands in for the console's FIR filter). It runs over the loop twice
    and keeps the second pass, so the echo tail carries across the loop point."""
    d = int(delay_sec * RATE)
    length = len(dry)
    src = dry + dry
    wet = [0.0] * (2 * length)   # wet[i] = src[i-d] + feedback * (filtered wet[i-d])
    g = ECHO_FEEDBACK / 2
    for start in range(d + 1, 2 * length, d):
        end = min(start + d, 2 * length)
        wet[start:end] = map(lambda x, p, q: x + g * (p + q),
                             src[start - d:end - d], wet[start - d:end - d], wet[start - d - 1:end - d - 1])
    return wet[length:]


def render() -> tuple[list[float], list[float]]:
    rng = random.Random(1994)
    length = int(LOOP_SECONDS * RATE)
    dry = [0.0] * length

    # strings: tie notes that carry over into the next bar so the bow doesn't restart
    held: dict[int, int] = {}   # note -> bar it started
    for bar in range(1, BARS + 2):
        chord = set(CHORDS[bar - 1]) if bar <= BARS else set()
        for note in list(held):
            if note not in chord:
                start = held.pop(note)
                _place(dry, strings(note, (bar - start) * BEATS_PER_BAR, rng), _at(start, 0), 0.075)
        for note in chord:
            held.setdefault(note, bar)

    pizz_cache: dict[int, list[float]] = {}
    for bar, root in enumerate(ROOTS, start=1):
        for beat, step in PIZZ_PATTERN:
            note = root + step
            if note not in pizz_cache:
                pizz_cache[note] = pizzicato(note)
            accent = 1.0 if beat == 0 else 0.7
            _place(dry, pizz_cache[note], _at(bar, beat), 0.32 * accent)

    for line, gain in ((TRUMPET_1, 0.36), (TRUMPET_2, 0.22)):
        for bar, beat, beats, note in line:
            _place(dry, trumpet(note, beats), _at(bar, beat), gain)

    for bar, beat, note in TIMPANI:
        _place(dry, timpani(note, rng), _at(bar, beat), 0.30)
    bar, beat, beats, note = TIMPANI_ROLL
    hits = int(beats * 6)                      # sextuplet roll, swelling
    for k in range(hits):
        _place(dry, timpani(note, rng, 0.35 + 0.65 * k / hits), _at(bar, beat + k * beats / hits), 0.24)

    for _ in range(DRIPS):
        _place(dry, drip(rng), _at(1, rng.uniform(0, 8 * BEATS_PER_BAR)), 0.10)

    echo_l, echo_r = _echo(dry, ECHO_DELAY_L), _echo(dry, ECHO_DELAY_R)
    left = list(map(add, dry, map(mul, echo_l, repeat(ECHO_MIX))))
    right = list(map(add, dry, map(mul, echo_r, repeat(ECHO_MIX))))
    return left, right


def write_wav(path: Path, left: list[float], right: list[float]):
    peak = max(max(map(abs, left)), max(map(abs, right))) or 1.0
    scale = 32767 * 0.89 / peak
    frames = [0] * (2 * len(left))
    frames[0::2] = (int(v * scale) for v in left)
    frames[1::2] = (int(v * scale) for v in right)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(array("h", frames).tobytes())
    tmp.replace(path)


def cache_path() -> Path:
    digest = hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:10]
    return CACHE_DIR / f"underground_{digest}.wav"


def render_to_cache(path: Path):
    for old in CACHE_DIR.glob("underground_*.wav"):   # renders of older versions of the score
        old.unlink(missing_ok=True)
    write_wav(path, *render())


# ================================================================= playback
class Music:
    """Starts the theme looping as soon as its WAV is ready. Call update() every frame.
    stop() silences it (when the player dies) and restart() plays it again from the top."""

    def __init__(self):
        self.sound: pygame.mixer.Sound | None = None
        self.channel: pygame.mixer.Channel | None = None
        self.muted = False
        self.stopped = False        # stop() called: don't start, even once the render is ready
        self.path = cache_path()
        self._thread: threading.Thread | None = None
        self.enabled = pygame.mixer.get_init() is not None
        if not self.enabled:
            return
        if not self.path.exists():
            self._thread = threading.Thread(target=self._render_to_cache, daemon=True)
            self._thread.start()

    def _render_to_cache(self):
        render_to_cache(self.path)

    def update(self):
        if not self.enabled or self.sound is not None or self.stopped:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        try:
            self.sound = pygame.mixer.Sound(str(self.path))
        except (pygame.error, FileNotFoundError):
            self.enabled = False    # the render failed; play on in silence
            return
        self._play()

    def _play(self):
        self.sound.set_volume(0 if self.muted else MUSIC_VOLUME)
        self.channel = self.sound.play(loops=-1, fade_ms=int(MUSIC_FADE_IN * 1000))

    def stop(self):
        """Fade the theme out. Safe to call every frame."""
        if self.stopped:
            return
        self.stopped = True
        if self.sound is not None:
            self.sound.fadeout(int(MUSIC_FADE_OUT * 1000))

    def restart(self):
        """Play the theme again from the start (or let update() start it once it's ready)."""
        self.stopped = False
        if self.sound is not None:
            self.sound.stop()
            self._play()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.sound is not None:
            self.sound.set_volume(0 if self.muted else MUSIC_VOLUME)


if __name__ == "__main__":   # render and save without starting the game: py -m game.music
    import time
    t = time.perf_counter()
    path = cache_path()
    render_to_cache(path)
    print(f"wrote {path} in {time.perf_counter() - t:.1f}s")
