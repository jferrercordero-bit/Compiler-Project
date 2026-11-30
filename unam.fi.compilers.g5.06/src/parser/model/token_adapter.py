"""Convierte los tokens del lexer en los terminales de la gramática (Paso 2 del diseño)."""

from dataclasses import dataclass

from lexer.model.token import Token
from lexer.model.token_type import TokenType

# Tokens cuyo terminal es su clase y no su lexema.
_BY_TYPE = {
    TokenType.ID: "id",
    TokenType.INT_CONST: "num",
    TokenType.FLOAT_CONST: "real",
    TokenType.CHAR_CONST: "chr",
    TokenType.STRING: "str",
}


@dataclass(frozen=True)
class InputSymbol:
    """Un símbolo de la entrada del parser: terminal de la gramática más su token de origen."""

    terminal: str
    lexeme: str
    line: int
    column: int

    def shown(self) -> str:
        return "end of input" if self.terminal == "$" else f"'{self.lexeme}'"


def adapt(tokens: list[Token]) -> list[InputSymbol]:
    """Palabras reservadas, operadores y puntuación usan su lexema como terminal.

    Un token que la gramática no usa (por ejemplo return o ==) conserva su lexema;
    como no tiene columna en la tabla LL(1), el parser lo reporta como inesperado.
    """
    return [
        InputSymbol(_BY_TYPE.get(t.type, t.lexeme), t.lexeme, t.line, t.column)
        for t in tokens
    ]
