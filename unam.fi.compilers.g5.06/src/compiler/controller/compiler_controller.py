"""Runs the phases in order and collects everything each one produced.

lexer -> parser (LL(1)) -> SDT (typed AST + semantic checks) -> TAC -> optimizer
      -> target code -> virtual machine

A phase only runs if the previous ones had no errors.
"""

from dataclasses import dataclass, field
from pathlib import Path

from lexer.controller.lexer_controller import LexerController, LexResult
from parser.model.grammar import Grammar
from parser.model.ll1_parser import LL1Parser, ParseError, TraceRow
from parser.model.ll1_table import LL1Table
from parser.model.parse_tree import Node

from ..model.codegen import CodeGenerator, Instr
from ..model.optimizer import OptimizationReport, Optimizer
from ..model.sdt import SemanticError, Translator
from ..model.symbols import FunctionInfo, Symbol
from ..model.syntax_tree import AST
from ..model.tac import Quad, TACGenerator
from ..model.token_adapter import adapt
from ..model.vm import RunResult, VirtualMachine

GRAMMAR_PATH = Path(__file__).resolve().parent.parent / "data" / "grammar.txt"
TABLE_PATH = Path(__file__).resolve().parent.parent / "data" / "ll1_table.csv"

PHASES = ("Lexical analysis", "Syntax analysis", "Semantic analysis (SDT)",
          "Intermediate code", "Optimization", "Target code", "Execution")


@dataclass
class Phase:
    name: str
    status: str = "skipped"      # "ok", "error" or "skipped"
    detail: str = ""


@dataclass
class CompileResult:
    source: str
    phases: list[Phase] = field(default_factory=lambda: [Phase(n) for n in PHASES])
    lex: LexResult | None = None
    parse_tree: Node | None = None
    trace: list[TraceRow] = field(default_factory=list)
    syntax_error: ParseError | None = None
    ast: AST | None = None
    semantic_errors: list[SemanticError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    tac: list[Quad] = field(default_factory=list)
    optimized: list[Quad] = field(default_factory=list)
    optimization: OptimizationReport | None = None
    target: list[Instr] = field(default_factory=list)
    run: RunResult | None = None

    def phase(self, name: str) -> Phase:
        return next(p for p in self.phases if p.name == name)

    @property
    def compiled(self) -> bool:
        return self.phase("Target code").status == "ok"

    @property
    def errors(self) -> list[tuple[str, int, str]]:
        """(phase, line, message) of every error, in the order the phases ran."""
        out = []
        if self.lex:
            out += [("lexical", e.line, f"{e.message} (column {e.column})") for e in self.lex.errors]
        if self.syntax_error:
            out.append(("syntax", self.syntax_error.line, self.syntax_error.message))
        out += [("semantic", e.line, e.message) for e in self.semantic_errors]
        if self.run and self.run.error:
            out.append(("runtime", self.run.error.line, self.run.error.message))
        return out


class CompilerController:
    def __init__(self) -> None:
        self.grammar = Grammar.load(GRAMMAR_PATH)
        self.table = LL1Table(self.grammar)        # raises LL1Conflict if the grammar is not LL(1)
        self.parser = LL1Parser(self.table)
        self.lexer = LexerController()

    def compile(self, text: str, execute: bool = True, trace: bool = False) -> CompileResult:
        result = CompileResult(text)

        # 1. Lexical analysis
        result.lex = self.lexer.run(text)
        lex_phase = result.phase("Lexical analysis")
        if result.lex.errors:
            lex_phase.status, lex_phase.detail = "error", f"{len(result.lex.errors)} lexical error(s)"
            return result
        lex_phase.status, lex_phase.detail = "ok", f"{len(result.lex.tokens)} tokens"

        # 2. Syntax analysis
        syntax = result.phase("Syntax analysis")
        try:
            result.parse_tree = self.parser.parse(adapt(result.lex.tokens), result.trace if trace else None)
        except ParseError as error:
            result.syntax_error = error
            syntax.status, syntax.detail = "error", "1 syntax error"
            return result
        syntax.status, syntax.detail = "ok", "LL(1) parse tree built"

        # 3. Semantic analysis: the SDT builds the typed AST
        sdt = Translator()
        result.ast = sdt.translate(result.parse_tree)
        result.semantic_errors, result.warnings = sdt.errors, sdt.warnings
        result.symbols, result.functions = sdt.scopes.all, sdt.functions.entries()
        semantic = result.phase("Semantic analysis (SDT)")
        if sdt.errors:
            semantic.status, semantic.detail = "error", f"{len(sdt.errors)} semantic error(s)"
            return result
        semantic.status, semantic.detail = "ok", f"AST with {result.ast.count()} nodes"

        # 4. Intermediate code
        result.tac = TACGenerator().generate(result.ast)
        result.phase("Intermediate code").status = "ok"
        result.phase("Intermediate code").detail = f"{len(result.tac)} TAC instructions"

        # 5. Optimization
        result.optimized, result.optimization = Optimizer().optimize(result.tac)
        result.phase("Optimization").status = "ok"
        result.phase("Optimization").detail = f"{len(result.tac)} -> {len(result.optimized)} instructions"

        # 6. Target code
        globals_ = [s for s in result.symbols if s.level == 0]
        result.target = CodeGenerator().generate(result.optimized, globals_)
        result.phase("Target code").status = "ok"
        result.phase("Target code").detail = f"{len(result.target)} stack-machine instructions"

        # 7. Execution
        if execute:
            run_phase = result.phase("Execution")
            if not any(f.name == "main" for f in result.functions):
                run_phase.detail = "no function 'main'"
                return result
            result.run = VirtualMachine(result.target).run()
            if result.run.error:
                run_phase.status, run_phase.detail = "error", str(result.run.error)
            else:
                run_phase.status = "ok"
                run_phase.detail = f"{result.run.steps} instructions executed, main returned {result.run.exit_value}"
        return result
