# unam.fi.compilers.g5.06 — Compiler for a subset of C

Final project of Compilers (Group 5, Team 06, Facultad de Ingeniería, UNAM). The compiler takes a `.c`
file and runs every phase seen in class. It is written in Python 3.10+ with the standard library only:
no FLEX, no Yacc/Bison, no regex or parsing libraries.

| Phase | Method |
| --- | --- |
| 1. Lexical analysis | regular expressions → NFA → 25-state DFA driven by a transition table (52 token types) |
| 2. Syntax analysis | LL(1) grammar of 118 productions → FIRST and FOLLOW → LL(1) table → predictive parser with a stack |
| 3. Semantic analysis | L-attributed SDT over the parse tree: typed AST, scope stack, function table, type checks |
| 4. Intermediate code | three-address code (TAC) with temporaries, labels and jumps |
| 5. Optimization | constant folding and propagation, copy propagation, algebraic simplification, dead code, jump cleanup |
| 6. Target code | assembly for a stack machine |
| 7. Execution | virtual machine that runs the target code |

**Final report:** [docs/final/06-Compilers-FinalProject.pdf](docs/final/06-Compilers-FinalProject.pdf) (Word version in the same folder).

## Run it

**Graphical interface:** double click `executable.bat` (Windows) or `executable.command` (macOS and Linux).
The script checks Python, Tkinter and Graphviz, creates `.venv`, runs `tools/check_environment.py` and opens
the GUI. Without the scripts: `python gui.py`.

**Terminal:**

```bash
python compile.py --file samples/compiler/03_full_features_ok.c
python compile.py --file samples/compiler/02_function_param_index_ok.c --all
python compile.py --text "int main() { print(2 + 3); return 0; }" --tac --opt --asm
```

Options: `--tokens`, `--trace` (LL(1) trace), `--ast`, `--symbols`, `--functions`, `--tac`, `--opt`,
`--asm`, `--all`, `--no-run`, `--dot ast.dot`. The exit code is 0 when the program compiles and runs
without errors.

## Language

- Types `int`, `float`, `double`, `char`, `bool` and `void` (functions only). Constants: integers, reals,
  characters, `true` and `false`.
- Global and local variables, several declarators per line (`int a = 1, b;`), arrays of one and two
  dimensions with list initializers.
- Functions with parameters, recursion, `return`. Execution starts in `main`.
- `if` / `else if` / `else`, `while`, `for`, `switch` / `case` / `default`, `break`, `continue`, blocks
  with their own scope.
- Operators `|| && == != < <= > >= + - * / %`, unary `-` and `!`, with C precedence.
- Assignment is also an expression: `return a = a + 1;`, `x = v[1] = 0;`.
- `print(expr)` and `printf("format", args)` with `%d %i %f %.Nf %c %b %%`.

Every error is reported as `error in line n: <phase> error: <message>`.

## Structure

```
compile.py, gui.py              entry points of the final compiler (terminal and GUI)
executable.bat / .command       one-click launchers; they call setup/setup_and_run.ps1 / .sh
tools/check_environment.py      checks Python 3.10+, Tkinter and Graphviz (optional)
src/lexer/                      phase 1 (first deliverable, extended with 7 token types)
src/parser/                     Parser & SDT deliverable; its Grammar, LL1Table and LL1Parser are reused
src/compiler/
  data/grammar.txt              final LL(1) grammar (118 productions)
  data/ll1_table.csv            its LL(1) table (366 cells, no conflicts)
  model/                        token_adapter, sdt, syntax_tree, symbols, type_rules,
                                tac, optimizer, codegen, vm
  controller/                   compiler_controller (runs the 7 phases)
  view/                         formatter (text of every artifact), gui (Tkinter)
samples/compiler/               test programs: 5 valid, lexical, syntax, semantic and runtime errors
tests/                          119 automated tests (lexer, parser & SDT, final compiler)
docs/                           design documents and the final report
main.py, parse.py               entry points of the first two deliverables
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## Previous deliverables

- Lexer: `python main.py --file samples/class_example.c --detail`
- Parser & SDT: `python parse.py --file samples/parser/valid_program.c --tree --symbols`
  ([design summary](docs/parser/MODEL_DESIGNER.md))

## Team

| Role | Name |
| --- | --- |
| Project Manager | |
| Model Designer | |
| Developer | |
| Writer | |
| Presenter | |
