"""Text for every artifact of a compilation. Used by the terminal interface and the GUI."""

from ..controller.compiler_controller import CompileResult
from ..model.codegen import listing as target_listing
from ..model.tac import listing as tac_listing

MARK = {"ok": "[OK]   ", "error": "[ERROR]", "skipped": "[--]   "}


def phases(result: CompileResult) -> str:
    lines = []
    for p in result.phases:
        lines.append(f"{MARK[p.status]} {p.name:<26} {p.detail}".rstrip())
    return "\n".join(lines)


def errors(result: CompileResult) -> str:
    lines = [f"error in line {line}: {kind} error: {message}" for kind, line, message in result.errors]
    lines += [f"warning: {w}" for w in result.warnings]
    return "\n".join(lines) if lines else "No errors."


def tokens(result: CompileResult) -> str:
    if result.lex is None:
        return ""
    rows = [f"{'#':>4}  {'Line':>4}  {'Col':>4}  {'Class':<12} {'Type':<12} Lexeme"]
    for i, t in enumerate(result.lex.tokens, 1):
        rows.append(f"{i:>4}  {t.line:>4}  {t.column:>4}  {t.token_class.label:<12} {t.type.name:<12} {t.lexeme}")
    return "\n".join(rows)


def symbols(result: CompileResult) -> str:
    if not result.symbols:
        return "The symbol table is empty."
    rows = [f"{'Name':<12} {'Kind':<10} {'Type':<12} {'Scope':<18} {'Size':>5} {'Address':>8} {'Line':>5}  IR name"]
    for s in result.symbols:
        rows.append(f"{s.name:<12} {s.kind:<10} {s.shown_type:<12} {s.scope:<18} {s.size:>5} "
                    f"{s.offset:>8} {s.line:>5}  {s.ir_name}")
    return "\n".join(rows)


def functions(result: CompileResult) -> str:
    if not result.functions:
        return "The function table is empty."
    rows = [f"{'Name':<12} {'Returns':<8} {'Parameters':<30} {'Frame':>6} {'Line':>5}"]
    for f in result.functions:
        params = ", ".join(f"{p.type} {p.name}" for p in f.params) or "-"
        rows.append(f"{f.name:<12} {f.return_type:<8} {params:<30} {f.frame_size:>6} {f.line:>5}")
    return "\n".join(rows)


def ast(result: CompileResult) -> str:
    return result.ast.render() if result.ast else ""


def tac(result: CompileResult) -> str:
    return tac_listing(result.tac) if result.tac else ""


def optimized(result: CompileResult) -> str:
    if not result.optimized:
        return ""
    return tac_listing(result.optimized) + "\n\n; " + "\n; ".join(result.optimization.lines())


def target(result: CompileResult) -> str:
    return target_listing(result.target) if result.target else ""


def trace(result: CompileResult) -> str:
    rows = [f"{r.step:>5}  {r.stack[-60:]:<60}  {r.input[:40]:<40}  {r.action}" for r in result.trace]
    return "\n".join(rows)


def execution(result: CompileResult) -> str:
    if result.run is None:
        failed = next((p.name for p in result.phases if p.status == "error"), None)
        reason = result.phase("Execution").detail or (f"{failed.lower()} failed" if failed else "not requested")
        return f"(not executed: {reason})"
    text = result.run.output
    if result.run.error:
        text += ("" if text.endswith("\n") or not text else "\n") + str(result.run.error)
    return text


def summary(result: CompileResult) -> str:
    if result.run is not None and result.run.error is None:
        return "Compilation and execution finished without errors."
    if result.compiled and result.run is None:
        return "Compilation finished without errors."
    failed = next((p.name for p in result.phases if p.status == "error"), None)
    return f"Compilation stopped in: {failed}." if failed else "Compilation finished."
