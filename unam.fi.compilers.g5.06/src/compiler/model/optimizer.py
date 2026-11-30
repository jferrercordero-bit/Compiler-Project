"""Machine-independent optimizations on the three-address code.

All of them keep the behavior of the program:
  1. constant folding and constant propagation inside each basic block
  2. copy propagation inside each basic block
  3. algebraic simplification (x + 0, x * 1, x * 0...)
  4. branches with a constant condition
  5. dead code: temporaries that are never read and code that can never run
  6. jump cleanup: jumps to the next instruction, jump chains and unused labels
"""

from collections import Counter
from dataclasses import dataclass, field

from .symbols import is_temp_name
from .tac import BINARY_OPS, Lit, Quad

_ENDS_BLOCK = ("goto", "if", "ifFalse", "return", "halt", "call")
_UNCONDITIONAL = ("goto", "return", "halt")


def is_temp(x) -> bool:
    return isinstance(x, str) and is_temp_name(x)


def c_div(a, b):
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool):
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q
    return a / b


def c_mod(a, b):
    return a - b * c_div(a, b)


def evaluate(op: str, a, b=None):
    """Computes an operation the same way the virtual machine does."""
    if op == "+": return a + b
    if op == "-": return a - b
    if op == "*": return a * b
    if op == "/": return c_div(a, b)
    if op == "%": return c_mod(a, b)
    if op == "<": return a < b
    if op == "<=": return a <= b
    if op == ">": return a > b
    if op == ">=": return a >= b
    if op == "==": return a == b
    if op == "!=": return a != b
    if op == "neg": return -a
    if op == "!": return not a
    raise ValueError(op)


def truthy(v) -> bool:
    return v != "\0" if isinstance(v, str) else bool(v)


@dataclass
class OptimizationReport:
    counts: Counter = field(default_factory=Counter)
    before: int = 0
    after: int = 0

    def lines(self) -> list[str]:
        out = [f"{self.before} instructions before, {self.after} after "
               f"({self.before - self.after} removed)"]
        for name, n in self.counts.most_common():
            out.append(f"  {name}: {n}")
        return out


