"""Sound effects, synthesized at startup in the same 16-bit-console style as the music.

Each effect is a few hundred milliseconds of samples built from noise, filters and
oscillators, so the whole set renders in well under a second and needs no files. Each one
gets a few slightly different variants, picked at random, so repeats don't sound
machine-gunned. Effects with a position are panned left/right by where they are on screen
and get quieter with distance from the player.

Fire is the exception: one crackling loop, whose volume follows how much is burning nearby.
"""

import io
import math
import random
import wave
from array import array

import pygame

from .settings import FIRE_SOUND_TILES, SCREEN_WIDTH, SFX_HEARING_RANGE, SFX_VOLUME

RATE = 22050
VARIANTS = 3
CHANNELS = 16                   # mixer channels, so overlapping blasts don't cut each other off
CRACKLE_CHANNEL = 0             # kept free for the fire loop
CRACKLE_LOUDNESS = 1         # balances it against the EFFECTS
CRACKLE_FADE = 0.25             # s it takes to follow a change in the fire, so it never starts or stops with a click


# ================================================================ building blocks
def _noise(n: int, rng: random.Random) -> list[float]:
    return [rng.uniform(-1, 1) for _ in range(n)]


def _bandpass(src: list[float], cutoff, q: float = 1.0) -> list[float]:
    """State-variable filter, band-pass output. cutoff(i) gives Hz at sample i."""
    low = band = 0.0
    damp = 1 / q
    out = []
    for i, x in enumerate(src):
        f = 2 * math.sin(math.pi * min(cutoff(i), RATE / 6) / RATE)
        high = x - low - damp * band
        band += f * high
        low += f * band
        out.append(band)
    return out


def _lowpass(src: list[float], cutoff) -> list[float]:
    """One-pole low-pass. cutoff(i) gives Hz at sample i."""
    out, y = [], 0.0
    for i, x in enumerate(src):
        a = 1 - math.exp(-2 * math.pi * cutoff(i) / RATE)
        y += a * (x - y)
        out.append(y)
    return out


def _sweep(n: int, f0: float, f1: float, shape) -> list[float]:
    """Oscillator gliding exponentially from f0 to f1 Hz. shape(phase 0-1) -> sample."""
    out, phase = [], 0.0
    for i in range(n):
        f = f0 * (f1 / f0) ** (i / n)
        phase = (phase + f / RATE) % 1.0
        out.append(shape(phase))
    return out


def _env(n: int, attack: float, decay_power: float = 1.0) -> list[float]:
    """Linear attack over `attack` seconds, then a decay to silence at sample n."""
    a = max(1, int(attack * RATE))
    return [i / a if i < a else (1 - (i - a) / (n - a)) ** decay_power for i in range(n)]


def _crush(src: list[float], hold: int) -> list[float]:
    """Sample-and-hold: the crunchy low-rate grit of an old sound chip."""
    return [src[i - i % hold] for i in range(len(src))]


def _triangle(p: float) -> float:
    return 4 * abs(p - 0.5) - 1


def _square(p: float) -> float:
    return 1.0 if p < 0.5 else -1.0


# ======================================================================= effects
def strike(rng: random.Random) -> list[float]:
    """Sword swing: a band of noise sweeping down fast (the whoosh), with a faint ring."""
    n = int(0.16 * RATE)
    top = rng.uniform(4200, 5200)
    whoosh = _bandpass(_noise(n, rng), lambda i: top * (0.25 + 0.75 * (1 - i / n) ** 2), q=2.5)
    ring_hz = rng.uniform(2300, 2600)
    ring = _sweep(n, ring_hz, ring_hz * 0.97, lambda p: math.sin(2 * math.pi * p))
    env = _env(n, 0.012, 2.0)
    return [e * (1.6 * w + 0.12 * r) for e, w, r in zip(env, whoosh, ring)]


def explosion(rng: random.Random) -> list[float]:
    """Boom: a sub thump that drops in pitch, under noise whose brightness dies away."""
    n = int(1.1 * RATE)
    rumble = _lowpass(_noise(n, rng), lambda i: 2600 * math.exp(-i / (0.12 * RATE)) + 160)
    thump = _sweep(n, rng.uniform(95, 115), 32, lambda p: math.sin(2 * math.pi * p))
    thump_env = [math.exp(-i / (0.18 * RATE)) for i in range(n)]
    env = _env(n, 0.004, 2.2)
    mixed = [e * (1.8 * r + 0.9 * t * te) for e, r, t, te in zip(env, rumble, thump, thump_env)]
    return _crush(mixed, 2)


