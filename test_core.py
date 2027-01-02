import json, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import core

class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, *items):
        self.send_response(200); self.end_headers()
        self.wfile.write("".join(json.dumps(i) + "\n" for i in items).encode())
    def do_GET(self): self.reply({"models": [{"name": core.MODEL}]})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/api/pull": self.reply({"total": 10, "completed": 5})
        else: self.reply({"message": {"content": "Hel"}}, {"message": {"content": "lo"}})

class T(unittest.TestCase):
    def test_api(self):
        s = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        core.HOST = f"http://127.0.0.1:{s.server_port}"
        self.assertTrue(core.running() and core.full_name(core.MODEL) in core.installed())
        self.assertIn("50%", next(core.pull("x")))
        self.assertEqual("".join(core.chat("x", "hi")), "Hello")
        s.shutdown(); s.server_close()
    def test_history_and_files(self):
        h = core.History(":memory:"); h.add("p", "a")
        self.assertEqual(h.all()[0][1:], ("p", "a")); h.clear(); self.assertEqual(h.all(), [])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.txt"; f.write_text("a" * 6000, encoding="utf-8")
            text, cut = core.read_file(f)
            self.assertEqual((len(text), cut), (core.MAX_FILE, True))
            self.assertRaises(ValueError, core.read_file, Path(d) / "a.exe")

if __name__ == "__main__":
    unittest.main()
