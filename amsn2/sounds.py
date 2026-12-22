import math
import os
import shutil
import struct
import wave

from amsn2 import paths

RATE = 22050

_SPECS = {
    "message": [(880, 0.09, 0.5), (0, 0.03, 0), (1175, 0.16, 0.45)],
    "online": [(659, 0.10, 0.4), (784, 0.10, 0.4), (988, 0.10, 0.4), (1319, 0.22, 0.35)],
    "nudge": [(140, 0.55, 0.6, "buzz")],
    "transfer": [(988, 0.08, 0.4), (784, 0.08, 0.4), (988, 0.18, 0.4)],
    "oim": [(523, 0.12, 0.4), (784, 0.20, 0.4)],
}


def _render(spec, path):
    frames = bytearray()
    for item in spec:
        freq, dur, vol = item[0], item[1], item[2]
        buzz = len(item) > 3
        n = int(RATE * dur)
        for i in range(n):
            t = i / RATE
            env = min(1.0, i / (RATE * 0.005)) * min(1.0, (n - i) / (RATE * 0.03))
            if freq == 0:
                v = 0.0
            elif buzz:
                v = (1.0 if math.sin(2 * math.pi * freq * t) > 0 else -1.0) * (0.6 + 0.4 * math.sin(2 * math.pi * 23 * t))
            else:
                v = math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t)
            frames += struct.pack("<h", int(max(-1.0, min(1.0, v * vol * env)) * 30000))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))


def sound_path(name):
    path = os.path.join(paths.cache_dir("sounds"), name + ".wav")
    if not os.path.exists(path) and name in _SPECS:
        _render(_SPECS[name], path)
    return path


_PLAYER = None


def _player():
    global _PLAYER
    if _PLAYER is None:
        for cand in ("pw-play", "paplay", "aplay"):
            exe = shutil.which(cand)
            if exe:
                _PLAYER = [exe] + (["-q"] if cand == "aplay" else [])
                break
        else:
            _PLAYER = []
    return _PLAYER


def play(name, enabled=True):
    if not enabled:
        return
    cmd = _player()
    if not cmd:
        return
    from PySide6.QtCore import QProcess
    QProcess.startDetached(cmd[0], cmd[1:] + [sound_path(name)])
