"""Abstract syntax tree: the structure of the program without punctuation or ε nodes."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(eq=False)
class AST:
    kind: str                         # Program, Function, VarDecl, If, BinOp, Var, Const...
    value: Any = None                 # name, operator or constant value
    children: list["AST"] = field(default_factory=list)
    line: int = 0
    type: str | None = None           # type computed by the SDT (expressions and declarations)
    info: dict[str, Any] = field(default_factory=dict)

    def label(self) -> str:
        text = self.kind
        if self.value is not None:
            text += f" {self._value_text()}"
        if self.type is not None and self.kind not in ("Program", "Block"):
            text += f" : {self.type}"
        return text

    def _value_text(self) -> str:
        v = self.value
        if isinstance(v, bool):
            return "true" if v else "false"
        if self.kind == "Const" and self.type == "char":
            return repr(v)
        if self.kind == "Printf":
            return '"' + v.encode("unicode_escape").decode() + '"'
        return str(v)

    def render(self) -> str:
        lines = [self.label()]
        self._render(lines, "")
        return "\n".join(lines)

    def _render(self, lines: list[str], prefix: str) -> None:
        for i, child in enumerate(self.children):
            last = i == len(self.children) - 1
            lines.append(prefix + ("└── " if last else "├── ") + child.label())
            child._render(lines, prefix + ("    " if last else "│   "))

    def count(self) -> int:
        return 1 + sum(c.count() for c in self.children)


def to_dot(root: AST) -> str:
    """Graphviz DOT text of the tree (one rounded box per node)."""
    lines = ["digraph AST {", '  node [shape=box, style="rounded", fontname="Helvetica"];']
    counter = [0]

    def visit(node: AST) -> str:
        name = f"n{counter[0]}"
        counter[0] += 1
        label = node.label().replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  {name} [label="{label}"];')
        for child in node.children:
            lines.append(f"  {name} -> {visit(child)};")
        return name

    visit(root)
    lines.append("}")
    return "\n".join(lines)
