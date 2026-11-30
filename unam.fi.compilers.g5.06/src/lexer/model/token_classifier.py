"""Assigns a TokenType to a lexeme based on the final state of the DFA."""

from .token_type import TokenType as T

# Lookup table: maps lexemes that end in q1 to their corresponding token types.
LOOKUP = {
    "int": T.INT, "float": T.FLOAT, "char": T.CHAR, "double": T.DOUBLE,
    "void": T.VOID, "return": T.RETURN, "if": T.IF, "else": T.ELSE,
    "while": T.WHILE, "for": T.FOR, "print": T.PRINT,
    "true": T.TRUE, "false": T.FALSE,
    # Final phase
    "bool": T.BOOL, "break": T.BREAK, "continue": T.CONTINUE, "switch": T.SWITCH,
    "case": T.CASE, "default": T.DEFAULT,
}

OPERATORS = {
    "+": T.PLUS, "-": T.MINUS, "*": T.STAR, "/": T.SLASH, "%": T.PERCENT,
    "=": T.ASSIGN, "==": T.EQ, "!": T.NOT, "!=": T.NEQ,
    "<": T.LT, "<=": T.LE, ">": T.GT, ">=": T.GE,
    "&": T.AMP, "&&": T.AND, "|": T.BAR, "||": T.OR,
}

PUNCTUATION = {
    "(": T.LPAREN, ")": T.RPAREN, "{": T.LBRACE, "}": T.RBRACE,
    "[": T.LBRACKET, "]": T.RBRACKET, ";": T.SEMI, ",": T.COMMA, ":": T.COLON,
}

SPECIALS = {"#": T.HASH, ".": T.DOT}

# Final states that correspond to lexemes that should be discarded (not returned as tokens).
DISCARDED_STATES = frozenset({"q9", "q18", "q19"})

_OPERATOR_STATES = frozenset({"q7", "q8", "q12", "q13", "q14", "q15"})
_FIXED = {"q2": T.INT_CONST, "q4": T.FLOAT_CONST, "q24": T.CHAR_CONST, "q6": T.STRING}


class TokenClassifier:
    def classify(self, final_state: str, lexeme: str) -> T | None:
        """Returns the TokenType, or None if the lexeme is discarded."""
        if final_state in DISCARDED_STATES:
            return None
        if final_state == "q1":
            # Priority rule 2: the lookup table takes precedence over identifiers.
            return LOOKUP.get(lexeme, T.ID)
        if final_state in _FIXED:
            return _FIXED[final_state]
        if final_state in _OPERATOR_STATES:
            return OPERATORS[lexeme]
        if final_state == "q16":
            return PUNCTUATION[lexeme]
        if final_state == "q17":
            return SPECIALS[lexeme]
        raise ValueError(f"{final_state} is not a valid final state for lexeme '{lexeme}'")
