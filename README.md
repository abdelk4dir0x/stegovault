# StegoVault — Hide Any File Inside Any File

**CONCEAL ANYTHING · INSIDE ANYTHING**

[![CI](https://github.com/abdelk4dir0x/stegovault/actions/workflows/ci.yml/badge.svg)](https://github.com/abdelk4dir0x/stegovault/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Stars](https://img.shields.io/github/stars/abdelk4dir0x/stegovault?style=social)](https://github.com/abdelk4dir0x/stegovault/stargazers)

StegoVault is a **free, open-source, local-only steganography and file-encryption tool** that hides **any payload inside any carrier**: an image, PDF, ZIP, DOCX, MP4, or executable. Payloads are compressed and encrypted with **AES-256-GCM** before embedding, and restored byte-for-byte with SHA-256 verification.

Unlike image-only steganography tools, StegoVault supports **universal concealment** — hide an EXE inside a PDF, a folder inside a PNG, or an executable inside another executable. A live preflight panel tells you the exact sealed size, available stealth capacity, and which channel will be used before you write anything.

> **Keywords:** steganography, hide file in image, hide exe in pdf, encrypt file, AES-256-GCM, LSB steganography, PyQt5, cybersecurity, cryptography, data hiding, local-only encryption, open-source steganography tool.

---

## Screenshots

| Conceal — preflight & seal | Reveal — scan & decrypt | Briefing — field manual |
|---|---|---|
| ![StegoVault Conceal page](docs/screenshots/conceal.png) | ![StegoVault Reveal page](docs/screenshots/reveal.png) | ![StegoVault Briefing page](docs/screenshots/briefing.png) |

---

## Features

- **Any carrier, any payload:** files, multiple files, and recursive folders in; images, PDFs, archives, media, and executables out.
- **Two steganography channels:**
  - **Stealth LSB** — 3 bits per pixel in the red, green, and blue channels of a raster image; output is a lossless PNG that looks identical to the original.
  - **Append Envelope** — appends an encrypted container to the carrier's bytes; the carrier keeps its original format and remains usable.
  - **Auto** picks LSB when it fits and falls back to Append Envelope otherwise.
- **Strong encryption:** AES-256-GCM authenticated encryption, PBKDF2-HMAC-SHA256 (200,000 rounds, 128-bit salt, 96-bit nonce), zlib level 6 compression.
- **Encrypted metadata:** original names, relative paths, MIME types, sizes, SHA-256 hashes, and timestamps live inside the ciphertext.
- **Plain-English capacity diagnostics:** required bytes, available capacity, exact deficit, utilization percentage, 3-bpp explanation, and minimum carrier dimensions — plus a one-click **SWITCH TO APPEND**.
- **Detection & recovery:** probes both channels before asking for a passphrase; wrong passwords release no partial data.
- **Privacy by design:** zero telemetry, zero network calls, zero cloud storage, everything stays on your device.
- **Modern desktop UI:** custom-painted PyQt5 workstation with drag & drop, passphrase generator, strength meter, and live progress.

---

## Quick start

Requires **Python 3.9+**.

### Windows (easiest)

1. Install Python from [python.org](https://www.python.org/downloads/) (check **Add Python to PATH**).
2. Download or clone this repository.
3. Double-click **`run_windows.bat`** — it installs dependencies and launches StegoVault.

### Any platform (pip / source)

```bash
git clone https://github.com/abdelk4dir0x/stegovault.git
cd stegovault
python -m pip install -r requirements.txt
python main.py
```

Optional — install as a command-line launcher:

```bash
python -m pip install .
stegovault
```

On Linux, install Qt dependencies if needed (`sudo apt install python3-pyqt5`), or run headless under `xvfb-run`.

---

## How to use

### Hide a payload (CONCEAL)

1. Drop a **carrier** — the public-facing file (PNG, JPG, PDF, ZIP, MP4, EXE, …).
2. Drop one or more **payload** files, or click **+ FOLDER** to bundle a directory tree.
3. Read the **Preflight Analysis**: carrier, stealth capacity, sealed size, selected channel, and an exact explanation if LSB cannot fit.
4. Enter a passphrase of at least 8 characters (or press **GENERATE**) and press **CONCEAL PAYLOAD**.
5. Choose the output path. StegoVault never overwrites the carrier.

### Recover a payload (REVEAL)

1. Drop the suspected file. The scan report shows LSB, append-footer, and GCM probe results.
2. Enter the original passphrase and press **DECRYPT & REVEAL** (or hit Enter).
3. Preview the recovered file, then **SAVE FILE** or **EXPORT N FILES** to a folder of your choice.

---

## What can I hide inside what?

| Payload → Carrier | Works? | Channel & why |
|---|---|---|
| Image → Image | Yes | Stealth LSB if it fits (lossless PNG), otherwise Append Envelope |
| **EXE → PDF** | Yes | Append Envelope: encrypted bytes follow the PDF; readers ignore trailing data |
| **EXE → Image** | Yes | LSB only if small enough; normally Auto uses Append on the PNG output |
| **EXE → EXE** | Yes | Append Envelope: the Windows PE loader ignores trailing bytes, so the host still runs |
| Folder → PDF / ZIP / Image | Yes | Files are bundled recursively with relative paths preserved |
| Any file → Any file | Yes | Payloads are opaque bytes; only the carrier's *format* determines LSB eligibility |

Appending to a **code-signed executable invalidates its digital signature**, and re-compressing a sealed image (for example, uploading to social media) destroys the payload. See [Limitations](#honest-limitations).

---

## How capacity works

Stealth LSB stores **3 bits per pixel** — one in each R, G, and B channel:

```
stealth_capacity_bytes = width × height × 3 / 8
sealed_container_bytes = 60 + len(zlib(manifest + payload))
```

`60` bytes = 44-byte container header + 16-byte GCM tag. Compression often shrinks documents and bundles.

| Carrier resolution | Stealth capacity |
|---|---|
| 1280 × 900 | ≈ 421.9 KB |
| 1920 × 1080 | ≈ 759.4 KB |
| 3840 × 2160 | ≈ 2.96 MiB |

If a payload exceeds LSB capacity, preflight reports the exact deficit and the minimum carrier dimensions needed at the current aspect ratio, and offers **SWITCH TO APPEND**. Append Envelope has no carrier-imposed capacity limit; the engine caps each operation at **200 MB** of raw payload for memory safety.

---

## Container format (v2)

```
┌──────────────────────────── container ────────────────────────────┐
│ MAGIC "STGV\x02\x00"  6 B │ FLAGS 1 B │ METHOD 1 B               │
│ SALT 16 B │ NONCE 12 B │ CIPHERTEXT LENGTH 8 B                   │
│ AES-256-GCM ciphertext (zlib-compressed plaintext + 16-byte tag)  │
└───────────────────────────────────────────────────────────────────┘

plaintext = [manifest length 4 B][manifest JSON][payload blob]
```

Append Envelope adds a 16-byte locator footer `[container length 8 B]["STGVLT2A" 8 B]` at the end of the file. Archive entry names are sanitized on extraction to prevent path traversal.

---

## Security details

| Component | Implementation |
|---|---|
| Cipher | AES-256-GCM (authenticated encryption) |
| Key derivation | PBKDF2-HMAC-SHA256 · 200,000 iterations · 128-bit random salt |
| Nonce | 96-bit random per seal |
| Compression | zlib level 6 before encryption |
| Integrity | GCM tag + per-file SHA-256 verification |
| Metadata | Encrypted manifest (name, relative path, MIME, size, hash, timestamp, image dimensions) |
| UI minimum passphrase | 8 characters |
| Network access | None |

**The passphrase is the only key.** It is never stored, logged, or transmitted; lost passphrases cannot be recovered.

---

## Honest limitations

- StegoVault protects payload **contents**, not the **fact** that a file carries data. Append Envelope is recognizable by its footer, and LSB changes can be found by statistical steganalysis.
- LSB output is a **lossless PNG**. Saving it as JPEG, resizing, screenshotting, or transcoding destroys the payload.
- LSB flattens animated carriers to their first frame; EXIF orientation is baked into the pixels and ICC profiles are preserved.
- Appending changes the carrier's hash and size, invalidating digital signatures on signed executables; antivirus tools may flag appended high-entropy data.
- Upload filters, PDF optimizers, and messaging apps that strip or rewrite trailing bytes can remove the envelope.
- Maximum raw payload per operation: **200 MB**.

---

## Programmatic API

```python
import stego_engine as SE

carrier = SE.analyze_carrier("cover.png")
payload = SE.estimate_payload(["secret.pdf", "documents/"])
fit = SE.fit_report(carrier, payload["container_bytes"])
print(fit["fits"], fit["capacity"], fit["deficit"])

stats = SE.encode("cover.png", ["secret.pdf"], "sealed.png",
                  "a-long-unique-passphrase", mode="auto")
print(stats["method_name"], stats["output_size"])

det = SE.detect("sealed.png")
print(det["found"], det["method_name"])

result = SE.decode("sealed.png", "a-long-unique-passphrase", "recovered/")
print(result["verified"], [f["name"] for f in result["files"]])
```

`mode` accepts `"auto"`, `"lsb"`, or `"append"`. Exceptions: `StegoError`, `NoPayloadError`, `WrongPasswordError`, `CapacityError` (with `.details`), `PayloadTooLargeError`.

---

## FAQ

**Can I hide an EXE inside a PDF, image, or another EXE?**
Yes. Append Envelope treats the EXE as encrypted bytes and leaves the carrier's header intact, so the PDF opens, the PNG displays, and the host EXE runs. See the [compatibility table](#what-can-i-hide-inside-what).

**Why does StegoVault say my payload is too large for Stealth LSB?**
A raster image stores 3 bits per pixel. Preflight shows the exact required bytes, capacity, deficit, and minimum dimensions — switch to **APPEND** to bypass image capacity entirely.

**Is this undetectable?**
No tool can promise that. The payload is encrypted and its metadata hidden, but the container has a recognizable signature and appended files grow in size.

**Does it upload or store my files?**
No. StegoVault has no telemetry, no analytics, and no network code.

**What happens if I enter the wrong passphrase?**
AES-256-GCM authentication fails before any plaintext is released, so no partial output is written.

---

## Run the tests

```bash
python -m unittest discover -s tests -v
```

CI runs the engine suite on Linux and Windows across Python 3.10–3.13 plus a headless GUI smoke test.

---

## Project structure

```
stegovault/
├── main.py                    PyQt5 desktop workstation & theme system
├── stego_engine.py            Container format, LSB + append channels, crypto
├── tests/
│   └── test_stego_engine.py   12 end-to-end engine tests
├── docs/screenshots/          UI screenshots
├── .github/workflows/ci.yml   Automated tests
├── run_windows.bat            One-click Windows launcher
├── run_mac_linux.sh           macOS / Linux launcher
├── requirements.txt           Runtime dependencies
├── pyproject.toml             Package metadata & stegovault CLI entry point
├── LICENSE                    MIT
├── CHANGELOG.md
├── CONTRIBUTING.md
└── SECURITY.md
```

---

## Contributing · Author · License

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

Created by [@abdelk4dir0x](https://github.com/abdelk4dir0x) · [github.com/abdelk4dir0x/stegovault](https://github.com/abdelk4dir0x/stegovault)

Licensed under the [MIT License](LICENSE). Use responsibly and only on files you are authorized to handle.

---
*StegoVault 2.0 · local-only universal concealment · AES-256-GCM · PBKDF2 200K · no telemetry*
