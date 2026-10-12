"""Integrity-checked image transport through existing scoped media actions."""
from __future__ import annotations
import base64
import hashlib
import struct
import zlib
from .. import media

MAX_IMAGE = 32 * 1024 * 1024

def image_info(raw):
    """Inspect complete PNG chunks or JPEG marker dimensions, without claiming a decode."""
    if not isinstance(raw, bytes) or not 16 <= len(raw) <= MAX_IMAGE:
        raise ValueError("Image must contain 16 bytes through 32 MiB.")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        pos, width, height, color, ended, idat = 8, 0, 0, None, False, False
        while pos + 12 <= len(raw):
            size = struct.unpack(">I", raw[pos:pos+4])[0]
            tag = raw[pos+4:pos+8]
            stop = pos + 12 + size
            if stop > len(raw):
                raise ValueError("Truncated PNG chunk.")
            payload = raw[pos+8:pos+8+size]
            crc = struct.unpack(">I", raw[pos+8+size:stop])[0]
            if zlib.crc32(tag + payload) & 0xffffffff != crc:
                raise ValueError("PNG integrity check failed.")
            if pos == 8:
                if tag != b"IHDR" or size != 13:
                    raise ValueError("PNG requires a valid first IHDR.")
                width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
                if compression or filtering or interlace not in (0, 1):
                    raise ValueError("Unsupported PNG header.")
            if tag == b"IDAT":
                idat = True
            if tag == b"IEND":
                if size or stop != len(raw):
                    raise ValueError("PNG end chunk mismatch.")
                ended = True
                break
            pos = stop
        if not ended or not idat or not width or not height:
            raise ValueError("Incomplete PNG.")
        return dict(mime="image/png", width=width, height=height, alpha=color in (4, 6), inspection="png_crc_chunks_dimensions")
    if raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
        pos, width, height = 2, 0, 0
        while pos < len(raw)-2:
            if raw[pos] != 255:
                raise ValueError("Invalid JPEG marker.")
            while pos < len(raw) and raw[pos] == 255:
                pos += 1
            marker = raw[pos]
            pos += 1
            if marker == 0xda:
                break
            if marker in (0x01, *range(0xd0, 0xda)):
                continue
            if pos + 2 > len(raw):
                break
            length = int.from_bytes(raw[pos:pos+2], "big")
            if length < 2 or pos+length > len(raw):
                raise ValueError("Truncated JPEG segment.")
            if marker in (0xc0, 0xc1, 0xc2):
                if length < 8:
                    raise ValueError("Invalid JPEG dimensions.")
                height = int.from_bytes(raw[pos+3:pos+5], "big")
                width = int.from_bytes(raw[pos+5:pos+7], "big")
            pos += length
        if not width or not height:
            raise ValueError("JPEG has no supported frame header.")
        return dict(mime="image/jpeg", width=width, height=height, alpha=False, inspection="jpeg_sof_dimensions_eoi")
    raise ValueError("Provide a complete PNG or JPEG image.")

def read_asset(data, core, asset_id, max_bytes=MAX_IMAGE):
    item = data.get("asset." + core.safe_id(asset_id))
    if not isinstance(item, dict) or item.get("status") != "ready" or not 0 < item.get("size", 0) <= max_bytes:
        raise ValueError("Ready asset is missing or exceeds this action's byte limit.")
    output = bytearray()
    for i, chunk in enumerate(item.get("chunks", [])):
        raw = data.get_file(chunk["path"])
        if chunk.get("index") != i or not isinstance(raw, bytes) or len(raw) != chunk["size"] or hashlib.sha256(raw).hexdigest() != chunk["sha256"]:
            raise ValueError("Stored asset chunk integrity failed.")
        output.extend(raw)
        if len(output) > max_bytes:
            raise ValueError("Asset exceeds this action's byte limit.")
    result = bytes(output)
    if len(result) != item["size"] or hashlib.sha256(result).hexdigest() != item["sha256"]:
        raise ValueError("Stored asset integrity failed.")
    return item, result

def persist_image(api, core, project_id, name, raw):
    info = image_info(raw)
    if info["width"] * info["height"] > 64 * 1024 * 1024:
        raise ValueError("Image pixel limit exceeded.")
    actions = media.build(api, core)
    out = actions["imk_asset_begin"](project_id=project_id, name=name, mime=info["mime"], size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    if not out.get("ok"):
        raise ValueError(out.get("error", "Image reservation failed."))
    aid = out["item"]["id"]
    for index, start in enumerate(range(0, len(raw), media.CHUNK_BYTES)):
        chunk = raw[start:start+media.CHUNK_BYTES]
        out = actions["imk_asset_putchunk"](asset_id=aid, index=index, b64=base64.b64encode(chunk).decode("ascii"), sha256=hashlib.sha256(chunk).hexdigest())
        if not out.get("ok"):
            raise ValueError(out.get("error", "Image upload failed."))
    out = actions["imk_asset_commit"](asset_id=aid)
    if not out.get("ok"):
        raise ValueError(out.get("error", "Image commit failed."))
    return dict(asset_ref=aid, mime=info["mime"], size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), width=info["width"], height=info["height"], alpha=info["alpha"], inspection=info["inspection"], decode_verified=False)
