"""Intermediate code: three-address code (TAC) generated from the typed AST."""

from dataclasses import dataclass, field
from typing import Any

from .syntax_tree import AST

DEFAULT = {"int": 0, "float": 0.0, "double": 0.0, "char": "\0", "bool": False}
BINARY_OPS = ("+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=")


@dataclass(frozen=True)
class Lit:
    """A constant operand."""
    value: Any

    def __str__(self) -> str:
        return format_value(self.value, literal=True)


def format_value(v: Any, literal: bool = False) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.1f}" if v == int(v) else f"{round(v, 6)}"
    if isinstance(v, str):
        if literal:
            body = v.encode("unicode_escape").decode()
            return f"'{body}'" if len(v) == 1 else f'"{body}"'
        return v
    return str(v)


@dataclass(eq=False)
class Quad:
    op: str
    arg1: Any = None
    arg2: Any = None
    result: Any = None
    line: int = 0

    def __str__(self) -> str:
        a, b, r, op = self.arg1, self.arg2, self.result, self.op
        if op == "=":
            return f"{r} = {a}"
        if op in BINARY_OPS:
            return f"{r} = {a} {op} {b}"
        if op == "neg":
            return f"{r} = -{a}"
        if op == "!":
            return f"{r} = !{a}"
        if op == "cast":
            return f"{r} = ({b}) {a}"
        if op == "=[]":
            return f"{r} = {a}[{b}]"
        if op == "[]=":
            return f"{r}[{a}] = {b}"
        if op == "goto":
            return f"goto {r}"
        if op in ("if", "ifFalse"):
            return f"{op} {a} goto {r}"
        if op == "label":
            return f"{r}:"
        if op == "param":
            return f"param {a}"
        if op == "call":
            return f"{r} = call {a}, {b}" if r is not None else f"call {a}, {b}"
        if op == "return":
            return "return" if a is None else f"return {a}"
        if op == "func":
            return f"func {a}({', '.join(b)})"
        if op == "endfunc":
            return f"endfunc {a}"
        if op == "print":
            return f"print {a}"
        if op == "printf":
            return f"printf {a}, {b}"
        if op == "array":
            return f"array {r}[{a}] : {b}"
        if op == "halt":
            return "halt"
        raise ValueError(op)

    def uses(self) -> list[Any]:
        """Operands read by the instruction."""
        if self.op in ("=", "neg", "!", "cast", "param", "print", "if", "ifFalse", "return"):
            return [self.arg1]
        if self.op in BINARY_OPS or self.op == "=[]":
            return [self.arg1, self.arg2]
        if self.op == "[]=":
            return [self.arg1, self.arg2, self.result]
        return []

    @property
    def defines(self) -> Any:
        """Name written by the instruction, or None."""
        if self.op in ("=", "neg", "!", "cast", "=[]", "call") or self.op in BINARY_OPS:
            return self.result
        return None


def listing(code: list[Quad]) -> str:
    lines = []
    for q in code:
        if q.op in ("label", "func", "endfunc"):
            lines.append(str(q))
        else:
            lines.append("    " + str(q))
    return "\n".join(lines)


