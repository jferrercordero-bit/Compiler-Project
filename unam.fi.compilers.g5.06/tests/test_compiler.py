"""Automated tests of the final compiler.

Run from the repository root:
    python -m unittest discover -s tests -v
"""

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from compiler.controller.compiler_controller import TABLE_PATH, CompilerController  # noqa: E402
from compiler.model.codegen import CodeGenerator  # noqa: E402
from compiler.model.optimizer import Optimizer  # noqa: E402
from compiler.model.syntax_tree import to_dot  # noqa: E402
from compiler.model.tac import listing  # noqa: E402
from compiler.model.vm import VirtualMachine  # noqa: E402
from parser.model.grammar import EPSILON  # noqa: E402
import compile as compile_cli  # noqa: E402

SAMPLES = ROOT / "samples" / "compiler"
COMPILER = CompilerController()


def run(text):
    return COMPILER.compile(text)


def sample(name):
    return COMPILER.compile((SAMPLES / name).read_text(encoding="utf-8"))


def messages(result):
    return [(line, msg) for _, line, msg in result.errors]


def main_program(body, before=""):
    return f"{before}\nint main() {{\n{body}\nreturn 0;\n}}\n"


class Grammar(unittest.TestCase):
    """The grammar of the final compiler is LL(1)."""

    def test_size(self):
        g = COMPILER.grammar
        self.assertEqual((len(g.productions), len(g.nonterminals), len(g.terminals)), (118, 52, 44))

    def test_table_has_no_conflicts(self):
        # LL1Table raises LL1Conflict while it is built. 366 cells are filled.
        self.assertEqual(len(COMPILER.table.cells), 366)

    def test_table_csv_matches(self):
        self.assertEqual(COMPILER.table.to_csv(), TABLE_PATH.read_text(encoding="utf-8"))

    def test_no_left_recursion(self):
        for p in COMPILER.grammar.productions:
            self.assertFalse(p.body and p.body[0] == p.head, str(p))

    def test_else_is_not_in_follow_of_else_part(self):
        # The dangling else does not appear because if and else always take a block.
        self.assertNotIn("else", COMPILER.grammar.follow["ElsePart"])
        self.assertIn(EPSILON, COMPILER.grammar.first["ElsePart"])


class Phases(unittest.TestCase):
    def test_valid_samples_run(self):
        expected = {
            "01_declarations_arrays_ok.c": "sum = 66, average = 13.20 (high)\n3\n2\n1\n",
            "02_function_param_index_ok.c": "13\n",
            "08_scopes_shadowing_ok.c": "1\n2\n3\n2\n",
            "09_statement_example_ok.c": "function(4) = 5, x = 10, v[1] = 10\n",
        }
        for name, output in expected.items():
            r = sample(name)
            self.assertEqual(r.errors, [], name)
            self.assertEqual(r.run.output, output, name)

    def test_full_features(self):
        r = sample("03_full_features_ok.c")
        self.assertEqual(r.errors, [])
        self.assertIn("5! = 120 after 5 calls", r.run.output)
        self.assertIn("score 7.25 -> grade B", r.run.output)
        self.assertIn("200\n300\n", r.run.output)              # switch fall-through until break
        self.assertIn("2 4 6 \n8 10 12 \n", r.run.output)      # matrix
        self.assertTrue(r.run.output.endswith("all checks passed: true\n"))
        self.assertEqual([p.status for p in r.phases], ["ok"] * 7)

    def test_lexical_error_stops_everything(self):
        r = sample("04_lexical_invalid_symbol.c")
        self.assertEqual(r.errors, [("lexical", 4, "unexpected character '@' (column 19)")])
        self.assertEqual([p.status for p in r.phases][:2], ["error", "skipped"])

    def test_syntax_error(self):
        r = sample("05_syntax_missing_semicolon.c")
        self.assertEqual(messages(r), [(4, "missing ';' after '2'")])
        self.assertIsNone(r.ast)

    def test_runtime_error(self):
        r = sample("07_runtime_error.c")
        self.assertEqual(r.run.output, "4\n6\n12\n")
        self.assertEqual((r.run.error.line, r.run.error.message), (3, "division by zero"))


