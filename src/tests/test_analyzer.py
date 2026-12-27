import unittest
from unittest import TestCase

from lexer.lexer import Lexer
from lexer.tokens import Token, TokenKind
from parser.ast import ASTNode
from parser.parser import Parser
from semantics.analyzer import Analyzer, CompilerError, SemanticError
from semantics.scope import Symbol
from semantics.types import INT, NONE, FunctionType, PrimitiveType


class TestAnalyzer(TestCase):
    def parse(self, source: str) -> ASTNode:
        tokens = Lexer(source).tokenize()
        return Parser(tokens).parse()

    def analyze(self, source: str) -> tuple[ASTNode, Analyzer]:
        ast = self.parse(source)
        analyzer = Analyzer(ast)
        analyzed = analyzer.analyze()
        self.assertIs(analyzed, ast)
        return ast, analyzer

    def assert_semantic_error(
        self, source: str, message: str | None = None
    ) -> Analyzer:
        ast = self.parse(source)
        analyzer = Analyzer(ast)
        with self.assertRaises(SemanticError) as raised:
            analyzer.analyze()
        if message is not None:
            self.assertIn(message, str(raised.exception))
        return analyzer

    def assert_compiler_error(
        self, node: ASTNode, message: str | None = None
    ) -> Analyzer:
        analyzer = Analyzer(node)
        with self.assertRaises(CompilerError) as raised:
            analyzer.visit(node)
        if message is not None:
            self.assertIn(message, str(raised.exception))
        return analyzer

    def nodes(self, ast: ASTNode, node_type: str) -> list[ASTNode]:
        found = []
        if ast.type == node_type:
            found.append(ast)
        for child in ast.children:
            found.extend(self.nodes(child, node_type))
        return found

    def function(self, ast: ASTNode, name: str) -> ASTNode:
        for node in self.nodes(ast, "function"):
            if node.children[0].value.value == name:
                return node
        raise AssertionError(f"Function '{name}' not found")

    def declaration(self, ast: ASTNode, name: str) -> ASTNode:
        for node in self.nodes(ast, "declaration"):
            if node.children[1].value.value == name:
                return node
        raise AssertionError(f"Declaration '{name}' not found")

    @staticmethod
    def valid_main(body: str = "") -> str:
        return f"fn main() -> none {{{body}}}"


class TestVariableDeclarationsAndExpressions(TestAnalyzer):
    def test_integer_literal_initialization(self):
        ast, _ = self.analyze("int x = 42 " + self.valid_main())
        declaration = self.declaration(ast, "x")
        literal = declaration.children[2]
        self.assertEqual(declaration.resolved_type, INT)
        self.assertEqual(literal.resolved_type, INT)

    def test_supported_arithmetic_operators_are_individually_valid(self):
        expressions = ("1 + 2", "1 - 2", "1 * 2", "8 / 2")
        for expression in expressions:
            with self.subTest(expression=expression):
                self.analyze(
                    f"fn main() -> none {{ int result = {expression} }}"
                )

    def test_nested_arithmetic_expression_is_valid(self):
        ast, _ = self.analyze(
            "fn main() -> none { int result = 1 + 2 * 3 - 8 / 2 }"
        )
        declaration = self.declaration(ast, "result")
        expression = declaration.children[2]
        self.assertEqual(expression.resolved_type, INT)

    def test_parenthesized_expression_is_valid(self):
        ast, _ = self.analyze(
            "fn main() -> none { int result = (1 + 2) * 3 }"
        )
        expression = self.declaration(ast, "result").children[2]
        self.assertEqual(expression.resolved_type, INT)

    def test_reference_to_previous_global_variable_is_valid(self):
        self.analyze("int x = 1 int y = x " + self.valid_main())

    def test_reference_to_previous_local_variable_is_valid(self):
        self.analyze(
            "fn main() -> none { int x = 1 int y = x }"
        )

    def test_reference_to_undefined_variable_raises_semantic_error(self):
        self.assert_semantic_error(
            "fn main() -> none { int x = missing }",
            "Undefined Identifier",
        )

    def test_forward_reference_to_undeclared_global_variable_raises(self):
        self.assert_semantic_error(
            "int x = y int y = 1 " + self.valid_main(),
            "Undefined Identifier 'y'",
        )

    def test_forward_reference_to_undeclared_local_variable_raises(self):
        self.assert_semantic_error(
            "fn main() -> none { int x = y int y = 1 }",
            "Undefined Identifier 'y'",
        )

    def test_self_referencing_global_initializer_resolves_as_undefined(self):
        self.assert_semantic_error(
            "int x = x " + self.valid_main(),
            "Undefined Identifier 'x'",
        )

    def test_self_referencing_local_initializer_resolves_as_undefined(self):
        self.assert_semantic_error(
            "fn main() -> none { int x = x }",
            "Undefined Identifier 'x'",
        )

    def test_duplicate_global_variable_declaration_raises(self):
        self.assert_semantic_error(
            "int x = 1 int x = 2 " + self.valid_main(),
            "Symbol already exists",
        )

    def test_duplicate_local_variable_declaration_raises(self):
        self.assert_semantic_error(
            "fn main() -> none { int x = 1 int x = 2 }",
            "Symbol already exists",
        )

    def test_function_identifier_cannot_be_used_as_value(self):
        self.assert_semantic_error(
            "fn helper() -> none {} "
            "fn main() -> none { int x = helper }",
            "Cannot initialize",
        )

    def test_function_identifier_in_binary_expression_is_type_mismatch(self):
        self.assert_semantic_error(
            "fn helper() -> none {} "
            "fn main() -> none { int x = helper + 1 }",
            "Type mismatch in expression",
        )

    def test_undefined_identifier_deeply_nested_in_expression_raises(self):
        self.assert_semantic_error(
            "fn main() -> none { int x = (1 + (missing * 3)) }",
            "Undefined Identifier 'missing'",
        )


