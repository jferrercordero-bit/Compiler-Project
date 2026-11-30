"""Árbol de análisis sintáctico. El SDT guarda sus atributos en cada nodo."""

from dataclasses import dataclass, field

from .grammar import EPSILON, Production
from .token_adapter import InputSymbol

_LEXEME_TERMINALS = {"id", "num", "real", "chr"}


@dataclass(eq=False)
class Node:
    symbol: str
    children: list["Node"] = field(default_factory=list)
    production: Production | None = None   # solo en no terminales ya expandidos
    token: InputSymbol | None = None       # solo en hojas terminales ya emparejadas
    attrs: dict[str, object] = field(default_factory=dict)

    def label(self) -> str:
        if self.symbol == EPSILON:
            return EPSILON
        text = self.symbol
        if self.token is not None and self.symbol in _LEXEME_TERMINALS:
            text += f": {self.token.lexeme}"
        if self.attrs:
            text += "  [" + ", ".join(f"{k}={v}" for k, v in self.attrs.items()) + "]"
        return text

    def leaves(self) -> list["Node"]:
        """Hojas terminales de izquierda a derecha (sin ε): el 'producto' del árbol."""
        if not self.children:
            return [] if self.symbol == EPSILON else [self]
        return [leaf for child in self.children for leaf in child.leaves()]

    def render(self) -> str:
        lines = [self.label()]
        self._render_children("", lines)
        return "\n".join(lines)

    def _render_children(self, prefix: str, lines: list[str]) -> None:
        for i, child in enumerate(self.children):
            last = i == len(self.children) - 1
            lines.append(prefix + ("└── " if last else "├── ") + child.label())
            child._render_children(prefix + ("    " if last else "│   "), lines)
