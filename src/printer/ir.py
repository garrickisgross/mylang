from lower.types import (
    IRProgram,
    IRFunction,
    IRGlobal,
    Instruction,
    Variable,
    Constant,
    Temporary,
    Operand,
)


class IRPrinter:
    def __init__(self, program: IRProgram):
        self.program = program

    def format(self) -> str:
        lines = []

        for global_var in self.program.globals:
            lines.append(self.format_global(global_var))

        if self.program.globals:
            lines.append("")

        for function in self.program.functions:
            lines.append(self.format_function(function))
            lines.append("")

        return "\n".join(lines).rstrip()

    def format_global(self, global_var: IRGlobal) -> str:
        variable = self.format_operand(global_var.variable)
        initializer = self.format_operand(global_var.initializer)

        return f"global {variable} = {initializer}"

    def format_function(self, function: IRFunction) -> str:
        parameters = ", ".join(
            self.format_operand(p)
            for p in function.parameters
        )

        lines = [
            f"function {function.name}({parameters}) "
            f"-> {function.return_type}:"
        ]

        for instruction in function.instructions:
            lines.append(
                f"    {self.format_instruction(instruction)}"
            )

        return "\n".join(lines)

    def format_instruction(self, instruction: Instruction) -> str:
        opcode = instruction.opcode.name

        operands = ", ".join(
            self.format_operand(operand)
            for operand in instruction.operands
        )

        expression = f"{opcode} {operands}".rstrip()

        if instruction.destination is not None:
            destination = self.format_operand(
                instruction.destination
            )

            return f"{destination} = {expression}"

        return expression

    def format_operand(self, operand: Operand) -> str:
        match operand:
            case Variable():
                return operand.value

            case Constant():
                return str(operand.value)

            case Temporary():
                return f"t{operand.id}"

            case _:
                raise TypeError(
                    f"Unexpected operand: {operand}"
                )

    def print(self):
        print(self.format())