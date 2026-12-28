"""
StegoVault 2.0 — Universal Concealment Engine
=============================================

Conceal *any* file (or folder) inside *any* carrier file.

Two embedding channels
----------------------
1. STEALTH LSB  — raster-image carriers only. The encrypted container is
   written into the least-significant bit of every RGB channel. The carrier
   is re-saved as a lossless PNG and remains visually identical.
2. APPEND ENVELOPE — any carrier. The encrypted container is appended after
   the carrier's own bytes, followed by a sealed footer. PDF, ZIP, DOCX,
   MP4, PNG, EXE, ... all work because readers stop at their own end-of-file
   marker and ignore trailing bytes.

Security
--------
- AES-256-GCM authenticated encryption
- PBKDF2-HMAC-SHA256, 200 000 iterations, 128-bit random salt
- zlib compression before encryption
- Encrypted manifest (file names, sizes, MIME types, SHA-256 digests)
"""

from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import os
import shutil
import struct
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
from PIL import Image, ImageOps
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


# ──────────────────────────────────────────────────────────────
#  CONSTANTS
# ──────────────────────────────────────────────────────────────

MAGIC            = b"STGV\x02\x00"          # container magic + version (6 bytes)
APPEND_FOOTER    = b"STGVLT2A"              # 8-byte footer magic
HEADER           = struct.Struct(">6sBB16s12sQ")   # 44 bytes
FOOTER           = struct.Struct(">Q8s")           # 16 bytes
SALT_SIZE        = 16
NONCE_SIZE       = 12
TAG_SIZE         = 16
BITS_PER_BYTE    = 8
LSB_CHANNELS     = 3                        # R, G, B

FLAG_BUNDLE      = 0x01
FLAG_COMPRESSED  = 0x02

METHOD_UNSET     = 0
METHOD_LSB       = 1
METHOD_APPEND    = 2

METHOD_NAMES = {
    METHOD_LSB:    "Stealth LSB",
    METHOD_APPEND: "Append Envelope",
}

MAX_PAYLOAD_BYTES = 200 * 1024 * 1024        # 200 MB per operation (memory safety)
CHUNK             = 1024 * 1024


# ──────────────────────────────────────────────────────────────
#  ERRORS
# ──────────────────────────────────────────────────────────────

class StegoError(Exception):
    """Base error for the concealment engine."""


class NoPayloadError(StegoError):
    """Raised when no StegoVault container can be found."""


class WrongPasswordError(StegoError):
    """Raised when AES-GCM authentication fails."""


class CapacityError(StegoError):
    """Raised when a payload cannot fit inside the chosen channel."""

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.details = details or {}


class PayloadTooLargeError(StegoError):
    """Raised when the payload exceeds the engine's safe in-memory limit."""


# ──────────────────────────────────────────────────────────────
#  SMALL HELPERS
# ──────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _guess_mime(path: str) -> str:
    mime, _ = mimetypes.guess_type(path)
    if mime:
        return mime
    ext = Path(path).suffix.lower().lstrip(".")
    return f"application/x-{ext}" if ext else "application/octet-stream"


def _safe_arcname(name: str) -> str:
    """Turn an arbitrary path fragment into a traversal-safe archive name."""
    name = str(name).replace("\\", "/")
    parts = []
    for part in name.split("/"):
        part = part.strip()
        if part in ("", ".", ".."):
            continue
        part = part.replace(":", "_").replace("\x00", "")
        parts.append(part)
    return "/".join(parts) or "file"


def _unique_path(path: str) -> str:
    """Return a path that does not yet exist (append ' (n)' before suffix)."""
    if not os.path.exists(path):
        return path
    stem, suffix = os.path.splitext(path)
    idx = 2
    while True:
        candidate = f"{stem} ({idx}){suffix}"
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def _safe_dest(root: str, arcname: str) -> str:
    """Join an archive name under root and refuse path traversal."""
    clean = _safe_arcname(arcname)
    target = os.path.abspath(os.path.join(root, clean))
    if os.path.commonpath([os.path.abspath(root), target]) != os.path.abspath(root):
        raise StegoError("Unsafe path inside payload archive.")
    return target


