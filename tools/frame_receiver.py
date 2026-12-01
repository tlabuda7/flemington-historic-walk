"""
frame_receiver.py - tiny local HTTP receiver for the video-tour frame capture (tools/video_capture.js).

    python -I tools/frame_receiver.py            listens on 127.0.0.1:8011, writes under media/

POST /?path=video-tour/frames/03/000123.jpg  (body = JPEG) -> media/video-tour/frames/03/000123.jpg
POST /?batch=1  (body = lines "path<TAB>data URL") -> many frames in one request
GET  /?dir=video-tour/frames/03              -> number of .jpg files there (for resuming)
Local only (127.0.0.1); paths are kept inside media/.
"""
import base64
import http.server
import os
import urllib.parse

ROOT = os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")), "media")


def safe(rel):
    p = os.path.abspath(os.path.join(ROOT, rel.replace("\\", "/")))
    return p if p.startswith(ROOT + os.sep) else None


class Handler(http.server.BaseHTTPRequestHandler):
    def cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.end_headers()

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        d = safe(q.get("dir", [""])[0] or ".")
        n = len([f for f in os.listdir(d) if f.endswith(".jpg")]) if d and os.path.isdir(d) else 0
        self.send_response(200)
        self.cors()
        self.end_headers()
        self.wfile.write(str(n).encode())

    def do_POST(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "batch" in q:
            # body: lines "relative/path.jpg<TAB>data:image/jpeg;base64,...."
            body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("ascii")
            n = 0
            for line in body.splitlines():
                rel, _, url = line.partition(chr(9))
                p = safe(rel)
                if not p or "," not in url:
                    continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(base64.b64decode(url.split(",", 1)[1]))
                n += 1
            self.send_response(200)
            self.cors()
            self.end_headers()
            self.wfile.write(str(n).encode())
            return
        p = safe(q.get("path", [""])[0])
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not p:
            self.send_response(400)
            self.cors()
            self.end_headers()
            return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        self.send_response(200)
        self.cors()
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("frame receiver on http://127.0.0.1:8011 ->", ROOT)
    http.server.ThreadingHTTPServer(("127.0.0.1", 8011), Handler).serve_forever()
