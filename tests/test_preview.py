"""Check the preview command's build, loopback server and command-line behaviour."""

import shutil
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import urlopen

import pytest
from conftest import SYNTHETIC_COURSE
from test_cli import run_cli

from agrarian_builder import cli, preview
from agrarian_builder.preview import preview_server


@pytest.fixture
def preview_course(tmp_path: Path) -> Path:
    """Copy a publishable synthetic course for the preview entry point."""
    shutil.copytree(SYNTHETIC_COURSE, tmp_path / "exercises")
    shutil.copyfile(SYNTHETIC_COURSE / "people.yml", tmp_path / "people.yml")
    return tmp_path


def test_preview_builds_before_serving_the_index_on_loopback(
    preview_course: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(preview_course)
    served: list[bytes] = []

    def fetch_index(directory: Path, port: int, *, open_browser: bool) -> None:
        assert directory == Path("_site")
        assert port == 0
        assert not open_browser
        with preview_server(directory, port) as server:
            address, bound_port = server.server_address
            assert address == "127.0.0.1"
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                with urlopen(f"http://{address}:{bound_port}/index.html", timeout=5) as response:
                    assert response.status == 200
                    served.append(response.read())
            finally:
                server.shutdown()
                thread.join(timeout=5)
                assert not thread.is_alive()

    monkeypatch.setattr(cli, "serve_preview", fetch_index)
    assert cli.main(["preview", "--port", "0", "--no-open"]) == 0
    assert served == [(preview_course / "_site/index.html").read_bytes()]


def test_preview_reports_an_occupied_port(preview_course: Path) -> None:
    with preview_server(preview_course, 0) as server:
        port = server.server_port
        result = run_cli(preview_course, "preview", "--port", port, "--no-open")
    assert result.returncode == 1
    assert result.stderr == (
        f"Preview failed: Port {port} is in use. Choose another port with --port.\n"
    )


@pytest.mark.parametrize("port", ["-1", "65536", "not-a-port"])
def test_preview_rejects_invalid_ports_before_building(tmp_path: Path, port: str) -> None:
    result = run_cli(tmp_path, "preview", "--port", port)
    assert result.returncode == 2
    assert "argument --port:" in result.stderr
    assert not (tmp_path / "_site").exists()


def test_preview_help_explains_the_404_page(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "preview", "--help")
    assert result.returncode == 0, result.stderr
    assert "404 page links to the production site." in " ".join(result.stdout.split())


def test_preview_opens_the_browser_and_releases_the_port_on_interrupt(
    preview_course: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(preview_course)
    urls: list[str] = []
    port: list[int] = []

    def interrupt(server: ThreadingHTTPServer) -> None:
        port.append(server.server_port)
        raise KeyboardInterrupt

    def bind_alternative(directory: Path, requested_port: int) -> ThreadingHTTPServer:
        assert requested_port == 8000
        return preview_server(directory, 0)

    monkeypatch.setattr(ThreadingHTTPServer, "serve_forever", interrupt)
    monkeypatch.setattr(preview, "preview_server", bind_alternative)
    monkeypatch.setattr(preview.webbrowser, "open", urls.append)
    assert cli.main(["preview"]) == 0
    assert urls == [f"http://127.0.0.1:{port[0]}/"]
    assert capsys.readouterr().out == f"Preview: {urls[0]}\nPress Ctrl+C to stop\n"
    with preview_server(preview_course, port[0]) as server:
        assert server.server_port == port[0]
