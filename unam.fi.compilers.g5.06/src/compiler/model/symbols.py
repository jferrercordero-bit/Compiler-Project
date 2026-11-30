"""Symbol table with nested scopes and the function table."""

from dataclasses import dataclass, field

from .type_rules import WIDTH


def is_temp_name(name: str) -> bool:
    return len(name) > 1 and name[0] == "t" and name[1:].isdigit()


@dataclass(eq=False)
class Symbol:
    name: str
    kind: str                 # "variable", "array" or "parameter"
    type: str
    line: int
    scope: str                # "global", or "<function>" / "<function>:block N"
    level: int                # 0 = global, 1 = function body, 2+ = inner blocks
    dims: tuple[int, ...] = ()
    ir_name: str = ""         # unique name used by the intermediate code
    offset: int = 0           # relative address inside its area (globals or frame)

    @property
    def size(self) -> int:
        count = 1
        for d in self.dims:
            count *= d
        return WIDTH.get(self.type, 0) * count

    @property
    def is_array(self) -> bool:
        return bool(self.dims)

    @property
    def shown_type(self) -> str:
        return self.type + "".join(f"[{d}]" for d in self.dims)


@dataclass(eq=False)
class FunctionInfo:
    name: str
    return_type: str
    params: list[Symbol]
    line: int
    has_return: bool = False
    frame_size: int = 0

    @property
    def signature(self) -> str:
        args = ", ".join(p.type for p in self.params) or "void"
        return f"{self.return_type} {self.name}({args})"


class ScopeStack:
    """A stack of dictionaries. Lookup goes from the innermost scope to the global one."""

    def __init__(self) -> None:
        self.scopes: list[dict[str, Symbol]] = [{}]
        self.labels: list[str] = ["global"]
        self.all: list[Symbol] = []          # every symbol ever declared, for the report
        self._block_counter: dict[str, int] = {}
        self._global_names: set[str] = set()
        self._function_names: set[str] = set()
        self._every_local: set[str] = set()   # globals and locals never share a name in the IR

    @property
    def level(self) -> int:
        return len(self.scopes) - 1

    @property
    def current_label(self) -> str:
        return self.labels[-1]

    def push(self, function: str | None = None) -> None:
        if function is not None:
            label = function
            self._function_names = set()
        else:
            owner = self.labels[-1].split(":")[0]
            self._block_counter[owner] = self._block_counter.get(owner, 0) + 1
            label = f"{owner}:block {self._block_counter[owner]}"
        self.scopes.append({})
        self.labels.append(label)

    def pop(self) -> None:
        self.scopes.pop()
        self.labels.pop()

    def lookup(self, name: str) -> Symbol | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def lookup_current(self, name: str) -> Symbol | None:
        return self.scopes[-1].get(name)

    def declare(self, symbol: Symbol) -> None:
        # Unique name for the intermediate code inside its function (globals included):
        # a variable that shadows another one gets a suffix.
        if self.level == 0:
            used = self._global_names | self._every_local
        else:
            used = self._global_names | self._function_names
        base, k, ir = symbol.name, 1, symbol.name
        while ir in used or is_temp_name(ir):     # t1, t2... are temporaries
            k += 1
            ir = f"{base}_{k}"
        if self.level == 0:
            self._global_names.add(ir)
        else:
            self._function_names.add(ir)
            self._every_local.add(ir)
        symbol.ir_name = ir
        self.scopes[-1][symbol.name] = symbol
        self.all.append(symbol)


class FunctionTable:
    def __init__(self) -> None:
        self.functions: dict[str, FunctionInfo] = {}

    def lookup(self, name: str) -> FunctionInfo | None:
        return self.functions.get(name)

    def add(self, info: FunctionInfo) -> None:
        self.functions[info.name] = info

    def entries(self) -> list[FunctionInfo]:
        return list(self.functions.values())