class Parser(unittest.TestCase):
    def test_missing_semicolon_only_when_the_stack_needs_it(self):
        r = run("int main() { int x = (10\n return 0; }")
        self.assertNotIn("missing ';'", r.syntax_error.message)
        self.assertIn("')'", r.syntax_error.message)

    def test_unexpected_token(self):
        r = run("int main() { int x = 5 & 3; return 0; }")
        self.assertEqual(r.syntax_error.line, 1)
        self.assertTrue(r.syntax_error.message.startswith("unexpected '&'"))

    def test_if_needs_a_block(self):
        r = run(main_program("if (1) print(1);"))
        self.assertIsNotNone(r.syntax_error)

    def test_else_if_chain(self):
        r = run(main_program("int a = 2;\nif (a == 1) { print(1); } else if (a == 2) { print(2); } else { print(3); }"))
        self.assertEqual(r.run.output, "2\n")


class SDT(unittest.TestCase):
    """Semantic rules: one test per rule, messages and lines."""

    def test_semantic_sample_reports_every_error(self):
        r = sample("06_semantic_errors.c")
        self.assertEqual([line for line, _ in messages(r)], list(range(11, 22)))
        self.assertIsNone(r.tac or None)

    def check(self, text, expected):
        r = run(text)
        self.assertIn(expected, [m for _, m in messages(r)], messages(r))

    def test_undeclared(self):
        self.check(main_program("x = 1;"), "'x' is not declared")

    def test_not_visible_in_own_initializer(self):
        self.check(main_program("int x = x;"), "'x' is not declared")

    def test_redeclaration_same_scope_only(self):
        self.check(main_program("int x; float x;"), "'x' is already declared in line 3")
        self.assertEqual(run(main_program("int x; { int x; x = 1; }")).errors, [])

    def test_widening_and_narrowing(self):
        self.assertEqual(run(main_program("float f = 1; double d = f;")).errors, [])
        self.check(main_program("int i = 2.5;"), "type mismatch: 'i' is int but the value is float")
        self.check(main_program("char c = 65;"), "type mismatch: 'c' is char but the value is int")

    def test_operators(self):
        self.check(main_program("int a = 5 % 2.0;"), "operator '%' needs int operands, found int and float")
        self.check(main_program("bool b = 'a' < 3;"), "operator '<' cannot compare char and int")
        self.check(main_program("int a = -true;"), "unary '-' needs a numeric operand, found bool")
        self.check(main_program("int a = 4 / 0;"), "division by zero")

    def test_conditions(self):
        self.check(main_program("if ('a') { print(1); }"), "the condition of 'if' must be bool or numeric, found char")

    def test_arrays(self):
        self.check(main_program("int v[2]; v = 3;"), "array 'v' needs an index")
        self.check(main_program("int v[2]; v[1.5] = 3;"), "array index must be int, found float")
        self.check(main_program("int v[2]; v[2] = 3;"), "index 2 is out of bounds for 'v' (size 2)")
        self.check(main_program("int m[2][2]; m[1] = 3;"), "'m' needs 2 index(es), found 1")
        self.check(main_program("int x; x[0] = 1;"), "'x' is not an array")
        self.check(main_program("int m[2][2] = {1, 2};"), "matrix 'm' needs one { ... } per row")

    def test_functions(self):
        f = "int add(int a, int b) { return a + b; }\nvoid nothing() { print(0); }"
        self.check(main_program("int r = add(1);", f), "function 'add' expects 2 argument(s) but got 1")
        self.check(main_program("int r = add(1, 'c');", f), "argument 2 of 'add' must be int, found char")
        self.check(main_program("int r = nothing();", f), "function 'nothing' returns void and cannot be used in an expression")
        self.check(main_program("int r = missing(1);", f), "function 'missing' is not declared")
        self.check("int f() { print(1); }\nint main() { return 0; }", "function 'f' must return a value of type int")
        self.check("void f() { return 1; }\nint main() { return 0; }", "void function 'f' cannot return a value")
        self.check("int f(int a, int a) { return a; }\nint main() { return 0; }", "parameter 'a' is repeated")

    def test_assignment_is_an_expression(self):
        # Reading example of the final project statement: return a = a+1;
        r = run("int function(int a){\n return a = a+1;\n}\nint main() { int b; int c = b = function(2); print(c + b); return 0; }")
        self.assertEqual(r.errors, [])
        self.assertEqual(r.run.output, "6\n")
        self.check(main_program("int a = 1; int b = (a + 1) = 2;"), "the left side of '=' must be a variable or an array element")
        self.check(main_program("int a; float f; a = f = 2.5;"), "type mismatch: 'a' is int but the value is float")

    def test_recursion_is_allowed(self):
        r = run("int fib(int n) { if (n < 2) { return n; } return fib(n - 1) + fib(n - 2); }\n"
                "int main() { print(fib(10)); return 0; }")
        self.assertEqual(r.run.output, "55\n")

    def test_break_and_continue_context(self):
        self.check(main_program("continue;"), "'continue' outside a loop")
        self.check(main_program("switch (1) { case 1: continue; }"), "'continue' outside a loop")
        self.assertEqual(run(main_program("switch (1) { case 1: break; }")).errors, [])

    def test_switch(self):
        self.check(main_program("switch (2.5) { case 1: break; }"), "switch expression must be int, char or bool, found float")
        self.check(main_program("switch (1) { case 1: break; case 1: break; }"), "duplicate case value 1")
        self.check(main_program("switch (1) { case 'a': break; }"), "case value 'a' (char) does not match the switch type int")

    def test_printf(self):
        self.check(main_program('printf("%d %d", 1);'), "printf format expects 2 argument(s) but got 1")
        self.check(main_program('printf("%d", 1.5);'), "printf argument 1 for '%d' must be int, found float")
        self.check(main_program('printf("%s", 1);'), "unknown format specifier '%s' in printf")

    def test_missing_main_is_a_warning(self):
        r = run("int x = 3;")
        self.assertEqual(r.errors, [])
        self.assertTrue(r.compiled)
        self.assertIn("there is no function 'main'", r.warnings[0])

    def test_symbol_table_scopes_and_addresses(self):
        r = sample("03_full_features_ok.c")
        table = {(s.name, s.scope): s for s in r.symbols}
        self.assertEqual(table[("calls", "global")].offset, 0)
        self.assertEqual(table[("m", "show_matrix")].size, 24)
        self.assertEqual((table[("r", "show_matrix")].offset, table[("c", "show_matrix")].offset), (24, 28))
        self.assertEqual(table[("scores", "main")].shown_type, "float[3]")

    def test_shadowing_gets_unique_ir_names(self):
        r = sample("08_scopes_shadowing_ok.c")
        self.assertEqual([s.ir_name for s in r.symbols], ["x", "x_2", "x_3"])

    def test_implicit_conversion_becomes_a_cast(self):
        r = run(main_program("float f = 1 + 2;"))
        decl = r.ast.children[0].children[1].children[0]
        self.assertEqual((decl.children[0].kind, decl.children[0].type), ("Cast", "float"))


