import json, os, sqlite3, subprocess, sys, time, urllib.request
from pathlib import Path

DATA = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "AISohokari"
HOST = os.getenv("SOHOKARI_HOST", "http://127.0.0.1:11535")  # own port, no clash
MODEL = os.getenv("SOHOKARI_MODEL", "gemma3:4b")
MAX_FILE = 5000
TEMPLATES = {
    "ইমেইল লেখা": "[বিষয়] নিয়ে [প্রাপক]-কে একটি ভদ্র ইমেইল লিখুন।",
    "আবেদনপত্র": "[কারণ] জানিয়ে [কর্তৃপক্ষ] বরাবর একটি আনুষ্ঠানিক আবেদনপত্র লিখুন।",
    "ইংরেজিতে অনুবাদ": "নিচের লেখাটি সহজ ইংরেজিতে অনুবাদ করুন:\n\n[লেখা]",
    "সারসংক্ষেপ": "সংযুক্ত লেখাটি ৫টি পয়েন্টে সহজ বাংলায় সারসংক্ষেপ করুন।",
    "ফেসবুক পোস্ট": "[পণ্য/সেবা] নিয়ে একটি আকর্ষণীয় ফেসবুক পোস্ট লিখুন।",
}

def templates():
    f = DATA / "templates.json"
    try:
        if not f.exists():
            DATA.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(TEMPLATES, ensure_ascii=False, indent=2), encoding="utf-8")
        return json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return TEMPLATES

def read_file(path):
    """Return (text, truncated)."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        text = "\n".join(pg.extract_text() or "" for pg in PdfReader(p).pages)
    elif ext == ".docx":
        from docx import Document
        d = Document(p)
        text = "\n".join([x.text for x in d.paragraphs] +
                         [c.text for t in d.tables for r in t.rows for c in r.cells])
    elif ext in (".txt", ".md", ".csv"):
        text = p.read_text(encoding="utf-8-sig", errors="replace")
    else:
        raise ValueError("শুধু PDF, DOCX, TXT, MD, CSV ফাইল দেওয়া যাবে")
    text = text.strip()
    if not text:
        raise ValueError("ফাইলে কোনো লেখা পাওয়া যায়নি (স্ক্যান করা ছবি হতে পারে)")
    return text[:MAX_FILE], len(text) > MAX_FILE

class History:
    def __init__(self, path=None):
        if path is None:
            DATA.mkdir(parents=True, exist_ok=True)
            path = DATA / "history.db"
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS h(id INTEGER PRIMARY KEY, prompt TEXT, answer TEXT)")
    def add(self, prompt, answer):
        with self.db:
            self.db.execute("INSERT INTO h(prompt,answer) VALUES(?,?)", (prompt, answer))
    def all(self):
        return self.db.execute("SELECT id,prompt,answer FROM h ORDER BY id DESC LIMIT 200").fetchall()
    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM h")

def _call(path, body=None, timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(HOST + path, data, {"Content-Type": "application/json"})
    # ignore system proxy for localhost
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)

def _stream(path, body):
    with _call(path, body) as r:
        for line in r:
            item = json.loads(line)
            if "error" in item:
                raise RuntimeError(item["error"])
            yield item

def running():
    try:
        _call("/api/tags", timeout=2).close()
        return True
    except OSError:
        return False

def start_server():
    if running():
        return None
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
    exe = base / "ollama" / "ollama.exe"
    env = dict(os.environ, OLLAMA_HOST=HOST.split("//")[1], OLLAMA_MODELS=str(DATA / "models"))
    proc = subprocess.Popen([str(exe) if exe.exists() else "ollama", "serve"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(60):
        if running():
            return proc
        time.sleep(0.5)
    proc.kill()
    raise RuntimeError("AI ইঞ্জিন চালু হয়নি")

def has_model():
    with _call("/api/tags") as r:
        return any(m["name"] == MODEL for m in json.load(r)["models"])

def pull():
    for i in _stream("/api/pull", {"model": MODEL}):
        total = i.get("total")
        yield f"মডেল নামছে: {i.get('completed', 0) * 100 // total}%" if total else "মডেল প্রস্তুত হচ্ছে..."

def chat(prompt):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
            "options": {"num_ctx": 4096}}
    for i in _stream("/api/chat", body):
        yield i.get("message", {}).get("content", "")
