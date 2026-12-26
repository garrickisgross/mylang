from lower.types import Opcode, IRProgram, IRFunction, IRGlobal, Variable, Operand, Constant, Temporary, Instruction
from .stack_frame import StackFrame
from semantics.types import INT, NONE
from errors import *

class FasmCodegen:
    ARGUMENT_REGISTERS = (
        "rdi",
        "rsi",
        "rdx",
        "rcx",
        "r8",
        "r9"
    )

    # rax is primary register, result 
    # rcx is secondary operand where needed
    # rdx right now is necessary for division, may have future uses
    # rbp stack frame reference
    # rsp stack pointer
    # Others are unused.

    def __init__(self, program: IRProgram):
        self.program = program
        self.lines: list[str] = []
        self.current_frame: StackFrame | None  = None

        self.global_names: set[str] = {
            _global.variable.name for _global in self.program.globals
        }

    def emit(self, line: str):
        self.lines.append(line)
        

    def generate(self) -> list[str]:
        self.generate_header()

        return_type  = None
        for fn in self.program.functions:
            if fn.name == "main":
                return_type = fn.return_type
            self.generate_function(fn)

        if return_type is None:
            raise CompilerError("Undefined return type for main, not sure how you would have gotten here.")
        
        self.generate_entry(return_type)

        if self.program.globals:
            self.emit("segment readable writeable")

            for _global in self.program.globals:
                self.generate_global(_global)
        

        return self.lines

    def generate_header(self):
        self.emit("; header")
        self.emit("format ELF64 executable 3")
        self.emit("entry _start")
        self.emit("segment readable executable")

    def generate_entry(self, return_type):
        self.emit("_start:")
        self.emit("  call main")

        if return_type == INT:
            self.emit("  mov rdi, rax")
        elif return_type == NONE:
            self.emit("  mov rdi, 0")
        else:
            raise CompilerError("Invalid main return type")


        self.emit("  mov rax, 60")
        self.emit("  syscall")

    def generate_global(self, _global: IRGlobal):
        self.emit(f"{_global.variable.name} dq {_global.initializer.value}")

    def generate_function(self, fn: IRFunction):
        stack_frame = StackFrame(fn)
        self.current_frame = stack_frame

        try:
            self.emit(f"{fn.name}:")
            self.generate_prolog()
            self.generate_parameters(fn.parameters)
            self.generate_instructions(fn.instructions)
            self.generate_epilog()

        finally:
            self.current_frame = None

    def generate_prolog(self):
        if self.current_frame is None:
            raise CompilerError("I shouldn't generate a prolog outside of a function")
        self.emit( "  ;prolog")
        self.emit( "  push rbp")
        self.emit( "  mov rbp, rsp")

        frame_size = self.current_frame.get_aligned_frame_size()

        if frame_size > 0:
            self.emit(f"  sub rsp, {frame_size}")

    def generate_epilog(self):
        self.emit("  ;epilog")
        self.emit("  mov rsp, rbp")
        self.emit("  pop rbp")
        self.emit("  ret")

    def generate_parameters(self, parameters: list[Variable]):
        if len(parameters) > len(self.ARGUMENT_REGISTERS):
            raise CompilerError("Unable to generate functions with more than 6 parameters at this time")

        if self.current_frame is None:
            raise CompilerError("No function to generate parameters for.")

        for p, reg in zip(parameters, self.ARGUMENT_REGISTERS):
            self.store_operand(p, reg)

    def resolve_operand(self, operand: Operand) -> str:
        if isinstance(operand, Constant):
            return str(operand.value)

        if not isinstance(operand, (Variable, Temporary)):
            raise CompilerError("Invalid operand type.")

        if self.current_frame is None:
            raise CompilerError("No active stack frame.")

        name = operand.name
        offset = self.current_frame.get_offset(name)

        if offset is not None:
            return f"[rbp{offset:+d}]"

        if isinstance(operand, Variable):
            if name in self.global_names:
                return f"[{name}]"

        raise CompilerError(f"Unable to resolve operand: {name}")

    def load_operand(self, operand: Operand, register: str):
        source = self.resolve_operand(operand)
        self.emit(f"  mov {register}, {source}")

    def store_operand(self, operand: Operand, register: str):
        if not isinstance(operand, (Variable, Temporary)):
            raise CompilerError("Invalid store destination")

        destination = self.resolve_operand(operand)

        self.emit(f"  mov {destination}, {register}")

    def generate_instructions(self, instructions: list[Instruction]):
        for instruction in instructions:
            self.generate_instruction(instruction)

    def generate_instruction(self, instruction: Instruction):
        match instruction.opcode:
            case Opcode.COPY:
                self.generate_copy(instruction)
            case Opcode.RETURN:
                self.generate_return(instruction)
            case Opcode.ADD:
                self.generate_add(instruction)
            case Opcode.SUB:
                self.generate_sub(instruction)
            case Opcode.MUL:
                self.generate_mul(instruction)
            case Opcode.DIV:
                self.generate_div(instruction)
            case _:
                raise CompilerError(f"Unsupported Opcode: {instruction.opcode}")

    def generate_copy(self, instruction: Instruction):
        destination = instruction.destination
        if destination is None:
            raise CompilerError("No destination for copy")

        if len(instruction.operands) > 1:
            raise CompilerError("Too many operands for copy")
        
        source = instruction.operands[0]

        self.load_operand(source, "rax")
        self.store_operand(destination, "rax")
        

    def generate_return(self, instruction: Instruction):
        if len(instruction.operands) == 1:
            operand = instruction.operands[0]
            self.load_operand(operand, "rax")
            return
        elif len(instruction.operands) == 0:
            pass

        else:
            raise CompilerError(f"Too many operands for return statement.")




