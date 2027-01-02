import queue, threading, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import core

HELP = """HOW TO USE
1. Pick a ready-made prompt or type your own.
2. Replace the words in [brackets] with your details.
3. Optionally attach a PDF, DOCX, TXT, MD or CSV file.
4. Click Send. Use Stop to cancel and Copy answer to copy.

MODELS
- The Model box shows the model in use. Select another installed one to switch.
- To add one, pick or type a name and click Install model. Stop cancels the download.
- 1b models are faster and lighter. 4b models usually answer better but are slower.

FAQ
Is it free?  Yes, the models run on your own computer.
Do I need internet?  Only to download models.
Is my data sent online?  Prompts and files are processed on this computer.
Why is it slow?  Without a supported graphics card it can be slow. Try a smaller model.
Does it remember earlier chats?  No. Each prompt is answered on its own.
Can answers be wrong?  Yes. Check important facts before using them.
"""

class App:
    def __init__(self, root):
        self.root, self.q = root, queue.Queue()
        self.history, self.templates = core.History(), core.templates()
        self.file_text, self.proc, self.busy, self.stop = "", None, True, False
        root.title("AI Sohokari"); root.geometry("900x620")
        side = ttk.Frame(root, padding=8); side.pack(side="left", fill="y")
        ttk.Label(side, text="History").pack(anchor="w")
        self.hist = tk.Listbox(side, width=28); self.hist.pack(fill="y", expand=True)
        self.hist.bind("<<ListboxSelect>>", self.show_old)
        ttk.Button(side, text="Clear history", command=self.clear).pack(fill="x")
        main = ttk.Frame(root, padding=8); main.pack(fill="both", expand=True)
        top = ttk.Frame(main); top.pack(fill="x", pady=(0, 6))
        self.model = core.load_model()
        ttk.Label(top, text="Model:").pack(side="left")
        self.models = ttk.Combobox(top, state="readonly", width=20); self.models.set(self.model)
        self.models.pack(side="left", padx=4)
        self.models.bind("<<ComboboxSelected>>", self.switch)
        self.new_model = ttk.Combobox(top, values=core.SUGGESTED, width=20); self.new_model.pack(side="left", padx=(16, 4))
        self.new_model.set(core.SUGGESTED[0])
        ttk.Button(top, text="Install model", command=self.install).pack(side="left")
        ttk.Button(top, text="Help / FAQ", command=self.help).pack(side="right")
        self.combo = ttk.Combobox(main, values=list(self.templates), state="readonly")
        self.combo.set("Choose a ready-made prompt"); self.combo.pack(fill="x")
        self.combo.bind("<<ComboboxSelected>>", self.use_template)
        self.prompt = ScrolledText(main, height=6, wrap="word"); self.prompt.pack(fill="x", pady=6)
        bar = ttk.Frame(main); bar.pack(fill="x")
        ttk.Button(bar, text="Attach file", command=self.attach).pack(side="left")
        ttk.Button(bar, text="Remove file", command=self.detach).pack(side="left")
        self.send_btn = ttk.Button(bar, text="Send", command=self.send); self.send_btn.pack(side="right")
        ttk.Button(bar, text="Stop", command=lambda: setattr(self, "stop", True)).pack(side="right")
        ttk.Button(bar, text="Copy answer", command=self.copy).pack(side="right")
        self.file_label = ttk.Label(main, text=""); self.file_label.pack(anchor="w")
        self.answer = ScrolledText(main, wrap="word", state="disabled"); self.answer.pack(fill="both", expand=True)
        self.status = ttk.Label(main, text="Starting..."); self.status.pack(anchor="w")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh(); self.poll()
        threading.Thread(target=self.setup, daemon=True).start()

    def setup(self):
        try:
            self.proc = core.start_server()
            names = core.installed()
            if core.full_name(self.model) not in names:
                if names:
                    self.model = names[0]
                else:
                    self.download(self.model)
            self.q.put(("models", core.installed()))
            self.q.put(("ready", "Ready"))
        except Exception as e:
            self.q.put(("fatal", f"Error: {e}. Check your internet connection and restart the app."))

    def download(self, name):
        for s in core.pull(name):
            if self.stop:
                raise RuntimeError("Download stopped")
            self.q.put(("status", s))

    def switch(self, _):
        if self.busy:
            self.models.set(self.model); return
        self.model = self.models.get(); core.save_model(self.model)
        self.status.config(text=f"Using {self.model}")

    def install(self):
        name = self.new_model.get().strip()
        if self.busy or not name: return
        if not messagebox.askyesno("Install model", f"Download {name}? It needs internet and may be several GB. "
                                   "Large models will not run well on 8 GB RAM."):
            return
        self.busy, self.stop = True, False
        threading.Thread(target=self.install_work, args=(name,), daemon=True).start()

    def install_work(self, name):
        try:
            self.download(name)
            self.model = core.full_name(name); core.save_model(self.model)
            self.q.put(("models", core.installed()))
            self.q.put(("ready", f"Installed. Using {self.model}"))
        except Exception as e:
            self.q.put(("error", f"Error: {e}"))

    def help(self):
        win = tk.Toplevel(self.root); win.title("Help / FAQ"); win.geometry("600x480")
        box = ScrolledText(win, wrap="word", padx=10, pady=10); box.pack(fill="both", expand=True)
        box.insert("1.0", HELP); box.config(state="disabled")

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
            self.file_label.config(text=Path(path).name + (" (large file: only the first part is used)" if cut else ""))
        except Exception as e:
            messagebox.showerror("File", str(e))

    def detach(self):
        self.file_text = ""; self.file_label.config(text="")

    def send(self):
        text = self.prompt.get("1.0", "end").strip()
        if self.busy or not text: return
        full = text + (f"\n\nAttached file:\n{self.file_text}" if self.file_text else "")
        self.busy, self.stop = True, False
        self.write("", True); self.status.config(text="Writing... (this may take a while)")
        threading.Thread(target=self.work, args=(text, full), daemon=True).start()

    def work(self, text, full):
        answer = ""
        try:
            for part in core.chat(self.model, full):
                if self.stop: break
                answer += part; self.q.put(("part", part))
            self.q.put(("done", (text, answer)))
        except Exception as e:
            self.q.put(("error", f"Error: {e}"))

    def poll(self):
        while not self.q.empty():
            kind, val = self.q.get()
            if kind == "models":
                self.models.config(values=val); self.models.set(self.model)
            elif kind == "part": self.write(val)
            elif kind == "done":
                if val[1]: self.history.add(*val); self.refresh()
                self.busy = False; self.status.config(text="Ready")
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
        if messagebox.askyesno("History", "Delete all history?"):
            self.history.clear(); self.refresh()

    def copy(self):
        self.root.clipboard_clear(); self.root.clipboard_append(self.answer.get("1.0", "end").strip())

    def close(self):
        if self.proc: self.proc.terminate()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk(); App(root); root.mainloop()
