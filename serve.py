"""Stream a local directory of audiobook chapters with resume and seeking."""
import argparse
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

MIME_TYPES = {".m4a": "audio/mp4", ".m4b": "audio/mp4", ".mp3": "audio/mpeg",
              ".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac"}
SCRIPT = Path(__file__).with_name("listener.js")


if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel.CreateFileW
    create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create_file.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL


def open_media(path):
    if os.name != "nt":
        return path.open("rb")
    # Keep streaming the opened version when production atomically replaces the path.
    generic_read, share_read_write_delete, open_existing = 0x80000000, 0x7, 3
    handle = create_file(str(path), generic_read, share_read_write_delete, None, open_existing, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(handle)
        raise
    return os.fdopen(fd, "rb")


def byte_range(value, size):
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", value)
    if match is None or not any(match.groups()) or size == 0:
        return None
    start, stop = match.groups()
    if start:
        first = int(start)
        last = min(size - 1, int(stop)) if stop else size - 1
    else:
        first = max(0, size - int(stop))
        last = size - 1
    if first <= last:
        return first, last


class Listener(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.serve(body=False)

    def do_GET(self):
        self.serve(body=True)

    def serve(self, body):
        route = unquote(urlsplit(self.path).path)
        if route == "/":
            self.index(body)
            return
        if route == "/listener.js":
            path, mime = SCRIPT, "text/javascript; charset=utf-8"
        else:
            name = route.removeprefix("/chapters/")
            if (route == name or not name or Path(name).name != name
                    or any(char in name for char in ("/", chr(92), ":", chr(0)))
                    or Path(name).suffix.lower() not in MIME_TYPES):
                self.send_error(404)
                return
            path = self.server.library / name
            mime = MIME_TYPES[path.suffix.lower()]
        try:
            if path != SCRIPT and (path.resolve().parent != self.server.library or not path.is_file()):
                self.send_error(404)
                return
            source = open_media(path)
        except (OSError, ValueError, RuntimeError):
            self.send_error(404)
            return
        with source:
            size = os.fstat(source.fileno()).st_size
            requested = self.headers.get("Range")
            if requested:
                bounds = byte_range(requested, size)
                if bounds is None:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                first, last = bounds
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            else:
                first, last = 0, size - 1
                self.send_response(200)
            remaining = last - first + 1
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(remaining))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if body:
                source.seek(first)
                try:
                    while remaining and (block := source.read(min(remaining, 128 * 1024))):
                        self.wfile.write(block)
                        remaining -= len(block)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass  # Phones routinely cancel a request when seeking or switching tracks.


    def index(self, body):
        folder = self.server.library
        files = sorted((p for p in folder.iterdir() if p.suffix.lower() in MIME_TYPES
                        and p.is_file() and p.resolve().parent == folder), key=lambda p: p.name.casefold())
        cards = []
        for path in files:
            src = "chapters/" + quote(path.name, safe="")
            cards.append(f'<section><h2>{escape(path.stem)}</h2><audio controls preload="none" '
                         f'src="{src}"></audio> <a href="{src}" download>Download</a></section>')
        if not cards:
            cards.append("<p>Add chapter audio to the selected folder and refresh.</p>")
        title = escape(self.server.title)
        library_id = sha256(os.fsencode(folder)).hexdigest()[:24]
        page = (f'<!doctype html><html lang="en"><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
                '<style>body{max-width:48rem;margin:auto;padding:2rem;font:1rem system-ui;color:#22291f;'
                'background:#f8f6f0}audio{width:100%}section{border-top:1px solid #bfc5bb;margin:1rem 0}'
                'a{color:#285551}button{font:inherit;padding:.5rem}</style>'
                f'<body data-library="{library_id}"><main><h1>{title}</h1><p id="resume-row" hidden>'
                '<button id="resume-book" type="button">Resume audiobook</button></p>'
                + "".join(cards) + '</main><script src="/listener.js"></script></body></html>')
        data = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="Folder containing the audio to share")
    parser.add_argument("--title", help="Display title (default: folder name)")
    parser.add_argument("--bind", default="127.0.0.1", help="Address on which to listen")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not args.library.is_dir():
        parser.error("Choose an existing folder of chapter audio.")
    with ThreadingHTTPServer((args.bind, args.port), Listener) as server:
        server.library = args.library.resolve()
        server.title = args.title or server.library.name or "Audiobook"
        print(f"Chapter listener: http://{args.bind}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
