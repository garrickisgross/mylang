import unittest
from unittest import TestCase

from lexer.lexer import Lexer
from lexer.tokens import Token, TokenKind
from parser.ast import ASTNode
from parser.parser import Parser


_UNSET = object()


class TestParser(TestCase):
    def tokenize(self, source: str) -> list[Token]:
        return Lexer(source).tokenize()

    def parse(self, source: str) -> ASTNode:
        return Parser(self.tokenize(source)).parse()

    def assert_ast(
        self,
        actual: ASTNode,
        expected_type: str,
        expected_value=_UNSET,
        children=None,
    ) -> None:
        self.assertIsInstance(actual, ASTNode)
        self.assertEqual(actual.type, expected_type)
        if expected_value is not _UNSET:
            self.assertEqual(actual.value, expected_value)
        if children is not None:
            self.assertEqual(len(actual.children), len(children))
            for child, (child_type, child_value, child_children) in zip(
                actual.children, children
            ):
                self.assert_ast(child, child_type, child_value, child_children)

    @staticmethod
    def token(kind: TokenKind, value: str) -> Token:
        return Token(kind, value)

    @classmethod
    def id_node(cls, name: str):
        return ("identifier", cls.token(TokenKind.IDENTIFIER, name), [])

    @classmethod
    def type_node(cls, value: str = "int"):
        kind = TokenKind.NONE if value == "none" else TokenKind.INT
        return ("type", cls.token(kind, value), [])

    @classmethod
    def literal_node(cls, value: str):
        return ("literal", cls.token(TokenKind.NUMBER, value), [])

    @classmethod
    def binary_node(cls, left, operator: str, right):
        kind = {
            "+": TokenKind.PLUS,
            "-": TokenKind.MINUS,
            "*": TokenKind.STAR,
            "/": TokenKind.SLASH,
        }[operator]
        return (
            "binary_expression",
            None,
            [left, ("op", cls.token(kind, operator), []), right],
        )

    @classmethod
    def function_call_node(cls, name: str, arguments):
        return (
            "function_call",
            None,
            [
                cls.id_node(name),
                ("arguments", None, arguments),
            ],
        )

    @classmethod
    def declaration_node(cls, name: str, expression, type_value: str = "int"):
        return (
            "declaration",
            None,
            [cls.type_node(type_value), cls.id_node(name), expression],
        )

    @classmethod
    def return_node(cls, expression=_UNSET):
        children = [] if expression is _UNSET else [expression]
        return ("return_statement", None, children)

    @classmethod
    def parameter_node(cls, name: str, type_value: str = "int"):
        return (
            "parameter",
            None,
            [cls.type_node(type_value), cls.id_node(name)],
        )

    @classmethod
    def function_node(
        cls, name: str, parameters, return_type: str, statements
    ):
        return (
            "function",
            None,
            [
                cls.id_node(name),
                ("parameters", None, parameters),
                ("return_type", None, [cls.type_node(return_type)]),
                ("block", None, statements),
            ],
        )

    def assert_syntax_error(self, source: str, message: str | None = None) -> None:
        with self.assertRaises(SyntaxError) as raised:
            self.parse(source)
        if message is not None:
            self.assertIn(message, str(raised.exception))


