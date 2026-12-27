from lower.types import Opcode, IRProgram, IRFunction, IRGlobal, Variable, Operand, Constant, Temporary, Instruction
from .stack_frame import StackFrame
from.fasm_emitter import FasmEmitter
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
        self.emitter = FasmEmitter()
        self.current_frame: StackFrame | None  = None

        self.global_names: set[str] = {
            _global.variable.name for _global in self.program.globals
        }
    
    @property
    def lines(self) -> list[str]:
        return self.emitter.lines
        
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
            self.emitter.emit("segment readable writeable")
            self.emitter.emit("\n")

            for _global in self.program.globals:
                self.generate_global(_global)
        

        return self.emitter.lines

    def generate_header(self):
        self.emitter.emit("; header")
        self.emitter.emit("\n") # strictly for readability
        self.emitter.emit("format ELF64 executable 3")
        self.emitter.emit("entry _start")
        self.emitter.emit("\n") # strictly for readability
        self.emitter.emit("segment readable executable")
        self.emitter.emit("\n")

    def generate_entry(self, return_type):
        self.emitter.emit("_start:")
        self.emitter.call("main")

        if return_type == INT:
            self.emitter.emit("  mov rdi, rax")
        elif return_type == NONE:
            self.emitter.emit("  mov rdi, 0")
        else:
            raise CompilerError("Invalid main return type")


        self.emitter.emit("  mov rax, 60")
        self.emitter.emit("  syscall")

    def generate_global(self, _global: IRGlobal):
        self.emitter.define_global( _global.variable.name, _global.initializer.value)

    def generate_function(self, fn: IRFunction):
        stack_frame = StackFrame(fn)
        self.current_frame = stack_frame

        try:
            self.emitter.define_function(fn.name)
            self.generate_prolog()
            self.generate_parameters(fn.parameters)
            self.generate_instructions(fn.instructions)
            self.generate_epilog()

        finally:
            self.current_frame = None

    def generate_prolog(self):
        if self.current_frame is None:
            raise CompilerError("I shouldn't generate a prolog outside of a function")
        self.emitter.emit("\n")
        self.emitter.emit( "  ;prolog")
        self.emitter.emit( "  push rbp")
        self.emitter.emit( "  mov rbp, rsp")

        frame_size = self.current_frame.get_aligned_frame_size()

        if frame_size > 0:
            self.emitter.emit(f"  sub rsp, {frame_size}")

    def generate_epilog(self):
        self.emitter.emit("\n")
        self.emitter.emit("  ;epilog")
        self.emitter.emit("  mov rsp, rbp")
        self.emitter.emit("  pop rbp")
        self.emitter.emit("  ret")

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

        offset = self.current_frame.get_offset(operand)

        if offset is not None:
            return f"[rbp{offset:+d}]"

        name = operand.name

        if isinstance(operand, Variable):
            if name in self.global_names:
                return self.emitter.global_address(name)

        raise CompilerError(f"Unable to resolve operand: {name}")

    def load_operand(self, operand: Operand, register: str):
        """Moves the operand into the provided register"""
        source = self.resolve_operand(operand)
        self.emitter.mov(register, source)

    def store_operand(self, operand: Operand, register: str):
        """Put value from register into operand"""
        if not isinstance(operand, (Variable, Temporary)):
            raise CompilerError("Invalid store destination")

        destination = self.resolve_operand(operand)

        self.emitter.mov(destination, register)

    def generate_instructions(self, instructions: list[Instruction]):
        for instruction in instructions:
            self.generate_instruction(instruction)

    def generate_instruction(self, instruction: Instruction):
        match instruction.opcode:
            case Opcode.COPY:
                self.generate_copy(instruction)
            case Opcode.RETURN:
                self.generate_return(instruction)
            case Opcode.ADD | Opcode.SUB | Opcode.MUL:
                self.generate_binary_op(instruction)
            case Opcode.DIV:
                self.generate_div(instruction)
            case Opcode.CALL:
                self.generate_call(instruction)
            case _:
                raise CompilerError(f"Unsupported Opcode: {instruction.opcode}")

    def generate_copy(self, instruction: Instruction):
        destination = instruction.destination
        if destination is None:
            raise CompilerError("No destination for copy")

        if len(instruction.operands) != 1:
            raise CompilerError("Too many operands for copy")
        
        source = instruction.operands[0]

        self.load_operand(source, "rax")
        self.store_operand(destination, "rax")
        

    def generate_return(self, instruction: Instruction):
        if instruction.destination is not None:
            raise CompilerError("Return instructions cannot have destinations")

        if len(instruction.operands) == 1:
            operand = instruction.operands[0]
            self.load_operand(operand, "rax")
            return
        elif len(instruction.operands) == 0:
            pass

        else:
            raise CompilerError(f"Too many operands for return statement.")

    def generate_binary_op(self, instruction: Instruction):
        opcode = instruction.opcode
        dest = instruction.destination

        if dest is None:
            raise CompilerError("No destination for operation.")

        if len(instruction.operands) != 2:
            raise CompilerError("Too many operands for binary expression operation.")

        left_operand = instruction.operands[0]
        right_operand = instruction.operands[1]

        self.load_operand(left_operand, "rax")
        self.load_operand(right_operand, "rcx")

        match opcode:
            case Opcode.MUL:
                self.emitter.emit("  imul rax, rcx")
            case Opcode.ADD:
                self.emitter.emit("  add rax, rcx")
            case Opcode.SUB:
                self.emitter.emit("  sub rax, rcx")
            case _:
                raise CompilerError("Unknown Binary Opcode.")

        self.store_operand(dest, "rax")

    def generate_div(self, instruction: Instruction):
        dest = instruction.destination

        if dest is None:
            raise CompilerError("No destination for operation.")

        if len(instruction.operands) != 2:
            raise CompilerError("Too many operands for binary expression operation.")

        left_operand = instruction.operands[0]
        right_operand = instruction.operands[1]

        self.load_operand(left_operand, "rax")
        self.load_operand(right_operand, "rcx")

        self.emitter.emit("  cqo")
        self.emitter.emit("  idiv rcx")

        self.store_operand(dest, "rax")

    def generate_call(self, instruction: Instruction):
        if instruction.callee is None:
            raise CompilerError("No function to call")

        if instruction.destination is None:
            raise CompilerError("No destination for function call.")

        dest = instruction.destination

        arguments = instruction.operands

        if len(arguments) > len(self.ARGUMENT_REGISTERS):
            raise CompilerError("Unable to generate functions with more than 6 parameters at this time")

        for arg, reg in zip(arguments, self.ARGUMENT_REGISTERS):
            self.load_operand(arg, reg)

        self.emitter.call(instruction.callee)
        self.store_operand(dest, "rax")

        