class TestScopeAndSymbolResolution(TestAnalyzer):
    def test_local_variable_references_global_variable(self):
        ast, _ = self.analyze(
            "int global_value = 7 "
            "fn main() -> none { int local = global_value }"
        )
        identifier = self.nodes(
            self.declaration(ast, "local"), "identifier"
        )
        global_decl = self.declaration(ast, "global_value")
        self.assertIs(
            identifier[-1].resolved_symbol,
            global_decl.resolved_symbol,
        )

    def test_local_variable_references_parameter(self):
        ast, _ = self.analyze(
            "fn f(int p) -> none { int local = p } "
            "fn main() -> none {}"
        )
        local_decl = self.declaration(ast, "local")
        parameter = self.function(ast, "f").children[1].children[0]
        reference = local_decl.children[2]
        self.assertIs(reference.resolved_symbol, parameter.resolved_symbol)

    def test_local_variable_references_previously_declared_local(self):
        ast, _ = self.analyze(
            "fn main() -> none { int first = 1 int second = first }"
        )
        first = self.declaration(ast, "first")
        second = self.declaration(ast, "second")
        self.assertIs(second.children[2].resolved_symbol, first.resolved_symbol)

    def test_local_variable_shadows_global_variable(self):
        ast, _ = self.analyze(
            "int x = 1 fn main() -> none { int x = 2 int y = x }"
        )
        global_decl = ast.children[0]
        main = self.function(ast, "main")
        block = main.children[3]
        local_decl = block.children[0]
        subsequent_decl = block.children[1]
        subsequent_reference = subsequent_decl.children[2]
        self.assertIsNot(local_decl.resolved_symbol, global_decl.resolved_symbol)
        self.assertIs(subsequent_reference.resolved_symbol,
                      local_decl.resolved_symbol)
        self.assertIsNot(subsequent_reference.resolved_symbol,
                         global_decl.resolved_symbol)

    def test_parameter_shadows_global_variable(self):
        ast, _ = self.analyze(
            "int x = 1 fn f(int x) -> none { int y = x } "
            "fn main() -> none {}"
        )
        global_decl = ast.children[0]
        function = self.function(ast, "f")
        parameter = function.children[1].children[0]
        reference = function.children[3].children[0].children[2]
        self.assertIsNot(parameter.resolved_symbol, global_decl.resolved_symbol)
        self.assertIs(reference.resolved_symbol, parameter.resolved_symbol)
        self.assertIsNot(reference.resolved_symbol, global_decl.resolved_symbol)

    def test_local_declaration_conflicting_with_parameter_name_raises(self):
        self.assert_semantic_error(
            "fn f(int x) -> none { int x = 1 } "
            "fn main() -> none {}",
            "Symbol already exists",
        )

    def test_identically_named_locals_in_separate_functions_have_distinct_symbols(self):
        ast, _ = self.analyze(
            "fn first() -> none { int value = 1 } "
            "fn second() -> none { int value = 2 } "
            "fn main() -> none {}"
        )
        declarations = self.nodes(ast, "declaration")
        self.assertIsNot(declarations[0].resolved_symbol,
                         declarations[1].resolved_symbol)

    def test_another_functions_local_is_inaccessible(self):
        self.assert_semantic_error(
            "fn first() -> none { int secret = 1 } "
            "fn main() -> none { int x = secret }",
            "Undefined Identifier 'secret'",
        )

    def test_another_functions_parameter_is_inaccessible(self):
        self.assert_semantic_error(
            "fn first(int secret) -> none {} "
            "fn main() -> none { int x = secret }",
            "Undefined Identifier 'secret'",
        )

    def test_shadowing_initializer_resolves_enclosing_symbol_before_declaration(self):
        ast, _ = self.analyze(
            "int x = 1 fn main() -> none { int x = x + 1 int y = x }"
        )
        global_decl = ast.children[0]
        block = self.function(ast, "main").children[3]
        local_decl = block.children[0]
        initializer = local_decl.children[2]
        left_identifier = initializer.children[0]
        subsequent_decl = block.children[1]
        subsequent_reference = subsequent_decl.children[2]
        self.assertIs(left_identifier.resolved_symbol, global_decl.resolved_symbol)
        self.assertIsNot(left_identifier.resolved_symbol,
                         local_decl.resolved_symbol)
        self.assertIs(subsequent_reference.resolved_symbol,
                      local_decl.resolved_symbol)
        self.assertIsNot(subsequent_reference.resolved_symbol,
                         global_decl.resolved_symbol)


