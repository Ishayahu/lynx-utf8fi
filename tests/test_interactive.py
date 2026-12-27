import os, pathlib, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
import pexpect
import pyte

lynx = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
save_mode = "--save" in sys.argv
failures = []
for label in ("ЖЯ", "שלום", "中文", "A𐐀B"):
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if q:
                requests.append(q)
            body = ('<html><head><meta charset="utf-8"></head><body>'
                    '<form action="/" method="get">BEFORE '
                    '<select name="choice"><option value="first">ASCII</option>'
                    f'<option value="second">{label}</option></select> AFTER '
                    '<input type="submit" value="SEND"></form></body></html>')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = dict(os.environ, TERM="xterm", LANG="C.UTF-8", LC_ALL="C.UTF-8")
    child = pexpect.spawn(str(lynx), [f"-cfg={lynx.parent / 'lynx.cfg'}",
        f"-lss={lynx.parent / 'samples/lynx.lss'}",
        "-display_charset=UTF-8", f"http://127.0.0.1:{server.server_port}/"],
        env=env, encoding="utf-8", dimensions=(24, 80), timeout=10)
    transcript = (out / (str(ord(label[0])) + ".terminal.log")).open("w", encoding="utf-8")
    child.logfile_read = transcript
    screen = pyte.Screen(80, 24)
    stream = pyte.Stream(screen)
    def wait_for(predicate):
        import time
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                stream.feed(child.read_nonblocking(4096, timeout=0.3))
            except pexpect.TIMEOUT:
                pass
            if predicate("\n".join(screen.display)):
                return
        raise AssertionError("\n".join(screen.display))
    try:
        wait_for(lambda s: "BEFORE" in s and "ASCII" in s and "AFTER" in s)
        child.send("\r")
        wait_for(lambda s: label in s)
        child.send("\x1b[B")
        child.send("\r")
        wait_for(lambda s: any("BEFORE" in row and label in row and "AFTER" in row for row in s.splitlines()))
        (out / (str(ord(label[0])) + ".screen.txt")).write_text("\n".join(screen.display), encoding="utf-8")
        if save_mode:
            target = (out / (str(ord(label[0])) + ".saved.txt")).resolve()
            target.unlink(missing_ok=True)
            child.send("p")
            wait_for(lambda s: "Save to a local file" in s)
            child.send("\r")
            wait_for(lambda s: "filename" in s.lower() or "file name" in s.lower())
            child.send("\x15")
            child.send(str(target) + "\r")
            wait_for(lambda s: target.exists() and target.stat().st_size > 0)
            saved = target.read_bytes().decode("utf-8", errors="surrogateescape")
            import re
            match = re.search(r"BEFORE\s+\[([^\]]*)\]\s+AFTER", saved)
            valid = not any(0xdc80 <= ord(c) <= 0xdcff for c in saved)
            ok = bool(match and match.group(1).rstrip("_ ") == label and valid)
            print("SAVE", repr(label), "PASS" if ok else "FAIL", repr(saved), flush=True)
            if not ok:
                failures.append(label)
        else:
            child.send("\t")
            child.send("\r")
            wait_for(lambda s: any(q.get("choice") == ["second"] for q in requests))
            print("PASS", repr(label), requests)
    except Exception:
        transcript.flush()
        print("TERMINAL:", repr(pathlib.Path(transcript.name).read_text(encoding="utf-8")), flush=True)
        print("SCREEN:", "\n".join(screen.display), flush=True)
        raise
    finally:
        child.close(force=True)
        transcript.close()
        server.shutdown()
        server.server_close()

if failures and "--strict" in sys.argv:
    raise SystemExit("Saved output mismatches: " + repr(failures))
