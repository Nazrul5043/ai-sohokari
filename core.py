import json, os, sqlite3, subprocess, sys, time, urllib.request
from pathlib import Path

DATA = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "AISohokari"
HOST = os.getenv("SOHOKARI_HOST", "http://127.0.0.1:11535")  # own port, no clash
MODEL = os.getenv("SOHOKARI_MODEL", "gemma3:4b")
MAX_FILE = 5000
TEMPLATES = {
    "Write an email": "Write a polite email to [recipient] about [subject].",
    "Formal application": "Write a formal application to [authority] explaining [reason].",
    "Translate to English": "Translate the text below into simple English:\n\n[text]",
    "Summarize": "Summarize the attached text in 5 simple points.",
    "Social media post": "Write an attractive social media post about [product or service].",
}
SUGGESTED = ["gemma3:1b", "gemma3:4b", "qwen2.5:3b", "llama3.2:3b"]

def templates():
    f = DATA / "templates_en.json"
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
        raise ValueError("Only PDF, DOCX, TXT, MD and CSV files are supported")
    text = text.strip()
    if not text:
        raise ValueError("No text found in the file (it may be a scanned image)")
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
    raise RuntimeError("The AI engine did not start")

def installed():
    with _call("/api/tags") as r:
        return sorted(m["name"] for m in json.load(r)["models"])

def full_name(name):
    return name if ":" in name.split("/")[-1] else name + ":latest"

def load_model():
    try:
        return json.loads((DATA / "settings.json").read_text(encoding="utf-8"))["model"]
    except (OSError, ValueError, KeyError):
        return MODEL

def save_model(name):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "settings.json").write_text(json.dumps({"model": name}), encoding="utf-8")

def pull(model):
    for i in _stream("/api/pull", {"model": model}):
        total = i.get("total")
        yield (f"Downloading {model}: {i.get('completed', 0) * 100 // total}%"
               if total else f"{model}: {i.get('status', 'preparing')}")

def chat(model, prompt):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "options": {"num_ctx": 4096}}
    for i in _stream("/api/chat", body):
        yield i.get("message", {}).get("content", "")
