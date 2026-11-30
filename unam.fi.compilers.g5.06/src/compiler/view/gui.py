"""Graphical interface (Tkinter): code editor on the left, one tab per compiler phase on the right."""

import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from ..controller.compiler_controller import CompileResult, CompilerController
from ..model.syntax_tree import AST, to_dot
from . import formatter as fmt

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / "samples" / "compiler"
OUTPUTS = ROOT / "outputs"

MONO = ("Courier New", 10)
COLORS = {"ok": "#1f7a3a", "error": "#b3261e", "info": "#1f4f9a"}
STARTER = """int main() {
    int a = 4, b = 6;
    printf("a + b = %d\\n", a + b);
    return 0;
}
"""


class CompilerGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.controller = CompilerController()
        self.result: CompileResult | None = None
        self.current_file: Path | None = None
        root.title("Compiler — Team 06, Group 5")
        root.geometry("1360x800")
        root.minsize(1000, 600)
        self._style()
        self._toolbar()
        self._body()
        self._status_bar()
        self.editor.insert("1.0", STARTER)
        self._update_line_numbers()
        root.after(50, lambda: self.panes.sashpos(0, 470))

    # ------------------------------------------------------------------ layout
    def _style(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Treeview", font=MONO, rowheight=20)
        style.configure("Treeview.Heading", font=("Helvetica", 10, "bold"))
        style.configure("TNotebook.Tab", padding=(6, 3), font=("Helvetica", 9))

    def _toolbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 6))
        bar.pack(side=tk.TOP, fill=tk.X)
        buttons = [
            ("Compile and run", self.compile_and_run),
            ("Lexical analysis", self.only_lexer),
            ("Syntax analysis", self.only_parser),
            ("Open file", self.open_file),
            ("Save", self.save_file),
            ("Clear", self.clear),
        ]
        for text, command in buttons:
            ttk.Button(bar, text=text, command=command).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="  Examples:").pack(side=tk.LEFT)
        self.examples = ttk.Combobox(bar, state="readonly", width=34,
                                     values=sorted(p.name for p in SAMPLES.glob("*.c")))
        self.examples.pack(side=tk.LEFT, padx=4)
        self.examples.bind("<<ComboboxSelected>>", self.load_example)

    def _body(self) -> None:
        panes = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.panes = panes
        panes.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 4))

        left = ttk.Frame(panes)
        ttk.Label(left, text="Source code", font=("Helvetica", 10, "bold")).pack(anchor="w")
        editor_frame = ttk.Frame(left)
        editor_frame.pack(fill=tk.BOTH, expand=True)
        self.lines = tk.Text(editor_frame, width=4, padx=4, takefocus=0, border=0, background="#eeeeea",
                             foreground="#77776f", state="disabled", font=MONO)
        self.lines.pack(side=tk.LEFT, fill=tk.Y)
        self.editor = tk.Text(editor_frame, wrap="none", undo=True, font=MONO)
        scroll = ttk.Scrollbar(editor_frame, command=self._scroll_both)
        self.editor.configure(yscrollcommand=lambda *a: (scroll.set(*a), self._sync_lines()))
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.editor.tag_configure("error_line", background="#fde2e0")
        self.editor.bind("<<Modified>>", self._on_modified)
        panes.add(left, weight=2)

        right = ttk.Frame(panes)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill=tk.BOTH, expand=True)
        panes.add(right, weight=3)

        self.output = self._text_tab("Output")
        self.tokens = self._tree_tab("Tokens", ("#", "Line", "Col", "Class", "Type", "Lexeme"),
                                     (45, 50, 45, 110, 120, 200))
        self.errors = self._tree_tab("Errors", ("Phase", "Line", "Message"), (100, 60, 600))
        self.trace = self._tree_tab("LL(1) Parser", ("Step", "Stack (top on the right)", "Input", "Action"),
                                    (55, 380, 260, 260))
        self.symbols = self._tree_tab("Symbols", ("Name", "Kind", "Type", "Scope", "Size", "Address", "Line"),
                                      (90, 90, 90, 140, 55, 70, 55))
        self.functions = self._tree_tab("Functions", ("Name", "Returns", "Parameters", "Frame", "Line"),
                                        (110, 80, 300, 60, 55))
        self.ast_text = self._text_tab("AST Text")
        self._ast_graph_tab()
        self.tac = self._text_tab("TAC")
        self.opt = self._text_tab("TAC Opt")
        self.target = self._text_tab("Target")
        self.vm = self._text_tab("VM")

    def _status_bar(self) -> None:
        self.status = tk.Label(self.root, text="Ready.", anchor="w", padx=10, pady=4,
                               font=("Helvetica", 10, "bold"), fg="white", bg=COLORS["info"])
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

    def _text_tab(self, title: str) -> ScrolledText:
        frame = ttk.Frame(self.tabs)
        text = ScrolledText(frame, wrap="none", font=MONO, state="disabled")
        text.pack(fill=tk.BOTH, expand=True)
        self.tabs.add(frame, text=title)
        return text

    def _tree_tab(self, title: str, columns: tuple, widths: tuple) -> ttk.Treeview:
        frame = ttk.Frame(self.tabs)
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        for col, width in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, width=width, anchor="w", stretch=col == columns[-1])
        ys = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        ys.pack(side=tk.RIGHT, fill=tk.Y)
        tree.pack(fill=tk.BOTH, expand=True)
        tree.tag_configure("error", foreground=COLORS["error"])
        self.tabs.add(frame, text=title)
        return tree

    def _ast_graph_tab(self) -> None:
        frame = ttk.Frame(self.tabs)
        top = ttk.Frame(frame, padding=4)
        top.pack(fill=tk.X)
        ttk.Button(top, text="Export DOT / PNG", command=self.export_ast).pack(side=tk.LEFT)
        self.ast_info = ttk.Label(top, text="")
        self.ast_info.pack(side=tk.LEFT, padx=8)
        holder = ttk.Frame(frame)
        holder.pack(fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(holder, background="white")
        xs = ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        xs.pack(side=tk.BOTTOM, fill=tk.X)
        ys.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.tabs.add(frame, text="AST Graph")

    # ----------------------------------------------------------------- editor
    def _scroll_both(self, *args) -> None:
        self.editor.yview(*args)
        self._sync_lines()

    def _sync_lines(self) -> None:
        self.lines.yview_moveto(self.editor.yview()[0])

    def _on_modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            self._update_line_numbers()
            self.editor.tag_remove("error_line", "1.0", tk.END)
            self.editor.edit_modified(False)

    def _update_line_numbers(self) -> None:
        count = int(self.editor.index("end-1c").split(".")[0])
        self.lines.configure(state="normal")
        self.lines.delete("1.0", tk.END)
        self.lines.insert("1.0", "\n".join(str(i) for i in range(1, count + 1)))
        self.lines.configure(state="disabled")
        self._sync_lines()

    def source(self) -> str:
        return self.editor.get("1.0", "end-1c")

    def set_source(self, text: str) -> None:
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", text)
        self._update_line_numbers()

    # ---------------------------------------------------------------- actions
    def load_example(self, _event=None) -> None:
        path = SAMPLES / self.examples.get()
        self.set_source(path.read_text(encoding="utf-8"))
        self.current_file = path
        self.set_status(f"Loaded {path.name}", "info")

    def open_file(self) -> None:
        name = filedialog.askopenfilename(initialdir=SAMPLES, filetypes=[("C source", "*.c"), ("All files", "*.*")])
        if name:
            self.current_file = Path(name)
            self.set_source(self.current_file.read_text(encoding="utf-8"))
            self.set_status(f"Loaded {self.current_file.name}", "info")

    def save_file(self) -> None:
        name = filedialog.asksaveasfilename(defaultextension=".c", initialfile=(
            self.current_file.name if self.current_file else "program.c"), filetypes=[("C source", "*.c")])
        if name:
            Path(name).write_text(self.source(), encoding="utf-8")
            self.current_file = Path(name)
            self.set_status(f"Saved {Path(name).name}", "info")

    def clear(self) -> None:
        self.set_source("")
        self.result = None
        for widget in (self.output, self.ast_text, self.tac, self.opt, self.target, self.vm):
            self.write(widget, "")
        for tree in (self.tokens, self.errors, self.trace, self.symbols, self.functions):
            tree.delete(*tree.get_children())
        self.canvas.delete("all")
        self.set_status("Ready.", "info")

    def compile_and_run(self) -> None:
        self.run(execute=True)

    def only_lexer(self) -> None:
        result = CompileResult(self.source())
        result.lex = self.controller.lexer.run(self.source())
        phase = result.phase("Lexical analysis")
        phase.status = "error" if result.lex.errors else "ok"
        phase.detail = f"{len(result.lex.tokens)} tokens, {len(result.lex.errors)} error(s)"
        self.show(result)
        self.tabs.select(1)

    def only_parser(self) -> None:
        result = self.controller.compile(self.source(), execute=False, trace=True)
        for name in ("Semantic analysis (SDT)", "Intermediate code", "Optimization", "Target code", "Execution"):
            result.phase(name).status, result.phase(name).detail = "skipped", ""
        result.semantic_errors, result.ast, result.tac, result.optimized, result.target = [], None, [], [], []
        result.symbols, result.functions = [], []
        self.show(result)
        self.tabs.select(3)

    def run(self, execute: bool) -> None:
        result = self.controller.compile(self.source(), execute=execute, trace=True)
        self.show(result)
        self.tabs.select(0)

    # ---------------------------------------------------------------- display
    def write(self, widget: ScrolledText, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def set_status(self, text: str, kind: str) -> None:
        self.status.configure(text=text, bg=COLORS[kind])

    def show(self, result: CompileResult) -> None:
        self.result = result
        out = ["Phases", fmt.phases(result), "", "Errors", fmt.errors(result), "", "Program output",
               fmt.execution(result).rstrip("\n")]
        self.write(self.output, "\n".join(out))

        self.tokens.delete(*self.tokens.get_children())
        if result.lex:
            for i, t in enumerate(result.lex.tokens, 1):
                self.tokens.insert("", tk.END, values=(i, t.line, t.column, t.token_class.label, t.type.name, t.lexeme))

        self.errors.delete(*self.errors.get_children())
        self.editor.tag_remove("error_line", "1.0", tk.END)
        for kind, line, message in result.errors:
            self.errors.insert("", tk.END, values=(kind, line, message), tags=("error",))
            self.editor.tag_add("error_line", f"{line}.0", f"{line}.end+1c")
        for w in result.warnings:
            self.errors.insert("", tk.END, values=("warning", "", w))

        self.trace.delete(*self.trace.get_children())
        for r in result.trace:
            stack = r.stack if len(r.stack) <= 46 else "… " + r.stack[-44:]   # keep the top visible
            item = self.trace.insert("", tk.END, values=(r.step, stack, r.input, r.action),
                                     tags=("error",) if r.action.startswith("error") else ())
        if result.syntax_error and result.trace:
            self.trace.see(item)                    # show the step where the parser stopped
            self.trace.selection_set(item)

        self.symbols.delete(*self.symbols.get_children())
        for s in result.symbols:
            self.symbols.insert("", tk.END, values=(s.name, s.kind, s.shown_type, s.scope, s.size, s.offset, s.line))
        self.functions.delete(*self.functions.get_children())
        for f in result.functions:
            params = ", ".join(f"{p.type} {p.name}" for p in f.params) or "-"
            self.functions.insert("", tk.END, values=(f.name, f.return_type, params, f.frame_size, f.line))

        self.write(self.ast_text, fmt.ast(result))
        self.draw_ast(result.ast)
        self.write(self.tac, fmt.tac(result))
        self.write(self.opt, fmt.optimized(result))
        self.write(self.target, fmt.target(result))
        self.write(self.vm, fmt.execution(result))

        failed = any(p.status == "error" for p in result.phases)
        self.set_status(fmt.summary(result), "error" if failed else "ok")

    # ------------------------------------------------------------- AST drawing
    def draw_ast(self, root: AST | None) -> None:
        c = self.canvas
        c.delete("all")
        if root is None:
            self.ast_info.configure(text="")
            return
        font, level_gap, gap, pad = ("Helvetica", 9), 64, 14, 8
        widths: dict[int, float] = {}

        def box_width(node: AST) -> float:
            return max(48, len(node.label()) * 6.4 + 2 * pad)

        def subtree(node: AST) -> float:
            own = box_width(node)
            kids = sum(subtree(k) for k in node.children) + gap * max(0, len(node.children) - 1)
            widths[id(node)] = max(own, kids)
            return widths[id(node)]

        positions: dict[int, tuple[float, float]] = {}

        def place(node: AST, left: float, depth: int) -> None:
            total = widths[id(node)]
            positions[id(node)] = (left + total / 2, 30 + depth * level_gap)
            kids_width = sum(widths[id(k)] for k in node.children) + gap * max(0, len(node.children) - 1)
            x = left + (total - kids_width) / 2
            for k in node.children:
                place(k, x, depth + 1)
                x += widths[id(k)] + gap

        subtree(root)
        place(root, 20, 0)

        def draw(node: AST) -> None:
            x, y = positions[id(node)]
            for k in node.children:
                kx, ky = positions[id(k)]
                c.create_line(x, y + 12, kx, ky - 12, fill="#9a9a90")
                draw(k)
            w = box_width(node)
            fill = "#e8f0fb" if node.kind in ("Program", "Function") else (
                "#fff3d6" if node.kind in ("Const", "Var", "Index", "Param") else "#f4f4f1")
            c.create_rectangle(x - w / 2, y - 12, x + w / 2, y + 12, fill=fill, outline="#5c5c57")
            c.create_text(x, y, text=node.label(), font=font)

        draw(root)
        bbox = c.bbox("all")
        c.configure(scrollregion=(0, 0, bbox[2] + 20, bbox[3] + 20))
        # Start the view centered on the root node.
        c.update_idletasks()
        visible = max(c.winfo_width(), 1)
        root_x = positions[id(root)][0]
        c.xview_moveto(max(0.0, (root_x - visible / 2) / (bbox[2] + 20)))
        c.yview_moveto(0)
        self.ast_info.configure(text=f"{root.count()} nodes")

    def export_ast(self) -> None:
        if self.result is None or self.result.ast is None:
            messagebox.showinfo("AST", "Compile a program first.")
            return
        OUTPUTS.mkdir(exist_ok=True)
        dot_path = OUTPUTS / "ast.dot"
        dot_path.write_text(to_dot(self.result.ast), encoding="utf-8")
        message = f"DOT file: {dot_path}"
        if shutil.which("dot"):
            png = OUTPUTS / "ast.png"
            subprocess.run(["dot", "-Tpng", str(dot_path), "-o", str(png)], check=False)
            message += f"\nPNG image: {png}"
        else:
            message += "\nGraphviz is not installed, so only the DOT file was written."
        messagebox.showinfo("AST exported", message)


def launch() -> None:
    root = tk.Tk()
    CompilerGUI(root)
    root.mainloop()
