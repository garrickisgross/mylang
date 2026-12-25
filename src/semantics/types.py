from dataclasses import dataclass

class Type:
    pass

@dataclass(frozen=True)
class PrimitiveType(Type):
    name: str

@dataclass(frozen=True)
class FunctionType(Type):
    parameter_types: tuple[Type, ...]
    return_type: Type


INT = PrimitiveType("int")
NONE = PrimitiveType("none")