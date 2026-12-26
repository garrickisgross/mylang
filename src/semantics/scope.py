from typing import Self

from semantics.types import Type

class Symbol:
    def __init__(self, kind: str,name: str, data_type: Type):
        self.kind = kind
        self.name = name
        self.data_type = data_type

class Scope:
    def __init__(self, parent: Self | None = None):
        self.symbols: dict[str, Symbol] = {}
        self.parent = parent

    def declare(self, name: str, symbol: Symbol) -> bool:
        if name in self.symbols:
            return False

        self.symbols[name] = symbol
        return True

    def resolve(self, name: str) -> Symbol | None:
        if name in self.symbols.keys():
            return self.symbols[name]
        elif self.parent is not None:
            return self.parent.resolve(name)
        else:
            return None

