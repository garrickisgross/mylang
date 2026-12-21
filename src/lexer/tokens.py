from enum import Enum, auto
from dataclasses import dataclass



class TokenKind(Enum):
    # Keywords 
    FN = auto()
    RET = auto()
    INT = auto()
    NONE = auto()

    # Values
    IDENTIFIER = auto()
    NUMBER = auto()

    # Ops
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    EQUAL = auto()
    ARROW = auto()

    # Delims
    LPAREN = auto()
    RPAREN = auto()
    LBRACE = auto()
    RBRACE = auto()
    COMMA = auto()

    EOF = auto()

KEYWORDS: dict[str, TokenKind] = {
    "fn": TokenKind.FN,
    "return": TokenKind.RET,
    "int": TokenKind.INT,
    "none": TokenKind.NONE
    
}

@dataclass(frozen=True)
class Token:
    kind: TokenKind
    value: str