class TestProgramStructure(TestParser):
    def test_empty_program_has_an_empty_root(self):
        self.assert_ast(self.parse(""), "root", children=[])

    def test_single_global_declaration_preserves_type_identifier_and_value(self):
        self.assert_ast(
            self.parse("int count = 7"),
            "root",
            children=[
                self.declaration_node("count", self.literal_node("7"))
            ],
        )

    def test_multiple_global_declarations_preserve_source_order(self):
        self.assert_ast(
            self.parse("int first = 1 int second = 2"),
            "root",
            children=[
                self.declaration_node("first", self.literal_node("1")),
                self.declaration_node("second", self.literal_node("2")),
            ],
        )

    def test_single_and_multiple_function_declarations(self):
        one = self.parse("fn first() -> int {}")
        self.assert_ast(
            one,
            "root",
            children=[self.function_node("first", [], "int", [])],
        )

        many = self.parse("fn first() -> int {} fn second() -> none {}")
        self.assert_ast(
            many,
            "root",
            children=[
                self.function_node("first", [], "int", []),
                self.function_node("second", [], "none", []),
            ],
        )

    def test_interleaved_top_level_declarations_and_functions_keep_order(self):
        self.assert_ast(
            self.parse(
                "int before = 1 fn work() -> int {} "
                "int after = 2 fn done() -> none {}"
            ),
            "root",
            children=[
                self.declaration_node("before", self.literal_node("1")),
                self.function_node("work", [], "int", []),
                self.declaration_node("after", self.literal_node("2")),
                self.function_node("done", [], "none", []),
            ],
        )

    def test_unexpected_top_level_token_raises_syntax_error(self):
        self.assert_syntax_error("return", "Unexpected token")
        self.assert_syntax_error("name", "Unexpected token")

    def test_return_statement_outside_function_is_rejected(self):
        self.assert_syntax_error("return 1", "Unexpected token")


class TestVariableDeclarations(TestParser):
    def test_declaration_initializers_accept_literals_identifiers_and_expressions(self):
        self.assert_ast(
            self.parse("int literal = 12 int copied = source int sum = 2 + 3"),
            "root",
            children=[
                self.declaration_node("literal", self.literal_node("12")),
                self.declaration_node("copied", self.id_node("source")),
                self.declaration_node(
                    "sum",
                    self.binary_node(
                        self.literal_node("2"), "+", self.literal_node("3")
                    ),
                ),
            ],
        )

    def test_declarations_are_supported_at_global_and_local_scope(self):
        self.assert_ast(
            self.parse("int global = 1 fn f() -> int { int local = global }"),
            "root",
            children=[
                self.declaration_node("global", self.literal_node("1")),
                self.function_node(
                    "f",
                    [],
                    "int",
                    [
                        self.declaration_node(
                            "local", self.id_node("global")
                        )
                    ],
                ),
            ],
        )

    def test_missing_type_is_a_syntax_error(self):
        self.assert_syntax_error("value = 1", "Unexpected token")

    def test_missing_identifier_is_a_syntax_error(self):
        self.assert_syntax_error("int = 1", "Expected identifier")

    def test_missing_equals_sign_is_a_syntax_error(self):
        self.assert_syntax_error("int value 1", "Expected '='")

    def test_missing_initializer_is_a_syntax_error(self):
        self.assert_syntax_error("int value =", "Expected identifier or integer")

    def test_invalid_initializer_is_a_syntax_error(self):
        self.assert_syntax_error("int value = none", "Expected identifier or integer")


