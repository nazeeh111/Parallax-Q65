"""Exercise the downloader's range and final digest checks on a real cached feed.

This locally emulates valid HTTP responses. It does not test the public
server's availability, authentication, range support or upstream headers.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from parallax import catalog as c


class Truncated(io.BytesIO):
    def __init__(self, url, raw, size, etag):
        super().__init__(raw)
        self.status = 200
        self.url = url
        self.headers = {"Content-Length": str(size), "ETag": etag}


class Partial:
    def __init__(self, url, file, offset, size, etag):
        self.url = url
        self.status = 206
        self.headers = {
            "Content-Length": str(size - offset),
            "Content-Range": f"bytes {offset}-{size - 1}/{size}",
            "ETag": etag,
        }
        self._stream = file.open("rb")
        self._stream.seek(offset)

    def read(self, n):
        return self._stream.read(n)

    def close(self):
        self._stream.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iq", type=Path, default=c.IQ)
    args = parser.parse_args()
    path = c.data_path(c.allowed()[0])
    src = args.iq / path
    size = src.stat().st_size
    expected = json.loads((c.ROOT / "protocol/streams.json").read_bytes())[path]
    if size != 401000000 or c.digest(src) != expected:
        raise ValueError("wrong cached capture")
    base = c.ROOT / "work"
    if shutil.disk_usage(base).free < 2_000_000_000:
        raise ValueError("skipping local copy with under 2 GB space")
    offset = 2**20 + 3117
    with src.open("rb") as stream:
        prefix = stream.read(offset)
    etag = '"fixed-test-file"'
    with TemporaryDirectory(
        prefix="resume-check-", dir=base, ignore_cleanup_errors=True
    ) as name:
        folder = Path(name)
        partial = folder / (path + ".part")
        destination = folder / path
        with patch.object(
            c, "urlopen", return_value=Truncated(c.BASE + path, prefix, size, etag)
        ):
            try:
                c.fetch_one(folder, path)
            except OSError as exc:
                if "short download" not in str(exc):
                    raise
            else:
                raise ValueError("interrupted response accepted")
        if destination.exists() or partial.read_bytes() != prefix:
            raise ValueError("wrong checkpoint")

        def reply(request, timeout):
            if (
                request.full_url != c.BASE + path
                or request.headers.get("Range") != f"bytes={offset}-"
                or request.headers.get("If-range") != etag
            ):
                raise ValueError("bad resumption request")
            return closing(Partial(c.BASE + path, src, offset, size, etag))

        with patch.object(c, "urlopen", side_effect=reply) as urlopen:
            c.fetch_one(folder, path)
            c.fetch_one(folder, path)
            if urlopen.call_count != 1:
                raise ValueError("retrieved an already complete file")
        if (
            c.digest(destination) != expected
            or partial.exists()
            or partial.with_suffix(".validator").exists()
        ):
            raise ValueError("bad file or stale partial state")
        print("Recovered", size, "bytes from an interrupted copy at", offset, "bytes.")
        print("SHA-256", expected)
        destination.unlink()


if __name__ == "__main__":
    main()
