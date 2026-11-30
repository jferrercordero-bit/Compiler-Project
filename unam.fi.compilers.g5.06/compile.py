"""Terminal interface of the final compiler.

Examples:
    python compile.py --file samples/compiler/03_full_features_ok.c
    python compile.py --file program.c --all
    python compile.py --text "int main() { print(2 + 3); return 0; }" --tac --asm
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from compiler.controller.compiler_controller import CompilerController  # noqa: E402
from compiler.model.syntax_tree import to_dot  # noqa: E402
from compiler.view import formatter as fmt  # noqa: E402

SECTIONS = [
    ("tokens", "Tokens", fmt.tokens),
    ("trace", "LL(1) parser trace", fmt.trace),
    ("ast", "Abstract syntax tree", fmt.ast),
    ("symbols", "Symbol table", fmt.symbols),
    ("functions", "Function table", fmt.functions),
    ("tac", "Three-address code", fmt.tac),
    ("opt", "Optimized three-address code", fmt.optimized),
    ("asm", "Target code (stack machine)", fmt.target),
]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Compiler for a subset of C (team 06, group 5)")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--file", type=Path, help="source file (.c)")
    src.add_argument("--text", help="source code as a string")
    for key, title, _ in SECTIONS:
        p.add_argument(f"--{key}", action="store_true", help=f"print the {title.lower()}")
    p.add_argument("--all", action="store_true", help="print every section")
    p.add_argument("--no-run", action="store_true", help="compile without running the program")
    p.add_argument("--dot", type=Path, help="write the AST in Graphviz DOT format to this file")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.file:
        try:
            text = args.file.read_text(encoding="utf-8")
        except FileNotFoundError:
            print(f"file not found: {args.file}")
            return 2
    elif args.text is not None:
        text = args.text
    else:
        text = sys.stdin.read()

    result = CompilerController().compile(text, execute=not args.no_run, trace=args.trace or args.all)

    print("Phases")
    print(fmt.phases(result))
    print("\nErrors")
    print(fmt.errors(result))
    for key, title, render in SECTIONS:
        if (getattr(args, key) or args.all) and render(result):
            print(f"\n{title}")
            print(render(result))
    if args.dot and result.ast is not None:
        args.dot.write_text(to_dot(result.ast), encoding="utf-8")
        print(f"\nAST written to {args.dot}")
    print("\nProgram output")
    print(fmt.execution(result).rstrip("\n"))
    print("\n" + fmt.summary(result))
    ok = not result.errors and (result.run is None or result.run.error is None)
    return 0 if ok else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
