"""Type system of the final compiler: sizes, promotion and compatibility rules."""

INT, FLOAT, DOUBLE, CHAR, BOOL, VOID = "int", "float", "double", "char", "bool", "void"
ERROR = "error"  # internal type: the error was already reported, do not report it again

NUMERIC = (INT, FLOAT, DOUBLE)
REAL = (FLOAT, DOUBLE)
WIDTH = {INT: 4, FLOAT: 4, DOUBLE: 8, CHAR: 1, BOOL: 1}


def promote(left: str, right: str) -> str:
    """Usual C promotion: double > float > int."""
    if DOUBLE in (left, right):
        return DOUBLE
    if FLOAT in (left, right):
        return FLOAT
    return INT


def arithmetic(op: str, left: str, right: str) -> tuple[str, str | None]:
    """Result type of + - * / % and an error message, or None."""
    if ERROR in (left, right):
        return ERROR, None
    if op == "%":
        if left == INT and right == INT:
            return INT, None
        return ERROR, f"operator '%' needs int operands, found {left} and {right}"
    if left in NUMERIC and right in NUMERIC:
        return promote(left, right), None
    return ERROR, f"operator '{op}' needs numeric operands, found {left} and {right}"


def relational(op: str, left: str, right: str) -> tuple[str, str | None]:
    """< <= > >= compare two numbers or two chars. == and != also compare two bools."""
    if ERROR in (left, right):
        return ERROR, None
    if left in NUMERIC and right in NUMERIC:
        return BOOL, None
    if left == right and (left == CHAR or (left == BOOL and op in ("==", "!="))):
        return BOOL, None
    return ERROR, f"operator '{op}' cannot compare {left} and {right}"


def logical(op: str, left: str, right: str) -> tuple[str, str | None]:
    if ERROR in (left, right):
        return ERROR, None
    if is_condition(left) and is_condition(right):
        return BOOL, None
    return ERROR, f"operator '{op}' needs bool or numeric operands, found {left} and {right}"


def negate(operand: str) -> tuple[str, str | None]:
    if operand == ERROR:
        return ERROR, None
    if operand in NUMERIC:
        return operand, None
    return ERROR, f"unary '-' needs a numeric operand, found {operand}"


def logical_not(operand: str) -> tuple[str, str | None]:
    if operand == ERROR:
        return ERROR, None
    if is_condition(operand):
        return BOOL, None
    return ERROR, f"operator '!' needs a bool or numeric operand, found {operand}"


def is_condition(t: str) -> bool:
    """if, while, for and && || accept bool or a number (0 is false), as in C."""
    return t == BOOL or t in NUMERIC


def assignable(target: str, source: str) -> bool:
    """Same type, or a widening conversion: int -> float -> double."""
    if target == source:
        return True
    order = {INT: 0, FLOAT: 1, DOUBLE: 2}
    return target in order and source in order and order[source] < order[target]
