import unittest
from unittest.mock import patch

from errors import CompilerError, SemanticError
from lexer.lexer import Lexer
from lexer.tokens import Token, TokenKind
from lower.lower import Lower
from lower.types import (
    Constant,
    IRFunction,
    IRGlobal,
    IRProgram,
    Instruction,
    Opcode,
    Temporary,
    Variable,
)
from parser.ast import ASTNode
from parser.parser import Parser
from semantics.analyzer import Analyzer
from semantics.scope import Symbol
from semantics.types import FunctionType, INT, NONE


def compile_source(source: str) -> IRProgram:
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    analyzed_ast = Analyzer(ast).analyze()
    return Lower(analyzed_ast).lower()


def integer_function(body: str = "") -> str:
    return f"fn main() -> int {{ {body} }}"


def token(kind: TokenKind, value: str) -> Token:
    return Token(kind, value)


def literal(value: str) -> ASTNode:
    return ASTNode("literal", token(TokenKind.NUMBER, value))


def identifier(name: str) -> ASTNode:
    return ASTNode("identifier", token(TokenKind.IDENTIFIER, name))


def function_call(name: str, arguments=None) -> ASTNode:
    return ASTNode(
        "function_call",
        children=[
            identifier(name),
            ASTNode("arguments", children=arguments or []),
        ],
    )


def operator(kind: TokenKind, value: str) -> ASTNode:
    return ASTNode("op", token(kind, value))


def declaration_node(name: str, expression: ASTNode) -> ASTNode:
    return ASTNode(
        "declaration",
        children=[
            ASTNode("type", token(TokenKind.INT, "int")),
            identifier(name),
            expression,
        ],
    )


def function_node(
    name: str,
    parameters: list[ASTNode] | None = None,
    return_type: str = "int",
    statements: list[ASTNode] | None = None,
) -> ASTNode:
    type_kind = TokenKind.NONE if return_type == "none" else TokenKind.INT
    return ASTNode(
        "function",
        children=[
            identifier(name),
            ASTNode("parameters", children=parameters or []),
            ASTNode(
                "return_type",
                children=[ASTNode("type", token(type_kind, return_type))],
            ),
            ASTNode("block", children=statements or []),
        ],
    )


