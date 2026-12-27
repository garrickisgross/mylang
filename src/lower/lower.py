
from parser.ast import ASTNode
from .types import Opcode, IRProgram, IRFunction, IRGlobal, Variable, Constant, Instruction, Temporary, Operand
from semantics.types import FunctionType, INT, NONE
from semantics.scope import Symbol
from errors import *
from lexer.tokens import TokenKind

class Lower:
    def __init__(self, ast: ASTNode):
        self.ast = ast
        self.program = IRProgram()
        self.current_function: IRFunction | None = None
        self.temp_counter = 0
        self.var_counter = 0
        self.symbol_map: dict[Symbol, Variable] = {}
        self.global_values: dict[Symbol, Constant] = {}

    def new_temp(self) -> Temporary:
        temp = Temporary(self.temp_counter)
        self.temp_counter += 1
        return temp

    def register_variable(self, symbol: Symbol) -> Variable:
        name = f"{symbol.name}_{self.var_counter}"
        self.var_counter += 1

        var = Variable(name)

        self.symbol_map[symbol] = var

        return var

    def emit(self, instruction: Instruction):
        if self.current_function is None:
            raise Exception("No active function")

        self.current_function.instructions.append(instruction)

    def lower(self) -> IRProgram:
        self.lower_node(self.ast)
        return self.program

    def lower_node(self, ast: ASTNode):
        match ast.type:
            case "root":
                self.lower_root(ast)

            case "declaration":
                self.lower_declaration(ast)

            case "function":
                self.lower_function(ast)

            case "block":
                self.lower_block(ast)

            case "return_statement":
                self.lower_return_statement(ast)
            
            case _:
                raise Exception("Unknow AST Node during lowering")

    def lower_root(self, root: ASTNode):
        for child in root.children:
            self.lower_node(child)

    def lower_block(self, ast: ASTNode):
        for child in ast.children:
            self.lower_node(child)

            if child.type == "return_statement":
                break

    def lower_parameter(self, ast: ASTNode) -> Variable:
        symbol = ast.resolved_symbol

        if symbol is None:
            raise CompilerError("Unresolved parameter.")

        return self.register_variable(symbol)
    
    def lower_function(self, ast: ASTNode):
        symbol = ast.resolved_symbol

        if symbol is None: 
            raise CompilerError("Uresolved Function Symbol")

        name = symbol.name
        fn_type: FunctionType = symbol.data_type

        if not isinstance(fn_type, FunctionType):
            raise CompilerError("Expected function type.")

        _, parameter_node, _ , block_node = ast.children
        
        parameters = [self.lower_parameter(p) for p in parameter_node.children]
        return_type = fn_type.return_type

        function = IRFunction(
            name,
            parameters,
            return_type,
            instructions=[]
        )

        self.current_function = function

        try:
            self.lower_block(block_node)
            if return_type == NONE:
                if (
                    not function.instructions
                    or function.instructions[-1].opcode != Opcode.RETURN
                ):
                    self.emit(Instruction(Opcode.RETURN, None, []))
        finally:
            self.current_function = None

        self.program.functions.append(function)

    def lower_expression(self, ast: ASTNode) -> Operand:
        match ast.type:
            case "literal":
                return Constant(int(ast.value.value))
            case "identifier":
                symbol = ast.resolved_symbol

                if symbol is None:
                    raise CompilerError("Unresolved symbol.")

                if symbol not in self.symbol_map:
                    raise CompilerError("Unmapped Symbol.")

                return self.symbol_map[symbol]

            case "binary_expression":
                left, op, right = ast.children

                left_operand = self.lower_expression(left)
                right_operand = self.lower_expression(right)

                opcode = self.lower_operator(op)

                temp_var = self.new_temp()
                instr = Instruction(opcode, temp_var, [left_operand, right_operand])

                self.emit(instr)

                return temp_var

            case "function_call":
                return self.lower_fn_call(ast)

            case _: 
                raise CompilerError(f"Unexpected Expression Type: {ast.type}")

    def lower_operator(self, ast: ASTNode) -> Opcode:
        kind = ast.value.kind

        match kind:
            case TokenKind.PLUS:
                return Opcode.ADD
            case TokenKind.MINUS:
                return Opcode.SUB
            case TokenKind.STAR:
                return Opcode.MUL
            case TokenKind.SLASH:
                return Opcode.DIV
            case _:
                raise CompilerError(f"Undefinded Opcode: {kind}")

    def lower_fn_call(self, ast: ASTNode) -> Temporary:
        symbol = ast.resolved_symbol

        if symbol is None:
            raise CompilerError("Unresolved function call.")

        if not isinstance(symbol.data_type, FunctionType):
            raise CompilerError("Expected function symbol.")

        _ , argument_node = ast.children

        operands = []
        for arg in argument_node.children:
            operands.append(self.lower_expression(arg))

        temp_var = self.new_temp()

        instr = Instruction(
            Opcode.CALL,
            temp_var,
            operands,
            callee=symbol.name
        )

        self.emit(instr)

        return temp_var

    def lower_return_statement(self, ast: ASTNode):
        if ast.children:
            return_val = self.lower_expression(ast.children[0])
            operands = [return_val]
        else:
            operands = []

        instr = Instruction(Opcode.RETURN, None, operands)
        self.emit(instr)

    def lower_declaration(self, ast: ASTNode):
        symbol = ast.resolved_symbol

        if symbol is None:
            raise CompilerError("Unresolved declaration.")

        _, _, expression_node = ast.children

        if self.current_function is None:
            constant = self.evaluate_constant_expression(expression_node)
            variable = self.register_variable(symbol)

            self.global_values[symbol] = constant

            _global = IRGlobal(variable, constant)

            self.program.globals.append(_global)

        else:
            operand = self.lower_expression(expression_node)
            variable = self.register_variable(symbol)

            instr = Instruction(Opcode.COPY, variable, [operand] )
            self.emit(instr)

    def evaluate_constant_expression(self, ast: ASTNode) -> Constant:
        match ast.type:
            case "literal":
                return Constant(int(ast.value.value))

            case "identifier":
                symbol = ast.resolved_symbol
                if symbol is None:
                    raise CompilerError("Unresolved symbol.")

                if symbol not in self.global_values:
                    raise CompilerError("Unmapped Symbol.")

                return self.global_values[symbol]


            case "binary_expression":
                left, op, right = ast.children

                left_operand = self.evaluate_constant_expression(left)
                right_operand = self.evaluate_constant_expression(right)

                opcode = self.lower_operator(op)

                match opcode:
                    case Opcode.ADD:
                        return Constant(left_operand.value + right_operand.value)
                    case Opcode.SUB:
                        return Constant(left_operand.value - right_operand.value)
                    case Opcode.MUL:
                        return Constant(left_operand.value * right_operand.value)
                    case Opcode.DIV:

                        a = left_operand.value
                        b = right_operand.value

                        if b == 0:
                            raise SemanticError("Division by zero in constant expression.")

                        quotient = abs(a) // abs(b)

                        if (a < 0) != (b < 0):
                            quotient = -quotient

                        return Constant(quotient)
                    case _:
                        raise CompilerError(f"Unimplemented Compiletime Opcode: {opcode}")


            case _:
                raise CompilerError(
                    "Invalid constant expression."
                )

    