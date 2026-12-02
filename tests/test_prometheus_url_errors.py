"""`report --prometheus-url` with a malformed URL or a non-HTTP reply is a clean error (exit 1).

A port that isn't a number (`http://localhost:abc`), a space in the host, or a port that
answers with something other than HTTP (an SSH banner, say) raised http.client's
InvalidURL or BadStatusLine. Those are not OSError or ValueError, so they skipped the
report's error handling and printed a traceback. They now print one `✗` line naming the
URL, like an unreachable Prometheus does, and still exit 1.
"""

import re
import socket
import threading

import pytest
from typer.testing import CliRunner

from slo_toolkit.cli import app

from .conftest import ROOT

runner = CliRunner()
# Strip colour codes: CI forces colour.
ANSI = re.compile(r"\x1b\[[0-9;]*m")
SPEC = str(ROOT / "examples/http-api/checkout-api.slo.yaml")


def _report(url):
    result = runner.invoke(app, ["report", SPEC, "--prometheus-url", url])
    text = ANSI.sub("", result.output)
    return result, text


def _clean_error(result, text):
    assert result.exit_code == 1, text
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert "Traceback" not in text


@pytest.fixture
def not_http():
    """A loopback port that answers every connection with an SSH banner instead of HTTP."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def serve():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:  # closed by the fixture teardown
                return
            with conn:
                conn.recv(65536)
                conn.sendall(b"SSH-2.0-OpenSSH_9.6\r\n")

    threading.Thread(target=serve, daemon=True).start()
    yield f"http://127.0.0.1:{server.getsockname()[1]}"
    server.close()


def test_non_numeric_port():
    result, text = _report("http://localhost:abc")
    _clean_error(result, text)
    assert "✗ cannot query http://localhost:abc: InvalidURL: nonnumeric port: 'abc'" in text


def test_space_in_host():
    result, text = _report("http://exa mple.com")
    _clean_error(result, text)
    assert "✗ cannot query http://exa mple.com: InvalidURL:" in text


def test_reply_is_not_http(not_http):
    result, text = _report(not_http)
    _clean_error(result, text)
    assert f"✗ cannot query {not_http}: BadStatusLine: SSH-2.0-OpenSSH_9.6" in text


def test_unreachable_prometheus_unchanged():
    # Guard: errors the report already handled keep their message and exit code.
    result, text = _report("http://127.0.0.1:1")
    _clean_error(result, text)
    assert "✗ <urlopen error [Errno 111] Connection refused>" in text