def arrow(rng: random.Random) -> list[float]:
    """Bow release: a plucked string (Karplus-Strong) twang, then a short airy hiss."""
    n = int(0.32 * RATE)
    period = int(RATE / rng.uniform(150, 175))
    buf = _noise(period, rng)
    twang = []
    for i in range(n):
        j = i % period
        sample = buf[j]
        buf[j] = 0.497 * (sample + buf[(j + 1) % period])   # averaging = the string's damping
        twang.append(sample)
    twang = _lowpass(twang, lambda i: 2400)
    hiss_n = int(0.12 * RATE)
    hiss = _bandpass(_noise(hiss_n, rng), lambda i: 3000 + 2500 * i / hiss_n, q=1.5)
    hiss_env = _env(hiss_n, 0.03, 1.5)
    out = [t * (1 - i / n) for i, t in enumerate(twang)]
    for i in range(hiss_n):
        out[i] += 0.5 * hiss[i] * hiss_env[i]
    return out


def jump(rng: random.Random) -> list[float]:
    """A soft, quick upward chirp: a rounded square wave gliding up an octave."""
    n = int(0.11 * RATE)
    f0 = rng.uniform(250, 280)
    tone = _sweep(n, f0, f0 * 2.1, lambda p: 0.6 * _square(p) + 0.4 * _triangle(p))
    tone = _lowpass(tone, lambda i: 1800)
    env = _env(n, 0.006, 1.6)
    return [e * t for e, t in zip(env, tone)]


def player_hurt(rng: random.Random) -> list[float]:
    """Taking a hit: a sharp noise smack, then a square-wave yelp that wobbles and falls."""
    n = int(0.18 * RATE)
    f0 = rng.uniform(560, 620)
    out, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        f = f0 * (0.32 ** (i / n)) * (1 + 0.06 * math.sin(2 * math.pi * 28 * t))  # falling, shaky
        phase = (phase + f / RATE) % 1.0
        out.append(0.7 * _square(phase) + 0.3 * _triangle(phase))
    out = _lowpass(out, lambda i: 2600)
    env = _env(n, 0.004, 1.8)
    smack_n = int(0.035 * RATE)
    smack = _lowpass(_noise(smack_n, rng), lambda i: 3500)
    out = [e * v for e, v in zip(env, out)]
    for i in range(smack_n):
        out[i] += 1.3 * smack[i] * (1 - i / smack_n)
    return out


def enemy_hurt(rng: random.Random) -> list[float]:
    """Landing a hit: a short crunchy thwack (noise burst over a quick dropping thump)."""
    n = int(0.17 * RATE)
    crack = _lowpass(_noise(n, rng), lambda i: 4000 * math.exp(-i / (0.025 * RATE)) + 400)
    thump = _sweep(n, rng.uniform(210, 240), 70, lambda p: _triangle(p))
    env = _env(n, 0.002, 2.5)
    mixed = [e * (1.4 * c + 0.8 * t) for e, c, t in zip(env, crack, thump)]
    return _crush(mixed, 3)


def boulder(rng: random.Random) -> list[float]:
    """A boulder slamming into something: a deep knock with a crumble of gravel after it."""
    n = int(0.35 * RATE)
    gravel = _lowpass(_noise(n, rng), lambda i: 1500 * math.exp(-i / (0.06 * RATE)) + 220)
    knock = _sweep(n, rng.uniform(120, 145), 45, lambda p: math.sin(2 * math.pi * p))
    env = _env(n, 0.002, 2.6)
    return _crush([e * (1.5 * g + 1.0 * k) for e, g, k in zip(env, gravel, knock)], 2)


def cannon(rng: random.Random) -> list[float]:
    """A cannon firing: a hard crack over a short, punchy boom, tighter than an explosion."""
    n = int(0.5 * RATE)
    blast = _lowpass(_noise(n, rng), lambda i: 3800 * math.exp(-i / (0.05 * RATE)) + 180)
    boom = _sweep(n, rng.uniform(150, 175), 38, lambda p: math.sin(2 * math.pi * p))
    env = _env(n, 0.002, 3.0)
    return _crush([e * (1.5 * b + 1.1 * t) for e, b, t in zip(env, blast, boom)], 2)


