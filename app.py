import queue, threading, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import core

class App:
    def __init__(self, root):
        self.root, self.q = root, queue.Queue()
        self.history, self.templates = core.History(), core.templates()
        self.file_text, self.proc, self.busy, self.stop = "", None, True, False
        root.title("AI সহকারী"); root.geometry("900x620")
        side = ttk.Frame(root, padding=8); side.pack(side="left", fill="y")
        ttk.Label(side, text="হিস্ট্রি").pack(anchor="w")
        self.hist = tk.Listbox(side, width=28); self.hist.pack(fill="y", expand=True)
        self.hist.bind("<<ListboxSelect>>", self.show_old)
        ttk.Button(side, text="হিস্ট্রি মুছুন", command=self.clear).pack(fill="x")
        main = ttk.Frame(root, padding=8); main.pack(fill="both", expand=True)
        self.combo = ttk.Combobox(main, values=list(self.templates), state="readonly")
        self.combo.set("রেডিমেড প্রম্পট বাছাই করুন"); self.combo.pack(fill="x")
        self.combo.bind("<<ComboboxSelected>>", self.use_template)
        self.prompt = ScrolledText(main, height=6, wrap="word"); self.prompt.pack(fill="x", pady=6)
        bar = ttk.Frame(main); bar.pack(fill="x")
        ttk.Button(bar, text="ফাইল যোগ", command=self.attach).pack(side="left")
        ttk.Button(bar, text="ফাইল বাদ", command=self.detach).pack(side="left")
        self.send_btn = ttk.Button(bar, text="পাঠান", command=self.send); self.send_btn.pack(side="right")
        ttk.Button(bar, text="থামান", command=lambda: setattr(self, "stop", True)).pack(side="right")
        ttk.Button(bar, text="উত্তর কপি", command=self.copy).pack(side="right")
        self.file_label = ttk.Label(main, text=""); self.file_label.pack(anchor="w")
        self.answer = ScrolledText(main, wrap="word", state="disabled"); self.answer.pack(fill="both", expand=True)
        self.status = ttk.Label(main, text="চালু হচ্ছে..."); self.status.pack(anchor="w")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh(); self.poll()
        threading.Thread(target=self.setup, daemon=True).start()

    def setup(self):
        try:
            self.proc = core.start_server()
            if not core.has_model():
                for s in core.pull():
                    self.q.put(("status", s))
            self.q.put(("ready", "প্রস্তুত"))
        except Exception as e:
            self.q.put(("fatal", f"সমস্যা: {e}। ইন্টারনেট দেখে অ্যাপ আবার চালু করুন।"))

    def write(self, text, replace=False):
        self.answer.config(state="normal")
        if replace: self.answer.delete("1.0", "end")
        self.answer.insert("end", text); self.answer.see("end")
        self.answer.config(state="disabled")

    def use_template(self, _):
        self.prompt.delete("1.0", "end"); self.prompt.insert("1.0", self.templates[self.combo.get()])

    def attach(self):
        path = filedialog.askopenfilename(filetypes=[("Documents", "*.pdf *.docx *.txt *.md *.csv")])
        if not path: return
        try:
            self.file_text, cut = core.read_file(path)
            self.file_label.config(text=Path(path).name + (" (বড় ফাইল: শুধু প্রথম অংশ পড়া হবে)" if cut else ""))
        except Exception as e:
            messagebox.showerror("ফাইল", str(e))

    def detach(self):
        self.file_text = ""; self.file_label.config(text="")

    def send(self):
        text = self.prompt.get("1.0", "end").strip()
        if self.busy or not text: return
        full = text + (f"\n\nসংযুক্ত ফাইল:\n{self.file_text}" if self.file_text else "")
        self.busy, self.stop = True, False
        self.write("", True); self.status.config(text="লিখছে... (একটু সময় লাগতে পারে)")
        threading.Thread(target=self.work, args=(text, full), daemon=True).start()

    def work(self, text, full):
        answer = ""
        try:
            for part in core.chat(full):
                if self.stop: break
                answer += part; self.q.put(("part", part))
            self.q.put(("done", (text, answer)))
        except Exception as e:
            self.q.put(("error", f"সমস্যা: {e}"))

    def poll(self):
        while not self.q.empty():
            kind, val = self.q.get()
            if kind == "part": self.write(val)
            elif kind == "done":
                if val[1]: self.history.add(*val); self.refresh()
                self.busy = False; self.status.config(text="প্রস্তুত")
            else:
                self.status.config(text=val)
                if kind in ("ready", "error"): self.busy = False
        self.root.after(80, self.poll)

    def refresh(self):
        self.rows = self.history.all(); self.hist.delete(0, "end")
        for r in self.rows: self.hist.insert("end", r[1].replace("\n", " ")[:40])

    def show_old(self, _):
        sel = self.hist.curselection()
        if not sel or self.busy: return
        _, p, a = self.rows[sel[0]]
        self.prompt.delete("1.0", "end"); self.prompt.insert("1.0", p); self.write(a, True)

    def clear(self):
        if messagebox.askyesno("হিস্ট্রি", "সব হিস্ট্রি মুছবেন?"):
            self.history.clear(); self.refresh()

    def copy(self):
        self.root.clipboard_clear(); self.root.clipboard_append(self.answer.get("1.0", "end").strip())

    def close(self):
        if self.proc: self.proc.terminate()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk(); App(root); root.mainloop()