class Optimizer:
    MAX_PASSES = 10

    def optimize(self, code: list[Quad]) -> tuple[list[Quad], OptimizationReport]:
        report = OptimizationReport(before=len(code))
        code = [Quad(q.op, q.arg1, q.arg2, q.result, q.line) for q in code]
        for _ in range(self.MAX_PASSES):
            snapshot = [str(q) for q in code]
            code = self.local_pass(code, report)
            code = self.merge_copies(code, report)
            code = self.dead_temporaries(code, report)
            code = self.unreachable(code, report)
            code = self.jumps(code, report)
            if [str(q) for q in code] == snapshot:
                break
        report.after = len(code)
        return code, report

    # ------------------------------------------------------- inside basic blocks
    def local_pass(self, code: list[Quad], report: OptimizationReport) -> list[Quad]:
        out: list[Quad] = []
        env: dict[str, object] = {}       # name -> Lit (constant) or name (copy)
        for q in code:
            if q.op in ("label", "func", "endfunc"):
                env.clear()
            self._substitute(q, env, report)
            q = self._fold(q, report)
            if q is None:
                continue
            out.append(q)
            d = q.defines
            if d is not None:
                env.pop(d, None)
                for k in [k for k, v in env.items() if v == d]:
                    del env[k]
                if q.op == "=" and q.arg1 != d:
                    env[d] = q.arg1
            if q.op in _ENDS_BLOCK:
                env.clear()
        return out

    def _substitute(self, q: Quad, env: dict, report: OptimizationReport) -> None:
        def sub(x):
            if isinstance(x, str) and x in env:
                report.counts["constant propagation" if isinstance(env[x], Lit) else "copy propagation"] += 1
                return env[x]
            return x
        if q.op in ("=", "neg", "!", "cast", "param", "print", "if", "ifFalse", "return"):
            q.arg1 = sub(q.arg1)
        elif q.op in BINARY_OPS:
            q.arg1, q.arg2 = sub(q.arg1), sub(q.arg2)
        elif q.op == "=[]":
            q.arg2 = sub(q.arg2)
        elif q.op == "[]=":
            q.arg1, q.arg2 = sub(q.arg1), sub(q.arg2)

    def _fold(self, q: Quad, report: OptimizationReport) -> Quad | None:
        a, b = q.arg1, q.arg2
        if q.op in BINARY_OPS and isinstance(a, Lit) and isinstance(b, Lit):
            if q.op in ("/", "%") and b.value == 0:
                return q                                  # left for the VM to report
            report.counts["constant folding"] += 1
            return Quad("=", Lit(evaluate(q.op, a.value, b.value)), None, q.result, q.line)
        if q.op in ("neg", "!") and isinstance(a, Lit):
            report.counts["constant folding"] += 1
            return Quad("=", Lit(evaluate(q.op, a.value)), None, q.result, q.line)
        if q.op == "cast" and isinstance(a, Lit):
            report.counts["constant folding"] += 1
            return Quad("=", Lit(float(a.value)), None, q.result, q.line)
        if q.op in ("+", "-", "*", "/"):
            simplified = self._algebra(q)
            if simplified is not None:
                report.counts["algebraic simplification"] += 1
                return simplified
        if q.op in ("if", "ifFalse") and isinstance(a, Lit):
            report.counts["constant branch"] += 1
            jumps = truthy(a.value) == (q.op == "if")
            return Quad("goto", None, None, q.result, q.line) if jumps else None
        return q

    @staticmethod
    def _algebra(q: Quad) -> Quad | None:
        a, b = q.arg1, q.arg2
        value = lambda x: x.value if isinstance(x, Lit) and not isinstance(x.value, bool) else None
        va, vb = value(a), value(b)
        if q.op == "+" and vb == 0: return Quad("=", a, None, q.result, q.line)
        if q.op == "+" and va == 0: return Quad("=", b, None, q.result, q.line)
        if q.op == "-" and vb == 0: return Quad("=", a, None, q.result, q.line)
        if q.op == "*" and vb == 1: return Quad("=", a, None, q.result, q.line)
        if q.op == "*" and va == 1: return Quad("=", b, None, q.result, q.line)
        if q.op == "*" and vb == 0: return Quad("=", b, None, q.result, q.line)
        if q.op == "*" and va == 0: return Quad("=", a, None, q.result, q.line)
        if q.op == "/" and vb == 1: return Quad("=", a, None, q.result, q.line)
        return None

    # ------------------------------------------------------------ whole program
    @staticmethod
    def _read_count(code: list[Quad]) -> Counter:
        reads: Counter = Counter()
        for q in code:
            for x in q.uses():
                if isinstance(x, str):
                    reads[x] += 1
        return reads

    def merge_copies(self, code: list[Quad], report: OptimizationReport) -> list[Quad]:
        """t = a op b ; x = t   ->   x = a op b   (when t is read only there)."""
        reads = self._read_count(code)
        out: list[Quad] = []
        for q in code:
            prev = out[-1] if out else None
            if (q.op == "=" and is_temp(q.arg1) and prev is not None and prev.defines == q.arg1
                    and reads[q.arg1] == 1 and prev.op != "call"):
                prev.result = q.result
                report.counts["copy merged into its operation"] += 1
                continue
            out.append(q)
        return out

    def dead_temporaries(self, code: list[Quad], report: OptimizationReport) -> list[Quad]:
        reads = self._read_count(code)
        out = []
        for q in code:
            d = q.defines
            if is_temp(d) and reads[d] == 0:
                if q.op == "call":                      # the call stays, its result is dropped
                    if q.result is not None:
                        q.result = None
                        report.counts["unused call result dropped"] += 1
                    out.append(q)
                    continue
                report.counts["dead code (unused temporary)"] += 1
                continue
            out.append(q)
        return out

    def unreachable(self, code: list[Quad], report: OptimizationReport) -> list[Quad]:
        out, dead = [], False
        for q in code:
            if q.op in ("label", "func", "endfunc"):
                dead = False
            if dead:
                report.counts["dead code (unreachable)"] += 1
                continue
            out.append(q)
            if q.op in _UNCONDITIONAL:
                dead = True
        return out

    def jumps(self, code: list[Quad], report: OptimizationReport) -> list[Quad]:
        # Jump chains: goto L1 where L1: goto L2  ->  goto L2
        target_of = {}
        for i, q in enumerate(code[:-1]):
            if q.op == "label" and code[i + 1].op == "goto":
                target_of[q.result] = code[i + 1].result
        for q in code:
            if q.op in ("goto", "if", "ifFalse"):
                seen = set()
                while q.result in target_of and q.result not in seen and target_of[q.result] != q.result:
                    seen.add(q.result)
                    q.result = target_of[q.result]
                    report.counts["jump chain shortened"] += 1
        # A jump to the label right after it does nothing.
        out = []
        for i, q in enumerate(code):
            following_labels = []
            for n in code[i + 1:]:
                if n.op != "label":
                    break
                following_labels.append(n.result)
            if q.op in ("goto", "if", "ifFalse") and q.result in following_labels:
                report.counts["jump to next instruction removed"] += 1
                continue
            out.append(q)
        # Labels that nobody jumps to.
        used = {q.result for q in out if q.op in ("goto", "if", "ifFalse")}
        final = []
        for q in out:
            if q.op == "label" and q.result not in used:
                report.counts["unused label removed"] += 1
                continue
            final.append(q)
        return final
