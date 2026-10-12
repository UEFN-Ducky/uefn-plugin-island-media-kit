"""Explicit synthetic source generator for isolated live background-export checks."""
import json
import math
import os
import struct
import wave
from pathlib import Path

def main():
    root = Path(os.environ["LOCALAPPDATA"]) / "UEFN-Ducky" / "plugin-test-fixtures" / "audio-variants"
    root.mkdir(parents=True, exist_ok=True)
    target = root / "audio-source.wav"
    samples = bytearray()
    for index in range(48000 * 4):
        samples.extend(struct.pack("<h", round(4096 * math.sin(2 * math.pi * 440 * index / 48000))))
    with wave.open(str(target), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(samples)
    print(json.dumps(dict(ok=True, synthetic=True, path=str(target), size=target.stat().st_size, duration=4)))

if __name__ == "__main__":
    main()
