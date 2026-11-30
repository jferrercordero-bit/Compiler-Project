"""Lexer tokens -> grammar terminals for the final compiler."""

from lexer.model.token import Token
from lexer.model.token_type import TokenType
from parser.model.token_adapter import InputSymbol

# Every type keyword becomes the single terminal "type". The lexeme keeps the real type.
TYPE_KEYWORDS = {TokenType.INT, TokenType.FLOAT, TokenType.DOUBLE, TokenType.CHAR,
                 TokenType.BOOL, TokenType.VOID}

_BY_TYPE = {
    TokenType.ID: "id",
    TokenType.INT_CONST: "num",
    TokenType.FLOAT_CONST: "real",
    TokenType.CHAR_CONST: "chr",
    TokenType.STRING: "str",
}

# Identifiers with a fixed meaning for the parser. printf stays an identifier in the
# lexer (as in the first deliverable) and becomes its own terminal here.
_SPECIAL_IDS = {"printf": "printf"}


def terminal_of(token: Token) -> str:
    if token.type in TYPE_KEYWORDS:
        return "type"
    if token.type is TokenType.ID and token.lexeme in _SPECIAL_IDS:
        return _SPECIAL_IDS[token.lexeme]
    return _BY_TYPE.get(token.type, token.lexeme)


def adapt(tokens: list[Token]) -> list[InputSymbol]:
    """Keywords, operators and punctuation use their lexeme as terminal.

    A token the grammar does not use (for example '&' or '#') keeps its lexeme. It has no
    column in the LL(1) table, so the parser reports it as unexpected.
    """
    return [InputSymbol(terminal_of(t), t.lexeme, t.line, t.column) for t in tokens]
