# Contributing to StegoVault

Thanks for helping improve StegoVault. Contributions are welcome — bug reports,
documentation, tests, UI polish, and security fixes.

## Quick start for contributors

```bash
git clone https://github.com/abdelk4dir0x/stegovault.git
cd stegovault
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py
```

## Before opening a pull request

1. Run the test suite: `python -m unittest discover -s tests -v`
2. Verify syntax: `python -m compileall -q main.py stego_engine.py`
3. Add tests for new behavior in `tests/`.
4. Keep the container format backwards-compatible unless a version bump is part of the proposal.
5. Never commit sealed carriers, payloads, passphrases, or generated output files (see `.gitignore`).

## Guidelines

- **Security first:** never weaken key derivation, authentication, or path sanitization.
- **Be honest:** document limitations rather than claiming undetectability.
- **Keep it local:** StegoVault must never make network requests or phone home.
- **Match the codebase style:** clear names, concise docstrings, custom-painted Qt widgets.

## Reporting bugs

Use the bug report template and include your OS, Python version, carrier/payload
types (not the actual sensitive files), and the exact preflight or error message.

## Reporting security issues

Please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

---
Maintained by [@abdelk4dir0x](https://github.com/abdelk4dir0x).
