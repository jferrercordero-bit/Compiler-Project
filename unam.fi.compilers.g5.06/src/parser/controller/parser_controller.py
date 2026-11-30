"""Ejecuta las fases en orden: lexer → tokens → parser LL(1) → árbol → SDT."""

from dataclasses import dataclass, field

from lexer.controller.lexer_controller import LexerController
from lexer.model.error_handler import LexicalError
from lexer.model.symbol_table import SymbolTable

from ..model.grammar import Grammar
from ..model.ll1_parser import LL1Parser, ParseError, TraceRow
from ..model.ll1_table import LL1Table
from ..model.parse_tree import Node
from ..model.sdt import SDTError, SDTEvaluator
from ..model.token_adapter import InputSymbol, adapt


@dataclass
class ParseResult:
    input: list[InputSymbol]
    symbols: SymbolTable
    lexical_errors: list[LexicalError] = field(default_factory=list)
    syntax_error: ParseError | None = None
    sdt_errors: list[SDTError] = field(default_factory=list)
    tree: Node | None = None
    trace: list[TraceRow] = field(default_factory=list)

    @property
    def parsing_ok(self) -> bool:
        return not self.lexical_errors and self.syntax_error is None

    @property
    def sdt_ok(self) -> bool:
        # Sin árbol completo no hay dónde evaluar los atributos: el SDT no se verifica.
        return self.parsing_ok and not self.sdt_errors


class ParserController:
    def __init__(self) -> None:
        # La gramática y la tabla se construyen una sola vez; si la gramática
        # no fuera LL(1), LL1Table lanza LL1Conflict aquí mismo.
        self.grammar = Grammar.load()
        self.table = LL1Table(self.grammar)
        self.parser = LL1Parser(self.table)
        self.lexer = LexerController()

    def run(self, text: str, trace: bool = False) -> ParseResult:
        lexed = self.lexer.run(text)
        result = ParseResult(adapt(lexed.tokens), lexed.symbols)
        if lexed.errors:
            # La entrada del parser debe ser una secuencia válida de tokens.
            result.lexical_errors = lexed.errors
            return result
        try:
            result.tree = self.parser.parse(result.input, result.trace if trace else None)
        except ParseError as error:
            result.syntax_error = error
            return result
        result.sdt_errors = SDTEvaluator(lexed.symbols).evaluate(result.tree)
        return result