class TestLoweringPipeline(unittest.TestCase):
    def test_complete_program_lowers_to_expected_ir_structure(self):
        program = compile_source(
            """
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
        )

        self.assertEqual(
            program.globals,
            [
                IRGlobal(Variable("x_0"), Constant(5)),
                IRGlobal(Variable("y_4"), Constant(10)),
            ],
        )
        self.assertEqual(
            program.functions,
            [
                IRFunction(
                    "add",
                    [Variable("a_1"), Variable("b_2")],
                    INT,
                    [
                        Instruction(
                            Opcode.ADD,
                            Temporary(0),
                            [Variable("a_1"), Variable("b_2")],
                        ),
                        Instruction(
                            Opcode.COPY,
                            Variable("result_3"),
                            [Temporary(0)],
                        ),
                        Instruction(
                            Opcode.RETURN,
                            None,
                            [Variable("result_3")],
                        ),
                    ],
                ),
                IRFunction(
                    "empty",
                    [],
                    NONE,
                    [Instruction(Opcode.RETURN, None, [])],
                ),
                IRFunction(
                    "main",
                    [],
                    INT,
                    [
                        Instruction(
                            Opcode.ADD,
                            Temporary(1),
                            [Variable("x_0"), Variable("y_4")],
                        ),
                        Instruction(
                            Opcode.MUL,
                            Temporary(2),
                            [Temporary(1), Constant(2)],
                        ),
                        Instruction(
                            Opcode.DIV,
                            Temporary(3),
                            [Constant(4), Constant(2)],
                        ),
                        Instruction(
                            Opcode.SUB,
                            Temporary(4),
                            [Temporary(2), Temporary(3)],
                        ),
                        Instruction(
                            Opcode.COPY,
                            Variable("result_5"),
                            [Temporary(4)],
                        ),
                        Instruction(
                            Opcode.RETURN,
                            None,
                            [Variable("result_5")],
                        ),
                    ],
                ),
            ],
        )

        self.assertEqual((5 + 10) * 2 - 4 // 2, 28)


class TestGlobalLowering(unittest.TestCase):
    def test_single_global_integer_declaration(self):
        program = compile_source("int answer = 42 " + integer_function("return 0"))

        self.assertEqual(
            program.globals,
            [IRGlobal(Variable("answer_0"), Constant(42))],
        )

    def test_multiple_global_declarations_keep_source_order(self):
        program = compile_source(
            "int first = 1 int second = 2 int third = 3 "
            + integer_function("return 0")
        )

        self.assertEqual(
            program.globals,
            [
                IRGlobal(Variable("first_0"), Constant(1)),
                IRGlobal(Variable("second_1"), Constant(2)),
                IRGlobal(Variable("third_2"), Constant(3)),
            ],
        )

    def test_globals_interleaved_with_functions_keep_global_and_function_order(self):
        program = compile_source(
            "int before = 1 "
            "fn first() -> int { return before } "
            "int after = 2 "
            "fn main() -> int { return after }"
        )

        self.assertEqual([item.variable.value for item in program.globals],
                         ["before_0", "after_1"])
        self.assertEqual([fn.name for fn in program.functions], ["first", "main"])
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("before_0")])],
        )
        self.assertEqual(
            program.functions[1].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("after_1")])],
        )

    def test_global_initializer_arithmetic_is_constant_evaluated(self):
        program = compile_source(
            "int value = 8 + 3 * 2 " + integer_function("return 0")
        )

        self.assertEqual(program.globals[0].initializer, Constant(14))
        self.assertEqual(program.functions[0].instructions,
                         [Instruction(Opcode.RETURN, None, [Constant(0)])])

    def test_global_initializer_can_reference_previously_declared_global(self):
        program = compile_source(
            "int base = 7 int derived = base + 5 "
            + integer_function("return derived")
        )

        self.assertEqual(
            [item.initializer for item in program.globals],
            [Constant(7), Constant(12)],
        )
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("derived_1")])],
        )

    def test_nested_global_constant_expressions_are_evaluated(self):
        program = compile_source(
            "int result = (2 + 3) * (4 - (8 / 2)) + 10 "
            + integer_function("return result")
        )

        self.assertEqual(program.globals[0].initializer, Constant(10))

    def test_global_initializer_precedence_matches_language_grammar(self):
        program = compile_source(
            "int result = 20 - 6 / 2 * 3 + 1 "
            + integer_function("return result")
        )

        self.assertEqual(program.globals[0].initializer, Constant(12))

    def test_global_initializers_do_not_emit_runtime_instructions(self):
        program = compile_source(
            "int first = 1 + 2 int second = first * 4 "
            + integer_function("int local = second + 3 return local")
        )

        self.assertEqual(len(program.globals), 2)
        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(
                    Opcode.ADD,
                    Temporary(0),
                    [Variable("second_1"), Constant(3)],
                ),
                Instruction(
                    Opcode.COPY, Variable("local_2"), [Temporary(0)]
                ),
                Instruction(
                    Opcode.RETURN, None, [Variable("local_2")]
                ),
            ],
        )

    def test_division_by_zero_in_global_initializer_raises_semantic_error(self):
        with self.assertRaisesRegex(SemanticError, "Division by zero"):
            compile_source("int invalid = 4 / (2 - 2) " + integer_function("return 0"))


class TestFunctionLowering(unittest.TestCase):
    def test_function_without_parameters(self):
        program = compile_source(
            "fn helper() -> int { return 7 } "
            "fn main() -> none {}"
        )

        helper = program.functions[0]
        self.assertEqual(helper.name, "helper")
        self.assertEqual(helper.parameters, [])
        self.assertEqual(helper.return_type, INT)
        self.assertEqual(
            helper.instructions,
            [Instruction(Opcode.RETURN, None, [Constant(7)])],
        )

    def test_function_with_one_parameter(self):
        program = compile_source(
            "fn identity(int value) -> int { return value } "
            "fn main() -> none {}"
        )

        self.assertEqual(program.functions[0].parameters, [Variable("value_0")])
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("value_0")])],
        )

    def test_function_with_multiple_parameters_preserves_order(self):
        program = compile_source(
            "fn combine(int first, int second, int third) -> int "
            "{ return first - second / third } "
            "fn main() -> none {}"
        )

        function = program.functions[0]
        self.assertEqual(
            function.parameters,
            [Variable("first_0"), Variable("second_1"), Variable("third_2")],
        )
        self.assertEqual(
            function.instructions,
            [
                Instruction(
                    Opcode.DIV,
                    Temporary(0),
                    [Variable("second_1"), Variable("third_2")],
                ),
                Instruction(
                    Opcode.SUB,
                    Temporary(1),
                    [Variable("first_0"), Temporary(0)],
                ),
                Instruction(Opcode.RETURN, None, [Temporary(1)]),
            ],
        )

    def test_multiple_functions_keep_names_types_and_instructions_isolated(self):
        program = compile_source(
            "fn number() -> int { return 1 } "
            "fn nothing() -> none { int local = 2 } "
            "fn main() -> int { return 3 }"
        )

        self.assertEqual(
            [(fn.name, fn.return_type) for fn in program.functions],
            [("number", INT), ("nothing", NONE), ("main", INT)],
        )
        self.assertEqual(
            [fn.instructions for fn in program.functions],
            [
                [Instruction(Opcode.RETURN, None, [Constant(1)])],
                [
                    Instruction(Opcode.COPY, Variable("local_0"), [Constant(2)]),
                    Instruction(Opcode.RETURN, None, []),
                ],
                [Instruction(Opcode.RETURN, None, [Constant(3)])],
            ],
        )

    def test_main_entry_point_is_lowered_as_a_regular_named_function(self):
        program = compile_source("fn main() -> int { return 0 }")

        self.assertEqual(
            program.functions,
            [
                IRFunction(
                    "main",
                    [],
                    INT,
                    [Instruction(Opcode.RETURN, None, [Constant(0)])],
                )
            ],
        )


class TestLocalDeclarationLowering(unittest.TestCase):
    def test_literal_initializer_copies_to_a_distinct_declaration_variable(self):
        program = compile_source(
            integer_function("int local = 9 return local")
        )

        copy, ret = program.functions[0].instructions
        self.assertEqual(copy.opcode, Opcode.COPY)
        self.assertEqual(copy.destination, Variable("local_0"))
        self.assertEqual(copy.operands, [Constant(9)])
        self.assertNotEqual(copy.destination, copy.operands[0])
        self.assertEqual(ret.operands, [copy.destination])

    def test_local_initializer_can_copy_another_variable(self):
        program = compile_source(
            integer_function("int first = 9 int second = first return second")
        )

        first_copy, second_copy, ret = program.functions[0].instructions
        self.assertEqual(first_copy, Instruction(
            Opcode.COPY, Variable("first_0"), [Constant(9)]
        ))
        self.assertEqual(second_copy, Instruction(
            Opcode.COPY, Variable("second_1"), [Variable("first_0")]
        ))
        self.assertEqual(ret.operands, [Variable("second_1")])

    def test_local_initializer_can_reference_a_parameter(self):
        program = compile_source(
            "fn worker(int parameter) -> int { "
            "int local = parameter return local } "
            "fn main() -> none {}"
        )

        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(
                    Opcode.COPY,
                    Variable("local_1"),
                    [Variable("parameter_0")],
                ),
                Instruction(Opcode.RETURN, None, [Variable("local_1")]),
            ],
        )

    def test_local_initializer_can_reference_a_global_variable(self):
        program = compile_source(
            "int global = 6 "
            "fn main() -> int { int local = global return local }"
        )

        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(
                    Opcode.COPY, Variable("local_1"), [Variable("global_0")]
                ),
                Instruction(Opcode.RETURN, None, [Variable("local_1")]),
            ],
        )

    def test_binary_local_initializer_evaluates_expression_before_copy(self):
        program = compile_source(
            integer_function("int result = 2 + 3 * 4 return result")
        )

        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(
                    Opcode.MUL,
                    Temporary(0),
                    [Constant(3), Constant(4)],
                ),
                Instruction(
                    Opcode.ADD,
                    Temporary(1),
                    [Constant(2), Temporary(0)],
                ),
                Instruction(Opcode.COPY, Variable("result_0"), [Temporary(1)]),
                Instruction(Opcode.RETURN, None, [Variable("result_0")]),
            ],
        )

    def test_dependent_local_declarations_use_each_own_destination(self):
        program = compile_source(
            integer_function(
                "int first = 2 int second = first + 3 "
                "int third = second * first return third"
            )
        )
        instructions = program.functions[0].instructions

        self.assertEqual(
            [instruction.opcode for instruction in instructions],
            [Opcode.COPY, Opcode.ADD, Opcode.COPY, Opcode.MUL, Opcode.COPY, Opcode.RETURN],
        )
        self.assertEqual(
            [instructions[index].destination for index in (0, 2, 4)],
            [Variable("first_0"), Variable("second_1"), Variable("third_2")],
        )
        self.assertEqual(instructions[1].operands, [Variable("first_0"), Constant(3)])
        self.assertEqual(instructions[3].operands, [Variable("second_1"), Variable("first_0")])
        self.assertEqual(instructions[-1].operands, [Variable("third_2")])


class TestExpressionLowering(unittest.TestCase):
    def test_integer_literal_and_identifier_returns_are_operands_not_instructions(self):
        literal_program = compile_source(integer_function("return 42"))
        variable_program = compile_source(
            integer_function("int value = 42 return value")
        )

        self.assertEqual(
            literal_program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Constant(42)])],
        )
        self.assertEqual(
            variable_program.functions[0].instructions[-1],
            Instruction(Opcode.RETURN, None, [Variable("value_0")]),
        )

    def test_each_binary_operator_lowers_to_its_matching_opcode_and_operand_order(self):
        cases = (
            ("9 + 4", Opcode.ADD, Constant(9), Constant(4)),
            ("9 - 4", Opcode.SUB, Constant(9), Constant(4)),
            ("9 * 4", Opcode.MUL, Constant(9), Constant(4)),
            ("9 / 4", Opcode.DIV, Constant(9), Constant(4)),
        )

        for expression, opcode, left, right in cases:
            with self.subTest(expression=expression):
                program = compile_source(integer_function(f"return {expression}"))
                self.assertEqual(
                    program.functions[0].instructions,
                    [
                        Instruction(opcode, Temporary(0), [left, right]),
                        Instruction(Opcode.RETURN, None, [Temporary(0)]),
                    ],
                )

    def test_nested_expression_emits_postorder_temporaries(self):
        program = compile_source(integer_function("return (2 + 3) * (8 - 4)"))

        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(Opcode.ADD, Temporary(0), [Constant(2), Constant(3)]),
                Instruction(Opcode.SUB, Temporary(1), [Constant(8), Constant(4)]),
                Instruction(Opcode.MUL, Temporary(2), [Temporary(0), Temporary(1)]),
                Instruction(Opcode.RETURN, None, [Temporary(2)]),
            ],
        )

    def test_parentheses_override_precedence(self):
        program = compile_source(integer_function("return (2 + 3) * 4"))

        self.assertEqual(
            [instruction.opcode for instruction in program.functions[0].instructions],
            [Opcode.ADD, Opcode.MUL, Opcode.RETURN],
        )
        self.assertEqual(
            program.functions[0].instructions[1].operands,
            [Temporary(0), Constant(4)],
        )

    def test_operators_respect_precedence_in_runtime_expression(self):
        program = compile_source(integer_function("return 2 + 3 * 4 - 20 / 5"))

        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(Opcode.MUL, Temporary(0), [Constant(3), Constant(4)]),
                Instruction(Opcode.ADD, Temporary(1), [Constant(2), Temporary(0)]),
                Instruction(Opcode.DIV, Temporary(2), [Constant(20), Constant(5)]),
                Instruction(Opcode.SUB, Temporary(3), [Temporary(1), Temporary(2)]),
                Instruction(Opcode.RETURN, None, [Temporary(3)]),
            ],
        )

    def test_subtraction_and_division_are_left_associative(self):
        program = compile_source(integer_function("return 20 - 5 - 3 + 48 / 4 / 2"))

        self.assertEqual(
            [item.opcode for item in program.functions[0].instructions],
            [Opcode.SUB, Opcode.SUB, Opcode.DIV, Opcode.DIV, Opcode.ADD, Opcode.RETURN],
        )
        self.assertEqual(
            program.functions[0].instructions[1].operands,
            [Temporary(0), Constant(3)],
        )
        self.assertEqual(
            program.functions[0].instructions[3].operands,
            [Temporary(2), Constant(2)],
        )

    def test_noncommutative_operations_keep_left_and_right_operands_in_order(self):
        program = compile_source(integer_function("return 17 - 5 / 2"))
        instructions = program.functions[0].instructions

        self.assertEqual(instructions[0].operands, [Constant(5), Constant(2)])
        self.assertEqual(instructions[1].operands, [Constant(17), Temporary(0)])

    def test_runtime_arithmetic_is_not_evaluated_as_a_constant(self):
        program = compile_source(
            "int global = 4 "
            "fn main() -> int { return global * 3 + 2 }"
        )

        self.assertEqual(program.globals[0].initializer, Constant(4))
        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(Opcode.MUL, Temporary(0), [Variable("global_0"), Constant(3)]),
                Instruction(Opcode.ADD, Temporary(1), [Temporary(0), Constant(2)]),
                Instruction(Opcode.RETURN, None, [Temporary(1)]),
            ],
        )


class TestFunctionCallLowering(unittest.TestCase):
    def test_zero_one_and_multiple_argument_calls_lower_with_ordered_operands(self):
        program = compile_source(
            "fn zero() -> int { return 0 } "
            "fn unary(int value) -> int { return value } "
            "fn combine(int first, int second, int third) -> int { return first } "
            "fn main() -> int { "
            "return zero() + unary(41) + combine(17, 3, 29) "
            "}"
        )

        calls = [
            instruction
            for instruction in program.functions[-1].instructions
            if instruction.opcode == Opcode.CALL
        ]
        self.assertEqual(
            calls,
            [
                Instruction(Opcode.CALL, Temporary(0), [], callee="zero"),
                Instruction(
                    Opcode.CALL,
                    Temporary(1),
                    [Constant(41)],
                    callee="unary",
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(3),
                    [Constant(17), Constant(3), Constant(29)],
                    callee="combine",
                ),
            ],
        )
        self.assertTrue(all(isinstance(call.destination, Temporary) for call in calls))
        self.assertEqual(
            [type(operand) for call in calls for operand in call.operands],
            [Constant, Constant, Constant, Constant],
        )

    def test_calls_lower_global_local_and_parameter_symbols_without_registering_functions(self):
        source = (
            "int global = 13 "
            "fn consume(int first, int second, int third) -> int { return first } "
            "fn apply(int parameter) -> int { "
            "int local = 47 "
            "return consume(global, local, parameter) "
            "} "
            "fn main() -> int { return apply(global) }"
        )
        ast = Analyzer(Parser(Lexer(source).tokenize()).parse()).analyze()
        lower = Lower(ast)
        program = lower.lower()

        apply_instructions = next(
            fn.instructions for fn in program.functions if fn.name == "apply"
        )
        apply_call = apply_instructions[1]
        self.assertEqual(
            apply_call,
            Instruction(
                Opcode.CALL,
                Temporary(0),
                [
                    Variable("global_0"),
                    Variable("local_5"),
                    Variable("parameter_4"),
                ],
                callee="consume",
            ),
        )
        main_call = program.functions[-1].instructions[0]
        self.assertEqual(
            main_call,
            Instruction(
                Opcode.CALL,
                Temporary(1),
                [Variable("global_0")],
                callee="apply",
            ),
        )

        function_symbols = [
            node.resolved_symbol
            for node in ast.children
            if node.type == "function"
        ]
        for symbol in function_symbols:
            self.assertNotIn(symbol, lower.symbol_map)

    def test_call_destinations_flow_into_local_copy_and_return(self):
        program = compile_source(
            "fn fetch() -> int { return 23 } "
            "fn main() -> int { int result = fetch() return fetch() }"
        )

        self.assertEqual(
            program.functions[-1].instructions,
            [
                Instruction(Opcode.CALL, Temporary(0), [], callee="fetch"),
                Instruction(
                    Opcode.COPY,
                    Variable("result_0"),
                    [Temporary(0)],
                ),
                Instruction(Opcode.CALL, Temporary(1), [], callee="fetch"),
                Instruction(Opcode.RETURN, None, [Temporary(1)]),
            ],
        )

    def test_arithmetic_arguments_are_lowered_before_the_call(self):
        program = compile_source(
            "fn combine(int first, int second) -> int { return first } "
            "fn main() -> int { return combine(8 + 3 * 2, 19 - 4) }"
        )

        self.assertEqual(
            program.functions[-1].instructions,
            [
                Instruction(
                    Opcode.MUL,
                    Temporary(0),
                    [Constant(3), Constant(2)],
                ),
                Instruction(
                    Opcode.ADD,
                    Temporary(1),
                    [Constant(8), Temporary(0)],
                ),
                Instruction(
                    Opcode.SUB,
                    Temporary(2),
                    [Constant(19), Constant(4)],
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(3),
                    [Temporary(1), Temporary(2)],
                    callee="combine",
                ),
                Instruction(Opcode.RETURN, None, [Temporary(3)]),
            ],
        )

    def test_calls_on_both_sides_of_binary_expression_lower_in_order(self):
        program = compile_source(
            "fn left_value() -> int { return 37 } "
            "fn right_value() -> int { return 12 } "
            "fn main() -> int { return left_value() - right_value() }"
        )

        self.assertEqual(
            program.functions[-1].instructions,
            [
                Instruction(
                    Opcode.CALL, Temporary(0), [], callee="left_value"
                ),
                Instruction(
                    Opcode.CALL, Temporary(1), [], callee="right_value"
                ),
                Instruction(
                    Opcode.SUB,
                    Temporary(2),
                    [Temporary(0), Temporary(1)],
                ),
                Instruction(Opcode.RETURN, None, [Temporary(2)]),
            ],
        )

    def test_nested_calls_emit_inner_first_left_to_right_with_unique_temporaries(self):
        program = compile_source(
            "fn leaf(int value) -> int { return value } "
            "fn wrap(int value) -> int { return value } "
            "fn combine(int first, int second) -> int { return first } "
            "fn main() -> int { "
            "return combine(leaf(17), wrap(wrap(leaf(5)))) "
            "}"
        )

        instructions = program.functions[-1].instructions
        calls = [instruction for instruction in instructions
                 if instruction.opcode == Opcode.CALL]
        self.assertEqual(
            calls,
            [
                Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    [Constant(17)],
                    callee="leaf",
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(1),
                    [Constant(5)],
                    callee="leaf",
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(2),
                    [Temporary(1)],
                    callee="wrap",
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(3),
                    [Temporary(2)],
                    callee="wrap",
                ),
                Instruction(
                    Opcode.CALL,
                    Temporary(4),
                    [Temporary(0), Temporary(3)],
                    callee="combine",
                ),
            ],
        )
        self.assertEqual(
            [call.destination.id for call in calls],
            list(range(len(calls))),
        )
        self.assertEqual(
            instructions[-1],
            Instruction(Opcode.RETURN, None, [Temporary(4)]),
        )

    def test_recursive_call_is_emitted_in_its_own_function(self):
        program = compile_source(
            "fn recurse(int value) -> int { return recurse(value) } "
            "fn main() -> int { return recurse(31) }"
        )

        recurse, main = program.functions
        self.assertEqual(
            recurse.instructions,
            [
                Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    [Variable("value_0")],
                    callee="recurse",
                ),
                Instruction(Opcode.RETURN, None, [Temporary(0)]),
            ],
        )
        self.assertEqual(
            main.instructions,
            [
                Instruction(
                    Opcode.CALL,
                    Temporary(1),
                    [Constant(31)],
                    callee="recurse",
                ),
                Instruction(Opcode.RETURN, None, [Temporary(1)]),
            ],
        )

    def test_unresolved_and_non_function_call_symbols_raise_compiler_error(self):
        lower = Lower(ASTNode("root"))
        with self.assertRaisesRegex(CompilerError, "Unresolved function call"):
            lower.lower_expression(function_call("missing"))

        non_function_call = function_call("not_callable")
        non_function_call.resolved_symbol = Symbol(
            "variable", "not_callable", INT
        )
        with self.assertRaisesRegex(CompilerError, "Expected function symbol"):
            lower.lower_expression(non_function_call)

    def test_function_call_is_not_a_compile_time_constant_expression(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Invalid constant expression"):
            lower.evaluate_constant_expression(function_call("constant"))

    def test_non_call_instructions_default_to_no_callee(self):
        instructions = (
            Instruction(Opcode.COPY, Variable("value"), [Constant(3)]),
            Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)]),
            Instruction(Opcode.RETURN, None, []),
        )
        self.assertTrue(all(instruction.callee is None for instruction in instructions))


class TestReturnLowering(unittest.TestCase):
    def test_returning_integer_literal(self):
        program = compile_source(integer_function("return 5"))
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Constant(5)])],
        )

    def test_returning_local_variable(self):
        program = compile_source(integer_function("int local = 5 return local"))
        self.assertEqual(
            program.functions[0].instructions[-1],
            Instruction(Opcode.RETURN, None, [Variable("local_0")]),
        )

    def test_returning_parameter(self):
        program = compile_source(
            "fn worker(int parameter) -> int { return parameter } "
            "fn main() -> none {}"
        )
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("parameter_0")])],
        )

    def test_returning_global_variable(self):
        program = compile_source(
            "int global = 12 fn main() -> int { return global }"
        )
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("global_0")])],
        )

    def test_returning_binary_expression_emits_operations_then_return(self):
        program = compile_source(integer_function("return 4 * 3 + 1"))

        self.assertEqual(
            [item.opcode for item in program.functions[0].instructions],
            [Opcode.MUL, Opcode.ADD, Opcode.RETURN],
        )
        self.assertIsNone(program.functions[0].instructions[-1].destination)
        self.assertEqual(
            program.functions[0].instructions[-1].operands, [Temporary(1)]
        )

    def test_explicit_void_return_has_no_destination_or_operands(self):
        program = compile_source("fn main() -> none { return }")

        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [])],
        )

    def test_empty_none_function_gets_one_implicit_return(self):
        program = compile_source("fn main() -> none {}")

        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [])],
        )

    def test_implicit_return_follows_local_declarations(self):
        program = compile_source(
            "fn main() -> none { int first = 1 int second = first + 2 }"
        )

        self.assertEqual(
            [item.opcode for item in program.functions[0].instructions],
            [Opcode.COPY, Opcode.ADD, Opcode.COPY, Opcode.RETURN],
        )
        self.assertEqual(
            program.functions[0].instructions[-1],
            Instruction(Opcode.RETURN, None, []),
        )

    def test_explicit_return_does_not_get_a_duplicate_implicit_return(self):
        program = compile_source("fn main() -> none { return }")
        returns = [
            item for item in program.functions[0].instructions
            if item.opcode == Opcode.RETURN
        ]

        self.assertEqual(len(returns), 1)

    def test_unreachable_statements_after_return_emit_no_instructions(self):
        program = compile_source(
            "fn main() -> none { return int unreachable = 2 + 3 }"
        )

        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [])],
        )


class TestSymbolIdentityAndScope(unittest.TestCase):
    def test_same_local_name_in_different_functions_gets_distinct_ir_variables(self):
        program = compile_source(
            "fn first() -> int { int value = 1 return value } "
            "fn main() -> int { int value = 2 return value }"
        )

        first_destination = program.functions[0].instructions[0].destination
        main_destination = program.functions[1].instructions[0].destination
        self.assertNotEqual(first_destination, main_destination)
        self.assertEqual(first_destination, Variable("value_0"))
        self.assertEqual(main_destination, Variable("value_1"))
        self.assertEqual(program.functions[0].instructions[-1].operands, [first_destination])
        self.assertEqual(program.functions[1].instructions[-1].operands, [main_destination])

    def test_same_parameter_name_in_different_functions_gets_distinct_ir_variables(self):
        program = compile_source(
            "fn first(int value) -> int { return value } "
            "fn second(int value) -> int { return value } "
            "fn main() -> none {}"
        )

        first_parameter = program.functions[0].parameters[0]
        second_parameter = program.functions[1].parameters[0]
        self.assertNotEqual(first_parameter, second_parameter)
        self.assertEqual(first_parameter, Variable("value_0"))
        self.assertEqual(second_parameter, Variable("value_1"))
        self.assertEqual(program.functions[0].instructions[0].operands, [first_parameter])
        self.assertEqual(program.functions[1].instructions[0].operands, [second_parameter])

    def test_local_variable_shadows_global_and_reference_uses_local_symbol(self):
        program = compile_source(
            "int value = 1 "
            "fn main() -> int { int value = 2 return value }"
        )

        self.assertEqual(program.globals[0].variable, Variable("value_0"))
        self.assertEqual(
            program.functions[0].instructions,
            [
                Instruction(Opcode.COPY, Variable("value_1"), [Constant(2)]),
                Instruction(Opcode.RETURN, None, [Variable("value_1")]),
            ],
        )

    def test_parameter_shadows_global_variable(self):
        program = compile_source(
            "int item = 11 "
            "fn worker(int item) -> int { return item } "
            "fn main() -> none {}"
        )

        self.assertEqual(program.globals[0].variable, Variable("item_0"))
        self.assertEqual(
            program.functions[0].parameters, [Variable("item_1")]
        )
        self.assertEqual(
            program.functions[0].instructions,
            [Instruction(Opcode.RETURN, None, [Variable("item_1")])],
        )

    def test_global_references_remain_stable_across_functions(self):
        program = compile_source(
            "int shared = 8 "
            "fn first() -> int { return shared } "
            "fn main() -> int { return shared }"
        )

        for function in program.functions:
            with self.subTest(function=function.name):
                self.assertEqual(
                    function.instructions,
                    [Instruction(Opcode.RETURN, None, [Variable("shared_0")])],
                )

    def test_temporaries_do_not_collide_with_declared_variable_names(self):
        program = compile_source(
            integer_function("int t0 = 1 return t0 + 2")
        )

        temporary = program.functions[0].instructions[1].destination
        declared = program.functions[0].instructions[0].destination
        self.assertEqual(temporary, Temporary(0))
        self.assertEqual(declared, Variable("t0_0"))
        self.assertNotEqual(temporary, declared)
        self.assertIsInstance(temporary, Temporary)
        self.assertIsInstance(declared, Variable)
        self.assertEqual(
            program.functions[0].instructions[1].operands,
            [declared, Constant(2)],
        )

    def test_independent_lowering_instances_do_not_share_state(self):
        source = "int global = 1 fn main() -> int { return global + 2 }"
        first_lower = Lower(Analyzer(Parser(Lexer(source).tokenize()).parse()).analyze())
        second_lower = Lower(Analyzer(Parser(Lexer(source).tokenize()).parse()).analyze())

        first = first_lower.lower()
        second = second_lower.lower()

        self.assertEqual(first, second)
        self.assertIsNot(first.globals, second.globals)
        self.assertIsNot(first.functions, second.functions)
        self.assertIsNot(first_lower.symbol_map, second_lower.symbol_map)
        self.assertIsNot(first_lower.global_values, second_lower.global_values)
        self.assertEqual(first.functions[0].instructions[0].destination, Temporary(0))
        self.assertEqual(second.functions[0].instructions[0].destination, Temporary(0))


class TestCompileTimeIntegerArithmetic(unittest.TestCase):
    def test_constant_division_truncates_toward_zero(self):
        cases = (
            ("7 / 3", 2),
            ("(0 - 7) / 3", -2),
            ("7 / (0 - 3)", -2),
            ("(0 - 7) / (0 - 3)", 2),
            ("0 / 3", 0),
        )

        for expression, expected in cases:
            with self.subTest(expression=expression):
                program = compile_source(
                    f"int result = {expression} " + integer_function("return result")
                )
                self.assertEqual(program.globals[0].initializer, Constant(expected))

    def test_constant_division_preserves_arbitrary_precision(self):
        dividend = 10**100 + 17
        divisor = 3
        program = compile_source(
            f"int result = {dividend} / {divisor} "
            + integer_function("return result")
        )

        self.assertEqual(
            program.globals[0].initializer,
            Constant(dividend // divisor),
        )

    def test_constant_division_by_zero_is_rejected(self):
        with self.assertRaisesRegex(SemanticError, "Division by zero"):
            compile_source("int result = 0 / 0 " + integer_function("return 0"))


class TestLoweringInternalErrors(unittest.TestCase):
    def test_unresolved_declaration_symbol_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unresolved declaration"):
            lower.lower_declaration(declaration_node("value", literal("1")))

    def test_unresolved_function_symbol_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Function Symbol"):
            lower.lower_function(ASTNode("function"))

    def test_function_with_non_function_symbol_type_raises_compiler_error(self):
        fn = function_node("work")
        fn.resolved_symbol = Symbol("function", "work", INT)
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Expected function type"):
            lower.lower_function(fn)

    def test_unresolved_parameter_symbol_raises_compiler_error(self):
        fn = function_node(
            "work",
            parameters=[ASTNode("parameter")],
            statements=[],
        )
        fn.resolved_symbol = Symbol(
            "function", "work", FunctionType((INT,), INT)
        )
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unresolved parameter"):
            lower.lower_function(fn)

    def test_unresolved_identifier_symbol_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unresolved symbol"):
            lower.lower_expression(identifier("missing"))

    def test_resolved_but_unmapped_identifier_raises_compiler_error(self):
        expression = identifier("mapped_later")
        expression.resolved_symbol = Symbol("variable", "mapped_later", INT)
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unmapped Symbol"):
            lower.lower_expression(expression)

    def test_identifier_without_compile_time_global_value_raises_compiler_error(self):
        expression = identifier("not_constant")
        expression.resolved_symbol = Symbol("variable", "not_constant", INT)
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unmapped Symbol"):
            lower.evaluate_constant_expression(expression)

    def test_unresolved_constant_identifier_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unresolved symbol"):
            lower.evaluate_constant_expression(identifier("missing"))

    def test_block_node_is_accepted_by_node_dispatch(self):
        lower = Lower(ASTNode("root"))

        lower.lower_node(ASTNode("block"))

        self.assertEqual(lower.program, IRProgram())

    def test_unsupported_ast_node_raises_exception(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(Exception, "Unknow AST Node"):
            lower.lower_node(ASTNode("unsupported"))

    def test_unsupported_expression_node_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Unexpected Expression Type"):
            lower.lower_expression(ASTNode("unsupported_expression"))

    def test_unsupported_operator_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Opcode"):
            lower.lower_operator(operator(TokenKind.EQUAL, "="))

    def test_emitting_instruction_without_active_function_raises(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(Exception, "No active function"):
            lower.emit(Instruction(Opcode.RETURN, None, []))

    def test_invalid_constant_expression_raises_compiler_error(self):
        lower = Lower(ASTNode("root"))

        with self.assertRaisesRegex(CompilerError, "Invalid constant expression"):
            lower.evaluate_constant_expression(ASTNode("unsupported_constant"))

    def test_unimplemented_compile_time_opcode_raises_compiler_error(self):
        expression = ASTNode(
            "binary_expression",
            children=[literal("1"), operator(TokenKind.PLUS, "+"), literal("2")],
        )
        lower = Lower(ASTNode("root"))

        with patch.object(lower, "lower_operator", return_value=Opcode.COPY):
            with self.assertRaisesRegex(
                CompilerError, "Unimplemented Compiletime Opcode"
            ):
                lower.evaluate_constant_expression(expression)


if __name__ == "__main__":
    unittest.main()