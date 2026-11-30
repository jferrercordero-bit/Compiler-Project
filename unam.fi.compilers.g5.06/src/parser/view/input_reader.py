"""Lee la entrada: una cadena (--text), un archivo (--file) o la entrada estándar."""

import argparse
import sys
from pathlib import Path


class InputReader:
    def __init__(self) -> None:
        self.parser = argparse.ArgumentParser(
            prog="python parse.py",
            description="Parser LL(1) y SDT de unam.fi.compilers.g5.06",
        )
        source = self.parser.add_mutually_exclusive_group()
        source.add_argument("--text", help="cadena a analizar")
        source.add_argument("--file", help="ruta del archivo a analizar")
        self.parser.add_argument("--trace", action="store_true",
                                 help="muestra la traza del parser LL(1): pila, entrada y acción")
        self.parser.add_argument("--tree", action="store_true",
                                 help="muestra el árbol de análisis anotado con los atributos del SDT")
        self.parser.add_argument("--symbols", action="store_true",
                                 help="muestra la tabla de símbolos que completa el SDT")

    def read(self, argv: list[str] | None = None) -> tuple[str, argparse.Namespace]:
        options = self.parser.parse_args(argv)
        if options.text is not None:
            return options.text, options
        if options.file is not None:
            return Path(options.file).read_text(encoding="utf-8"), options
        return sys.stdin.read(), options
