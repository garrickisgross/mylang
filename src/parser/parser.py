from parser.ast import ASTNode

from lexer.tokens import TokenKind, Token

class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.start: int = 0
        self.current: int = self.start
        self.ast: ASTNode = ASTNode("root")

    def parse(self) -> ASTNode:
        """program = { declaration | function }"""
        while not self.is_at_end():

            if self.check(TokenKind.INT):
                declaration_node = self.parse_declaration()
                self.ast.add_child(declaration_node)
            
            elif self.check(TokenKind.FN):
                function_node = self.parse_fn()
                self.ast.add_child(function_node)

            else:
                raise SyntaxError("Unexpected token: " + str(self.peek()))

        return self.ast

    def parse_declaration(self) -> ASTNode:
        """declaration = type identifier "=" expression"""
        type_node = self.parse_type()
        identifier_node = self.parse_identifier()
        self.consume(TokenKind.EQUAL, "Expected '=' after identifier")
        expression_node = self.parse_expression()

        return ASTNode(
            type="declaration",
            children=[type_node, identifier_node, expression_node]
        )

    def parse_type(self) -> ASTNode:
        """type = 'int'""" #to be extended in the future. 
        token = self.consume(TokenKind.INT, "Expected 'int' type")
        return ASTNode(
            type="type",
            value=token
        )

    def parse_identifier(self) -> ASTNode:
        """identifier = (letter | "_") { letter | digit | "_"}"""
        token = self.consume(TokenKind.IDENTIFIER, "Expected identifier")
        return ASTNode(
            type="identifier",
            value=token
        )

    def parse_expression(self) -> ASTNode:
        """expression = term { ("+" | "-") term }"""
        node = self.parse_term()

        while self.match(TokenKind.MINUS, TokenKind.PLUS):
            op_token = self.previous()
            right_node = self.parse_term()

            node = ASTNode(
                type="binary_expression",
                children=[node, ASTNode("op", op_token), right_node]
            )

        return node

    def parse_term(self) -> ASTNode:
        """term = factor { ("*" | "/") factor } """
        node = self.parse_factor()

        while self.match(TokenKind.SLASH, TokenKind.STAR):
            op_token = self.previous()
            right_node = self.parse_factor()

            node = ASTNode(
                type="binary_expression",
                children=[node, ASTNode("op", op_token), right_node]
            )

        return node

    def parse_factor(self) -> ASTNode:
        """factor = function_call | identifier | number | "(" expression ")" """        
        if self.check(TokenKind.IDENTIFIER):
            next_token = self.peek(1)
            if next_token is not None and next_token.kind == TokenKind.LPAREN:
                return self.parse_fn_call()
            return self.parse_identifier()
        if self.check(TokenKind.NUMBER):
            return self.parse_int_literal()
        if self.match(TokenKind.LPAREN):
            expression_node = self.parse_expression()
            self.consume(TokenKind.RPAREN, "Exprected ')' after expression ")
            return expression_node
        raise SyntaxError("Expected identifier or integer literal or ( expression )")

    def parse_int_literal(self) -> ASTNode:
        token = self.consume(TokenKind.NUMBER, "Expected integer")
        return ASTNode(
            "literal",
            token
        )

    def parse_fn(self) -> ASTNode:
        """function = "fn" identifier "(" [ parameters ] ")" "->" return_type block"""
        self.consume(TokenKind.FN, "Expected 'fn' at the beginning of function declaration.")
        identifier_node = self.parse_identifier()
        self.consume(TokenKind.LPAREN, "Expected '(' after function identifier.")
        if not self.check(TokenKind.RPAREN):
            parameters = self.parse_parameters()
        else:
            parameters = ASTNode("parameters")
        self.consume(TokenKind.RPAREN, "Expected ')' after function parameters.")
        self.consume(TokenKind.ARROW, "Expected '->' after function parameters.")
        return_type_node = self.parse_return_type()
        block_node = self.parse_block()

        return ASTNode(
            "function",
            children=[identifier_node, parameters, return_type_node, block_node]
        )

    def parse_fn_call(self) -> ASTNode:
        """function_call = identifier "(" [arguments] ")"""
        identifier_node = self.parse_identifier()
        self.consume(TokenKind.LPAREN, "Expected '(' after function identifier")
        if not self.check(TokenKind.RPAREN):
            arguments = self.parse_arguments()
        else:
            arguments = ASTNode("arguments")

        self.consume(TokenKind.RPAREN, "Expected ')' after function call")

        return ASTNode(
            "function_call",
            children=[identifier_node, arguments]
        )

    def parse_arguments(self) -> ASTNode:
        """arguments = expression { "," expression }"""
        arguments = []
        arguments.append(self.parse_expression())

        while self.match(TokenKind.COMMA):
            arguments.append(self.parse_expression())

        return ASTNode(
            "arguments",
            children=arguments
        )

    def parse_parameters(self) -> ASTNode:
        """parameters = parameter { "," parameter }"""
        parameters = []

        parameters.append(self.parse_parameter())
        while self.match(TokenKind.COMMA):
            parameters.append(self.parse_parameter())

        return ASTNode(
            "parameters",
            children=parameters
        )

    def parse_parameter(self) -> ASTNode:
        """parameter = type identifier"""
        type_node = self.parse_type()
        identifier_node = self.parse_identifier()

        return ASTNode(
            "parameter",
            children=[type_node, identifier_node]
        )

    def parse_return_type(self) -> ASTNode:
        """return_type = type | "none" """

        if self.match(TokenKind.NONE):
            type_node = ASTNode("type", self.previous())
        else:
            type_node = self.parse_type()

        return ASTNode(
            "return_type",
            children=[type_node]
        )

    def parse_block(self) -> ASTNode:
        """block = "{" { statement } "}"""
        self.consume(TokenKind.LBRACE, "Expected '{' to begin function block.")
        children = []
        while not self.check(TokenKind.RBRACE) and not self.is_at_end():
            children.append(self.parse_statement())
        self.consume(TokenKind.RBRACE, "Expected '}' end of block.")
        return ASTNode(
            "block",
            children=children
        )

    def parse_statement(self) -> ASTNode:
        """statement = declaration | return_statement"""
        if self.check(TokenKind.RET):
            return self.parse_return_statement()
        elif self.check(TokenKind.INT):
            return self.parse_declaration()
        else:
            raise SyntaxError(f"Expected return statement or declaration. got {self.peek()}")
    def parse_return_statement(self) -> ASTNode:
        """return_statement = "return" [ expression ]"""

        self.consume(TokenKind.RET, "Expected 'return' keyword")

        children = []

        if self.check(TokenKind.IDENTIFIER, TokenKind.NUMBER, TokenKind.LPAREN):
            children.append(self.parse_expression())

        return ASTNode(
            "return_statement",
            children=children
        )


    def peek(self, offset: int = 0) -> Token | None:
        index = self.current + offset
        if 0 <= index < len(self.tokens):
            return self.tokens[index]
        return None

    def advance(self) -> Token | None:
        if self.current < len(self.tokens):
            self.current += 1
            return self.tokens[self.current - 1]
        return None

    def match(self, *token_kinds: TokenKind) -> bool:
        token = self.peek()
        if token and token.kind in token_kinds:
            self.advance()
            return True
        return False

    def consume(self, token_kind: TokenKind, error_message: str) -> Token | None:
        token = self.peek()
        if token and token.kind == token_kind:
            return self.advance()
        raise SyntaxError(error_message)    

    def is_at_end(self) -> bool:
        token = self.peek()
        return token is None or token.kind == TokenKind.EOF

    def previous(self) -> Token | None:
        if self.current > self.start:
            return self.tokens[self.current - 1]
        return None

    def check(self, *token_kinds: TokenKind) -> bool:
        token = self.peek()
        return token is not None and token.kind in token_kinds  