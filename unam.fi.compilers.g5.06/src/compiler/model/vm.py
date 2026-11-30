"""Virtual machine that runs the stack-machine target code."""

from dataclasses import dataclass, field

from .codegen import Instr
from .optimizer import c_div, c_mod, truthy
from .tac import Lit, format_value

_BINARY = {
    "ADD": lambda a, b: a + b, "SUB": lambda a, b: a - b, "MUL": lambda a, b: a * b,
    "LT": lambda a, b: a < b, "LE": lambda a, b: a <= b, "GT": lambda a, b: a > b,
    "GE": lambda a, b: a >= b, "EQ": lambda a, b: a == b, "NE": lambda a, b: a != b,
}


class VMError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.message = message

    def __str__(self) -> str:
        where = f" in line {self.line}" if self.line else ""
        return f"runtime error{where}: {self.message}"


@dataclass
class Frame:
    function: str
    locals: dict = field(default_factory=dict)
    return_pc: int = -1


@dataclass
class RunResult:
    output: str
    error: VMError | None
    steps: int
    exit_value: object = None


def format_printf(fmt: str, args: list) -> str:
    out, i, k = [], 0, 0
    while i < len(fmt):
        ch = fmt[i]
        if ch != "%":
            out.append(ch)
            i += 1
            continue
        j = i + 1
        if fmt[j] == "%":
            out.append("%")
            i = j + 1
            continue
        precision = 6
        if fmt[j] == ".":
            j += 1
            start = j
            while fmt[j].isdigit():
                j += 1
            precision = int(fmt[start:j] or 0)
        conv, value = fmt[j], args[k]
        k += 1
        if conv in "di":
            out.append(str(int(value)))
        elif conv == "f":
            out.append(f"{float(value):.{precision}f}")
        elif conv == "c":
            out.append(str(value))
        elif conv == "b":
            out.append("true" if value else "false")
        i = j + 1
    return "".join(out)


class VirtualMachine:
    MAX_STEPS = 1_000_000
    MAX_DEPTH = 500

    def __init__(self, code: list[Instr]) -> None:
        self.code = code
        self.labels = {}
        self.functions = {}
        self.global_names = set()
        for i, ins in enumerate(code):
            if ins.op == "LABEL":
                self.labels[ins.arg] = i
            elif ins.op == "FUNC":
                self.functions[ins.arg] = (i, ins.arg2)
            elif ins.op == "GLOBAL":
                self.global_names.add(ins.arg)

    def run(self) -> RunResult:
        self.stack, self.frames, self.globals, self.output = [], [], {}, []
        steps, pc, exit_value = 0, 0, None
        try:
            while True:
                if steps >= self.MAX_STEPS:
                    raise VMError(0, f"execution stopped after {self.MAX_STEPS} instructions (infinite loop?)")
                ins = self.code[pc]
                steps += 1
                pc += 1
                op = ins.op
                if op in ("GLOBAL", "LABEL", "FUNC"):
                    continue
                if op == "HALT":
                    break
                if op == "PUSH":
                    self.stack.append(ins.arg.value)
                elif op == "LOAD":
                    self.stack.append(self.load(ins.arg, ins.line))
                elif op == "STORE":
                    self.store(ins.arg, self.stack.pop())
                elif op == "POP":
                    self.stack.pop()
                elif op in _BINARY:
                    b, a = self.stack.pop(), self.stack.pop()
                    self.stack.append(_BINARY[op](a, b))
                elif op in ("DIV", "MOD"):
                    b, a = self.stack.pop(), self.stack.pop()
                    if b == 0:
                        raise VMError(ins.line, "division by zero")
                    self.stack.append(c_div(a, b) if op == "DIV" else c_mod(a, b))
                elif op == "NEG":
                    self.stack.append(-self.stack.pop())
                elif op == "NOT":
                    self.stack.append(not truthy(self.stack.pop()))
                elif op == "TOFLOAT":
                    self.stack.append(float(self.stack.pop()))
                elif op == "JMP":
                    pc = self.labels[ins.arg]
                elif op == "JZ":
                    if not truthy(self.stack.pop()):
                        pc = self.labels[ins.arg]
                elif op == "JNZ":
                    if truthy(self.stack.pop()):
                        pc = self.labels[ins.arg]
                elif op == "ALLOC":
                    default = self.stack.pop()
                    self.store(ins.arg, [default] * ins.arg2.value)
                elif op == "LOADA":
                    array = self.load(ins.arg, ins.line)
                    index = self.stack.pop()
                    self.check_index(ins, array, index)
                    self.stack.append(array[index])
                elif op == "STOREA":
                    value, index = self.stack.pop(), self.stack.pop()
                    array = self.load(ins.arg, ins.line)
                    self.check_index(ins, array, index)
                    array[index] = value
                elif op == "CALL":
                    start, params = self.functions[ins.arg]
                    args = [self.stack.pop() for _ in range(ins.arg2)][::-1]
                    if len(self.frames) >= self.MAX_DEPTH:
                        raise VMError(ins.line, f"too many nested calls ({self.MAX_DEPTH}): infinite recursion?")
                    self.frames.append(Frame(ins.arg, dict(zip(params, args)), pc))
                    pc = start + 1
                elif op in ("RET", "RETV"):
                    value = self.stack.pop() if op == "RETV" else None
                    frame = self.frames.pop()
                    pc = frame.return_pc
                    self.stack.append(value)
                    if not self.frames:
                        exit_value = value
                elif op == "PRINT":
                    self.output.append(format_value(self.stack.pop()) + "\n")
                elif op == "PRINTF":
                    n = ins.arg2
                    args = self.stack[len(self.stack) - n:] if n else []
                    del self.stack[len(self.stack) - n:]
                    self.output.append(format_printf(ins.arg.value, args))
                else:
                    raise VMError(ins.line, f"unknown instruction {op}")
        except VMError as error:
            return RunResult("".join(self.output), error, steps, exit_value)
        return RunResult("".join(self.output), None, steps, exit_value)

    # ------------------------------------------------------------------ memory
    def area(self, name: str) -> dict:
        if name in self.global_names or not self.frames:
            return self.globals
        return self.frames[-1].locals

    def load(self, name: str, line: int):
        area = self.area(name)
        if name not in area:
            raise VMError(line, f"variable '{_source_name(name)}' is used before it has a value")
        return area[name]

    def store(self, name: str, value) -> None:
        self.area(name)[name] = value

    @staticmethod
    def check_index(ins: Instr, array: list, index) -> None:
        if not 0 <= index < len(array):
            raise VMError(ins.line, f"index {index} is out of bounds for '{_source_name(ins.arg)}' (size {len(array)})")


def _source_name(ir_name: str) -> str:
    base, _, suffix = ir_name.rpartition("_")
    return base if base and suffix.isdigit() else ir_name