def fuse(rng: random.Random) -> list[float]:
    """Striking a match: a gritty scratch, the flare catching with a soft whoosh, and a
    few crackles as it settles."""
    n = int(0.5 * RATE)
    out = [0.0] * n
    # the scratch: a few rough rasps of bright noise in quick succession
    scratch_n = int(0.09 * RATE)
    rasp = _bandpass(_noise(scratch_n, rng), lambda i: 3200 + 1800 * i / scratch_n, q=1.2)
    for i in range(scratch_n):
        grit = 0.4 + 0.6 * abs(math.sin(math.pi * 3.5 * i / scratch_n))   # 3-4 bursts
        out[i] += 1.2 * rasp[i] * grit * (rng.random() * 0.5 + 0.5)
    # the flare: noise that swells up from dark to brighter, then fades
    flare_start = int(0.06 * RATE)
    flare_n = n - flare_start
    flare = _bandpass(_noise(flare_n, rng),
                      lambda i: 500 + 1700 * min(1.0, i / (0.08 * RATE)) * (1 - 0.5 * i / flare_n), q=0.8)
    for i in range(flare_n):
        t = i / flare_n
        swell = min(1.0, i / (0.05 * RATE)) * (1 - t) ** 1.6
        out[flare_start + i] += 0.9 * flare[i] * swell
    # crackles: tiny clicks scattered through the flare
    for _ in range(7):
        at = rng.randint(flare_start, n - 60)
        size = rng.uniform(0.3, 0.7) * (1 - at / n)
        for k in range(40):
            out[at + k] += size * rng.uniform(-1, 1) * (1 - k / 40)
    return out


def bat(rng: random.Random) -> list[float]:
    """A bat waking up: three quick, high squeaks, each a tiny chirp that bends down."""
    n = int(0.24 * RATE)
    out = [0.0] * n
    for k in range(3):
        start = int((0.065 * k + rng.uniform(0, 0.01)) * RATE)
        chirp_n = int(0.045 * RATE)
        f0 = rng.uniform(2300, 2700) * (1 - 0.06 * k)
        chirp = _sweep(chirp_n, f0, f0 * 0.6, lambda p: 0.5 * _square(p) + 0.5 * _triangle(p))
        env = _env(chirp_n, 0.003, 1.4)
        for i in range(chirp_n):
            if start + i < n:
                out[start + i] += env[i] * chirp[i]
    return _lowpass(out, lambda i: 4500)


def croak(rng: random.Random) -> list[float]:
    """A frog's "rib-bit": two short throaty buzzes, the second higher and bending up."""
    pitch = rng.uniform(0.9, 1.12)
    out = []
    #  seconds, buzz Hz start/end, throat resonance Hz start/end, loudness
    for length, f0, f1, r0, r1, loud in ((0.10, 105, 90, 520, 640, 0.75), (0.13, 120, 175, 700, 1250, 1.0)):
        n = int(length * RATE)
        buzz = _sweep(n, f0 * pitch, f1 * pitch, lambda p: 1 - 2 * p)
        throat = _bandpass(buzz, lambda i: pitch * (r0 + (r1 - r0) * i / n), q=4)
        env = _env(n, 0.012, 1.2)
        # A fast flutter in loudness gives it the croaky rattle
        out += [loud * env[i] * (0.65 + 0.35 * math.sin(2 * math.pi * 42 * i / RATE)) * throat[i] for i in range(n)]
        out += [0.0] * int(0.025 * RATE)
    return _lowpass(out, lambda i: 3500)


def throw(rng: random.Random) -> list[float]:
    """A miner's throw: a soft, low whoosh that swells and dies away."""
    n = int(0.2 * RATE)
    peak = rng.uniform(900, 1100)
    whoosh = _bandpass(_noise(n, rng), lambda i: 350 + peak * math.sin(math.pi * i / n), q=1.3)
    return [s * math.sin(math.pi * i / n) ** 1.5 for i, s in enumerate(whoosh)]


def crackle(rng: random.Random) -> list[float]:
    """Burning wood, as a seamless loop: a low, wavering roar under scattered snaps, with the odd
    loud pop. The end is blended into the start, and snaps near the end wrap round to it."""
    n, blend = int(6.0 * RATE), int(0.4 * RATE)
    roar = _lowpass(_lowpass(_noise(n + blend, rng), lambda i: 420), lambda i: 420)
    for i in range(blend):  # equal-power, as the two ends are unrelated noise
        t = i / blend * math.pi / 2
        roar[i] = roar[i] * math.sin(t) + roar[n + i] * math.cos(t)
    turn = 2 * math.pi / n  # the wavering repeats a whole number of times per loop
    out = [0.55 * roar[i] * (1 + 0.3 * math.sin(5 * turn * i) + 0.2 * math.sin(13 * turn * i)) for i in range(n)]

    def snap(at: int, size: float, seconds: float, hz: float):
        length = int(seconds * RATE)
        burst = _bandpass(_noise(length, rng), lambda i: hz, q=1.5)
        for i, s in enumerate(burst):
            out[(at + i) % n] += size * s * (1 - i / length) ** 3

    for _ in range(26):  # snaps come in little flurries
        at = rng.randrange(n)
        for _ in range(rng.randint(1, 6)):
            snap(at, rng.uniform(0.12, 0.5), rng.uniform(0.004, 0.014), rng.uniform(1500, 3400))
            at += int(rng.uniform(0.01, 0.09) * RATE)
    for _ in range(6):  # pops
        snap(rng.randrange(n), rng.uniform(0.7, 1.0), rng.uniform(0.025, 0.045), rng.uniform(700, 1300))
    return out


