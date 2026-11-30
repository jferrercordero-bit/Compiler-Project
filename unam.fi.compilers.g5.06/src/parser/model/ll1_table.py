"""Tabla de análisis LL(1) M[A, a] construida a partir de FIRST y FOLLOW."""

import csv
import io
from pathlib import Path

from .grammar import END, EPSILON, Grammar, Production

TABLE_PATH = Path(__file__).resolve().parent.parent / "data" / "ll1_table.csv"

# Orden de columnas para leer la tabla: tipos, operandos, operadores y puntuación.
COLUMN_ORDER = ["int", "float", "char", "id", "num", "real", "chr",
                "=", "+", "-", "*", "/", "%", "(", ")", ";", END]


class LL1Conflict(Exception):
    """Dos producciones quieren la misma celda: la gramática no es LL(1)."""


class LL1Table:
    def __init__(self, grammar: Grammar) -> None:
        self.grammar = grammar
        known = [t for t in COLUMN_ORDER if t in grammar.terminals or t == END]
        self.columns = known + [t for t in grammar.terminals if t not in known]
        self.cells: dict[tuple[str, str], Production] = {}
        for p in grammar.productions:
            first = grammar.first_of_sequence(p.body)
            # Regla de clase 2: la producción va bajo cada terminal de FIRST(α).
            for a in first - {EPSILON}:
                self._place(p, a)
            # Regla de clase 1: si α puede ser ε, va bajo cada terminal de FOLLOW(A).
            if EPSILON in first:
                for b in grammar.follow[p.head]:
                    self._place(p, b)

    def _place(self, p: Production, terminal: str) -> None:
        key = (p.head, terminal)
        if key in self.cells and self.cells[key] != p:
            raise LL1Conflict(
                f"M[{p.head}, {terminal}] tendría dos producciones: "
                f"({self.cells[key].number}) y ({p.number})"
            )
        self.cells[key] = p

    def get(self, nonterminal: str, terminal: str) -> Production | None:
        return self.cells.get((nonterminal, terminal))

    def expected(self, nonterminal: str) -> list[str]:
        """Terminales con entrada en la fila de A: lo único que el parser acepta ahí."""
        return [a for a in self.columns if (nonterminal, a) in self.cells]

    def to_csv(self) -> str:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["nonterminal", *self.columns])
        for a in self.grammar.nonterminals:
            row = [a]
            for t in self.columns:
                p = self.cells.get((a, t))
                row.append(str(p.number) if p else "")
            writer.writerow(row)
        return out.getvalue()
