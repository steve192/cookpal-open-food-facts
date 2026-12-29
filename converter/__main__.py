"""python -m converter <folder>: writes the products and products.json, which describes them, into the folder."""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import urllib.request
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import BinaryIO

from converter.checks import Sample, check
from converter.export import rows
from converter.product import LeftOut, product_of

SOURCE = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
MANIFEST_FILE = "products.json"
DOWNLOAD_PAGE = "https://github.com/steve192/cookpal-open-food-facts/releases/tag/data"
LICENCE = {
    "source": "Open Food Facts, https://world.openfoodfacts.org",
    "licence": "Open Database License (ODbL) 1.0, https://opendatacommons.org/licenses/odbl/1-0/",
    "contentsLicence": "Database Contents License (DbCL) 1.0, https://opendatacommons.org/licenses/dbcl/1-0/",
}
PROGRESS_EVERY = 500_000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="where the two files go")
    parser.add_argument("--export", type=Path, help="a downloaded export instead of today's")
    parser.add_argument("--last-manifest", type=Path, help="products.json of the last time")
    arguments = parser.parse_args()
    last_count = None
    if arguments.last_manifest:
        last_count = json.loads(arguments.last_manifest.read_text())["products"]
    export, exported_at = _open_file(arguments.export) if arguments.export else _open_download()
    with closing(export):
        convert(export, exported_at, arguments.folder, last_count=last_count)


def convert(export: BinaryIO, exported_at: datetime, folder: Path, *, last_count: int | None) -> None:
    """Write both files. The manifest comes last, so without it nothing is ready."""

    folder.mkdir(parents=True, exist_ok=True)
    unchecked = folder / "unchecked.jsonl.gz"
    exported = f"{exported_at:%Y-%m-%d}"
    sample = Sample()
    barcodes: set[int] = set()
    left_out: collections.Counter[str] = collections.Counter()
    with (
        unchecked.open("wb") as raw,
        # Without a date in it, the same export gives the same file.
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as finished,
    ):
        finished.write(_line({**LICENCE, "exported": exported}))
        for number, row in enumerate(rows(export), start=1):
            if number % PROGRESS_EVERY == 0:
                print(f"{number} rows read, {len(barcodes)} products", flush=True)
            if row is None:
                left_out["damaged line"] += 1
                continue
            try:
                product = product_of(row)
            except LeftOut as reason:
                left_out[str(reason)] += 1
                continue
            barcode = product["barcode"]
            # As numbers, because millions of texts would need several times the memory.
            if int(barcode) in barcodes:
                left_out["same barcode again"] += 1
                continue
            barcodes.add(int(barcode))
            sample.offer(barcode, row)
            finished.write(_line(product))

    print(f"{len(barcodes)} products. Left out:")
    for reason, count in left_out.most_common():
        print(f"  {count} {reason}")
    check(unchecked, sample=sample, expected_count=len(barcodes), last_count=last_count)
    print("All checks passed.")
    with unchecked.open("rb") as finished_file:
        digest = hashlib.file_digest(finished_file, "sha256").hexdigest()
    # Never the name of another content, so a manifest always fits the file it names.
    file = unchecked.rename(folder / f"products-{exported}-{digest[:8]}.jsonl.gz")
    manifest = {
        **LICENCE,
        "exported": exported,
        "products": len(barcodes),
        "file": file.name,
        "bytes": file.stat().st_size,
        "sha256": digest,
        "downloadPage": DOWNLOAD_PAGE,
    }
    (folder / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2) + "\n")


def _line(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def _open_file(path: Path) -> tuple[BinaryIO, datetime]:
    return path.open("rb"), datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _open_download() -> tuple[BinaryIO, datetime]:
    request = urllib.request.Request(SOURCE, headers={"User-Agent": "cookpal-open-food-facts/1.0"})
    response = urllib.request.urlopen(request, timeout=120)
    return response, parsedate_to_datetime(response.headers["Last-Modified"])


if __name__ == "__main__":
    main()