class IntermediateCode(unittest.TestCase):
    def test_tac_of_a_small_program(self):
        r = run("int main() { int a = 2; int b = a * 3 + 1; print(b); return 0; }")
        self.assertEqual(listing(r.tac), "\n".join([
            "    t1 = call main, 0", "    halt", "func main()", "    a = 2", "    t2 = a * 3",
            "    t3 = t2 + 1", "    b = t3", "    print b", "    return 0", "endfunc main"]))

    def test_short_circuit_skips_the_second_operand(self):
        r = run("int calls = 0;\nbool touch() { calls = calls + 1; return true; }\n"
                "int main() { bool b = false && touch(); bool c = true || touch(); print(calls); return 0; }")
        self.assertEqual(r.run.output, "0\n")

    def test_optimizations(self):
        r = run("int f(int n) { return n * 1 + 0; }\n"
                "int main() { int a = 2 * 3; int b = a + 1; print(b + f(2)); return 0; }")
        text = listing(r.optimized)
        self.assertIn("a = 6", text)          # folding: 2 * 3
        self.assertIn("b = 7", text)          # propagation of a, then folding
        self.assertIn("return n", text)       # n * 1 + 0 simplified
        names = set(r.optimization.counts)
        self.assertTrue({"constant folding", "constant propagation", "algebraic simplification"} <= names)
        self.assertLess(len(r.optimized), len(r.tac))

    def test_unreachable_code_is_removed(self):
        r = run("int main() { return 1; print(5); }")
        self.assertNotIn("print", listing(r.optimized))

    def test_optimized_program_behaves_the_same(self):
        # The optimizer must not change the output of any valid sample.
        for path in sorted(SAMPLES.glob("*_ok.c")):
            r = COMPILER.compile(path.read_text(encoding="utf-8"))
            globals_ = [s for s in r.symbols if s.level == 0]
            plain = VirtualMachine(CodeGenerator().generate(r.tac, globals_)).run()
            self.assertEqual(plain.output, r.run.output, path.name)
            self.assertIsNone(plain.error)

    def test_dot_export(self):
        r = sample("02_function_param_index_ok.c")
        dot = to_dot(r.ast)
        self.assertTrue(dot.startswith("digraph AST {"))
        self.assertEqual(dot.count("->"), r.ast.count() - 1)


