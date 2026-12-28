# Changelog

All notable changes to **StegoVault** are documented here.

## [2.0.0] — 2026-11-19

### Added
- Universal concealment: hide **any file or folder** inside **any carrier** (image, PDF, ZIP, DOCX, MP4, EXE, and more).
- Two channels: **Stealth LSB** (3 bits per pixel for raster images) and **Append Envelope** (universal, no carrier-imposed size limit).
- Auto channel selection with live preflight capacity analysis.
- Detailed oversized-payload diagnostics: required size, carrier capacity, exact deficit, utilization %, 3 bpp explanation, and minimum carrier dimensions at the current aspect ratio.
- Container v2 with encrypted manifest (names, relative paths, MIME types, sizes, SHA-256 digests, dimensions, timestamp) and multi-file ZIP bundles.
- Recursive folder payload support with path-traversal protection.
- AES-256-GCM authenticated encryption with PBKDF2-HMAC-SHA256 (200,000 iterations, 128-bit salt, 96-bit nonce) and zlib level 6 compression.
- Detection probe report (LSB signature, append footer, GCM container) before decryption.
- Custom-painted PyQt5 workstation: CONCEAL / REVEAL / BRIEFING pages, frameless window, drag & drop, passphrase generator and strength meter.
- Self-contained `unittest` engine suite, CI workflow, packaging metadata, and documentation.

### Changed
- Replaced the v1 image-only format with container v2 (`STGV\x02\x00`).
- LSB output preserves alpha and ICC profiles, bakes EXIF orientation, and uses PNG compression level 6.
- Windows launcher prefers the `py -3` launcher.

### Security
- GCM authentication releases no plaintext on a wrong passphrase or modified container.
- SHA-256 verification of every recovered file.

[2.0.0]: https://github.com/abdelk4dir0x/stegovault/releases/tag/v2.0.0