class TestFunctionDeclarations(TestAnalyzer):
    def test_function_without_parameters(self):
        ast, _ = self.analyze(
            "fn f() -> none {} " + self.valid_main()
        )
        self.assertIsInstance(
            self.function(ast, "f").resolved_symbol.data_type,
            FunctionType,
        )

    def test_function_with_one_parameter(self):
        ast, _ = self.analyze(
            "fn f(int x) -> none {} " + self.valid_main()
        )
        function_type = self.function(ast, "f").resolved_type
        self.assertEqual(function_type.parameter_types, (INT,))

    def test_function_with_multiple_parameters(self):
        ast, _ = self.analyze(
            "fn f(int x, int y) -> int { return x } "
            "fn main() -> none {}"
        )
        function_type = self.function(ast, "f").resolved_type
        self.assertEqual(function_type.parameter_types, (INT, INT))

    def test_duplicate_parameter_names_raise_semantic_error(self):
        analyzer = self.assert_semantic_error(
            "fn f(int x, int x) -> none {} " + self.valid_main(),
            "Symbol already exists",
        )
        self.assertIs(analyzer.current_scope, analyzer.global_scope)
        self.assertIsNone(analyzer.current_function)

    def test_duplicate_function_names_raise_semantic_error(self):
        self.assert_semantic_error(
            "fn f() -> none {} fn f() -> none {} " + self.valid_main(),
            "Symbol already exists",
        )

    def test_global_variable_and_function_conflict_variable_first(self):
        self.assert_semantic_error(
            "int f = 1 fn f() -> none {} " + self.valid_main(),
            "Symbol already exists",
        )

    def test_global_variable_and_function_conflict_function_first(self):
        self.assert_semantic_error(
            "fn f() -> none {} int f = 1 " + self.valid_main(),
            "Symbol already exists",
        )

    def test_function_signature_contains_parameter_and_return_types(self):
        ast, _ = self.analyze(
            "fn f(int x, int y) -> int { return x + y } "
            "fn main() -> none {}"
        )
        function_type = self.function(ast, "f").resolved_type
        self.assertIsInstance(function_type, FunctionType)
        self.assertEqual(function_type.parameter_types, (INT, INT))
        self.assertEqual(function_type.return_type, INT)

    def test_parameter_declaration_order_names_and_bindings_are_preserved(self):
        ast, _ = self.analyze(
            "fn f(int first, int second) -> none "
            "{ int a = first int b = second } "
            "fn main() -> none {}"
        )
        function = self.function(ast, "f")
        parameters = function.children[1].children
        block = function.children[3]
        first_parameter = parameters[0]
        second_parameter = parameters[1]

        self.assertEqual(first_parameter.children[1].value.value, "first")
        self.assertEqual(second_parameter.children[1].value.value, "second")
        self.assertEqual(first_parameter.resolved_type, INT)
        self.assertEqual(second_parameter.resolved_type, INT)
        self.assertIsNot(first_parameter.resolved_symbol,
                         second_parameter.resolved_symbol)

        first_reference = block.children[0].children[2]
        second_reference = block.children[1].children[2]
        self.assertIs(first_reference.resolved_symbol,
                      first_parameter.resolved_symbol)
        self.assertIs(second_reference.resolved_symbol,
                      second_parameter.resolved_symbol)

    def test_function_return_types_are_resolved(self):
        ast, _ = self.analyze(
            "fn i() -> int { return 1 } "
            "fn n() -> none {} " + self.valid_main()
        )
        self.assertEqual(
            self.function(ast, "i").resolved_type.return_type, INT
        )
        self.assertEqual(
            self.function(ast, "n").resolved_type.return_type, NONE
        )


