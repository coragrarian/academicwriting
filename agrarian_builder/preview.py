"""Serve a built course on the loopback interface for local review."""

import errno
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOOPBACK = "127.0.0.1"


def preview_server(directory: Path, port: int) -> ThreadingHTTPServer:
    """Bind a server for an existing site.

    Parameters
    ----------
    directory
        Complete site output to serve.
    port
        Loopback port. Use zero to let the operating system select a free port.

    Returns
    -------
    ThreadingHTTPServer
        Bound server ready to serve requests. The caller manages its lifetime.

    Raises
    ------
    ValueError
        The requested loopback port is already in use.
    """
    handler = partial(SimpleHTTPRequestHandler, directory=directory)
    try:
        return ThreadingHTTPServer((LOOPBACK, port), handler)
    except OSError as error:
        if error.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE)):
            raise ValueError(f"Port {port} is in use. Choose another port with --port.") from error
        raise


def serve_preview(directory: Path, port: int, *, open_browser: bool) -> None:
    """Show the local URL and serve the built site until interrupted.

    Parameters
    ----------
    directory
        Complete site output to serve.
    port
        Desired loopback port.
    open_browser
        Whether to open the local URL in the default browser.
    """
    with preview_server(directory, port) as server:
        url = f"http://{LOOPBACK}:{server.server_port}/"
        print(f"Preview: {url}", flush=True)
        print("Press Ctrl+C to stop", flush=True)
        try:
            if open_browser:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            # The server context closes the socket after the serving loop exits.
            return