class VirtualMachineTests(unittest.TestCase):
    def test_integer_division_truncates_toward_zero(self):
        r = run(main_program("print(-7 / 2); print(-7 % 2); print(7.0 / 2);"))
        self.assertEqual(r.run.output, "-3\n-1\n3.5\n")

    def test_index_out_of_bounds_at_runtime(self):
        r = run(main_program("int v[3]; int i = 3; v[i] = 1;"))
        self.assertEqual(r.run.error.message, "index 3 is out of bounds for 'v' (size 3)")

    def test_use_before_assignment(self):
        r = run(main_program("int x; print(x);"))
        self.assertEqual(r.run.error.message, "variable 'x' is used before it has a value")

    def test_infinite_loop_is_stopped(self):
        VirtualMachine.MAX_STEPS, old = 5000, VirtualMachine.MAX_STEPS
        try:
            r = run(main_program("while (true) { }"))
        finally:
            VirtualMachine.MAX_STEPS = old
        self.assertIn("infinite loop", r.run.error.message)

    def test_infinite_recursion_is_stopped(self):
        r = run("int f(int n) { return f(n + 1); }\nint main() { return f(0); }")
        self.assertIn("infinite recursion", r.run.error.message)

    def test_printf_formats(self):
        r = run(main_program('printf("%d|%.3f|%c|%b|%%\\n", 7, 2.5, \'z\', 3 > 2);'))
        self.assertEqual(r.run.output, "7|2.500|z|true|%\n")


class TerminalInterface(unittest.TestCase):
    def call(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = compile_cli.main(list(argv))
        return code, out.getvalue()

    def test_success_exit_code_and_sections(self):
        code, text = self.call("--file", str(SAMPLES / "02_function_param_index_ok.c"), "--all")
        self.assertEqual(code, 0)
        for title in ("Tokens", "LL(1) parser trace", "Abstract syntax tree", "Symbol table",
                      "Function table", "Three-address code", "Optimized three-address code",
                      "Target code (stack machine)", "Program output"):
            self.assertIn(title, text)

    def test_error_exit_code(self):
        code, text = self.call("--file", str(SAMPLES / "06_semantic_errors.c"))
        self.assertEqual(code, 1)
        self.assertIn("error in line 11: semantic error", text)



@unittest.skipUnless(__import__("importlib").util.find_spec("tkinter") and __import__("os").environ.get("DISPLAY"),
                     "Tkinter or a display is not available")
class GraphicalInterface(unittest.TestCase):
    def test_compile_from_the_gui(self):
        import tkinter as tk
        from compiler.view.gui import CompilerGUI
        root = tk.Tk()
        try:
            gui = CompilerGUI(root)
            gui.set_source((SAMPLES / "02_function_param_index_ok.c").read_text(encoding="utf-8"))
            gui.compile_and_run()
            self.assertEqual(gui.vm.get("1.0", "end-1c"), "13\n")
            self.assertEqual(len(gui.symbols.get_children()), 3)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