def _image_size(path: str):
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def is_raster_image(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def _load_cover(path: str):
    """Load a raster cover preserving alpha and colour profile.

    EXIF orientation is baked into the pixels so the sealed PNG looks upright
    even though PNG does not carry the original orientation tag.
    Returns (image, has_alpha, icc_profile).
    """
    with Image.open(path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        has_alpha = "A" in src.getbands() or (
            src.mode == "P" and "transparency" in src.info
        )
        upright = ImageOps.exif_transpose(src)
        img = upright.convert("RGBA" if has_alpha else "RGB")
    return img, has_alpha, icc


def _rgb_plane(img: Image.Image) -> np.ndarray:
    """Return only the RGB channels of an image as an (h, w, 3) array."""
    arr = np.asarray(img, dtype=np.uint8)
    if arr.ndim == 2:                       # grayscale safety net
        arr = np.stack([arr, arr, arr], axis=-1)
    return arr[..., :3]


# ──────────────────────────────────────────────────────────────
#  CAPACITY / CARRIER ANALYSIS
# ──────────────────────────────────────────────────────────────

def analyze_carrier(path: str) -> dict:
    """Describe a carrier file and its concealment capacity."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise StegoError("Carrier file not found.")

    size = os.path.getsize(path)
    dims = _image_size(path)
    raster = dims is not None
    width, height = (dims if dims else (None, None))
    lsb_capacity = 0
    if raster and width and height:
        lsb_capacity = (width * height * LSB_CHANNELS) // BITS_PER_BYTE

    mime = _guess_mime(path)
    fmt = None
    if raster:
        try:
            with Image.open(path) as im:
                fmt = im.format
        except Exception:
            fmt = None

    return {
        "path": path,
        "name": os.path.basename(path),
        "size": size,
        "mime": mime,
        "ext": Path(path).suffix.lower(),
        "is_image": raster,
        "format": fmt or (Path(path).suffix.lstrip(".").upper() or "FILE"),
        "width": width,
        "height": height,
        "pixels": (width * height) if raster else 0,
        "lsb_capacity": lsb_capacity,
        "can_lsb": bool(raster and lsb_capacity > 0),
        "can_append": True,
    }


def _minimum_dims(carrier: dict, required_bytes: int):
    """Smallest carrier dimensions (same aspect ratio) able to hold required_bytes."""
    if not carrier.get("width") or not carrier.get("height"):
        return None
    need_pixels = int((required_bytes * BITS_PER_BYTE + LSB_CHANNELS - 1) // LSB_CHANNELS)
    current = max(1, carrier["width"] * carrier["height"])
    if need_pixels <= current:
        return (carrier["width"], carrier["height"])
    scale = (need_pixels / current) ** 0.5
    w = max(carrier["width"], int(carrier["width"] * scale) + 1)
    h = max(carrier["height"], int(carrier["height"] * scale) + 1)
    # Guard against rounding shortfalls.
    while (w * h * LSB_CHANNELS) // BITS_PER_BYTE < required_bytes and w < 40000:
        w += 2
        h = max(h, int(w * carrier["height"] / carrier["width"]) + 1)
    return (w, h)


def fit_report(carrier: dict, container_bytes: int) -> dict:
    """Compare an estimated container with a carrier's LSB capacity."""
    capacity = int(carrier.get("lsb_capacity") or 0)
    required = max(0, int(container_bytes))
    fits = bool(carrier.get("can_lsb")) and required <= capacity
    deficit = max(0, required - capacity)
    ratio = (required / capacity * 100.0) if capacity else None
    return {
        "required": required,
        "capacity": capacity,
        "fits": fits,
        "deficit": deficit,
        "ratio": ratio,
        "over_pct": (deficit / capacity * 100.0) if capacity else None,
        "min_dims": _minimum_dims(carrier, required) if carrier.get("is_image") else None,
        "auto_method": METHOD_LSB if fits else METHOD_APPEND,
    }


# ──────────────────────────────────────────────────────────────
#  PAYLOAD INSPECTION / MANIFEST
# ──────────────────────────────────────────────────────────────

def _collect_entries(paths: Iterable[str], progress_cb=None) -> tuple[list[dict], bool]:
    """Expand files/folders into manifest entries. Returns (entries, bundle)."""
    entries: list[dict] = []
    seen_arc: set[str] = set()
    bundle = False
    paths = [os.path.abspath(p) for p in paths if p]

    for root_path in paths:
        if os.path.isdir(root_path):
            bundle = True
            root_name = os.path.basename(os.path.normpath(root_path)) or "folder"
            for dirpath, dirnames, filenames in os.walk(root_path):
                dirnames.sort()
                for filename in sorted(filenames):
                    src = os.path.join(dirpath, filename)
                    rel = os.path.relpath(src, root_path)
                    arc = _safe_arcname(os.path.join(root_name, rel))
                    entries.append(_entry_for(src, arc, seen_arc))
        elif os.path.isfile(root_path):
            entries.append(_entry_for(root_path, _safe_arcname(os.path.basename(root_path)), seen_arc))
        else:
            raise StegoError(f"Input not found: {os.path.basename(root_path)}")

    if len(entries) > 1:
        bundle = True
    if not entries:
        raise StegoError("The payload contains no files.")
    return entries, bundle


def _entry_for(src: str, arc: str, seen: set[str]) -> dict:
    if arc in seen:
        stem, suffix = os.path.splitext(arc)
        idx = 2
        while f"{stem} ({idx}){suffix}" in seen:
            idx += 1
        arc = f"{stem} ({idx}){suffix}"
    seen.add(arc)

    size = os.path.getsize(src)
    dims = _image_size(src)
    return {
        "src": src,
        "name": os.path.basename(src),
        "arcname": arc,
        "size": size,
        "mime": _guess_mime(src),
        "sha256": _sha256_file(src),
        "image": {"width": dims[0], "height": dims[1]} if dims else None,
    }


def _build_manifest(entries: list[dict], bundle: bool) -> dict:
    files = []
    for e in entries:
        files.append({
            "name": e["name"],
            "path": e["arcname"],
            "size": e["size"],
            "mime": e["mime"],
            "sha256": e["sha256"],
            "image": e["image"],
        })
    return {
        "app": "StegoVault",
        "version": 2,
        "created": _now_iso(),
        "bundle": bool(bundle),
        "compression": "zlib",
        "files": files,
    }


def _build_blob(entries: list[dict], bundle: bool) -> bytes:
    if bundle:
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            for e in entries:
                zf.write(e["src"], e["arcname"])
        return bio.getvalue()
    with open(entries[0]["src"], "rb") as fh:
        return fh.read()


def _plaintext(manifest: dict, blob: bytes) -> bytes:
    manifest_bytes = json.dumps(
        manifest, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return struct.pack(">I", len(manifest_bytes)) + manifest_bytes + blob


def _container_overhead() -> int:
    return HEADER.size + TAG_SIZE


def estimate_payload(paths: Iterable[str]) -> dict:
    """
    Inspect payload inputs and estimate the exact sealed container size
    (without encrypting). Safe to call from a worker thread.
    """
    paths = list(paths)
    if not paths:
        raise StegoError("No payload selected.")

    entries, bundle = _collect_entries(paths)
    raw_total = sum(e["size"] for e in entries)
    if raw_total > MAX_PAYLOAD_BYTES:
        raise PayloadTooLargeError(
            f"Payload is {raw_total / 1024**2:,.1f} MB. The engine supports up to "
            f"{MAX_PAYLOAD_BYTES // 1024**2} MB per operation to keep memory use safe."
        )

    manifest = _build_manifest(entries, bundle)
    blob = _build_blob(entries, bundle)
    plain = _plaintext(manifest, blob)
    compressed = zlib.compress(plain, level=6)
    container_bytes = _container_overhead() + len(compressed)

    return {
        "paths": paths,
        "entries": entries,
        "manifest": manifest,
        "bundle": bundle,
        "file_count": len(entries),
        "raw_total": raw_total,
        "blob_bytes": len(blob),
        "compressed_bytes": len(compressed),
        "container_bytes": container_bytes,
        "compression_ratio": (len(compressed) / len(plain) * 100.0) if plain else 0.0,
        "sealed_overhead": container_bytes - raw_total,
    }


# ──────────────────────────────────────────────────────────────
#  KEY DERIVATION / SEALING
# ──────────────────────────────────────────────────────────────

def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=200_000,
    )
    return kdf.derive(password.encode("utf-8"))


def _seal(compressed: bytes, password: str, method: int, bundle: bool) -> bytes:
    salt = os.urandom(SALT_SIZE)
    nonce = os.urandom(NONCE_SIZE)
    key = _derive_key(password, salt)
    ciphertext = AESGCM(key).encrypt(nonce, compressed, None)
    flags = FLAG_COMPRESSED | (FLAG_BUNDLE if bundle else 0)
    header = HEADER.pack(MAGIC, flags, method, salt, nonce, len(ciphertext))
    return header + ciphertext


def _parse_header(raw: bytes) -> Optional[dict]:
    if len(raw) < HEADER.size:
        return None
    try:
        magic, flags, method, salt, nonce, ct_len = HEADER.unpack(raw[:HEADER.size])
    except struct.error:
        return None
    if magic != MAGIC:
        return None
    return {
        "flags": flags,
        "method": method,
        "salt": salt,
        "nonce": nonce,
        "ct_len": ct_len,
        "container_len": HEADER.size + ct_len,
        "bundle": bool(flags & FLAG_BUNDLE),
    }


# ──────────────────────────────────────────────────────────────
#  LSB PRIMITIVES
# ──────────────────────────────────────────────────────────────

def _extract_bytes(rgb: np.ndarray, n_bytes: int, offset_bytes: int = 0) -> bytes:
    n_bits = n_bytes * BITS_PER_BYTE
    start = offset_bytes * BITS_PER_BYTE
    flat = np.ascontiguousarray(rgb).reshape(-1)
    if n_bits <= 0:
        return b""
    if start + n_bits > flat.size:
        raise CapacityError("Requested data exceeds the carrier's pixel capacity.")
    return np.packbits(flat[start:start + n_bits] & 1).tobytes()


def _embed_bytes(rgb: np.ndarray, data: bytes) -> None:
    bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8))
    flat = np.ascontiguousarray(rgb).reshape(-1)
    if len(bits) > flat.size:
        raise CapacityError("Payload does not fit in the cover image.")
    flat[:len(bits)] = (flat[:len(bits)] & 0xFE) | bits
    rgb[...] = flat.reshape(rgb.shape)