class TestFunctionCalls(TestAnalyzer):
    def test_previously_declared_functions_accept_zero_one_and_multiple_arguments(self):
        ast, _ = self.analyze(
            "fn zero() -> int { return 0 } "
            "fn one(int value) -> int { return value } "
            "fn many(int first, int second) -> int { return first + second } "
            "fn main() -> int { return zero() + one(1) + many(2, 3) }"
        )

        calls = self.nodes(ast, "function_call")
        self.assertEqual(
            [call.children[0].value.value for call in calls],
            ["zero", "one", "many"],
        )
        self.assertEqual(
            [len(call.children[1].children) for call in calls],
            [0, 1, 2],
        )
        for call in calls:
            with self.subTest(function=call.children[0].value.value):
                self.assertEqual(call.resolved_type, INT)
                self.assertIsInstance(call.resolved_symbol.data_type, FunctionType)
                self.assertTrue(
                    all(
                        argument.resolved_type == INT
                        for argument in call.children[1].children
                    )
                )

    def test_calls_annotate_function_signature_arguments_and_contexts(self):
        ast, _ = self.analyze(
            "int global = 4 "
            "fn combine(int first, int second) -> int { return first + second } "
            "fn apply(int parameter) -> int { "
            "int local = combine(global, parameter + 1) "
            "return combine(local, global) "
            "} "
            "fn main() -> int { return apply(global) }"
        )

        global_declaration = self.declaration(ast, "global")
        combine_declaration = self.function(ast, "combine")
        combine_symbol = combine_declaration.resolved_symbol
        function_type = combine_symbol.data_type
        self.assertIsInstance(function_type, FunctionType)
        self.assertEqual(function_type.parameter_types, (INT, INT))
        self.assertIs(function_type.return_type, INT)
        self.assertEqual(combine_symbol.kind, "function")

        apply_function = self.function(ast, "apply")
        parameter = apply_function.children[1].children[0]
        local_declaration = self.declaration(ast, "local")
        local_call = local_declaration.children[2]
        self.assertIs(local_call.resolved_symbol, combine_symbol)
        self.assertEqual(local_call.resolved_symbol.kind, "function")
        self.assertIs(local_call.resolved_symbol.data_type, function_type)
        self.assertIs(local_call.resolved_type, INT)
        self.assertIsNot(local_call.resolved_type, function_type)

        global_argument, arithmetic_argument = local_call.children[1].children
        self.assertIs(global_argument.resolved_type, INT)
        self.assertIs(global_argument.resolved_symbol, global_declaration.resolved_symbol)
        self.assertIs(arithmetic_argument.resolved_type, INT)
        parameter_reference, literal = arithmetic_argument.children[0::2]
        self.assertIs(parameter_reference.resolved_type, INT)
        self.assertIs(parameter_reference.resolved_symbol, parameter.resolved_symbol)
        self.assertIs(literal.resolved_type, INT)
        self.assertIsNone(literal.resolved_symbol)

        return_call = apply_function.children[3].children[1].children[0]
        local_argument, second_global_argument = return_call.children[1].children
        self.assertIs(return_call.resolved_symbol, combine_symbol)
        self.assertIs(return_call.resolved_type, INT)
        self.assertIs(local_argument.resolved_type, INT)
        self.assertIs(
            local_argument.resolved_symbol, local_declaration.resolved_symbol
        )
        self.assertIs(second_global_argument.resolved_type, INT)
        self.assertIs(
            second_global_argument.resolved_symbol,
            global_declaration.resolved_symbol,
        )

        main_call = self.function(ast, "main").children[3].children[0].children[0]
        self.assertIs(main_call.resolved_type, INT)
        self.assertIs(main_call.children[1].children[0].resolved_symbol,
                      global_declaration.resolved_symbol)

    def test_nested_calls_in_binary_expressions_receive_annotations(self):
        ast, _ = self.analyze(
            "fn leaf(int value) -> int { return value } "
            "fn wrap(int value) -> int { return value } "
            "fn main() -> int { return wrap(leaf(1)) + leaf(wrap(2)) }"
        )

        leaf_symbol = self.function(ast, "leaf").resolved_symbol
        wrap_symbol = self.function(ast, "wrap").resolved_symbol
        main_expression = self.function(ast, "main").children[3].children[0].children[0]
        self.assertEqual(main_expression.type, "binary_expression")
        self.assertIs(main_expression.resolved_type, INT)
        left_call, _, right_call = main_expression.children
        self.assertIs(left_call.resolved_type, INT)
        self.assertIs(left_call.resolved_symbol, wrap_symbol)
        left_nested_call = left_call.children[1].children[0]
        self.assertIs(left_nested_call.resolved_type, INT)
        self.assertIs(left_nested_call.resolved_symbol, leaf_symbol)
        self.assertIs(left_nested_call.children[1].children[0].resolved_type, INT)

        self.assertIs(right_call.resolved_type, INT)
        self.assertIs(right_call.resolved_symbol, leaf_symbol)
        right_nested_call = right_call.children[1].children[0]
        self.assertIs(right_nested_call.resolved_type, INT)
        self.assertIs(right_nested_call.resolved_symbol, wrap_symbol)
        self.assertIs(right_nested_call.children[1].children[0].resolved_type, INT)

    def test_recursive_call_resolves_current_function_symbol(self):
        ast, _ = self.analyze(
            "fn recurse(int value) -> int { return recurse(value) } "
            "fn main() -> int { return recurse(0) }"
        )

        recurse_symbol = self.function(ast, "recurse").resolved_symbol
        recursive_call = self.function(ast, "recurse").children[3].children[0].children[0]
        entry_call = self.function(ast, "main").children[3].children[0].children[0]
        self.assertIs(recursive_call.resolved_symbol, recurse_symbol)
        self.assertIs(entry_call.resolved_symbol, recurse_symbol)
        self.assertIs(recursive_call.resolved_type, INT)

    def test_call_to_undefined_function_raises_semantic_error(self):
        self.assert_semantic_error(
            "fn main() -> int { return missing() }",
            "undefined function",
        )

    def test_variable_cannot_be_called_as_a_function(self):
        self.assert_semantic_error(
            "fn main() -> int { int target = 1 return target() }",
            "non-function",
        )

    def test_parameter_cannot_be_called_as_a_function(self):
        self.assert_semantic_error(
            "fn invoke(int target) -> int { return target() } "
            "fn main() -> int { return invoke(1) }",
            "non-function",
        )

    def test_call_to_function_before_its_declaration_is_rejected(self):
        self.assert_semantic_error(
            "fn main() -> int { return later() } "
            "fn later() -> int { return 1 }",
            "undefined function",
        )

    def test_local_variable_shadows_function_for_call_resolution(self):
        self.assert_semantic_error(
            "fn target() -> int { return 1 } "
            "fn main() -> int { int target = 0 return target() }",
            "non-function",
        )

    def test_wrong_function_argument_counts_raise_semantic_error(self):
        programs = (
            (
                "fn one(int value) -> int { return value } "
                "fn main() -> int { return one() }"
            ),
            (
                "fn one(int value) -> int { return value } "
                "fn main() -> int { return one(1, 2) }"
            ),
            (
                "fn zero() -> int { return 1 } "
                "fn main() -> int { return zero(1) }"
            ),
        )
        for source in programs:
            with self.subTest(source=source):
                self.assert_semantic_error(source, "Mismatch in number of args")

    def test_invalid_identifiers_and_nested_argument_expressions_are_rejected(self):
        programs = (
            (
                "fn value() -> int { return 1 } "
                "fn take(int argument) -> int { return argument } "
                "fn main() -> int { return take(value) }",
                "Type mismatch in function call",
            ),
            (
                "fn take(int argument) -> int { return argument } "
                "fn main() -> int { return take(missing) }",
                "Undefined Identifier 'missing'",
            ),
            (
                "fn take(int argument) -> int { return argument } "
                "fn main() -> int { return take(take(missing)) }",
                "Undefined Identifier 'missing'",
            ),
        )
        for source, message in programs:
            with self.subTest(message=message):
                self.assert_semantic_error(source, message)

    def test_none_returning_calls_are_rejected_where_values_are_required(self):
        programs = (
            (
                "fn nothing() -> none {} "
                "fn main() -> none { int value = nothing() }"
            ),
            (
                "fn nothing() -> none {} "
                "fn main() -> none { int value = nothing() + 1 }"
            ),
            (
                "fn nothing() -> none {} "
                "fn take(int value) -> int { return value } "
                "fn main() -> int { return take(nothing()) }"
            ),
            (
                "fn nothing() -> none {} "
                "fn main() -> none { return nothing() }"
            ),
        )

        for source in programs:
            with self.subTest(source=source):
                self.assert_semantic_error(
                    source, "does not return a value"
                )

    def test_function_calls_are_rejected_in_global_initializers(self):
        programs = (
            (
                "fn value() -> int { return 1 } "
                "int global = value() "
                "fn main() -> int { return 0 }"
            ),
            (
                "fn value() -> int { return 1 } "
                "int global = 1 + value() "
                "fn main() -> int { return 0 }"
            ),
        )
        for source in programs:
            with self.subTest(source=source):
                self.assert_semantic_error(
                    source, "not allowed in global initializers"
                )

    def test_constant_global_initializers_remain_valid(self):
        ast, _ = self.analyze(
            "int first = 2 int second = first + 3 "
            "fn main() -> int { return second }"
        )
        self.assertIs(self.declaration(ast, "first").resolved_type, INT)
        self.assertIs(self.declaration(ast, "second").resolved_type, INT)


