"""Bounded lossless AVI1 input transport; no encoder, staging files or readiness claims.

Input RGBA frames and interleaved signed 16-bit little-endian stereo PCM must
come from the exact deterministic source compositor. This module only muxes.
An actual managed decoder fixture must attest compatibility before activation.
"""
from __future__ import annotations
import struct
from fractions import Fraction

_MAX_FRAME = 16 * 1024 * 1024
_MAX_FILE = (1 << 32) - 1

def _chunk(tag, payload):
    return tag + struct.pack("<I", len(payload)) + payload + (b"\x00" if len(payload) & 1 else b"")

def _list(tag, payload):
    return _chunk(b"LIST", tag + payload)

def _stream_header(kind, handler, scale, rate, length, buffer_size, sample_size, width=0, height=0):
    return struct.pack("<4s4sIHHIIIIIIIIhhhh", kind, handler, 0, 0, 0,
        0, scale, rate, 0, length, buffer_size, 0xffffffff, sample_size,
        0, 0, width, height)

def layout(width, height, fps, frame_count, sample_rate, sample_count):
    """Return only validated transport parameters and exact byte length."""
    if any(isinstance(v, bool) or not isinstance(v, int)
           for v in (width, height, frame_count, sample_rate, sample_count)):
        raise ValueError("Integer dimensions/counts required.")
    rate = Fraction(str(fps))
    if not (1 <= width <= 4096 and 1 <= height <= 4096 and
            1 <= frame_count <= 200000 and 1 <= rate <= 240 and
            8000 <= sample_rate <= 192000 and sample_count > 0):
        raise ValueError("Unsupported transport bounds.")
    if max(rate.numerator, rate.denominator) > 0xffffffff:
        raise ValueError("Frame rate exceeds AVI rational bounds.")
    frame_size = width * height * 4
    if frame_size > _MAX_FRAME:
        raise ValueError("Frame exceeds bounded transport memory.")
    # Audio duration must describe the same timeline to within one sample.
    expected_samples = Fraction(frame_count * sample_rate, 1) / rate
    if abs(Fraction(sample_count) - expected_samples) > 1:
        raise ValueError("PCM duration does not match deterministic frame count.")
    max_audio = ((sample_count + frame_count - 1) // frame_count) * 4
    if max_audio > 1024 * 1024:
        raise ValueError("Per-frame PCM block exceeds transport limit.")
    avih = struct.pack("<14I", round(1000000 / rate), 0, 0, 0x100,
        frame_count, 0, 2, max(frame_size, max_audio), width, height, 0, 0, 0, 0)
    # Positive bitmap height means bottom-up BGRA; conversion is performed below.
    bitmap = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0,
        frame_size, 0, 0, 0, 0)
    video = _list(b"strl", _chunk(b"strh", _stream_header(b"vids", b"DIB ",
        rate.denominator, rate.numerator, frame_count, frame_size, 0, width, height))
        + _chunk(b"strf", bitmap))
    wave = struct.pack("<HHIIHH", 1, 2, sample_rate, sample_rate * 4, 4, 16)
    audio = _list(b"strl", _chunk(b"strh", _stream_header(b"auds", b"\x00" * 4,
        4, sample_rate * 4, sample_count, max_audio, 4))
        + _chunk(b"strf", wave))
    hdrl = _list(b"hdrl", _chunk(b"avih", avih) + video + audio)
    movi_size = 4 + frame_count * (16 + frame_size) + sample_count * 4
    riff_size = 4 + len(hdrl) + 8 + movi_size
    if riff_size > _MAX_FILE:
        raise ValueError("AVI1 transport exceeds 4 GiB; approved alternate transport required.")
    return dict(width=width, height=height, fps=str(rate), frame_count=frame_count,
        sample_rate=sample_rate, sample_count=sample_count, frame_size=frame_size,
        max_audio=max_audio, size=riff_size + 8,
        header=b"RIFF" + struct.pack("<I", riff_size) + b"AVI " + hdrl
            + b"LIST" + struct.pack("<I", movi_size) + b"movi")

def _bgra_bottom_up(rgba, width, height):
    """At most one frame copy; preserve every RGBA color channel losslessly."""
    stride = width * 4
    output = bytearray(len(rgba))
    for row in range(height):
        source = rgba[row * stride:(row + 1) * stride]
        target = (height - 1 - row) * stride
        output[target:target + stride:4] = source[2::4]
        output[target + 1:target + stride:4] = source[1::4]
        output[target + 2:target + stride:4] = source[0::4]
        output[target + 3:target + stride:4] = source[3::4]
    return output

def iter_avi(config, rgba_frames, pcm_blocks, cancel=None):
    """Yield AVI bytes with one RGBA frame plus one small PCM block in flight.

    pcm_blocks must have exactly one block per video frame; block i contains
    floor((i+1)*sample_count/frame_count)-floor(i*sample_count/frame_count)
    stereo samples. No absent audio, repeated frame or padding is invented.
    """
    spec = layout(**config)
    frames, audio = iter(rgba_frames), iter(pcm_blocks)
    yield spec["header"]
    total = len(spec["header"])
    count, samples = spec["frame_count"], spec["sample_count"]
    for i in range(count):
        if cancel and cancel():
            raise InterruptedError("Transport cancelled.")
        try:
            rgba, pcm = next(frames), next(audio)
        except StopIteration:
            raise ValueError("Compositor ended before the declared frame/audio count.")
        if not isinstance(rgba, bytes) or len(rgba) != spec["frame_size"]:
            raise ValueError("Compositor RGBA frame size mismatch.")
        needed = ((i + 1) * samples // count - i * samples // count) * 4
        if not isinstance(pcm, bytes) or len(pcm) != needed:
            raise ValueError("Compositor stereo PCM block size mismatch.")
        yield b"00db" + struct.pack("<I", spec["frame_size"])
        yield _bgra_bottom_up(rgba, spec["width"], spec["height"])
        yield b"01wb" + struct.pack("<I", needed)
        yield pcm
        total += 16 + len(rgba) + len(pcm)
    sentinel = object()
    if next(frames, sentinel) is not sentinel or next(audio, sentinel) is not sentinel:
        raise ValueError("Compositor supplied undeclared extra frames/audio.")
    if total != spec["size"]:
        raise ValueError("Transport size accounting mismatch.")
