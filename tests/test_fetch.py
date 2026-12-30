import io
import json
from unittest.mock import patch

import pytest

from parallax import catalog as c


class Reply(io.BytesIO):
    def __init__(self, url, data, status=200, extra=None):
        super().__init__(data)
        self.url = url
        self.status = status
        self.headers = {"Content-Length": str(len(data)), **(extra or {})}


def test_sanitize_then_publish(tmp_path):
    h = c.allowed()[1]
    m = c.projected(c.HEADERS[h])
    m["global"].update({"core:author": "private", "core:description": "not receiver input"})
    with patch.object(
        c, "urlopen", return_value=Reply(c.BASE + h, json.dumps(m).encode())
    ) as call:
        c.fetch_one(tmp_path, h)
        c.fetch_one(tmp_path, h)
        assert call.call_count == 1
    assert json.loads((tmp_path / h).read_text()) == c.projected(c.HEADERS[h])
    assert b"private" not in (tmp_path / h).read_bytes()


def test_bad_resumption(tmp_path):
    h = c.data_path(c.allowed()[0])
    partial = tmp_path / (h + ".part")
    partial.write_bytes(b"prefix")
    (tmp_path / (h + ".validator")).write_text("valid")
    response = Reply(c.BASE + h, b"test", 206, {"Content-Range": "bytes 4-7/8"})
    with patch.object(c, "urlopen", return_value=response) as f:
        with pytest.raises(OSError, match="range"):
            c.fetch_one(tmp_path, h)
        assert f.call_args.args[0].headers["Range"] == "bytes=6-"
    assert partial.read_bytes() == b"prefix" and not (tmp_path / h).exists()


def test_short_or_html_response(tmp_path):
    h = c.allowed()[0]
    for status, data in [(403, b"forbidden"), (200, b"<html>...")]:
        with patch.object(c, "urlopen", return_value=Reply(c.BASE + h, data, status)):
            with pytest.raises(OSError):
                c.fetch_one(tmp_path, h)
        assert not (tmp_path / h).exists()