class TestReturnStatements(TestAnalyzer):
    def test_integer_function_returns_literal(self):
        self.analyze("fn main() -> int { return 1 }")

    def test_integer_function_returns_variable(self):
        self.analyze(
            "int x = 2 fn main() -> int { return x }"
        )

    def test_integer_function_returns_parameter(self):
        self.analyze(
            "fn value(int x) -> int { return x } "
            "fn main() -> none {}"
        )

    def test_integer_function_returns_arithmetic_expression(self):
        ast, _ = self.analyze(
            "fn main() -> int { return 1 + 2 * 3 }"
        )
        return_node = self.nodes(ast, "return_statement")[0]
        self.assertEqual(return_node.children[0].resolved_type, INT)

    def test_bare_return_statement_in_integer_function_is_invalid(self):
        self.assert_semantic_error(
            "fn main() -> int { return }",
            "Return Type mismatch",
        )

    def test_integer_function_missing_return_statement_is_invalid(self):
        self.assert_semantic_error(
            "fn main() -> int { int x = 10 }",
            "missing a return statement",
        )

    def test_empty_integer_function_is_invalid(self):
        self.assert_semantic_error(
            "fn main() -> int {}",
            "missing a return statement",
        )

    def test_empty_none_function_is_valid(self):
        self.analyze("fn main() -> none {}")

    def test_none_function_with_declarations_has_no_required_return(self):
        self.analyze(
            "fn main() -> none { int x = 1 int y = x }"
        )

    def test_none_function_accepts_bare_return(self):
        ast, _ = self.analyze(
            "fn main() -> none { return }"
        )
        self.assertEqual(len(self.nodes(ast, "return_statement")), 1)

    def test_none_function_rejects_value_return(self):
        self.assert_semantic_error(
            "fn main() -> none { return 1 }",
            "Return Type mismatch",
        )

    def test_function_accepts_multiple_valid_return_statements(self):
        self.analyze(
            "fn main() -> int { return 1 return 2 }"
        )

    def test_invalid_return_after_valid_return_is_still_validated(self):
        self.assert_semantic_error(
            "fn main() -> int { return 1 return }",
            "Return Type mismatch",
        )

    def test_unreachable_statement_is_semantically_validated(self):
        self.assert_semantic_error(
            "fn main() -> int { return 1 int x = missing }",
            "Undefined Identifier 'missing'",
        )


