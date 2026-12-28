# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 2.0.x | Yes |
| 1.x | No (legacy image-only format) |

## Reporting a vulnerability

**Do not open a public issue for a security vulnerability.**

Report privately via GitHub Security Advisories:
https://github.com/abdelk4dir0x/stegovault/security/advisories/new

Include:
- affected version and platform,
- steps to reproduce (using harmless test files),
- potential impact,
- suggested fix if you have one.

You should receive an acknowledgement within 7 days. Please allow up to 30 days
before public disclosure so a fix can be released.

## Security model

- AES-256-GCM authenticated encryption; PBKDF2-HMAC-SHA256 with 200,000 iterations,
  a fresh 128-bit salt and 96-bit nonce per operation.
- Manifest (file names, paths, MIME types, sizes, SHA-256 hashes, timestamps) is
  encrypted inside the container.
- Archive extraction sanitizes relative paths and rejects traversal outside the
  destination workspace.
- No telemetry, analytics, or network calls.

## Known limitations (not vulnerabilities)

- StegoVault hides the *contents* of a payload; the *presence* of an appended
  envelope is visible to anyone who knows the footer format, and LSB changes are
  detectable by statistical steganalysis.
- Appending to a signed executable invalidates its Authenticode signature.
- Recompression or editing of a sealed carrier destroys the payload.
- A lost passphrase cannot be recovered; there is no backdoor or key escrow.
