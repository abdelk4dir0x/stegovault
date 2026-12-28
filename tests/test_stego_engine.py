"""End-to-end tests for the StegoVault container engine.

Run with:  python -m unittest discover -s tests -v
No external fixtures or network access required.
"""

import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import stego_engine as SE

PASSWORD = "correct-horse-battery-staple-42"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class StegoVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stegovault_test_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def make_image(self, name="carrier.png", size=(220, 160), mode="RGB", color=(40, 90, 130)):
        p = self.path(name)
        img = Image.new(mode, size, color)
        if mode == "RGBA":
            alpha = Image.new("L", size, 200)
            img.putalpha(alpha)
        img.save(p, format="PNG")
        return p

    def make_bytes(self, name, size, prefix=b""):
        p = self.path(name)
        data = prefix + os.urandom(max(0, size - len(prefix)))
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def make_pdf(self, name="document.pdf", payload_size=0):
        p = self.path(name)
        body = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n"
        if payload_size:
            body += b"%" + b"x" * payload_size + b"\n"
        body += b"trailer<</Root 1 0 R>>\n%%EOF\n"
        with open(p, "wb") as fh:
            fh.write(body)
        return p

    # ── analysis ─────────────────────────────────────────────
    def test_analyze_carrier_and_capacity(self):
        carrier = self.make_image(size=(200, 150))
        info = SE.analyze_carrier(carrier)
        self.assertTrue(info["can_lsb"])
        self.assertEqual(info["width"], 200)
        self.assertEqual(info["height"], 150)
        self.assertEqual(info["lsb_capacity"], 200 * 150 * 3 // 8)
        self.assertEqual(info["format"], "PNG")

    def test_estimate_and_fit_report(self):
        a = self.make_bytes("a.bin", 1200)
        b = self.make_bytes("b.bin", 800)
        est = SE.estimate_payload([a, b])
        self.assertEqual(est["file_count"], 2)
        self.assertTrue(est["bundle"])
        self.assertGreater(est["container_bytes"], 2000)

        carrier = SE.analyze_carrier(self.make_image(size=(200, 150)))
        fit = SE.fit_report(carrier, est["container_bytes"])
        self.assertTrue(fit["fits"])
        self.assertEqual(fit["min_dims"], (200, 150))

    # ── channels ─────────────────────────────────────────────
    def test_lsb_roundtrip(self):
        carrier = self.make_image()
        payload = self.make_bytes("secret.bin", 900)
        out = self.path("sealed.png")
        stats = SE.encode(carrier, [payload], out, PASSWORD, mode="lsb")
        self.assertEqual(stats["method_name"], "Stealth LSB")
        self.assertTrue(out.lower().endswith(".png"))

        det = SE.detect(out)
        self.assertTrue(det["found"])
        self.assertEqual(det["method"], "lsb")

        dest = self.path("out_lsb")
        res = SE.decode(out, PASSWORD, dest)
        self.assertEqual(res["file_count"], 1)
        self.assertTrue(res["verified"])
        self.assertEqual(sha(res["files"][0]["path"]), sha(payload))

    def test_lsb_preserves_alpha(self):
        carrier = self.make_image("alpha.png", mode="RGBA")
        payload = self.make_bytes("tiny.bin", 300)
        out = self.path("alpha_sealed.png")
        SE.encode(carrier, [payload], out, PASSWORD, mode="lsb")
        with Image.open(carrier) as a, Image.open(out) as b:
            self.assertEqual(a.mode, "RGBA")
            self.assertEqual(b.mode, "RGBA")
            self.assertTrue(np.array_equal(np.asarray(a.getchannel("A")),
                                           np.asarray(b.getchannel("A"))))

    def test_append_to_pdf(self):
        pdf = self.make_pdf()
        with open(pdf, "rb") as fh:
            original = fh.read()
        payload = self.make_bytes("large.bin", 120_000)
        out = self.path("sealed.pdf")
        stats = SE.encode(pdf, [payload], out, PASSWORD, mode="auto")
        self.assertEqual(stats["method_name"], "Append Envelope")
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(len(original)), original)

        det = SE.detect(out)
        self.assertTrue(det["found"])
        self.assertEqual(det["method"], "append")
        res = SE.decode(out, PASSWORD, self.path("out_pdf"))
        self.assertTrue(res["verified"])
        self.assertEqual(sha(res["files"][0]["path"]), sha(payload))

    def test_exe_inside_exe(self):
        carrier = self.make_bytes("host.exe", 4096, b"MZ\x90\x00")
        payload = self.make_bytes("guest.exe", 20_000, b"MZ\x90\x00")
        out = self.path("host_sealed.exe")
        stats = SE.encode(carrier, [payload], out, PASSWORD, mode="auto")
        self.assertEqual(stats["method_name"], "Append Envelope")
        with open(out, "rb") as fh:
            self.assertTrue(fh.read(2) == b"MZ")

        res = SE.decode(out, PASSWORD, self.path("out_exe"))
        self.assertTrue(res["verified"])
        self.assertEqual(sha(res["files"][0]["path"]), sha(payload))

    def test_folder_bundle_and_relative_paths(self):
        folder = self.path("bundle")
        os.makedirs(os.path.join(folder, "nested"))
        with open(os.path.join(folder, "a.txt"), "wb") as fh:
            fh.write(b"hello")
        with open(os.path.join(folder, "nested", "b.bin"), "wb") as fh:
            fh.write(os.urandom(30_000))
        out = self.path("bundle_sealed.pdf")
        SE.encode(self.make_pdf(), [folder], out, PASSWORD, mode="append")

        res = SE.decode(out, PASSWORD, self.path("out_bundle"))
        self.assertEqual(res["file_count"], 2)
        self.assertTrue(res["verified"])
        rels = {f["rel"].replace("\\", "/") for f in res["files"]}
        self.assertIn("bundle/a.txt", rels)
        self.assertIn("bundle/nested/b.bin", rels)

    # ── failures & safety ────────────────────────────────────
    def test_wrong_password_releases_nothing(self):
        carrier = self.make_image()
        payload = self.make_bytes("secret.bin", 400)
        out = self.path("sealed.png")
        SE.encode(carrier, [payload], out, PASSWORD, mode="lsb")
        dest = self.path("wrong_out")
        with self.assertRaises(SE.WrongPasswordError):
            SE.decode(out, "not-the-password", dest)
        self.assertFalse(os.path.isdir(dest) and os.listdir(dest))

    def test_capacity_error_details(self):
        carrier = self.make_image(size=(120, 90))
        payload = self.make_bytes("too_big.bin", 60_000)
        out = self.path("never.png")
        with self.assertRaises(SE.CapacityError) as ctx:
            SE.encode(carrier, [payload], out, PASSWORD, mode="lsb")
        d = ctx.exception.details
        self.assertEqual(d["reason"], "too_large")
        self.assertGreater(d["required"], d["capacity"])
        self.assertEqual(d["deficit"], d["required"] - d["capacity"])
        self.assertGreater(d["ratio"], 100)
        self.assertIsNotNone(d["min_dims"])
        self.assertFalse(os.path.exists(out))

    def test_auto_falls_back_to_append_when_lsb_full(self):
        carrier = self.make_image(size=(120, 90))
        payload = self.make_bytes("too_big.bin", 60_000)
        out = self.path("auto.png")
        stats = SE.encode(carrier, [payload], out, PASSWORD, mode="auto")
        self.assertEqual(stats["method_name"], "Append Envelope")
        res = SE.decode(out, PASSWORD, self.path("out_auto"))
        self.assertTrue(res["verified"])
        self.assertEqual(sha(res["files"][0]["path"]), sha(payload))

    def test_detect_clean_file(self):
        clean = self.make_image("clean.png")
        det = SE.detect(clean)
        self.assertFalse(det["found"])
        for probe in det["probes"]:
            self.assertEqual(probe["state"], "none")

    def test_safe_dest_prevents_traversal(self):
        base = self.tmp
        for evil in ("../../evil.txt", "/etc/passwd", "C:\\Windows\\win.ini", "nested/../ok.txt"):
            dest = SE._safe_dest(base, evil)
            self.assertTrue(os.path.abspath(dest).startswith(os.path.abspath(base) + os.sep))
            self.assertNotIn("..", os.path.relpath(dest, base).split(os.sep))


if __name__ == "__main__":
    unittest.main()
