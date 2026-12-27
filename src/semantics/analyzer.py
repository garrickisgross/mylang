from semantics.scope import Scope, Symbol
from parser.ast import ASTNode
from semantics.types import INT, NONE, Type, FunctionType

from errors import *



class Analyzer:
    def __init__(self, ast: ASTNode):
        self.ast = ast
        self.global_scope = Scope()
        self.current_scope = self.global_scope
        self.current_function: FunctionType | None = None

    def analyze(self):
        self.visit(self.ast)
        self.validate_entry_point()
        return self.ast

    def validate_entry_point(self):
        symbols = self.global_scope.symbols

        if "main" not in symbols.keys():
            raise SemanticError("Global main function required.")

        main_type: Type = symbols["main"].data_type

        if not isinstance(main_type, FunctionType):
            raise SemanticError("'main' must be a function")


        if len(main_type.parameter_types) > 0:
            raise SemanticError("At this point, main does not support parameters.")

        if main_type.return_type != NONE and main_type.return_type != INT:
            raise SemanticError("Main should return 'none' or 'int'")

        


    def visit(self, ast_node: ASTNode):
        match ast_node.type:
            case "root":
                self.visit_root(ast_node)
            case "declaration":
                self.visit_declaration(ast_node)
            case "function":
                self.visit_function(ast_node)
            case "block":
                self.visit_block(ast_node)
            case "return_statement":
                self.visit_return_statement(ast_node)

            case _:
                raise CompilerError(f"Uknown AST type: {ast_node.type}")

    def visit_root(self, root_node: ASTNode):
        for child in root_node.children:
            self.visit(child)

    def visit_block(self, node: ASTNode):
        for child in node.children:
            self.visit(child)


    def visit_declaration(self, node: ASTNode):
        type_node, identifier_node, expression_node = node.children

        data_type = self.resolve_type(type_node)
        name = identifier_node.value.value
        expression_type = self.visit_expression(expression_node)

        if expression_type != data_type:
            raise SemanticError(f"Cannot initialize '{name}' of type '{data_type}' with  '{expression_type}'")

        symbol = Symbol("variable", name, data_type)

        success = self.current_scope.declare(name, symbol)

        if not success:
            raise SemanticError(f"Symbol already exists in current scope {name}")

        node.resolved_type = data_type
        node.resolved_symbol = symbol

    def visit_expression(self, node: ASTNode) -> Type:
        match node.type:

            case "literal":
                node.resolved_type = INT
                return INT
            
            case "identifier":
                symbol = self.current_scope.resolve(node.value.value)
                if not symbol:
                    raise SemanticError(f"Undefined Identifier '{node.value.value}'")
                node.resolved_symbol = symbol
                node.resolved_type = symbol.data_type
                return symbol.data_type
            
            case "binary_expression":
                left, op, right = node.children

                left_type = self.visit_expression(left)
                right_type = self.visit_expression(right)

                if left_type == right_type == INT:
                    node.resolved_type = INT
                    return left_type
                else:
                    raise SemanticError("Type mismatch in expression.")
                
            case "function_call":
                return self.visit_fn_call(node)
            
            case _:
                raise CompilerError("Unexpected Expression type.")

    def resolve_type(self, node: ASTNode) -> Type:
        match node.value.value:
            case "int":
                return INT
            case "none":
                return NONE
            case _:
                raise CompilerError(f"Unable to resolve type: {node.value.value}")

    def visit_function(self, node: ASTNode):
        identifier_node, parameters_node, return_type_node, block_node = node.children
        parameter_types: list[Type] = []
        name = identifier_node.value.value

        scope_symbols: list[tuple[str,Symbol]] = []

        for parameter in parameters_node.children:
            pm_type_node, pm_id_node = parameter.children
            Pm_type = self.resolve_type(pm_type_node)
            symbol = Symbol("parameter", pm_id_node.value.value , Pm_type)
            parameter.resolved_type = Pm_type
            parameter.resolved_symbol = symbol
            parameter_types.append(Pm_type)
            scope_symbols.append((pm_id_node.value.value ,symbol))

        _ret_type_node,  = return_type_node.children

        return_type = self.resolve_type(_ret_type_node)

        function_type = FunctionType(tuple(parameter_types), return_type)

        symbol = Symbol("function", name, function_type)

        if not self.current_scope.declare(name, symbol):
            raise SemanticError(f"Symbol already exists in current scope {name}")

        node.resolved_type = function_type
        node.resolved_symbol = symbol

        self.enter_scope()
        self.current_function = function_type
        try:
            for pm_name, symbol in scope_symbols:
                if not self.current_scope.declare(pm_name, symbol):
                    raise SemanticError(f"Symbol already exists in current scope {pm_name}")

            self.visit(block_node)
            has_return = any(child.type == "return_statement" for child in block_node.children)
            
            if return_type != NONE and not has_return:
                raise SemanticError(f"function '{name}' is missing a return statement.")

        finally: 
            self.exit_scope()
            self.current_function = None

    def visit_return_statement(self, node: ASTNode):
        if self.current_function is None:
            raise SemanticError("Return outside of function scope.")

        if node.children:
            expression_type = self.visit_expression(node.children[0])
        else:
            expression_type = NONE

        if self.current_function.return_type != expression_type:
            raise SemanticError("Return Type mismatch in function")

    def visit_fn_call(self, node: ASTNode) -> Type:
        if self.current_function is None:
            raise SemanticError("Function calls are not allowed in global initializers.")
        
        identifier_node, arguments_node = node.children

        # ensure function exists in scope
        name = identifier_node.value.value
        symbol = self.current_scope.resolve(name)
        if symbol is None:
            raise SemanticError("Call to an undefined function.")

        if not isinstance(symbol.data_type, FunctionType):
            raise SemanticError("Attempt to call a non-function.")
        
        resolved_type = symbol.data_type.return_type

        if resolved_type == NONE:
            raise SemanticError(f"function {name} does not return a value.")

        # ensure count of arguments match. 
        if (a:= len(symbol.data_type.parameter_types)) != (b:= len(arguments_node.children)):
            raise SemanticError(f"Mismatch in number of args: expected {a}, got {b}")

        # ensure types of arguments match.
        symbol_types = symbol.data_type.parameter_types
        arg_types: list[Type] = []
        for arg in arguments_node.children:
            arg_types.append(self.visit_expression(arg))

        arg_type_tuple = tuple(arg_types)
        if symbol_types != arg_type_tuple:
            raise SemanticError("Type mismatch in function call.")
        

        node.resolved_symbol = symbol
        node.resolved_type = resolved_type

        return resolved_type

    def enter_scope(self):
        new_scope = Scope(self.current_scope)
        self.current_scope = new_scope

    def exit_scope(self):
        if self.current_scope.parent is None:
            raise CompilerError("Cannot exit global scope.")

        
        self.current_scope = self.current_scope.parent

        



        