class TestArithmeticExpressions(TestParser):
    def test_single_integer_and_identifier_factors(self):
        for source, expected in (
            ("int result = 42", self.literal_node("42")),
            ("int result = value", self.id_node("value")),
        ):
            with self.subTest(source=source):
                self.assert_ast(
                    self.parse(source),
                    "root",
                    children=[self.declaration_node("result", expected)],
                )

    def test_each_arithmetic_operator_produces_an_operator_node(self):
        for operator, kind in (
            ("+", TokenKind.PLUS),
            ("-", TokenKind.MINUS),
            ("*", TokenKind.STAR),
            ("/", TokenKind.SLASH),
        ):
            with self.subTest(operator=operator):
                expression = self.parse(f"int result = 8 {operator} 2")
                declaration = expression.children[0]
                self.assert_ast(
                    declaration.children[2],
                    "binary_expression",
                    children=[
                        self.literal_node("8"),
                        ("op", self.token(kind, operator), []),
                        self.literal_node("2"),
                    ],
                )

    def test_multiple_consecutive_and_mixed_operators_are_left_nested_by_precedence(self):
        self.assert_ast(
            self.parse("int result = 1 + 2 - 3 + 4"),
            "root",
            children=[
                self.declaration_node(
                    "result",
                    self.binary_node(
                        self.binary_node(
                            self.binary_node(
                                self.literal_node("1"),
                                "+",
                                self.literal_node("2"),
                            ),
                            "-",
                            self.literal_node("3"),
                        ),
                        "+",
                        self.literal_node("4"),
                    ),
                )
            ],
        )

    def test_multiplication_and_division_bind_more_tightly_than_addition(self):
        cases = (
            (
                "2 + 3 * 4",
                self.binary_node(
                    self.literal_node("2"),
                    "+",
                    self.binary_node(
                        self.literal_node("3"), "*", self.literal_node("4")
                    ),
                ),
            ),
            (
                "2 * 3 + 4",
                self.binary_node(
                    self.binary_node(
                        self.literal_node("2"), "*", self.literal_node("3")
                    ),
                    "+",
                    self.literal_node("4"),
                ),
            ),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assert_ast(
                    self.parse(f"int result = {expression}"),
                    "root",
                    children=[self.declaration_node("result", expected)],
                )

    def test_subtraction_and_division_are_left_associative(self):
        cases = (
            (
                "10 - 3 - 2",
                self.binary_node(
                    self.binary_node(
                        self.literal_node("10"), "-", self.literal_node("3")
                    ),
                    "-",
                    self.literal_node("2"),
                ),
            ),
            (
                "20 / 5 / 2",
                self.binary_node(
                    self.binary_node(
                        self.literal_node("20"), "/", self.literal_node("5")
                    ),
                    "/",
                    self.literal_node("2"),
                ),
            ),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assert_ast(
                    self.parse(f"int result = {expression}"),
                    "root",
                    children=[self.declaration_node("result", expected)],
                )

    def test_parentheses_override_precedence_and_can_be_nested(self):
        cases = (
            (
                "(2 + 3) * 4",
                self.binary_node(
                    self.binary_node(
                        self.literal_node("2"), "+", self.literal_node("3")
                    ),
                    "*",
                    self.literal_node("4"),
                ),
            ),
            (
                "((2 + (3 * 4)))",
                self.binary_node(
                    self.literal_node("2"),
                    "+",
                    self.binary_node(
                        self.literal_node("3"), "*", self.literal_node("4")
                    ),
                ),
            ),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assert_ast(
                    self.parse(f"int result = {expression}"),
                    "root",
                    children=[self.declaration_node("result", expected)],
                )

    def test_identifier_and_literal_operands_keep_full_expression_nesting(self):
        expected = self.binary_node(
            self.binary_node(
                self.binary_node(
                    self.id_node("x"), "+", self.id_node("y")
                ),
                "*",
                self.literal_node("2"),
            ),
            "-",
            self.binary_node(
                self.literal_node("4"), "/", self.literal_node("2")
            ),
        )
        self.assert_ast(
            self.parse("int result = (x + y) * 2 - 4 / 2"),
            "root",
            children=[self.declaration_node("result", expected)],
        )

    def test_large_integer_literal_is_preserved_without_semantic_limit(self):
        large_number = "9" * 100
        self.assert_ast(
            self.parse(f"int result = {large_number}"),
            "root",
            children=[
                self.declaration_node("result", self.literal_node(large_number))
            ],
        )

    def test_missing_operands_invalid_operator_sequences_and_trailing_operators_fail(self):
        for expression in ("+ 1", "1 + )", "1 +", "1 ** 2", "1 + * 2"):
            with self.subTest(expression=expression):
                self.assert_syntax_error(
                    f"int result = {expression}",
                    "Expected identifier or integer",
                )

    def test_unmatched_and_empty_parentheses_fail(self):
        for expression in ("(1 + 2", "1 + 2)", "()"):
            with self.subTest(expression=expression):
                with self.assertRaises(SyntaxError):
                    self.parse(f"int result = {expression}")

    def test_unsupported_unary_operators_fail(self):
        for expression in ("-1", "+1"):
            with self.subTest(expression=expression):
                with self.assertRaises(SyntaxError):
                    self.parse(f"int result = {expression}")


class TestFunctionCalls(TestParser):
    def test_calls_with_zero_one_and_multiple_arguments_preserve_ast_shape(self):
        self.assert_ast(
            self.parse(
                "int zero = zero() "
                "int one = one(1) "
                "int many = many(1, 2, 3)"
            ),
            "root",
            children=[
                self.declaration_node(
                    "zero", self.function_call_node("zero", [])
                ),
                self.declaration_node(
                    "one",
                    self.function_call_node("one", [self.literal_node("1")]),
                ),
                self.declaration_node(
                    "many",
                    self.function_call_node(
                        "many",
                        [
                            self.literal_node("1"),
                            self.literal_node("2"),
                            self.literal_node("3"),
                        ],
                    ),
                ),
            ],
        )

    def test_identifiers_arithmetic_and_parenthesized_expressions_are_arguments(self):
        self.assert_ast(
            self.parse(
                "fn main() -> int { "
                "return combine(first, second, 1 + 2, (3 + 4), 5 * 6) "
                "}"
            ),
            "root",
            children=[
                self.function_node(
                    "main",
                    [],
                    "int",
                    [
                        self.return_node(
                            self.function_call_node(
                                "combine",
                                [
                                    self.id_node("first"),
                                    self.id_node("second"),
                                    self.binary_node(
                                        self.literal_node("1"),
                                        "+",
                                        self.literal_node("2"),
                                    ),
                                    self.binary_node(
                                        self.literal_node("3"),
                                        "+",
                                        self.literal_node("4"),
                                    ),
                                    self.binary_node(
                                        self.literal_node("5"),
                                        "*",
                                        self.literal_node("6"),
                                    ),
                                ],
                            )
                        )
                    ],
                )
            ],
        )

    def test_nested_function_calls_and_multiple_nested_arguments(self):
        self.assert_ast(
            self.parse(
                "fn main() -> int { "
                "return outer(inner(1), combine(left(), right(2, 3))) "
                "}"
            ),
            "root",
            children=[
                self.function_node(
                    "main",
                    [],
                    "int",
                    [
                        self.return_node(
                            self.function_call_node(
                                "outer",
                                [
                                    self.function_call_node(
                                        "inner", [self.literal_node("1")]
                                    ),
                                    self.function_call_node(
                                        "combine",
                                        [
                                            self.function_call_node("left", []),
                                            self.function_call_node(
                                                "right",
                                                [
                                                    self.literal_node("2"),
                                                    self.literal_node("3"),
                                                ],
                                            ),
                                        ],
                                    ),
                                ],
                            )
                        )
                    ],
                )
            ],
        )

    def test_calls_are_accepted_in_global_and_local_initializers_and_returns(self):
        self.assert_ast(
            self.parse(
                "int global = initialize(1) "
                "fn main() -> int { "
                "int local = transform(global) "
                "return finish(local) "
                "}"
            ),
            "root",
            children=[
                self.declaration_node(
                    "global",
                    self.function_call_node(
                        "initialize", [self.literal_node("1")]
                    ),
                ),
                self.function_node(
                    "main",
                    [],
                    "int",
                    [
                        self.declaration_node(
                            "local",
                            self.function_call_node(
                                "transform", [self.id_node("global")]
                            ),
                        ),
                        self.return_node(
                            self.function_call_node(
                                "finish", [self.id_node("local")]
                            )
                        ),
                    ],
                ),
            ],
        )

    def test_calls_bind_as_factors_in_arithmetic_expressions(self):
        cases = (
            (
                "add(1, 2) + 3",
                self.binary_node(
                    self.function_call_node(
                        "add",
                        [self.literal_node("1"), self.literal_node("2")],
                    ),
                    "+",
                    self.literal_node("3"),
                ),
            ),
            (
                "3 + add(1, 2)",
                self.binary_node(
                    self.literal_node("3"),
                    "+",
                    self.function_call_node(
                        "add",
                        [self.literal_node("1"), self.literal_node("2")],
                    ),
                ),
            ),
            (
                "add(1, 2) * 3",
                self.binary_node(
                    self.function_call_node(
                        "add",
                        [self.literal_node("1"), self.literal_node("2")],
                    ),
                    "*",
                    self.literal_node("3"),
                ),
            ),
            (
                "add(1, 2) + multiply(3, 4)",
                self.binary_node(
                    self.function_call_node(
                        "add",
                        [self.literal_node("1"), self.literal_node("2")],
                    ),
                    "+",
                    self.function_call_node(
                        "multiply",
                        [self.literal_node("3"), self.literal_node("4")],
                    ),
                ),
            ),
            (
                "add(1 + 2, 3 * 4)",
                self.function_call_node(
                    "add",
                    [
                        self.binary_node(
                            self.literal_node("1"),
                            "+",
                            self.literal_node("2"),
                        ),
                        self.binary_node(
                            self.literal_node("3"),
                            "*",
                            self.literal_node("4"),
                        ),
                    ],
                ),
            ),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assert_ast(
                    self.parse(f"int result = {expression}"),
                    "root",
                    children=[self.declaration_node("result", expected)],
                )

    def test_ordinary_identifier_still_parses_as_an_expression_factor(self):
        self.assert_ast(
            self.parse(
                "fn main() -> int { return value + increment(1) }"
            ),
            "root",
            children=[
                self.function_node(
                    "main",
                    [],
                    "int",
                    [
                        self.return_node(
                            self.binary_node(
                                self.id_node("value"),
                                "+",
                                self.function_call_node(
                                    "increment", [self.literal_node("1")]
                                ),
                            )
                        )
                    ],
                )
            ],
        )

    def test_malformed_function_calls_raise_syntax_error(self):
        for expression in (
            "foo(1",
            "foo(,1)",
            "foo(1,)",
            "foo(1,,2)",
            "foo(1 2)",
            "foo(1 +)",
        ):
            with self.subTest(expression=expression):
                self.assert_syntax_error(f"int result = {expression}")

    def test_function_call_standalone_statement_is_not_supported(self):
        self.assert_syntax_error(
            "fn main() -> none { foo(1) }",
            "Expected return statement or declaration",
        )


class TestFunctionDeclarations(TestParser):
    def test_function_without_parameters_has_empty_parameters_node(self):
        self.assert_ast(
            self.parse("fn empty() -> int {}"),
            "root",
            children=[self.function_node("empty", [], "int", [])],
        )

    def test_functions_with_one_or_multiple_parameters_preserve_order(self):
        self.assert_ast(
            self.parse(
                "fn one(int first) -> int {} "
                "fn many(int alpha, int beta, int gamma) -> none {}"
            ),
            "root",
            children=[
                self.function_node(
                    "one", [self.parameter_node("first")], "int", []
                ),
                self.function_node(
                    "many",
                    [
                        self.parameter_node("alpha"),
                        self.parameter_node("beta"),
                        self.parameter_node("gamma"),
                    ],
                    "none",
                    [],
                ),
            ],
        )

    def test_integer_and_none_return_types_keep_their_tokens(self):
        root = self.parse("fn integer() -> int {} fn nothing() -> none {}")
        self.assertEqual(root.children[0].children[2].children[0].value,
                         self.token(TokenKind.INT, "int"))
        self.assertEqual(root.children[1].children[2].children[0].value,
                         self.token(TokenKind.NONE, "none"))

    def test_function_body_can_be_empty_or_contain_multiple_statements(self):
        self.assert_ast(
            self.parse(
                "fn empty() -> none {} "
                "fn work() -> int { int value = 2 return value }"
            ),
            "root",
            children=[
                self.function_node("empty", [], "none", []),
                self.function_node(
                    "work",
                    [],
                    "int",
                    [
                        self.declaration_node("value", self.literal_node("2")),
                        self.return_node(self.id_node("value")),
                    ],
                ),
            ],
        )

    def test_missing_function_identifier_fails(self):
        self.assert_syntax_error("fn () -> int {}", "Expected identifier")

    def test_missing_opening_or_closing_parenthesis_fails(self):
        self.assert_syntax_error("fn f -> int {}", "Expected '('")
        self.assert_syntax_error(
            "fn f(int value -> int {}",
            "Expected ')' after function parameters",
        )
        self.assert_syntax_error("fn f() -> int {} )", "Unexpected token")
        self.assert_syntax_error("fn f() -> int {", "Expected '}'")

    def test_missing_arrow_or_return_type_fails(self):
        self.assert_syntax_error("fn f() int {}", "Expected '->'")
        self.assert_syntax_error("fn f() -> {}", "Expected 'int' type")

    def test_invalid_return_type_fails(self):
        self.assert_syntax_error("fn f() -> value {}", "Expected 'int' type")

    def test_missing_function_body_fails(self):
        self.assert_syntax_error("fn f() -> int", "Expected '{'")


class TestParameters(TestParser):
    def test_parameter_nodes_contain_type_then_identifier(self):
        self.assert_ast(
            self.parse("fn f(int item) -> int {}"),
            "root",
            children=[
                self.function_node(
                    "f", [self.parameter_node("item")], "int", []
                )
            ],
        )

    def test_comma_separated_parameters_keep_source_order(self):
        self.assert_ast(
            self.parse("fn f(int first, int second) -> int {}"),
            "root",
            children=[
                self.function_node(
                    "f",
                    [
                        self.parameter_node("first"),
                        self.parameter_node("second"),
                    ],
                    "int",
                    [],
                )
            ],
        )

    def test_missing_parameter_type_or_identifier_fails(self):
        self.assert_syntax_error("fn f(value) -> int {}", "Expected 'int' type")
        self.assert_syntax_error("fn f(int) -> int {}", "Expected identifier")

    def test_missing_comma_between_parameters_fails(self):
        self.assert_syntax_error(
            "fn f(int first int second) -> int {}",
            "Expected ')' after function parameters",
        )

    def test_leading_trailing_and_consecutive_commas_fail(self):
        for parameters in (
            ", int first",
            "int first,",
            "int first,, int second",
        ):
            with self.subTest(parameters=parameters):
                with self.assertRaises(SyntaxError):
                    self.parse(f"fn f({parameters}) -> int {{}}")

    def test_invalid_parameter_types_fail(self):
        for parameter in ("none value", "value name"):
            with self.subTest(parameter=parameter):
                with self.assertRaises(SyntaxError):
                    self.parse(f"fn f({parameter}) -> int {{}}")


class TestBlocksAndStatements(TestParser):
    def test_empty_block_has_no_statements(self):
        self.assert_ast(
            self.parse("fn f() -> int {}"),
            "root",
            children=[self.function_node("f", [], "int", [])],
        )

    def test_block_accepts_one_or_multiple_declarations(self):
        self.assert_ast(
            self.parse(
                "fn f() -> int { int first = 1 int second = first + 2 }"
            ),
            "root",
            children=[
                self.function_node(
                    "f",
                    [],
                    "int",
                    [
                        self.declaration_node("first", self.literal_node("1")),
                        self.declaration_node(
                            "second",
                            self.binary_node(
                                self.id_node("first"),
                                "+",
                                self.literal_node("2"),
                            ),
                        ),
                    ],
                )
            ],
        )

    def test_block_accepts_return_only_and_mixed_statements_in_order(self):
        self.assert_ast(
            self.parse(
                "fn returns() -> none { return return 1 } "
                "fn mixed() -> int { int value = 3 return value }"
            ),
            "root",
            children=[
                self.function_node(
                    "returns",
                    [],
                    "none",
                    [self.return_node(), self.return_node(self.literal_node("1"))],
                ),
                self.function_node(
                    "mixed",
                    [],
                    "int",
                    [
                        self.declaration_node("value", self.literal_node("3")),
                        self.return_node(self.id_node("value")),
                    ],
                ),
            ],
        )

    def test_unterminated_block_fails(self):
        self.assert_syntax_error(
            "fn f() -> int { int value = 1", "Expected '}'"
        )

    def test_invalid_statement_and_nested_function_fail(self):
        self.assert_syntax_error(
            "fn f() -> int { value }", "Expected return statement or declaration"
        )
        self.assert_syntax_error(
            "fn outer() -> int { fn inner() -> int {} }",
            "Expected return statement or declaration",
        )


class TestReturnStatements(TestParser):
    def test_return_without_expression_has_no_children(self):
        self.assert_ast(
            self.parse("fn f() -> none { return }"),
            "root",
            children=[self.function_node("f", [], "none", [self.return_node()])],
        )

    def test_return_accepts_literal_identifier_arithmetic_and_parentheses(self):
        expressions = (
            ("return 9", self.literal_node("9")),
            ("return value", self.id_node("value")),
            (
                "return 2 + 3 * 4",
                self.binary_node(
                    self.literal_node("2"),
                    "+",
                    self.binary_node(
                        self.literal_node("3"), "*", self.literal_node("4")
                    ),
                ),
            ),
            (
                "return (2 + 3) * 4",
                self.binary_node(
                    self.binary_node(
                        self.literal_node("2"), "+", self.literal_node("3")
                    ),
                    "*",
                    self.literal_node("4"),
                ),
            ),
        )
        for statement, expected in expressions:
            with self.subTest(statement=statement):
                self.assert_ast(
                    self.parse(f"fn f() -> int {{ {statement} }}"),
                    "root",
                    children=[
                        self.function_node(
                            "f", [], "int", [self.return_node(expected)]
                        )
                    ],
                )

    def test_return_expression_can_be_followed_by_another_statement(self):
        self.assert_ast(
            self.parse("fn f() -> int { return 1 int later = 2 }"),
            "root",
            children=[
                self.function_node(
                    "f",
                    [],
                    "int",
                    [
                        self.return_node(self.literal_node("1")),
                        self.declaration_node("later", self.literal_node("2")),
                    ],
                )
            ],
        )

    def test_invalid_return_expression_is_rejected_as_invalid_statement(self):
        self.assert_syntax_error(
            "fn f() -> int { return + 1 }",
            "Expected return statement or declaration",
        )
        self.assert_syntax_error(
            "fn f() -> int { return (1 +) }",
            "Expected identifier or integer",
        )


class TestParserUtilities(TestParser):
    def test_peek_does_not_consume_tokens_and_returns_none_past_boundary(self):
        parser = Parser(self.tokenize("foo(1)"))
        self.assertEqual(
            parser.peek(), self.token(TokenKind.IDENTIFIER, "foo")
        )
        self.assertEqual(
            parser.peek(1), self.token(TokenKind.LPAREN, "(")
        )
        self.assertEqual(parser.current, 0)
        self.assertIsNone(parser.peek(len(parser.tokens)))

    def test_previous_is_none_before_advance_and_returns_last_consumed_token(self):
        parser = Parser(self.tokenize("int value"))
        self.assertIsNone(parser.previous())
        first = parser.advance()
        self.assertEqual(first, self.token(TokenKind.INT, "int"))
        self.assertEqual(parser.previous(), first)

    def test_advance_consumes_one_token_and_returns_none_at_boundary(self):
        parser = Parser(self.tokenize("int"))
        self.assertEqual(parser.advance(), self.token(TokenKind.INT, "int"))
        self.assertEqual(parser.advance(), self.token(TokenKind.EOF, ""))
        self.assertIsNone(parser.advance())
        self.assertIsNone(parser.advance())

    def test_check_accepts_multiple_kinds_without_consuming(self):
        parser = Parser(self.tokenize("int value"))
        self.assertTrue(parser.check(TokenKind.FN, TokenKind.INT))
        self.assertTrue(parser.check(TokenKind.INT))
        self.assertFalse(parser.check(TokenKind.IDENTIFIER, TokenKind.NUMBER))
        self.assertEqual(parser.current, 0)
        parser.current = len(parser.tokens)
        self.assertFalse(parser.check(TokenKind.EOF))
        self.assertFalse(parser.check())

    def test_match_consumes_exactly_one_matching_kind(self):
        parser = Parser(self.tokenize("int value"))
        self.assertTrue(parser.match(TokenKind.FN, TokenKind.INT))
        self.assertEqual(parser.current, 1)
        self.assertEqual(parser.peek(), self.token(TokenKind.IDENTIFIER, "value"))

    def test_unsuccessful_match_does_not_consume_and_no_arguments_fails(self):
        parser = Parser(self.tokenize("int"))
        self.assertFalse(parser.match(TokenKind.FN))
        self.assertFalse(parser.match())
        self.assertEqual(parser.current, 0)

    def test_consume_returns_matching_token_and_advances_once(self):
        parser = Parser(self.tokenize("int value"))
        self.assertEqual(
            parser.consume(TokenKind.INT, "expected int"),
            self.token(TokenKind.INT, "int"),
        )
        self.assertEqual(parser.current, 1)

    def test_failed_consume_raises_message_without_advancing(self):
        parser = Parser(self.tokenize("int"))
        with self.assertRaisesRegex(SyntaxError, "expected identifier"):
            parser.consume(TokenKind.IDENTIFIER, "expected identifier")
        self.assertEqual(parser.current, 0)

    def test_eof_is_reported_as_end_and_checkable_but_matchable(self):
        parser = Parser(self.tokenize(""))
        self.assertTrue(parser.is_at_end())
        self.assertTrue(parser.check(TokenKind.EOF))
        self.assertTrue(parser.match(TokenKind.EOF))
        self.assertEqual(parser.current, 1)
        self.assertTrue(parser.is_at_end())

    def test_non_eof_token_at_stream_end_is_not_at_end(self):
        parser = Parser(self.tokenize("int"))
        parser.tokens.pop()
        self.assertFalse(parser.is_at_end())
        parser.advance()
        self.assertTrue(parser.is_at_end())


class TestSyntaxSemanticsSeparation(TestParser):
    def test_semantically_invalid_programs_remain_syntactically_valid(self):
        programs = (
            "int value = missing",
            "int value = 1 int value = 2",
            "fn f(int name, int name) -> int {}",
            "fn same() -> int {} fn same() -> none {}",
            "fn returns_int() -> int { return }",
            "fn returns_none() -> none { return 1 }",
            "fn no_return() -> int {}",
            "int value = 1",
            "fn divide() -> int { return 1 / 0 }",
        )
        for source in programs:
            with self.subTest(source=source):
                self.assert_ast(self.parse(source), "root")


class TestParserIntegration(TestParser):
    def test_complete_program_produces_expected_ast(self):
        source = """\
int x = 5

fn add(int a, int b) -> int {
    int result = a + b
    return result
}

int y = 10

fn empty() -> none {
    return
}

fn main() -> int {
    int result = (x + y) * 2 - 4 / 2
    return result
}
"""
        expected_main_expression = self.binary_node(
            self.binary_node(
                self.binary_node(
                    self.id_node("x"), "+", self.id_node("y")
                ),
                "*",
                self.literal_node("2"),
            ),
            "-",
            self.binary_node(
                self.literal_node("4"), "/", self.literal_node("2")
            ),
        )
        self.assert_ast(
            self.parse(source),
            "root",
            children=[
                self.declaration_node("x", self.literal_node("5")),
                self.function_node(
                    "add",
                    [self.parameter_node("a"), self.parameter_node("b")],
                    "int",
                    [
                        self.declaration_node(
                            "result",
                            self.binary_node(
                                self.id_node("a"), "+", self.id_node("b")
                            ),
                        ),
                        self.return_node(self.id_node("result")),
                    ],
                ),
                self.declaration_node("y", self.literal_node("10")),
                self.function_node(
                    "empty", [], "none", [self.return_node()]
                ),
                self.function_node(
                    "main",
                    [],
                    "int",
                    [
                        self.declaration_node("result", expected_main_expression),
                        self.return_node(self.id_node("result")),
                    ],
                ),
            ],
        )


if __name__ == "__main__":
    unittest.main()
