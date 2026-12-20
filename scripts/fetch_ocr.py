"""Download the files the browser needs to read ingredients from a photo.

Tesseract.js runs the OCR in the user's browser, so photos never leave it,
and libheif-js opens iPhone HEIC photos where the browser can't. The files
(about 17 MB) are too big to keep in git, so the Docker build runs
this script, and so can you for local development:

    python scripts/fetch_ocr.py

They go in allergeneo/static/vendor/tesseract/, which git ignores. Without
them the app still works; the "Read a photo" button just doesn't appear.
Versions are pinned and each download is checked against npm's hash.
"""
import base64
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

DEST = Path(__file__).resolve().parent.parent / "allergeneo" / "static" / "vendor" / "tesseract"

# (tarball, npm integrity, {path in tarball: path under DEST})
PACKAGES = [
    ("https://registry.npmjs.org/tesseract.js/-/tesseract.js-7.0.0.tgz",
     "sha512-exPBkd+z+wM1BuMkx/Bjv43OeLBxhL5kKWsz/9JY+DXcXdiBjiAch0V49QR3oAJqCaL5qURE0vx9Eo+G5YE7mA==",
     {"package/dist/tesseract.min.js": "tesseract.min.js",
      "package/dist/worker.min.js": "worker.min.js",
      "package/LICENSE.md": "LICENSE-tesseract.js.md"}),
    ("https://registry.npmjs.org/tesseract.js-core/-/tesseract.js-core-7.0.0.tgz",
     "sha512-WnNH518NzmbSq9zgTPeoF8c+xmilS8rFIl1YKbk/ptuuc7p6cLNELNuPAzcmsYw450ca6bLa8j3t0VAtq435Vw==",
     # The worker picks one of these to suit the browser. LSTM only, as that's the engine we use.
     {"package/tesseract-core-relaxedsimd-lstm.wasm.js": "core/tesseract-core-relaxedsimd-lstm.wasm.js",
      "package/tesseract-core-simd-lstm.wasm.js": "core/tesseract-core-simd-lstm.wasm.js",
      "package/tesseract-core-lstm.wasm.js": "core/tesseract-core-lstm.wasm.js",
      "package/LICENSE": "LICENSE-tesseract.js-core"}),
    ("https://registry.npmjs.org/@tesseract.js-data/eng/-/eng-1.0.0.tgz",
     "sha512-mbTumm6KQPUHyzTPQaF3ObXYnx0SqqfV2nabqFVQBwD6Kl7PhGSLSzOlfFTWy0P3BjghaSKA2W9GB19Jk+ZcTg==",
     {"package/4.0.0_best_int/eng.traineddata.gz": "lang/eng.traineddata.gz"}),
    # HEIC (iPhone) photos, for browsers that can't open them. LGPL-3.0, served unchanged.
    ("https://registry.npmjs.org/libheif-js/-/libheif-js-1.23.7.tgz",
     "sha512-jX25Uc3WYfIG3w3FJAMOIsW+H1mbnjcTA9S0E+a272o4WKQNgUBXMhWpPFijvwzHU2D0nKVuNx0zJY4qYk0dwg==",
     {"package/libheif-wasm/libheif-bundle.js": "heif/libheif-bundle.js",
      "package/LICENSE": "heif/LICENSE-libheif-js",
      "package/libheif-wasm/LICENSE": "heif/LICENSE-libheif"}),
]


def fetch(url: str, integrity: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    algo, expected = integrity.split("-", 1)
    actual = base64.b64encode(hashlib.new(algo, data).digest()).decode()
    if actual != expected:
        sys.exit(f"Hash mismatch for {url}")
    return data


def main() -> None:
    for url, integrity, files in PACKAGES:
        with tarfile.open(fileobj=io.BytesIO(fetch(url, integrity)), mode="r:gz") as tar:
            names = set(tar.getnames())
            for src, dest in files.items():
                if src not in names:
                    sys.exit(f"{src} is missing from {url}")
                out = DEST / dest
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(tar.extractfile(src).read())
    print(f"OCR files are in {DEST}")


if __name__ == "__main__":
    main()
