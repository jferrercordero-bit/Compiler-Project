"""Syntax-directed translation: parse tree -> typed AST, with the semantic checks.

The definition is L-attributed, as in the Parser & SDT deliverable. Each method handles
one nonterminal. Inherited attributes travel as parameters (for example the left operand
of an expression chain) and synthesized attributes are the return value (the AST node
with its type). One depth-first, left-to-right walk of the parse tree is enough.

The SDT also keeps the context the grammar cannot express: the scope stack, the function
table, the loop depth (for break and continue) and the function being compiled (for return).
"""

from dataclasses import dataclass

from parser.model.parse_tree import Node

from . import type_rules as T
from .symbols import FunctionInfo, FunctionTable, ScopeStack, Symbol
from .syntax_tree import AST

ERROR = T.ERROR
_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'", "0": "\0", "r": "\r"}


@dataclass(frozen=True)
class SemanticError:
    line: int
    message: str

    def __str__(self) -> str:
        return f"error in line {self.line}: {self.message}"


def unescape(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            out.append(_ESCAPES.get(text[i + 1], text[i + 1]))
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def body(node: Node) -> tuple[str, ...]:
    return node.production.body if node.production else ()


def tok(node: Node):
    return node.token


class Translator:
    def __init__(self) -> None:
        self.scopes = ScopeStack()
        self.functions = FunctionTable()
        self.errors: list[SemanticError] = []
        self.warnings: list[str] = []
        self.function: FunctionInfo | None = None
        self.loop_depth = 0       # continue is valid when > 0
        self.break_depth = 0      # break is valid when > 0 (loops and switch)
        self.global_offset = 0
        self.frame_offset = 0

    # ------------------------------------------------------------------ helpers
    def error(self, line: int, message: str | None) -> None:
        if message:
            self.errors.append(SemanticError(line, message))

    def coerce(self, expr: AST, target: str) -> AST:
        """Inserts an explicit Cast node for a widening conversion (int -> float...)."""
        if expr.type in (target, ERROR) or target == ERROR or not T.assignable(target, expr.type):
            return expr
        return AST("Cast", target, [expr], expr.line, target)

    def allocate(self, symbol: Symbol) -> None:
        if self.scopes.level == 0:
            symbol.offset = self.global_offset
            self.global_offset += symbol.size
        else:
            symbol.offset = self.frame_offset
            self.frame_offset += symbol.size

    # ------------------------------------------------------------------ program
    def translate(self, root: Node) -> AST:
        program = AST("Program", None, [], 1)
        ext_list = root.children[0]
        while body(ext_list):                       # ExtList -> External ExtList
            program.children.extend(self._external(ext_list.children[0]))
            ext_list = ext_list.children[1]
        main = self.functions.lookup("main")
        if main is None:
            self.warnings.append("there is no function 'main': the program compiles but cannot run")
        elif main.params:
            self.error(main.line, "function 'main' must not have parameters")
        return program

    def _external(self, node: Node) -> list[AST]:
        type_tok, id_tok, rest = tok(node.children[0]), tok(node.children[1]), node.children[2]
        if body(rest)[0] == "(":                   # ExtRest -> ( Params ) Block
            return [self._function(type_tok, id_tok, rest.children[1], rest.children[3])]
        return self._declaration(type_tok, id_tok, rest.children[0])   # ExtRest -> DeclRest ;

    # ---------------------------------------------------------------- functions
    def _function(self, type_tok, id_tok, params_node: Node, block: Node) -> AST:
        name, line, ret = id_tok.lexeme, id_tok.line, type_tok.lexeme
        previous = self.functions.lookup(name)
        if previous is not None:
            self.error(line, f"function '{name}' is already declared in line {previous.line}")
        elif self.scopes.lookup(name) is not None:
            self.error(line, f"'{name}' is already declared as a variable in line {self.scopes.lookup(name).line}")
        info = FunctionInfo(name, ret, [], line)
        if previous is None:
            self.functions.add(info)                # before the body: recursion is allowed

        self.scopes.push(function=name)
        self.function, self.frame_offset = info, 0
        params_ast = AST("Params", None, [], line)
        for p_type, p_tok in self._params(params_node):
            p_line = p_tok.line if p_tok else p_type.line
            if p_type.lexeme == T.VOID:
                if p_tok is not None:
                    self.error(p_line, f"parameter '{p_tok.lexeme}' cannot be void")
                continue
            if p_tok is None:
                self.error(p_line, f"a parameter of type {p_type.lexeme} needs a name")
                continue
            if self.scopes.lookup_current(p_tok.lexeme) is not None:
                self.error(p_line, f"parameter '{p_tok.lexeme}' is repeated")
                continue
            sym = Symbol(p_tok.lexeme, "parameter", p_type.lexeme, p_line, name, 1)
            self.allocate(sym)
            self.scopes.declare(sym)
            info.params.append(sym)
            params_ast.children.append(AST("Param", sym.name, [], p_line, sym.type, {"symbol": sym}))

        # The function body shares the scope of its parameters, as in C.
        stmts = self._stmt_list(block.children[1])
        if ret != T.VOID and not info.has_return:
            self.error(line, f"function '{name}' must return a value of type {ret}")
        info.frame_size = self.frame_offset
        self.scopes.pop()
        self.function = None
        return AST("Function", name, [params_ast, AST("Block", None, stmts, line)], line, ret,
                   {"function": info})

    def _params(self, node: Node) -> list[tuple]:
        result = []
        if not body(node):                          # Params -> ε
            return result
        param, more = node.children
        while True:
            name_node = param.children[1]
            result.append((tok(param.children[0]), tok(name_node.children[0]) if body(name_node) else None))
            if not body(more):
                return result
            param, more = more.children[1], more.children[2]

    # ------------------------------------------------------------- declarations
    def _declaration(self, type_tok, id_tok, decl_rest: Node) -> list[AST]:
        """DeclRest -> Dims Init DeclMore, and DeclMore -> , id Dims Init DeclMore | ε."""
        result = [self._declarator(type_tok, id_tok, decl_rest.children[0], decl_rest.children[1])]
        more = decl_rest.children[2]
        while body(more):
            result.append(self._declarator(type_tok, tok(more.children[1]), more.children[2], more.children[3]))
            more = more.children[4]
        return result

    def _dims(self, node: Node) -> list[int]:
        dims = []
        while body(node):                           # Dims -> [ num ] Dim2 ;  Dim2 -> [ num ]
            size_tok = tok(node.children[1])
            size = int(size_tok.lexeme)
            if size <= 0:
                self.error(size_tok.line, f"array size must be positive, found {size}")
                size = 1
            dims.append(size)
            node = node.children[3] if len(node.children) > 3 else Node("ε")
        return dims

    def _init(self, node: Node):
        """Returns None, ("expr", AST) or ("list", [AST or list[AST]])."""
        if not body(node):
            return None
        init_val = node.children[1]
        if body(init_val)[0] == "Expr":
            return ("expr", self._expr(init_val.children[0]))
        items, item, more = [], init_val.children[1].children[0], init_val.children[1].children[1]
        while True:
            if body(item)[0] == "Expr":
                items.append(self._expr(item.children[0]))
            else:                                   # InitItem -> { ExprList }
                items.append(self._expr_list(item.children[1]))
            if not body(more):
                return ("list", items)
            item, more = more.children[1], more.children[2]

    def _expr_list(self, node: Node) -> list[AST]:
        exprs, more = [self._expr(node.children[0])], node.children[1]
        while body(more):
            exprs.append(self._expr(more.children[1]))
            more = more.children[2]
        return exprs

    def _declarator(self, type_tok, id_tok, dims_node: Node, init_node: Node) -> AST:
        t, name, line = type_tok.lexeme, id_tok.lexeme, id_tok.line
        dims = self._dims(dims_node)
        init = self._init(init_node)                # evaluated before the name is visible
        decl = AST("ArrayDecl" if dims else "VarDecl", name, [], line, t)
        if t == T.VOID:
            self.error(line, f"variable '{name}' cannot be void")
            return decl

        children: list[AST] = []
        if init and init[0] == "expr":
            value = init[1]
            if dims:
                self.error(line, f"array '{name}' needs a list initializer {{ ... }}")
            elif value.type == T.VOID:
                self.error(line, f"'{name}' cannot be initialized with a void value")
            elif value.type != ERROR and not T.assignable(t, value.type):
                self.error(line, f"type mismatch: '{name}' is {t} but the value is {value.type}")
            else:
                children = [self.coerce(value, t)]
        elif init:
            children = self._check_list(name, t, dims, init[1], line)

        previous = self.scopes.lookup_current(name)
        if previous is not None:
            self.error(line, f"'{name}' is already declared in line {previous.line}")
            return decl
        if self.scopes.level == 0 and self.functions.lookup(name) is not None:
            self.error(line, f"'{name}' is already declared as a function")
            return decl
        sym = Symbol(name, "array" if dims else "variable", t, line,
                     self.scopes.current_label, self.scopes.level, tuple(dims))
        self.allocate(sym)
        self.scopes.declare(sym)
        decl.children, decl.info["symbol"] = children, sym
        if dims:
            decl.info["dims"] = dims
        return decl

    def _check_list(self, name: str, t: str, dims: list[int], items: list, line: int) -> list[AST]:
        if not dims:
            self.error(line, f"'{name}' is not an array and cannot take a list initializer")
            return []
        rows = []
        if len(dims) == 1:
            if any(isinstance(i, list) for i in items):
                self.error(line, f"array '{name}' has one dimension: use a flat list")
                return []
            if len(items) > dims[0]:
                self.error(line, f"too many values for '{name}': size {dims[0]}, found {len(items)}")
            return [AST("InitList", None, self._check_items(name, t, items), line)]
        if not all(isinstance(i, list) for i in items):
            self.error(line, f"matrix '{name}' needs one {{ ... }} per row")
            return []
        if len(items) > dims[0]:
            self.error(line, f"too many rows for '{name}': {dims[0]} rows, found {len(items)}")
        for row in items:
            if len(row) > dims[1]:
                self.error(line, f"too many values in a row of '{name}': {dims[1]} columns, found {len(row)}")
            rows.append(AST("Row", None, self._check_items(name, t, row), line))
        return [AST("InitList", None, rows, line)]

    def _check_items(self, name: str, t: str, items: list[AST]) -> list[AST]:
        checked = []
        for i, value in enumerate(items, 1):
            if value.type != ERROR and not T.assignable(t, value.type):
                self.error(value.line, f"value {i} of '{name}' must be {t}, found {value.type}")
            checked.append(self.coerce(value, t))
        return checked

    # --------------------------------------------------------------- statements
    def _block(self, node: Node) -> AST:
        self.scopes.push()
        stmts = self._stmt_list(node.children[1])
        self.scopes.pop()
        return AST("Block", None, stmts, tok(node.children[0]).line)

    def _stmt_list(self, node: Node) -> list[AST]:
        stmts = []
        while body(node):                           # StmtList -> Stmt StmtList
            stmts.extend(self._stmt(node.children[0]))
            node = node.children[1]
        return stmts

    def _stmt(self, node: Node) -> list[AST]:
        first, kids = body(node)[0], node.children
        if first == "type":
            return self._declaration(tok(kids[0]), tok(kids[1]), kids[2])
        if first == "id":
            return [self._id_stmt(tok(kids[0]), kids[1])]
        if first == "IfStmt":
            return [self._if(kids[0])]
        if first == "Block":
            return [self._block(kids[0])]
        line = tok(kids[0]).line
        if first == "while":
            cond = self._condition(kids[2], "while")
            body_ast = self._loop_body(kids[4])
            return [AST("While", None, [cond, body_ast], line)]
        if first == "for":
            return [self._for(kids, line)]
        if first == "switch":
            return [self._switch(kids, line)]
        if first == "break":
            if self.break_depth == 0:
                self.error(line, "'break' outside a loop or switch")
            return [AST("Break", None, [], line)]
        if first == "continue":
            if self.loop_depth == 0:
                self.error(line, "'continue' outside a loop")
            return [AST("Continue", None, [], line)]
        if first == "return":
            return [self._return(kids[1], line)]
        if first == "print":
            value = self._expr(kids[2])
            if value.type == T.VOID:
                self.error(line, "print needs a value, the expression is void")
            return [AST("Print", None, [value], line)]
        if first == "printf":
            return [self._printf(tok(kids[2]), kids[3], line)]
        raise ValueError(f"unexpected statement {first}")

    def _id_stmt(self, id_tok, node: Node) -> AST:
        name, line, kind = id_tok.lexeme, id_tok.line, body(node)[0]
        if kind == "(":                             # IdStmt -> ( Args )
            return self._call(id_tok, node.children[1], expression=False)
        if kind == "=":                             # IdStmt -> = Expr
            value = self._expr(node.children[1])
            sym = self._variable(id_tok, scalar=True)
            stmt = AST("Assign", name, [value], line, None, {"symbol": sym})
            if sym is not None:
                stmt.children = [self._check_assign(sym.type, value, name, line)]
            return stmt
        # IdStmt -> [ Expr ] Index2 = Expr
        target = self._index(id_tok, node.children[1], node.children[3])
        value = self._expr(node.children[5])
        stmt = AST("ArrayAssign", name, [*target.children, value], line, None, dict(target.info))
        if target.type not in (None, ERROR):
            stmt.children[-1] = self._check_assign(target.type, value, f"{name}[...]", line)
        return stmt

    def _check_assign(self, target: str, value: AST, name: str, line: int) -> AST:
        if value.type == T.VOID:
            self.error(line, f"cannot assign a void value to '{name}'")
        elif value.type != ERROR and not T.assignable(target, value.type):
            self.error(line, f"type mismatch: '{name}' is {target} but the value is {value.type}")
        return self.coerce(value, target)

    def _condition(self, expr_node: Node, where: str) -> AST:
        cond = self._expr(expr_node)
        if cond.type not in (ERROR,) and not T.is_condition(cond.type):
            self.error(cond.line, f"the condition of '{where}' must be bool or numeric, found {cond.type}")
        return cond

    def _loop_body(self, block: Node) -> AST:
        self.loop_depth += 1
        self.break_depth += 1
        result = self._block(block)
        self.loop_depth -= 1
        self.break_depth -= 1
        return result

    def _if(self, node: Node) -> AST:
        kids = node.children                        # if ( Expr ) Block ElsePart
        line = tok(kids[0]).line
        children = [self._condition(kids[2], "if"), self._block(kids[4])]
        else_part = kids[5]
        if body(else_part):                         # ElsePart -> else ElseBody
            else_body = else_part.children[1]
            if body(else_body)[0] == "Block":
                children.append(self._block(else_body.children[0]))
            else:
                children.append(self._if(else_body.children[0]))
        return AST("If", None, children, line)

    def _for(self, kids: list[Node], line: int) -> AST:
        # for ( ForInit ; ForCond ; ForUpdate ) Block. The init variable lives in the for.
        self.scopes.push()
        init_node, cond_node, update_node = kids[2], kids[4], kids[6]
        init = AST("Empty", None, [], line)
        if body(init_node) and body(init_node)[0] == "type":
            init = self._declarator(tok(init_node.children[0]), tok(init_node.children[1]), Node("ε"),
                                    _fake_init(init_node.children[2], init_node.children[3]))
        elif body(init_node):
            init = self._simple_assign(tok(init_node.children[0]), init_node.children[2])
        cond = self._condition(cond_node.children[0], "for") if body(cond_node) else AST("Empty", None, [], line)
        update = AST("Empty", None, [], line)
        if body(update_node):
            update = self._simple_assign(tok(update_node.children[0]), update_node.children[2])
        loop_body = self._loop_body(kids[8])
        self.scopes.pop()
        return AST("For", None, [init, cond, update, loop_body], line)

    def _simple_assign(self, id_tok, expr_node: Node) -> AST:
        value = self._expr(expr_node)
        sym = self._variable(id_tok, scalar=True)
        stmt = AST("Assign", id_tok.lexeme, [value], id_tok.line, None, {"symbol": sym})
        if sym is not None:
            stmt.children = [self._check_assign(sym.type, value, id_tok.lexeme, id_tok.line)]
        return stmt

    def _switch(self, kids: list[Node], line: int) -> AST:
        # switch ( Expr ) { CaseList DefaultPart }
        subject = self._expr(kids[2])
        if subject.type not in (ERROR, T.INT, T.CHAR, T.BOOL):
            self.error(line, f"switch expression must be int, char or bool, found {subject.type}")
        node = AST("Switch", None, [subject], line)
        self.break_depth += 1
        self.scopes.push()
        seen: set = set()
        case_list = kids[5]
        while body(case_list):                      # case CaseConst : StmtList CaseList
            const_tok = tok(case_list.children[1].children[0])
            value, ctype = _case_value(const_tok)
            if subject.type not in (ERROR, ctype) and not (subject.type == T.INT and ctype == T.INT):
                self.error(const_tok.line, f"case value {const_tok.lexeme} ({ctype}) does not match the switch type {subject.type}")
            if value in seen:
                self.error(const_tok.line, f"duplicate case value {const_tok.lexeme}")
            seen.add(value)
            stmts = self._stmt_list(case_list.children[3])
            node.children.append(AST("Case", value, stmts, const_tok.line, ctype))
            case_list = case_list.children[4]
        default = kids[6]
        if body(default):                           # default : StmtList
            node.children.append(AST("Default", None, self._stmt_list(default.children[2]),
                                     tok(default.children[0]).line))
        self.scopes.pop()
        self.break_depth -= 1
        return node

    def _return(self, ret_val: Node, line: int) -> AST:
        info = self.function
        node = AST("Return", None, [], line)
        if info is None:
            self.error(line, "'return' outside a function")
            return node
        info.has_return = True
        if not body(ret_val):
            if info.return_type != T.VOID:
                self.error(line, f"function '{info.name}' must return a value of type {info.return_type}")
            return node
        value = self._expr(ret_val.children[0])
        if info.return_type == T.VOID:
            self.error(line, f"void function '{info.name}' cannot return a value")
        elif value.type != ERROR and not T.assignable(info.return_type, value.type):
            self.error(line, f"return type mismatch: '{info.name}' returns {info.return_type} but the value is {value.type}")
        node.children = [self.coerce(value, info.return_type)]
        return node

    def _printf(self, fmt_tok, args_node: Node, line: int) -> AST:
        fmt = unescape(fmt_tok.lexeme[1:-1])
        args = []
        while body(args_node):                      # PrintArgs -> , Expr PrintArgs
            args.append(self._expr(args_node.children[1]))
            args_node = args_node.children[2]
        specs, i = [], 0
        while i < len(fmt):
            if fmt[i] != "%":
                i += 1
                continue
            j = i + 1
            if j < len(fmt) and fmt[j] == "%":
                i = j + 1
                continue
            if j < len(fmt) and fmt[j] == ".":     # precision, only for %f: %.2f
                j += 1
                while j < len(fmt) and fmt[j].isdigit():
                    j += 1
            conv = fmt[j] if j < len(fmt) else ""
            if conv not in "difcb" or not conv or (fmt[i + 1] == "." and conv != "f"):
                self.error(line, f"unknown format specifier '{fmt[i:j + 1]}' in printf")
            else:
                specs.append(conv)
            i = j + 1
        if len(specs) != len(args):
            self.error(line, f"printf format expects {len(specs)} argument(s) but got {len(args)}")
        allowed = {"d": (T.INT,), "i": (T.INT,), "f": T.NUMERIC, "c": (T.CHAR,), "b": (T.BOOL,)}
        for k, (conv, arg) in enumerate(zip(specs, args), 1):
            if arg.type != ERROR and arg.type not in allowed[conv]:
                self.error(line, f"printf argument {k} for '%{conv}' must be {' or '.join(allowed[conv])}, found {arg.type}")
        return AST("Printf", fmt, args, line)

    # ----------------------------------------------------------------- names
    def _variable(self, id_tok, scalar: bool) -> Symbol | None:
        name, line = id_tok.lexeme, id_tok.line
        sym = self.scopes.lookup(name)
        if sym is None:
            if self.functions.lookup(name) is not None:
                self.error(line, f"'{name}' is a function, call it with ( )")
            else:
                self.error(line, f"'{name}' is not declared")
            return None
        if scalar and sym.is_array:
            self.error(line, f"array '{name}' needs an index")
            return None
        return sym

    def _index(self, id_tok, first: Node, index2: Node) -> AST:
        """id [ Expr ] Index2 -> Index node with one or two index expressions."""
        name, line = id_tok.lexeme, id_tok.line
        indices = [self._expr(first)]
        if body(index2):
            indices.append(self._expr(index2.children[1]))
        node = AST("Index", name, indices, line, ERROR)
        sym = self.scopes.lookup(name)
        if sym is None:
            self.error(line, f"'{name}' is not declared")
            return node
        if not sym.is_array:
            self.error(line, f"'{name}' is not an array")
            return node
        if len(indices) != len(sym.dims):
            self.error(line, f"'{name}' needs {len(sym.dims)} index(es), found {len(indices)}")
            return node
        for k, (idx, size) in enumerate(zip(indices, sym.dims)):
            if idx.type != ERROR and idx.type != T.INT:
                self.error(line, f"array index must be int, found {idx.type}")
            elif idx.kind == "Const" and not 0 <= idx.value < size:
                self.error(line, f"index {idx.value} is out of bounds for '{name}' (size {size})")
        node.type, node.info["symbol"] = sym.type, sym
        return node

    def _call(self, id_tok, args_node: Node, expression: bool) -> AST:
        name, line = id_tok.lexeme, id_tok.line
        args = self._expr_list(args_node) if body(args_node) else []
        info = self.functions.lookup(name)
        node = AST("Call", name, args, line, ERROR)
        if info is None:
            if self.scopes.lookup(name) is not None:
                self.error(line, f"'{name}' is not a function")
            else:
                self.error(line, f"function '{name}' is not declared")
            return node
        if len(args) != len(info.params):
            self.error(line, f"function '{name}' expects {len(info.params)} argument(s) but got {len(args)}")
        else:
            for k, (arg, param) in enumerate(zip(args, info.params), 1):
                if arg.type != ERROR and not T.assignable(param.type, arg.type):
                    self.error(line, f"argument {k} of '{name}' must be {param.type}, found {arg.type}")
                args[k - 1] = self.coerce(arg, param.type)
        node.type, node.info["function"] = info.return_type, info
        if expression and info.return_type == T.VOID:
            self.error(line, f"function '{name}' returns void and cannot be used in an expression")
            node.type = ERROR
        return node

    # -------------------------------------------------------------- expressions
    def _expr(self, node: Node) -> AST:             # Expr -> And Or' AssignTail
        left = self._chain(node.children[1], self._and(node.children[0]), self._and, "logical")
        tail = node.children[2]
        if not body(tail):                          # AssignTail -> ε
            return left
        # AssignTail -> = Expr: an assignment used as an expression, as in "return a = a + 1;".
        # The value of the expression is the value stored. It is right associative: a = b = 0.
        line = tok(tail.children[0]).line
        value = self._expr(tail.children[1])
        if left.kind not in ("Var", "Index"):
            self.error(line, "the left side of '=' must be a variable or an array element")
            return AST("AssignExpr", None, [left, value], line, ERROR)
        node_ = AST("AssignExpr", left.value, [left, value], line, left.type, dict(left.info))
        if left.type != ERROR:
            node_.children[1] = self._check_assign(left.type, value, left.value, line)
        return node_

    def _and(self, node: Node) -> AST:              # And -> Eq And'
        return self._chain(node.children[1], self._eq(node.children[0]), self._eq, "logical")

    def _eq(self, node: Node) -> AST:               # Eq -> Rel Eq'
        return self._chain(node.children[1], self._rel(node.children[0]), self._rel, "relational")

    def _rel(self, node: Node) -> AST:              # Rel -> Add Rel'
        return self._chain(node.children[1], self._add(node.children[0]), self._add, "relational")

    def _add(self, node: Node) -> AST:              # Add -> Mul Add'
        return self._chain(node.children[1], self._mul(node.children[0]), self._mul, "arithmetic")

    def _mul(self, node: Node) -> AST:              # Mul -> Unary Mul'
        return self._chain(node.children[1], self._unary(node.children[0]), self._unary, "arithmetic")

    def _chain(self, rest: Node, left: AST, operand, family: str) -> AST:
        """X' -> op Y X' | ε. 'left' is the inherited attribute; the result is X'.syn."""
        while body(rest):
            op_tok = tok(rest.children[0])
            right = operand(rest.children[1])
            left = self._binary(op_tok.lexeme, left, right, op_tok.line, family)
            rest = rest.children[2]
        return left

    def _binary(self, op: str, left: AST, right: AST, line: int, family: str) -> AST:
        rule = {"arithmetic": T.arithmetic, "relational": T.relational, "logical": T.logical}[family]
        result, message = rule(op, left.type, right.type)
        self.error(line, message)
        if op in ("/", "%") and right.kind == "Const" and right.value == 0 and not isinstance(right.value, bool):
            self.error(line, "division by zero")
        if family != "logical" and result != ERROR and left.type in T.NUMERIC and right.type in T.NUMERIC:
            common = T.promote(left.type, right.type)
            left, right = self.coerce(left, common), self.coerce(right, common)
        return AST("BinOp", op, [left, right], line, result)

    def _unary(self, node: Node) -> AST:
        first = body(node)[0]
        if first == "Primary":
            return self._primary(node.children[0])
        op_tok = tok(node.children[0])
        operand = self._unary(node.children[1])
        result, message = T.negate(operand.type) if first == "-" else T.logical_not(operand.type)
        self.error(op_tok.line, message)
        return AST("UnOp", first, [operand], op_tok.line, result)

    def _primary(self, node: Node) -> AST:
        first, kids = body(node)[0], node.children
        if first == "(":
            return self._expr(kids[1])
        t = tok(kids[0])
        if first == "num":
            return AST("Const", int(t.lexeme), [], t.line, T.INT)
        if first == "real":
            return AST("Const", float(t.lexeme), [], t.line, T.FLOAT)
        if first == "chr":
            return AST("Const", unescape(t.lexeme[1:-1]), [], t.line, T.CHAR)
        if first in ("true", "false"):
            return AST("Const", first == "true", [], t.line, T.BOOL)
        # Primary -> id IdExpr
        id_expr = kids[1]
        kind = body(id_expr)[0] if body(id_expr) else None
        if kind == "[":
            return self._index(t, id_expr.children[1], id_expr.children[3])
        if kind == "(":
            return self._call(t, id_expr.children[1], expression=True)
        sym = self._variable(t, scalar=True)
        if sym is None:
            return AST("Var", t.lexeme, [], t.line, ERROR)
        return AST("Var", t.lexeme, [], t.line, sym.type, {"symbol": sym})


def _case_value(const_tok):
    lex = const_tok.lexeme
    if const_tok.terminal == "num":
        return int(lex), T.INT
    if const_tok.terminal == "chr":
        return unescape(lex[1:-1]), T.CHAR
    return lex == "true", T.BOOL


def _fake_init(assign_tok_node: Node, expr_node: Node) -> Node:
    """Builds the parse-tree shape Init -> = InitVal, InitVal -> Expr for 'for (int i = 0; ...)'."""
    from parser.model.grammar import Production
    init_val = Node("InitVal", [expr_node], Production(0, "InitVal", ("Expr",)))
    return Node("Init", [assign_tok_node, init_val], Production(0, "Init", ("=", "InitVal")))