def _lsb_container(img: Image.Image, ct_len: int) -> Optional[bytes]:
    """Extract a sealed container from an image's LSB plane, if present."""
    arr = _rgb_plane(img)
    capacity = arr.size
    if capacity < HEADER.size * BITS_PER_BYTE:
        return None
    header_raw = _extract_bytes(arr, HEADER.size)
    info = _parse_header(header_raw)
    if not info:
        return None
    if info["ct_len"] <= 0 or info["container_len"] * BITS_PER_BYTE > capacity:
        return None
    try:
        return header_raw + _extract_bytes(
            arr, info["container_len"] - HEADER.size, HEADER.size
        )
    except CapacityError:
        return None


# ──────────────────────────────────────────────────────────────
#  EMBEDDING
# ──────────────────────────────────────────────────────────────

def _resolve_method(carrier: dict, container_bytes: int, mode: str) -> tuple[int, dict]:
    mode = (mode or "auto").lower()
    carrier = dict(carrier)
    fit = fit_report(carrier, container_bytes)

    if mode == "lsb":
        if not carrier["can_lsb"]:
            raise CapacityError(
                f"Stealth LSB needs a raster image carrier, but {carrier['name']} "
                "is not a raster image. Use Append Envelope for any file type.",
                {"reason": "not_image", **fit, "carrier": carrier},
            )
        if not fit["fits"]:
            raise CapacityError(
                "Payload exceeds the carrier's stealth capacity.",
                {"reason": "too_large", **fit, "carrier": carrier},
            )
        return METHOD_LSB, fit

    if mode == "append":
        return METHOD_APPEND, fit

    return (METHOD_LSB if fit["fits"] else METHOD_APPEND), fit