# (builder, loudness): loudness balances the effects against each other
EFFECTS = {
    "strike": (strike, 0.45),
    "explosion": (explosion, 1.0),
    "arrow": (arrow, 0.55),
    "jump": (jump, 0.16),
    "player_hurt": (player_hurt, 0.5),
    "enemy_hurt": (enemy_hurt, 0.5),
    "fuse": (fuse, 0.4),
    "boulder": (boulder, 0.55),
    "cannon": (cannon, 0.7),
    "bat": (bat, 0.3),
    "croak": (croak, 0.4),
    "throw": (throw, 0.35),
}


def _to_sound(samples: list[float], gain: float) -> pygame.mixer.Sound:
    peak = max(map(abs, samples)) or 1.0
    scale = 32767 * gain / peak
    pcm = array("h", (int(v * scale) for v in samples))
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(pcm.tobytes())
    data.seek(0)
    return pygame.mixer.Sound(file=data)   # loading as a WAV converts it to the mixer's format


# ======================================================================= playback
class Sfx:
    def __init__(self):
        self.sounds: dict[str, list[pygame.mixer.Sound]] = {}
        self.enabled = pygame.mixer.get_init() is not None
        if not self.enabled:
            return
        pygame.mixer.set_num_channels(max(CHANNELS, pygame.mixer.get_num_channels()))
        pygame.mixer.set_reserved(CRACKLE_CHANNEL + 1)  # Sound.play() never picks it
        self.crackle = _to_sound(crackle(random.Random(11)), CRACKLE_LOUDNESS)
        self.crackle_volume, self.crackle_pan = 0.0, 0.5
        rng = random.Random(7)
        for name, (build, gain) in EFFECTS.items():
            self.sounds[name] = [_to_sound(build(rng), gain) for _ in range(VARIANTS)]

    def play(self, name: str, where: pygame.Vector2 | None = None,
             listener: pygame.Vector2 | None = None, camera_x: float = 0.0):
        """Play an effect. With `where` (world px) and `listener` (the player's position),
        it fades with distance and is panned by its x on screen."""
        if not self.enabled:
            return
        volume, pan = SFX_VOLUME, 0.5
        if where is not None and listener is not None:
            distance = where.distance_to(listener) / SFX_HEARING_RANGE
            if distance >= 1:
                return
            volume *= (1 - distance) ** 1.5
            pan = min(1.0, max(0.0, (where.x - camera_x) / SCREEN_WIDTH))
        channel = random.choice(self.sounds[name]).play()
        if channel is not None:
            self._set_volume(channel, volume, pan)

    @staticmethod
    def _set_volume(channel: pygame.mixer.Channel, volume: float, pan: float):
        # equal-power pan: centre is not quieter than the sides
        channel.set_volume(volume * math.cos(pan * math.pi / 2) * 1.41,
                           volume * math.sin(pan * math.pi / 2) * 1.41)

    def update_crackle(self, dt: float, fires: list[tuple[pygame.Vector2, float]], listener: pygame.Vector2,
                       camera_x: float):
        """Fade the fire loop toward what's burning. `fires` is (world position, strength 0-1) for each
        burning tile; the sound is panned to where most of what you hear is."""
        if not self.enabled:
            return
        heard = across = 0.0
        for where, strength in fires:
            distance = where.distance_to(listener) / SFX_HEARING_RANGE
            if distance < 1:
                loudness = strength * (1 - distance) ** 3
                heard += loudness
                across += loudness * min(1.0, max(0.0, (where.x - camera_x) / SCREEN_WIDTH))
        # The square root makes even one tile audible, and each one more matter less
        target = SFX_VOLUME * min(1.0, math.sqrt(heard / FIRE_SOUND_TILES))
        step = min(1.0, dt / CRACKLE_FADE)
        channel = pygame.mixer.Channel(CRACKLE_CHANNEL)
        playing = channel.get_busy()
        if heard:
            pan = across / heard
            self.crackle_pan = self.crackle_pan + (pan - self.crackle_pan) * step if playing else pan
        self.crackle_volume += (target - self.crackle_volume) * step
        if self.crackle_volume < 0.004 and not target:
            self.crackle_volume = 0.0
            if playing:
                channel.stop()
            return
        if not playing:
            channel.play(self.crackle, loops=-1, fade_ms=60)
        self._set_volume(channel, self.crackle_volume, self.crackle_pan)
