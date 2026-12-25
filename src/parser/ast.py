from semantics.types import Type
from semantics.scope import Symbol


class ASTNode:
    def __init__(self, type, value=None, children=None):
        self.type = type
        self.value = value
        self.children = children if children is not None else []
        self.resolved_type: Type | None = None
        self.resolved_symbol: Symbol | None = None

    def add_child(self, child):
        self.children.append(child)

    def pretty(self, depth: int = 0) -> str:
        indent = "    " * depth
        result = f"{indent}{self.type}"

        if self.value is not None:
            value = getattr(self.value, "value", self.value)
            result += f": {value}"

        for child in self.children:
            result += "\n" + child.pretty(depth + 1)

        return result

    def __repr__(self):
        return f"ASTNode(type={self.type}, value={self.value}, children={self.children})"