def encode(carrier_path: str,
           payload_paths: Iterable[str],
           output_path: str,
           password: str,
           mode: str = "auto",
           progress_cb: Optional[Callable[[int, str], None]] = None) -> dict:
    """Conceal any payload inputs inside any carrier file."""

    def report(pct, msg):
        if progress_cb:
            progress_cb(pct, msg)

    if not password:
        raise StegoError("A passphrase is required.")
    payload_paths = list(payload_paths)
    if not payload_paths:
        raise StegoError("No payload selected.")
    carrier_path = os.path.abspath(carrier_path)
    output_path = os.path.abspath(output_path)
    if carrier_path == output_path:
        raise StegoError("The output path must differ from the carrier path.")

    report(4, "Reading payload…")
    entries, bundle = _collect_entries(payload_paths)
    raw_total = sum(e["size"] for e in entries)
    if raw_total > MAX_PAYLOAD_BYTES:
        raise PayloadTooLargeError(
            f"Payload is {raw_total / 1024**2:,.1f} MB. The safe engine limit is "
            f"{MAX_PAYLOAD_BYTES // 1024**2} MB per operation."
        )

    report(10, "Building encrypted manifest…")
    manifest = _build_manifest(entries, bundle)
    blob = _build_blob(entries, bundle)

    report(26, "Compressing payload…")
    compressed = zlib.compress(_plaintext(manifest, blob), level=6)
    container_preview_len = _container_overhead() + len(compressed)

    report(36, "Analyzing carrier capacity…")
    carrier = analyze_carrier(carrier_path)
    method, fit = _resolve_method(carrier, container_preview_len, mode)

    report(44, "Encrypting with AES-256-GCM…")
    container = _seal(compressed, password, method, bundle)

    if method == METHOD_LSB:
        if len(container) > carrier["lsb_capacity"]:
            raise CapacityError(
                "Payload exceeds the carrier's stealth capacity.",
                {"reason": "too_large", **fit_report(carrier, len(container)), "carrier": carrier},
            )
        report(58, "Embedding bits into the cover image…")
        cover, has_alpha, icc = _load_cover(carrier_path)
        arr = np.asarray(cover, dtype=np.uint8).copy()
        rgb = arr[..., :3]
        _embed_bytes(rgb, container)
        report(82, "Writing lossless PNG…")
        result = Image.fromarray(arr)
        if not output_path.lower().endswith(".png"):
            output_path = os.path.splitext(output_path)[0] + ".png"
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        save_kwargs = {"format": "PNG", "compress_level": 6}
        if icc:
            save_kwargs["icc_profile"] = icc
        result.save(output_path, **save_kwargs)
        produced_method = METHOD_LSB
    else:
        report(58, "Appending encrypted envelope…")
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(carrier_path, "rb") as src, open(output_path, "wb") as dst:
            shutil.copyfileobj(src, dst, CHUNK)
            dst.write(container)
            dst.write(FOOTER.pack(len(container), APPEND_FOOTER))
        produced_method = METHOD_APPEND

    report(96, "Verifying output…")
    if os.path.getsize(output_path) == 0:
        raise StegoError("Failed to write output file.")

    output_size = os.path.getsize(output_path)
    report(100, "Sealed")

    return {
        "output_path": output_path,
        "output_size": output_size,
        "carrier_size": carrier["size"],
        "carrier": carrier,
        "method": produced_method,
        "method_name": METHOD_NAMES.get(produced_method, "Unknown"),
        "container_bytes": len(container),
        "payload_bytes": len(compressed),
        "raw_total": raw_total,
        "file_count": len(entries),
        "bundle": bundle,
        "files": [
            {"name": e["name"], "size": e["size"], "mime": e["mime"]}
            for e in entries
        ],
        "capacity": carrier["lsb_capacity"],
        "capacity_used": (
            round(len(container) / carrier["lsb_capacity"] * 100.0, 1)
            if produced_method == METHOD_LSB and carrier["lsb_capacity"] else None
        ),
    }