class TestEntryPointValidation(TestAnalyzer):
    def test_valid_main_function_returning_int(self):
        self.analyze("fn main() -> int { return 0 }")

    def test_valid_main_function_returning_none(self):
        self.analyze("fn main() -> none {}")

    def test_missing_main_function_raises(self):
        self.assert_semantic_error(
            "fn work() -> none {}",
            "Global main function required",
        )

    def test_empty_program_raises_missing_main(self):
        self.assert_semantic_error("", "Global main function required")

    def test_global_variable_named_main_is_not_a_function(self):
        self.assert_semantic_error(
            "int main = 1 fn work() -> none {}",
            "'main' must be a function",
        )

    def test_main_function_with_one_parameter_is_invalid(self):
        self.assert_semantic_error(
            "fn main(int x) -> int { return x }",
            "main does not support parameters",
        )

    def test_main_function_with_multiple_parameters_is_invalid(self):
        self.assert_semantic_error(
            "fn main(int x, int y) -> none {}",
            "main does not support parameters",
        )

    def test_main_function_may_appear_before_other_functions(self):
        self.analyze(
            "fn main() -> none {} fn work() -> none {}"
        )

    def test_main_function_may_appear_after_other_functions(self):
        self.analyze(
            "fn work() -> none {} fn main() -> none {}"
        )

    def test_duplicate_main_functions_raise_symbol_error(self):
        self.assert_semantic_error(
            "fn main() -> none {} fn main() -> none {}",
            "Symbol already exists",
        )

    def test_local_variable_named_main_without_global_entry_is_invalid(self):
        self.assert_semantic_error(
            "fn work() -> none { int main = 1 }",
            "Global main function required",
        )