class TACGenerator:
    def __init__(self) -> None:
        self.code: list[Quad] = []
        self.temp_count = 0
        self.label_count = 0
        self.break_labels: list[str] = []
        self.continue_labels: list[str] = []

    def temp(self) -> str:
        self.temp_count += 1
        return f"t{self.temp_count}"

    def label(self) -> str:
        self.label_count += 1
        return f"L{self.label_count}"

    def emit(self, op, arg1=None, arg2=None, result=None, line=0) -> None:
        self.code.append(Quad(op, arg1, arg2, result, line))

    # ---------------------------------------------------------------- program
    def generate(self, program: AST) -> list[Quad]:
        functions = [n for n in program.children if n.kind == "Function"]
        for decl in program.children:
            if decl.kind != "Function":
                self.declaration(decl, is_global=True)
        if any(f.value == "main" for f in functions):
            self.emit("call", "main", 0, self.temp())
        self.emit("halt")
        for f in functions:
            self.function(f)
        return self.code

    def function(self, node: AST) -> None:
        info = node.info["function"]
        params = [p.ir_name for p in info.params]
        self.emit("func", node.value, params, line=node.line)
        for stmt in node.children[1].children:
            self.statement(stmt)
        if not self.code or self.code[-1].op != "return":
            self.emit("return")
        self.emit("endfunc", node.value)

    # -------------------------------------------------------------- statements
    def declaration(self, node: AST, is_global: bool = False) -> None:
        sym = node.info.get("symbol")
        if sym is None:
            return
        if node.kind == "ArrayDecl":
            total = 1
            for d in sym.dims:
                total *= d
            self.emit("array", total, sym.type, sym.ir_name, node.line)
            if node.children:
                values = node.children[0].children
                if sym.dims and len(sym.dims) == 2:
                    for r, row in enumerate(values):
                        for c, item in enumerate(row.children):
                            self.emit("[]=", Lit(r * sym.dims[1] + c), self.expr(item), sym.ir_name, item.line)
                else:
                    for k, item in enumerate(values):
                        self.emit("[]=", Lit(k), self.expr(item), sym.ir_name, item.line)
            return
        if node.children:
            self.emit("=", self.expr(node.children[0]), None, sym.ir_name, node.line)
        elif is_global:
            self.emit("=", Lit(DEFAULT.get(sym.type, 0)), None, sym.ir_name, node.line)

    def statement(self, node: AST) -> None:
        k = node.kind
        if k in ("VarDecl", "ArrayDecl"):
            self.declaration(node)
        elif k == "Assign":
            sym = node.info.get("symbol")
            value = self.expr(node.children[0])
            if sym is not None:
                self.emit("=", value, None, sym.ir_name, node.line)
        elif k == "ArrayAssign":
            sym = node.info.get("symbol")
            index = self.linear_index(node.children[:-1], sym)
            value = self.expr(node.children[-1])
            if sym is not None:
                self.emit("[]=", index, value, sym.ir_name, node.line)
        elif k == "Block":
            for stmt in node.children:
                self.statement(stmt)
        elif k == "If":
            self.if_stmt(node)
        elif k == "While":
            self.while_stmt(node)
        elif k == "For":
            self.for_stmt(node)
        elif k == "Switch":
            self.switch_stmt(node)
        elif k == "Break":
            self.emit("goto", result=self.break_labels[-1], line=node.line)
        elif k == "Continue":
            self.emit("goto", result=self.continue_labels[-1], line=node.line)
        elif k == "Return":
            value = self.expr(node.children[0]) if node.children else None
            self.emit("return", value, line=node.line)
        elif k == "Print":
            self.emit("print", self.expr(node.children[0]), line=node.line)
        elif k == "Printf":
            values = [self.expr(a) for a in node.children]
            for v in values:
                self.emit("param", v, line=node.line)
            self.emit("printf", Lit(node.value), len(values), line=node.line)
        elif k == "Call":
            self.call(node, want_result=False)
        elif k == "Empty":
            pass
        else:
            raise ValueError(f"unknown statement {k}")

    def if_stmt(self, node: AST) -> None:
        cond = self.expr(node.children[0])
        else_label = self.label()
        self.emit("ifFalse", cond, None, else_label, node.line)
        self.statement(node.children[1])
        if len(node.children) == 3:
            end = self.label()
            self.emit("goto", result=end)
            self.emit("label", result=else_label)
            self.statement(node.children[2])
            self.emit("label", result=end)
        else:
            self.emit("label", result=else_label)

    def while_stmt(self, node: AST) -> None:
        begin, end = self.label(), self.label()
        self.emit("label", result=begin)
        cond = self.expr(node.children[0])
        self.emit("ifFalse", cond, None, end, node.line)
        self.loop_body(node.children[1], end, begin)
        self.emit("goto", result=begin)
        self.emit("label", result=end)

    def for_stmt(self, node: AST) -> None:
        init, cond, update, body = node.children
        self.statement(init)
        begin, step, end = self.label(), self.label(), self.label()
        self.emit("label", result=begin)
        if cond.kind != "Empty":
            self.emit("ifFalse", self.expr(cond), None, end, node.line)
        self.loop_body(body, end, step)
        self.emit("label", result=step)
        self.statement(update)
        self.emit("goto", result=begin)
        self.emit("label", result=end)

    def loop_body(self, body: AST, break_label: str, continue_label: str) -> None:
        self.break_labels.append(break_label)
        self.continue_labels.append(continue_label)
        self.statement(body)
        self.break_labels.pop()
        self.continue_labels.pop()

    def switch_stmt(self, node: AST) -> None:
        subject = self.expr(node.children[0])   # evaluated once, before the comparisons
        end = self.label()
        arms = node.children[1:]
        labels = [self.label() for _ in arms]
        for arm, lab in zip(arms, labels):
            if arm.kind == "Case":
                t = self.temp()
                self.emit("==", subject, Lit(arm.value), t, arm.line)
                self.emit("if", t, None, lab, arm.line)
        default = [lab for arm, lab in zip(arms, labels) if arm.kind == "Default"]
        self.emit("goto", result=default[0] if default else end)
        self.break_labels.append(end)
        for arm, lab in zip(arms, labels):
            self.emit("label", result=lab)
            for stmt in arm.children:
                self.statement(stmt)
        self.break_labels.pop()
        self.emit("label", result=end)

    # ------------------------------------------------------------- expressions
    def linear_index(self, indices: list[AST], sym) -> Any:
        first = self.expr(indices[0])
        if len(indices) == 1 or sym is None:
            return first
        row = self.temp()
        self.emit("*", first, Lit(sym.dims[1]), row)
        index = self.temp()
        self.emit("+", row, self.expr(indices[1]), index)
        return index

    def call(self, node: AST, want_result: bool) -> Any:
        values = [self.expr(a) for a in node.children]
        for v in values:
            self.emit("param", v, line=node.line)
        result = self.temp() if want_result else None
        self.emit("call", node.value, len(values), result, node.line)
        return result

    def expr(self, node: AST) -> Any:
        k = node.kind
        if k == "Const":
            return Lit(node.value)
        if k == "Var":
            return node.info["symbol"].ir_name
        if k == "Index":
            sym = node.info["symbol"]
            index = self.linear_index(node.children, sym)
            t = self.temp()
            self.emit("=[]", sym.ir_name, index, t, node.line)
            return t
        if k == "Call":
            return self.call(node, want_result=True)
        if k == "Cast":
            value = self.expr(node.children[0])
            t = self.temp()
            self.emit("cast", value, node.value, t, node.line)
            return t
        if k == "UnOp":
            value = self.expr(node.children[0])
            t = self.temp()
            self.emit("neg" if node.value == "-" else "!", value, None, t, node.line)
            return t
        if k == "AssignExpr":
            target, value = node.children
            sym = target.info["symbol"]
            v = self.expr(value)
            if target.kind == "Var":
                self.emit("=", v, None, sym.ir_name, node.line)
                return sym.ir_name
            self.emit("[]=", self.linear_index(target.children, sym), v, sym.ir_name, node.line)
            return v
        if k == "BinOp" and node.value in ("&&", "||"):
            return self.short_circuit(node)
        if k == "BinOp":
            a = self.expr(node.children[0])
            b = self.expr(node.children[1])
            t = self.temp()
            self.emit(node.value, a, b, t, node.line)
            return t
        raise ValueError(f"unknown expression {k}")

    def short_circuit(self, node: AST) -> str:
        """a && b stops at the first false operand, a || b at the first true one."""
        t, decided, end = self.temp(), self.label(), self.label()
        jump = "ifFalse" if node.value == "&&" else "if"
        self.emit(jump, self.expr(node.children[0]), None, decided, node.line)
        self.emit(jump, self.expr(node.children[1]), None, decided, node.line)
        self.emit("=", Lit(node.value == "&&"), None, t)
        self.emit("goto", result=end)
        self.emit("label", result=decided)
        self.emit("=", Lit(node.value != "&&"), None, t)
        self.emit("label", result=end)
        return t
