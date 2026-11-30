"""Target code: assembly for a stack machine, generated from the optimized TAC.

The machine has an operand stack, a frame per function call (locals and parameters) and
a global area. Every TAC instruction becomes a short sequence: push the operands, apply
the operation, store the result.
"""

from dataclasses import dataclass
from typing import Any

from .symbols import Symbol
from .tac import DEFAULT, Lit, Quad, format_value

OPCODES = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "%": "MOD",
           "<": "LT", "<=": "LE", ">": "GT", ">=": "GE", "==": "EQ", "!=": "NE"}


@dataclass(frozen=True)
class Instr:
    op: str
    arg: Any = None
    arg2: Any = None
    line: int = 0

    def __str__(self) -> str:
        if self.op == "LABEL":
            return f"{self.arg}:"
        if self.op == "FUNC":
            return f"{self.arg}:" + (f"          ; params: {', '.join(self.arg2)}" if self.arg2 else "")
        args = []
        for x in (self.arg, self.arg2):
            if x is None:
                continue
            args.append(format_value(x.value, literal=True) if isinstance(x, Lit) else str(x))
        return f"    {self.op:<8}{', '.join(args)}".rstrip()


class CodeGenerator:
    def generate(self, code: list[Quad], globals_: list[Symbol]) -> list[Instr]:
        out: list[Instr] = []
        for sym in globals_:
            out.append(Instr("GLOBAL", sym.ir_name, sym.size))
        for q in code:
            out.extend(self.translate(q))
        return out

    @staticmethod
    def push(x: Any, line: int) -> Instr:
        return Instr("PUSH", x, None, line) if isinstance(x, Lit) else Instr("LOAD", x, None, line)

    def translate(self, q: Quad) -> list[Instr]:
        op, a, b, r, ln = q.op, q.arg1, q.arg2, q.result, q.line
        p = lambda x: self.push(x, ln)
        if op == "=":
            return [p(a), Instr("STORE", r, None, ln)]
        if op in OPCODES:
            return [p(a), p(b), Instr(OPCODES[op], None, None, ln), Instr("STORE", r, None, ln)]
        if op == "neg":
            return [p(a), Instr("NEG", None, None, ln), Instr("STORE", r, None, ln)]
        if op == "!":
            return [p(a), Instr("NOT", None, None, ln), Instr("STORE", r, None, ln)]
        if op == "cast":
            return [p(a), Instr("TOFLOAT", None, None, ln), Instr("STORE", r, None, ln)]
        if op == "=[]":
            return [p(b), Instr("LOADA", a, None, ln), Instr("STORE", r, None, ln)]
        if op == "[]=":
            return [p(a), p(b), Instr("STOREA", r, None, ln)]
        if op == "goto":
            return [Instr("JMP", r, None, ln)]
        if op == "if":
            return [p(a), Instr("JNZ", r, None, ln)]
        if op == "ifFalse":
            return [p(a), Instr("JZ", r, None, ln)]
        if op == "label":
            return [Instr("LABEL", r)]
        if op == "param":
            return [p(a)]
        if op == "call":
            after = Instr("STORE", r, None, ln) if r is not None else Instr("POP", None, None, ln)
            return [Instr("CALL", a, b, ln), after]
        if op == "return":
            return [p(a), Instr("RETV", None, None, ln)] if a is not None else [Instr("RET", None, None, ln)]
        if op == "func":
            return [Instr("FUNC", a, tuple(b))]
        if op == "endfunc":
            return []
        if op == "print":
            return [p(a), Instr("PRINT", None, None, ln)]
        if op == "printf":
            return [Instr("PRINTF", a, b, ln)]
        if op == "array":
            # The element default (0, 0.0, '\0' or false) is pushed first, then ALLOC pops it.
            return [Instr("PUSH", Lit(DEFAULT.get(b, 0)), None, ln), Instr("ALLOC", r, Lit(a), ln)]
        if op == "halt":
            return [Instr("HALT")]
        raise ValueError(op)


def listing(code: list[Instr]) -> str:
    return "\n".join(str(i) for i in code)