class TestASTDecoration(TestAnalyzer):
    def test_analyze_returns_original_ast_object(self):
        ast = self.parse("fn main() -> none {}")
        analyzer = Analyzer(ast)
        self.assertIs(analyzer.analyze(), ast)

    def test_integer_literals_have_int_resolved_type(self):
        ast, _ = self.analyze(
            "fn main() -> none { int x = 10 }"
        )
        literal = self.nodes(ast, "literal")[0]
        self.assertEqual(literal.resolved_type, INT)

    def test_identifier_expressions_have_resolved_types(self):
        ast, _ = self.analyze(
            "int x = 1 fn main() -> none { int y = x }"
        )
        local_declaration = self.declaration(ast, "y")
        identifier = local_declaration.children[2]
        self.assertEqual(identifier.type, "identifier")
        self.assertEqual(identifier.resolved_type, INT)

    def test_binary_expressions_have_int_resolved_type(self):
        ast, _ = self.analyze(
            "fn main() -> none { int x = 1 + 2 }"
        )
        binary = self.nodes(ast, "binary_expression")[0]
        self.assertEqual(binary.resolved_type, INT)

    def test_nested_expressions_are_recursively_annotated(self):
        ast, _ = self.analyze(
            "fn main() -> none { int x = (1 + (2 * 3)) }"
        )
        binaries = self.nodes(ast, "binary_expression")
        self.assertGreaterEqual(len(binaries), 2)
        for node in binaries:
            self.assertEqual(node.resolved_type, INT)

    def test_variable_declarations_contain_type_and_symbol(self):
        ast, analyzer = self.analyze(
            "int x = 1 fn main() -> none {}"
        )
        declaration = ast.children[0]
        symbol = declaration.resolved_symbol
        self.assertEqual(declaration.resolved_type, INT)
        self.assertIsInstance(symbol, Symbol)
        self.assertEqual(symbol.kind, "variable")
        self.assertEqual(symbol.data_type, declaration.resolved_type)
        self.assertIs(
            analyzer.global_scope.resolve("x"),
            declaration.resolved_symbol,
        )

    def test_parameter_declarations_contain_type_and_symbol(self):
        ast, _ = self.analyze(
            "fn f(int x) -> none {} " + self.valid_main()
        )
        parameter = self.function(ast, "f").children[1].children[0]
        self.assertEqual(parameter.resolved_type, INT)
        symbol = parameter.resolved_symbol
        self.assertIsInstance(symbol, Symbol)
        self.assertEqual(symbol.kind, "parameter")
        self.assertEqual(symbol.data_type, parameter.resolved_type)

    def test_function_declarations_contain_function_type_and_symbol(self):
        ast, analyzer = self.analyze(
            "fn f(int x) -> int { return x } " + self.valid_main()
        )
        function = self.function(ast, "f")
        self.assertIsInstance(function.resolved_type, FunctionType)
        symbol = function.resolved_symbol
        self.assertIsInstance(symbol, Symbol)
        self.assertEqual(symbol.kind, "function")
        self.assertEqual(symbol.data_type, function.resolved_type)
        self.assertIs(analyzer.global_scope.resolve("f"), symbol)

    def test_function_signatures_contain_parameter_and_return_types(self):
        ast, _ = self.analyze(
            "fn f(int x, int y) -> int { return x } "
            "fn main() -> none {}"
        )
        function_type = self.function(ast, "f").resolved_type
        self.assertEqual(function_type.parameter_types, (INT, INT))
        self.assertEqual(function_type.return_type, INT)

    def test_multiple_references_share_exact_variable_symbol(self):
        ast, _ = self.analyze(
            "fn main() -> none { int x = 1 int y = x + x }"
        )
        block = self.function(ast, "main").children[3]
        declaration = block.children[0]
        binary = block.children[1].children[2]
        left_reference = binary.children[0]
        right_reference = binary.children[2]
        refs = (left_reference, right_reference)
        for reference in refs:
            self.assertIs(reference.resolved_symbol, declaration.resolved_symbol)

    def test_parameter_references_share_exact_declaration_symbol(self):
        ast, _ = self.analyze(
            "fn f(int x) -> int { return x } " + self.valid_main()
        )
        parameter = self.function(ast, "f").children[1].children[0]
        return_node = self.nodes(ast, "return_statement")[0]
        self.assertIs(
            return_node.children[0].resolved_symbol,
            parameter.resolved_symbol,
        )

    def test_global_references_share_exact_declaration_symbol(self):
        ast, _ = self.analyze(
            "int x = 1 fn main() -> int { return x }"
        )
        declaration = self.declaration(ast, "x")
        identifier = self.nodes(ast, "identifier")[-1]
        self.assertIs(identifier.resolved_symbol, declaration.resolved_symbol)

    def test_shadowed_variable_has_distinct_symbol_identity(self):
        ast, _ = self.analyze(
            "int x = 1 fn f() -> none { int x = 2 int y = x } "
            "fn main() -> none {}"
        )
        global_decl = ast.children[0]
        block = self.function(ast, "f").children[3]
        local_decl = block.children[0]
        subsequent_reference = block.children[1].children[2]
        self.assertIsNot(local_decl.resolved_symbol, global_decl.resolved_symbol)
        self.assertIs(subsequent_reference.resolved_symbol,
                      local_decl.resolved_symbol)
        self.assertIsNot(subsequent_reference.resolved_symbol,
                         global_decl.resolved_symbol)

    def test_identically_named_variables_in_separate_functions_are_distinct(self):
        ast, _ = self.analyze(
            "fn f() -> none { int x = 1 } "
            "fn g() -> none { int x = 2 } "
            "fn main() -> none {}"
        )
        declarations = self.nodes(ast, "declaration")
        self.assertIsNot(declarations[0].resolved_symbol,
                         declarations[1].resolved_symbol)

    def test_symbols_remain_accessible_after_scope_exit(self):
        ast, analyzer = self.analyze(
            "fn f(int x) -> int { int y = x return y } "
            "fn main() -> none {}"
        )
        parameter = self.function(ast, "f").children[1].children[0]
        y = self.declaration(ast, "y")
        return_node = self.nodes(ast, "return_statement")[0]
        self.assertIsNotNone(parameter.resolved_symbol)
        self.assertIsNotNone(y.resolved_symbol)
        self.assertIs(return_node.children[0].resolved_symbol, y.resolved_symbol)
        self.assertIs(analyzer.current_scope, analyzer.global_scope)


