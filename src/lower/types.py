from enum import Enum, auto
from dataclasses import dataclass, field

from semantics.types import Type

class Opcode(Enum):
    COPY = auto()
    ADD = auto()
    SUB = auto()
    MUL = auto()
    DIV = auto()
    CALL = auto()
    RETURN = auto()


@dataclass
class Constant:
    value: int

@dataclass(frozen=True)
class Variable:
    value: str

    @property
    def name(self) -> str:
        return self.value

@dataclass(frozen=True)
class Temporary:
    id: int

    @property
    def name(self) -> str:
        return f"%t_{self.id}"

Operand = Constant | Variable | Temporary


@dataclass
class Instruction:
    opcode: Opcode
    destination: Variable | Temporary | None
    operands: list[Operand] = field(default_factory=list)
    callee: str | None = None

@dataclass
class IRGlobal:
    variable: Variable
    initializer: Constant

@dataclass
class IRFunction:
    name: str
    parameters: list[Variable]
    return_type: Type
    instructions: list[Instruction] = field(default_factory=list)

@dataclass
class IRProgram:
    globals: list[IRGlobal] = field(default_factory=list)
    functions: list[IRFunction] = field(default_factory=list)
