from lexer.tokens import TokenKind, Token, KEYWORDS

class Lexer:

    def __init__(self, string: str):
        self.string = string
        self.start = 0
        self.current = 0
        self.line = 1
        self.tokens: list[Token] = []

    def tokenize(self) -> list[Token]:
        while not self.is_at_end():
            self.start = self.current
            self.scan_token()

        self.make_token(TokenKind.EOF, "")

        return self.tokens

    # Standard Parser Functions

    def peek(self) -> str:
        """Return the current character without consuming"""
        if self.is_at_end():
            return ""
        return self.string[self.current]

    def advance(self) -> str:
        """Consume current character and move forward"""
        if self.is_at_end():
            return ""
        
        curr = self.current
        self.current += 1

        return self.string[curr]

    def peek_next(self) -> str:
        """Take a look at the next character"""
        if self.current + 1 >= len(self.string):
            return ""

        return self.string[self.current + 1]

    def match(self, expected: str) -> bool:
        """Checks if current token matches expected value"""
        if self.is_at_end():
            return False

        if self.peek() != expected:
            return False

        self.advance()

        return True


    def is_at_end(self) -> bool:
        """Determines if we are at the end of the string"""

        if self.current >= len(self.string):
            return True
        else:
            return False

    # Recognition
    def scan_token(self):
        c = self.advance()
        match c:
            case _ if self.is_digit(c):
                self.scan_number()
            case _ if self.is_alpha(c):
                self.scan_identifier()

            case "\n":
                self.line += 1

            case _ if self.is_whitespace(c):
                pass
            case "+":
                self.make_token(TokenKind.PLUS, c)
            case "-":
                if self.match(">"):
                    self.make_token(TokenKind.ARROW, "->")
                else:
                    self.make_token(TokenKind.MINUS, c)
            case "=":
                self.make_token(TokenKind.EQUAL, c)
            case "*":
                self.make_token(TokenKind.STAR, c)
            case "/":
                self.make_token(TokenKind.SLASH, c)

            case "(":
                self.make_token(TokenKind.LPAREN, c)
            case ")":
                self.make_token(TokenKind.RPAREN, c)
            case "{":
                self.make_token(TokenKind.LBRACE, c)
            case "}":
                self.make_token(TokenKind.RBRACE, c)
            case ",":
                self.make_token(TokenKind.COMMA, c)

            case _:
                raise ValueError(f"Unexpected Character: {c!r}")
            

    def scan_number(self):
        while self.is_digit(self.peek()):
            self.advance()

        lexeme: str = self.string[self.start:self.current]

        self.make_token(TokenKind.NUMBER, lexeme)


    def scan_identifier(self):
        while self.is_alphanumeric(self.peek()):
            self.advance()

        lexeme: str = self.string[self.start:self.current]

        if lexeme in KEYWORDS.keys():
            self.make_token(KEYWORDS[lexeme], lexeme)

        else:
            self.make_token(TokenKind.IDENTIFIER, lexeme)

    def make_token(self, token_kind: TokenKind, value: str):
        self.tokens.append(Token(kind=token_kind, value=value))

    # Helper Char functions
    @staticmethod
    def is_alpha(c: str):
        return "a" <= c <= "z" or "A" <= c <= "Z" or c == "_"

    @staticmethod    
    def is_digit(c: str):
        return "0" <= c <= "9"
        
    def is_alphanumeric(self, c: str):
        return self.is_digit(c) or self.is_alpha(c)

    @staticmethod
    def is_whitespace(c: str):
        return c.isspace()

        