class TestAnalyzerStateManagement(TestAnalyzer):
    def test_current_scope_returns_to_global_after_success(self):
        _, analyzer = self.analyze(
            "fn f() -> none { int x = 1 } "
            "fn main() -> none {}"
        )
        self.assertIs(analyzer.current_scope, analyzer.global_scope)

    def test_current_function_resets_after_success(self):
        _, analyzer = self.analyze("fn main() -> none {}")
        self.assertIsNone(analyzer.current_function)

    def test_scope_restored_after_semantic_error_inside_function(self):
        analyzer = self.assert_semantic_error(
            "fn f() -> none { int x = missing } "
            "fn main() -> none {}",
            "Undefined Identifier",
        )
        self.assertIs(analyzer.current_scope, analyzer.global_scope)

    def test_function_context_restored_after_semantic_error_inside_function(self):
        analyzer = self.assert_semantic_error(
            "fn f() -> none { int x = missing } "
            "fn main() -> none {}",
            "Undefined Identifier",
        )
        self.assertIsNone(analyzer.current_function)

    def test_scope_restored_after_duplicate_parameter_error(self):
        analyzer = self.assert_semantic_error(
            "fn f(int x, int x) -> none {} " + self.valid_main(),
            "Symbol already exists",
        )
        self.assertIs(analyzer.current_scope, analyzer.global_scope)

    def test_exiting_global_scope_raises_compiler_error(self):
        analyzer = Analyzer(ASTNode("root"))
        with self.assertRaises(CompilerError) as raised:
            analyzer.exit_scope()
        self.assertIn("Cannot exit global scope", str(raised.exception))


class TestInternalCompilerErrorHandling(TestAnalyzer):
    def test_unknown_ast_node_type_raises_compiler_error(self):
        node = ASTNode("unknown")
        self.assert_compiler_error(node, "Uknown AST type")

    def test_unexpected_expression_node_type_raises_compiler_error(self):
        analyzer = Analyzer(ASTNode("root"))
        node = ASTNode("unexpected_expression")
        with self.assertRaises(CompilerError) as raised:
            analyzer.visit_expression(node)
        self.assertIn("Unexpected Expression type", str(raised.exception))

    def test_unsupported_type_node_raises_compiler_error(self):
        node = ASTNode(
            "type",
            Token(TokenKind.IDENTIFIER, "string"),
        )
        analyzer = Analyzer(ASTNode("root"))
        with self.assertRaises(CompilerError) as raised:
            analyzer.resolve_type(node)
        self.assertIn("Unable to resolve type", str(raised.exception))

    def test_return_statement_outside_function_raises_semantic_error(self):
        node = ASTNode("return_statement", children=[
            ASTNode("literal", Token(TokenKind.NUMBER, "1"))
        ])
        analyzer = Analyzer(ASTNode("root"))
        with self.assertRaises(SemanticError) as raised:
            analyzer.visit_return_statement(node)
        self.assertIn("Return outside of function scope", str(raised.exception))

    def test_invalid_entry_point_return_type_is_rejected(self):
        analyzer = Analyzer(ASTNode("root"))
        invalid_type = PrimitiveType("invalid")
        main_symbol = Symbol(
            "function",
            "main",
            FunctionType(parameter_types=(), return_type=invalid_type),
        )
        analyzer.global_scope.declare("main", main_symbol)
        with self.assertRaises(SemanticError) as raised:
            analyzer.validate_entry_point()
        self.assertIn("Main should return", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