# ──────────────────────────────────────────────────────────────
#  DETECTION
# ──────────────────────────────────────────────────────────────

def _append_container(path: str) -> Optional[bytes]:
    size = os.path.getsize(path)
    if size < FOOTER.size:
        return None
    with open(path, "rb") as fh:
        fh.seek(-FOOTER.size, os.SEEK_END)
        footer = fh.read(FOOTER.size)
        if len(footer) != FOOTER.size:
            return None
        try:
            container_len, magic = FOOTER.unpack(footer)
        except struct.error:
            return None
        if magic != APPEND_FOOTER:
            return None
        if container_len < HEADER.size or container_len > size - FOOTER.size:
            return None
        start = size - FOOTER.size - container_len
        fh.seek(start)
        data = fh.read(container_len)
    if len(data) != container_len:
        return None
    if not data.startswith(MAGIC):
        return None
    return data


def detect(path: str) -> dict:
    """
    Scan any file for a StegoVault container.
    Probes both supported channels and reports every result.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise StegoError("File not found.")

    carrier = analyze_carrier(path)
    probes = [
        {"method": "lsb", "label": "LSB pixel signature", "state": "unsupported"},
        {"method": "append", "label": "Appended envelope", "state": "none"},
        {"method": "crypto", "label": "AES-256-GCM container", "state": "none"},
    ]

    found = None
    method = None
    container = None

    if carrier["is_image"]:
        try:
            with Image.open(path) as im:
                im.load()
                container = _lsb_container(im, 0)
            probes[0]["state"] = "match" if container else "none"
            if container:
                found, method = "lsb", METHOD_LSB
        except Exception:
            probes[0]["state"] = "unsupported"

    appended = _append_container(path)
    probes[1]["state"] = "match" if appended else "none"
    if appended and not container:
        container = appended
        found, method = "append", METHOD_APPEND

    info = _parse_header(container) if container else None
    if info:
        probes[2]["state"] = "match"

    if not container or not info:
        return {
            "found": False,
            "method": None,
            "method_name": None,
            "carrier": carrier,
            "probes": probes,
            "payload_bytes": 0,
            "container_bytes": 0,
            "bundle": False,
        }

    return {
        "found": True,
        "method": found,
        "method_name": METHOD_NAMES.get(method, "Unknown"),
        "carrier": carrier,
        "probes": probes,
        "payload_bytes": max(0, info["ct_len"] - TAG_SIZE),
        "container_bytes": info["container_len"],
        "bundle": info["bundle"],
        "header": {
            "salt": info["salt"],
            "nonce": info["nonce"],
            "ct_len": info["ct_len"],
        },
    }


# ──────────────────────────────────────────────────────────────
#  EXTRACTION
# ──────────────────────────────────────────────────────────────

def _read_container(path: str, detection: dict) -> bytes:
    if detection["method"] == "lsb":
        with Image.open(path) as im:
            im.load()
            data = _lsb_container(im, 0)
        if not data:
            raise NoPayloadError("The image no longer contains a readable container.")
        return data
    data = _append_container(path)
    if not data:
        raise NoPayloadError("No appended StegoVault envelope was found.")
    return data


def decode(stego_path: str,
           password: str,
           dest_dir: Optional[str] = None,
           progress_cb: Optional[Callable[[int, str], None]] = None) -> dict:
    """Extract and decrypt every payload file from a sealed carrier."""

    def report(pct, msg):
        if progress_cb:
            progress_cb(pct, msg)

    stego_path = os.path.abspath(stego_path)
    if not password:
        raise StegoError("A passphrase is required.")

    report(4, "Scanning carrier…")
    detection = detect(stego_path)
    if not detection["found"]:
        raise NoPayloadError(
            "No StegoVault container was found. This file carries no recognized payload."
        )

    report(14, "Reading sealed container…")
    container = _read_container(stego_path, detection)
    info = _parse_header(container[:HEADER.size])
    if not info:
        raise StegoError("Container header is malformed.")

    report(30, "Deriving key (PBKDF2 · 200,000 rounds)…")
    key = _derive_key(password, info["salt"])
    ciphertext = container[HEADER.size:HEADER.size + info["ct_len"]]

    report(46, "Authenticating & decrypting (AES-256-GCM)…")
    try:
        compressed = AESGCM(key).decrypt(info["nonce"], ciphertext, None)
    except Exception:
        raise WrongPasswordError(
            "Authentication failed — the passphrase is wrong or the container was modified."
        )

    report(64, "Decompressing payload…")
    try:
        plain = zlib.decompress(compressed)
    except Exception:
        raise StegoError("Payload decompression failed — the container is corrupted.")

    if len(plain) < 4:
        raise StegoError("Payload manifest is truncated.")
    manifest_len = struct.unpack(">I", plain[:4])[0]
    if manifest_len <= 0 or 4 + manifest_len > len(plain):
        raise StegoError("Payload manifest is corrupted.")
    try:
        manifest = json.loads(plain[4:4 + manifest_len].decode("utf-8"))
    except Exception:
        raise StegoError("Payload manifest could not be parsed.")
    blob = plain[4 + manifest_len:]

    files_meta = manifest.get("files") or []
    if not files_meta:
        raise StegoError("Payload manifest contains no files.")

    workspace = dest_dir or tempfile.mkdtemp(prefix="stegovault_")
    os.makedirs(workspace, exist_ok=True)

    report(76, "Restoring payload files…")
    extracted = []
    total_raw = 0

    if manifest.get("bundle"):
        try:
            zf = zipfile.ZipFile(io.BytesIO(blob))
        except Exception:
            raise StegoError("Payload archive is corrupted.")
        with zf:
            by_name = {zi.filename: zi for zi in zf.infolist() if not zi.is_dir()}
            for meta in files_meta:
                arc = meta.get("path") or meta.get("name") or "file"
                if arc not in by_name:
                    raise StegoError(f"Payload file missing from archive: {os.path.basename(arc)}")
                target = _unique_path(_safe_dest(workspace, arc))
                os.makedirs(os.path.dirname(target) or workspace, exist_ok=True)
                with zf.open(by_name[arc]) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK)
                extracted.append(_extracted_meta(meta, target))
                total_raw += meta.get("size", 0)
    else:
        meta = files_meta[0]
        arc = meta.get("path") or meta.get("name") or "payload.bin"
        target = _unique_path(_safe_dest(workspace, arc))
        os.makedirs(os.path.dirname(target) or workspace, exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(blob)
        extracted.append(_extracted_meta(meta, target))
        total_raw += meta.get("size", 0)

    report(92, "Verifying SHA-256 integrity…")
    verified = True
    for item in extracted:
        try:
            if _sha256_file(item["path"]) != item["sha256"]:
                verified = False
                item["verified"] = False
        except Exception:
            verified = False
            item["verified"] = False

    report(100, "Recovered")

    return {
        "method": detection["method"],
        "method_name": detection["method_name"],
        "container_bytes": detection["container_bytes"],
        "payload_bytes": detection["payload_bytes"],
        "raw_total": total_raw,
        "manifest": manifest,
        "files": extracted,
        "file_count": len(extracted),
        "bundle": bool(manifest.get("bundle")),
        "verified": verified,
        "workspace": workspace,
        "created": manifest.get("created"),
    }


def _extracted_meta(meta: dict, target: str) -> dict:
    name = meta.get("name") or os.path.basename(target)
    dims = meta.get("image")
    return {
        "name": name,
        "rel": meta.get("path") or name,
        "path": target,
        "size": int(meta.get("size", os.path.getsize(target))),
        "mime": meta.get("mime") or _guess_mime(target),
        "sha256": meta.get("sha256", ""),
        "image": dims,
        "verified": True,
    }
