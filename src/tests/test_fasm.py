import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_ROOT = REPOSITORY_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from codegen.fasm_codegen import FasmCodegen
from codegen.stack_frame import StackFrame
from errors import CompilerError
from lexer.lexer import Lexer
from lower.lower import Lower
from lower.types import (
    Constant,
    Instruction,
    IRFunction,
    IRGlobal,
    IRProgram,
    Opcode,
    Temporary,
    Variable,
)
from parser.parser import Parser
from semantics.analyzer import Analyzer
from semantics.types import INT, NONE


def compile_source(source: str) -> IRProgram:
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    ast = Analyzer(ast).analyze()
    return Lower(ast).lower()


def generate(program: IRProgram) -> list[str]:
    return FasmCodegen(program).generate()


class TestStackFrame(unittest.TestCase):
    def frame(self, parameters=None, instructions=None) -> StackFrame:
        fn = IRFunction(
            "test",
            parameters or [],
            INT,
            instructions or [],
        )
        return StackFrame(fn)

    def test_empty_function_requires_zero_bytes(self):
        frame = self.frame()
        self.assertEqual(frame.get_frame_size(), 0)
        self.assertEqual(frame.get_aligned_frame_size(), 0)

    def test_each_variable_occupies_eight_bytes(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
                Instruction(Opcode.COPY, Variable("y"), [Constant(2)]),
            ]
        )
        self.assertEqual(frame.get_frame_size(), 16)

    def test_each_temporary_occupies_eight_bytes(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)]),
                Instruction(Opcode.ADD, Temporary(1), [Constant(3), Constant(4)]),
            ]
        )
        self.assertEqual(frame.get_frame_size(), 16)

    def test_stack_offsets_are_negative_and_spaced_by_eight(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
                Instruction(Opcode.COPY, Variable("y"), [Constant(2)]),
            ]
        )
        offsets = sorted(frame.offsets.values())
        self.assertEqual(offsets, [-16, -8])
        self.assertTrue(all(offset < 0 for offset in offsets))

    def test_function_parameters_receive_slots(self):
        frame = self.frame(parameters=[Variable("a"), Variable("b")])
        self.assertIsNotNone(frame.get_offset(Variable("a")))
        self.assertIsNotNone(frame.get_offset(Variable("b")))

    def test_instruction_destinations_receive_slots(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
                Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)]),
            ]
        )
        self.assertIsNotNone(frame.get_offset(Variable("x")))
        self.assertIsNotNone(frame.get_offset(Temporary(0)))

    def test_instructions_without_destinations_do_not_allocate_slots(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.RETURN, None, [Constant(1)]),
            ]
        )
        self.assertEqual(frame.get_frame_size(), 0)

    def test_repeated_variable_allocation_returns_existing_offset(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
                Instruction(Opcode.COPY, Variable("x"), [Constant(2)]),
            ]
        )
        self.assertEqual(frame.get_offset(Variable("x")), -8)
        self.assertEqual(frame.get_frame_size(), 8)

    def test_repeated_destinations_do_not_allocate_duplicate_slots(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)]),
                Instruction(Opcode.MUL, Temporary(0), [Constant(3), Constant(4)]),
            ]
        )
        self.assertEqual(frame.get_offset(Temporary(0)), -8)
        self.assertEqual(frame.get_frame_size(), 8)

    def test_call_destinations_allocate_once_and_function_labels_do_not(self):
        first = self.frame(instructions=[
            Instruction(Opcode.CALL, Temporary(0), [], callee="callee"),
            Instruction(Opcode.CALL, Temporary(0), [], callee="callee"),
        ])
        second = self.frame(instructions=[
            Instruction(Opcode.CALL, Temporary(1), [], callee="other"),
        ])

        self.assertEqual(first.get_offset(Temporary(0)), -8)
        self.assertEqual(first.get_frame_size(), 8)
        self.assertIsNone(first.get_offset(Variable("callee")))
        self.assertEqual(set(first.offsets), {Temporary(0)})
        self.assertEqual(second.get_offset(Temporary(1)), -8)
        self.assertEqual(second.get_frame_size(), 8)

    def test_distinct_variables_and_temporaries_get_distinct_slots(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
                Instruction(Opcode.ADD, Temporary(0), [Variable("x"), Constant(1)]),
                Instruction(Opcode.COPY, Variable("y"), [Temporary(0)]),
            ]
        )
        offsets = [
            frame.get_offset(Variable("x")),
            frame.get_offset(Temporary(0)),
            frame.get_offset(Variable("y")),
        ]
        self.assertEqual(len(set(offsets)), 3)
        self.assertEqual(frame.get_frame_size(), 24)

    def test_variable_and_temporary_name_collision_is_not_shared(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.COPY, Variable("%t_0"), [Constant(1)]),
                Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)]),
            ]
        )
        variable_offset = frame.get_offset(Variable("%t_0"))
        temporary_offset = frame.get_offset(Temporary(0))
        self.assertNotEqual(variable_offset, temporary_offset)
        self.assertEqual(frame.get_frame_size(), 16)

    def test_global_reference_does_not_allocate_local_slot(self):
        fn = IRFunction(
            "main",
            [],
            INT,
            [Instruction(Opcode.RETURN, None, [Variable("global")])],
        )
        program = IRProgram(
            globals=[IRGlobal(Variable("global"), Constant(42))],
            functions=[fn],
        )
        frame = StackFrame(fn)
        self.assertEqual(frame.get_frame_size(), 0)
        codegen = FasmCodegen(program)
        codegen.generate()

    def test_constants_do_not_allocate_slots(self):
        frame = self.frame(
            instructions=[
                Instruction(Opcode.RETURN, None, [Constant(42)]),
            ]
        )
        self.assertEqual(frame.offsets, {})

    def test_unknown_variable_lookup_returns_none(self):
        frame = self.frame()
        self.assertIsNone(frame.get_offset(Variable("missing")))

    def test_independent_frames_do_not_share_allocation_state(self):
        first = self.frame(instructions=[
            Instruction(Opcode.COPY, Variable("x"), [Constant(1)])
        ])
        second = self.frame(instructions=[
            Instruction(Opcode.COPY, Variable("y"), [Constant(2)])
        ])
        self.assertEqual(first.get_offset(Variable("x")), -8)
        self.assertEqual(second.get_offset(Variable("y")), -8)

    def test_declared_aligned_frame_sizes(self):
        cases = (
            (0, 0, 0),
            (1, 8, 16),
            (2, 16, 16),
            (3, 24, 32),
            (4, 32, 32),
            (5, 40, 48),
            (8, 64, 64),
        )
        for slots, raw, aligned in cases:
            with self.subTest(slots=slots):
                instructions = [
                    Instruction(Opcode.COPY, Variable(f"x{i}"), [Constant(i)])
                    for i in range(slots)
                ]
                frame = self.frame(instructions=instructions)
                self.assertEqual(frame.get_frame_size(), raw)
                self.assertEqual(frame.get_aligned_frame_size(), aligned)


class TestFasmExecutableStructure(unittest.TestCase):
    def test_correct_elf64_executable_header(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(0)])
            ])
        ]))
        self.assertIn("format ELF64 executable 3", lines)
        self.assertIn("entry _start", lines)

    def test_correct_executable_segment(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [])
        ]))
        self.assertIn("segment readable executable", lines)

    def test_correct_entry_point_calls_main(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [])
        ]))
        self.assertIn("_start:", lines)
        main_call = next(i for i, line in enumerate(lines) if line == "_start:")
        self.assertIn(
            "  call _mylang_fn_main",
            lines[main_call + 1:main_call + 3],
        )
        self.assertIn("  mov rax, 60", lines)
        self.assertIn("  syscall", lines)

    def test_writable_data_segment_when_globals_exist(self):
        lines = generate(IRProgram(
            globals=[IRGlobal(Variable("answer"), Constant(42))],
            functions=[IRFunction("main", [], INT, [])],
        ))
        self.assertIn("segment readable writeable", lines)

    def test_no_data_segment_when_globals_do_not_exist(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [])
        ]))
        self.assertNotIn("segment readable writeable", lines)

    def test_global_declarations_use_64_bit_storage(self):
        lines = generate(IRProgram(
            globals=[IRGlobal(Variable("answer"), Constant(42))],
            functions=[IRFunction("main", [], INT, [])],
        ))
        self.assertIn("_mylang_global_answer dq 42", lines)

    def test_multiple_functions_and_globals_are_generated(self):
        program = IRProgram(
            globals=[
                IRGlobal(Variable("a"), Constant(1)),
                IRGlobal(Variable("b"), Constant(2)),
            ],
            functions=[
                IRFunction("helper", [], NONE, []),
                IRFunction("main", [], INT, [
                    Instruction(Opcode.RETURN, None, [Constant(0)])
                ]),
            ],
        )
        lines = generate(program)
        self.assertIn("_mylang_fn_helper:", lines)
        self.assertIn("_mylang_fn_main:", lines)
        self.assertIn("_mylang_global_a dq 1", lines)
        self.assertIn("_mylang_global_b dq 2", lines)

    def test_missing_main_raises_compiler_error(self):
        with self.assertRaises(CompilerError):
            generate(IRProgram(functions=[
                IRFunction("helper", [], NONE, [])
            ]))

    def test_integer_main_passes_rax_to_exit_status(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [])
        ]))
        self.assertIn("  mov rdi, rax", lines)

    def test_none_main_exits_zero(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], NONE, [])
        ]))
        self.assertIn("  mov rdi, 0", lines)

    def test_invalid_main_return_type_is_rejected(self):
        class InvalidType:
            pass

        with self.assertRaises(CompilerError):
            generate(IRProgram(functions=[
                IRFunction("main", [], InvalidType(), [])
            ]))


class TestFasmFunctionsAndParameters(unittest.TestCase):
    def test_function_label_is_generated(self):
        lines = generate(IRProgram(functions=[
            IRFunction("worker", [], NONE, []),
            IRFunction("main", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(0)])
            ]),
        ]))
        self.assertIn("_mylang_fn_worker:", lines)

    def test_prologue_and_epilogue_are_generated(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], NONE, [])
        ]))
        self.assertIn("  push rbp", lines)
        self.assertIn("  mov rbp, rsp", lines)
        self.assertIn("  mov rsp, rbp", lines)
        self.assertIn("  pop rbp", lines)
        self.assertIn("  ret", lines)

    def test_empty_frame_has_no_sub_rsp(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(0)])
            ])
        ]))
        sub_rsp = [line for line in lines if line.startswith("  sub rsp,")]
        self.assertEqual(sub_rsp, [])

    def test_frame_allocation_is_aligned_to_16_bytes(self):
        instructions = [
            Instruction(Opcode.COPY, Variable(f"x{i}"), [Constant(i)])
            for i in range(3)
        ]
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, instructions)
        ]))
        self.assertIn("  sub rsp, 32", lines)

    def test_stack_is_restored_before_ret(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [
                Instruction(Opcode.COPY, Variable("x"), [Constant(42)]),
                Instruction(Opcode.RETURN, None, [Variable("x")]),
            ])
        ]))
        mov_rsp = lines.index("  mov rsp, rbp")
        pop_rbp = lines.index("  pop rbp")
        ret = lines.index("  ret", mov_rsp)
        self.assertLess(mov_rsp, pop_rbp)
        self.assertLess(pop_rbp, ret)
        self.assertEqual(lines[ret], "  ret")

    def test_return_does_not_bypass_epilogue(self):
        lines = generate(IRProgram(functions=[
            IRFunction("main", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(42)])
            ])
        ]))
        return_load = lines.index("  mov rax, 42")
        epilog = lines.index("  ;epilog")
        ret = next(i for i in range(epilog, len(lines)) if lines[i] == "  ret")
        self.assertLess(return_load, epilog)
        self.assertLess(epilog, ret)

    def test_generation_state_does_not_leak_between_functions(self):
        codegen = FasmCodegen(IRProgram(functions=[
            IRFunction("first", [], INT, [
                Instruction(Opcode.COPY, Variable("x"), [Constant(1)])
            ]),
            IRFunction("second", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(2)])
            ]),
            IRFunction("main", [], INT, [
                Instruction(Opcode.RETURN, None, [Constant(0)])
            ]),
        ]))
        codegen.generate()
        self.assertIsNone(codegen.current_frame)

    def test_zero_through_six_parameters_use_argument_registers(self):
        regs = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")
        for count in range(7):
            with self.subTest(count=count):
                parameters = [Variable(f"p{i}") for i in range(count)]
                fn = IRFunction("main", parameters, INT, [])
                codegen = FasmCodegen(IRProgram(functions=[fn]))
                codegen.generate()
                frame = StackFrame(fn)
                for index, parameter in enumerate(parameters):
                    offset = frame.get_offset(parameter)
                    self.assertIn(
                        f"  mov [rbp{offset:+d}], {regs[index]}",
                        codegen.lines,
                    )

    def test_more_than_six_parameters_raises_compiler_error(self):
        parameters = [Variable(f"p{i}") for i in range(7)]
        with self.assertRaises(CompilerError):
            generate(IRProgram(functions=[
                IRFunction("too_many", parameters, NONE, [])
            ]))

    def test_parameter_slots_do_not_overlap_local_slots(self):
        fn = IRFunction(
            "worker",
            [Variable("a"), Variable("b")],
            INT,
            [
                Instruction(Opcode.COPY, Variable("local"), [Constant(1)])
            ],
        )
        frame = StackFrame(fn)
        offsets = [
            frame.get_offset(Variable("a")),
            frame.get_offset(Variable("b")),
            frame.get_offset(Variable("local")),
        ]
        self.assertEqual(len(set(offsets)), 3)


class TestFasmOperandResolution(unittest.TestCase):
    def codegen_with_frame(self, fn: IRFunction, globals=None) -> FasmCodegen:
        codegen = FasmCodegen(IRProgram(
            globals=globals or [],
            functions=[fn],
        ))
        codegen.current_frame = StackFrame(fn)
        return codegen

    def test_positive_constant_resolves_to_literal(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        self.assertEqual(codegen.resolve_operand(Constant(42)), "42")

    def test_zero_constant_resolves_to_literal(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        self.assertEqual(codegen.resolve_operand(Constant(0)), "0")

    def test_negative_constant_resolves_to_literal(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        self.assertEqual(codegen.resolve_operand(Constant(-17)), "-17")

    def test_local_variable_resolves_to_negative_stack_offset(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.COPY, Variable("x"), [Constant(1)])
        ])
        codegen = self.codegen_with_frame(fn)
        result = codegen.resolve_operand(Variable("x"))
        self.assertRegex(result, r"\[rbp-[0-9]+\]")

    def test_parameter_resolves_to_stack_slot(self):
        fn = IRFunction("main", [Variable("p")], INT, [])
        codegen = self.codegen_with_frame(fn)
        self.assertRegex(codegen.resolve_operand(Variable("p")), r"\[rbp-[0-9]+\]")

    def test_temporary_resolves_to_stack_slot(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.ADD, Temporary(0), [Constant(1), Constant(2)])
        ])
        codegen = self.codegen_with_frame(fn)
        self.assertRegex(codegen.resolve_operand(Temporary(0)), r"\[rbp-[0-9]+\]")

    def test_global_variable_resolves_to_memory_name(self):
        fn = IRFunction("main", [], INT, [])
        codegen = self.codegen_with_frame(
            fn,
            globals=[IRGlobal(Variable("global"), Constant(42))],
        )
        self.assertEqual(
            codegen.resolve_operand(Variable("global")),
            "[_mylang_global_global]",
        )

    def test_unknown_variable_raises_compiler_error(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        with self.assertRaises(CompilerError):
            codegen.resolve_operand(Variable("missing"))

    def test_unknown_temporary_raises_compiler_error(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        with self.assertRaises(CompilerError):
            codegen.resolve_operand(Temporary(99))

    def test_invalid_operand_type_raises_compiler_error(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        with self.assertRaises(CompilerError):
            codegen.resolve_operand(object())

    def test_operand_resolution_without_active_stack_frame_raises(self):
        codegen = FasmCodegen(IRProgram(functions=[
            IRFunction("main", [], INT, [])
        ]))
        with self.assertRaises(CompilerError):
            codegen.resolve_operand(Variable("x"))

    def test_constant_cannot_be_store_destination(self):
        codegen = self.codegen_with_frame(IRFunction("main", [], INT, []))
        with self.assertRaises(CompilerError):
            codegen.store_operand(Constant(1), "rax")


class TestFasmInstructions(unittest.TestCase):
    def lines_for(self, instruction: Instruction, fn=None) -> list[str]:
        fn = fn or IRFunction("main", [], INT, [instruction])
        return generate(IRProgram(functions=[fn]))

    def test_copy_loads_source_before_storing_destination(self):
        lines = self.lines_for(Instruction(
            Opcode.COPY, Variable("x"), [Constant(42)]
        ))
        mov_rax = lines.index("  mov rax, 42")
        mov_destination = next(i for i, line in enumerate(lines)
                               if line.startswith("  mov [rbp") and line.endswith(", rax"))
        self.assertLess(mov_rax, mov_destination)

    def test_copy_uses_source_variable(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.COPY, Variable("x"), [Constant(1)]),
            Instruction(Opcode.COPY, Variable("y"), [Variable("x")]),
        ])
        lines = generate(IRProgram(functions=[fn]))
        self.assertIn("  mov rax, [rbp-8]", lines)
        self.assertIn("  mov [rbp-16], rax", lines)

    def test_add_emits_add_with_distinct_operands(self):
        lines = self.lines_for(Instruction(
            Opcode.ADD, Temporary(0), [Constant(10), Constant(5)]
        ))
        self.assertIn("  mov rax, 10", lines)
        self.assertIn("  mov rcx, 5", lines)
        self.assertIn("  add rax, rcx", lines)

    def test_sub_emits_subtraction_with_correct_order(self):
        lines = self.lines_for(Instruction(
            Opcode.SUB, Temporary(0), [Constant(10), Constant(3)]
        ))
        self.assertIn("  mov rax, 10", lines)
        self.assertIn("  mov rcx, 3", lines)
        self.assertIn("  sub rax, rcx", lines)

    def test_multiply_emits_imul(self):
        lines = self.lines_for(Instruction(
            Opcode.MUL, Temporary(0), [Constant(6), Constant(7)]
        ))
        self.assertIn("  imul rax, rcx", lines)

    def test_division_emits_cqo_and_signed_idiv(self):
        lines = self.lines_for(Instruction(
            Opcode.DIV, Temporary(0), [Constant(17), Constant(5)]
        ))
        cqo = lines.index("  cqo")
        idiv = lines.index("  idiv rcx")
        self.assertLess(cqo, idiv)

    def test_arithmetic_results_are_stored_in_destination(self):
        for opcode, mnemonic in (
            (Opcode.ADD, "add"),
            (Opcode.SUB, "sub"),
            (Opcode.MUL, "imul"),
            (Opcode.DIV, "idiv"),
        ):
            with self.subTest(opcode=opcode):
                lines = self.lines_for(Instruction(
                    opcode, Temporary(0), [Constant(10), Constant(5)]
                ))
                self.assertTrue(any(
                    line.startswith("  mov [rbp") and line.endswith(", rax")
                    for line in lines
                ))

    def test_left_operand_is_not_loaded_twice(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.ADD, Temporary(0), [
                Variable("left"), Variable("right")
            ]),
        ])
        fn.instructions.insert(
            0,
            Instruction(Opcode.COPY, Variable("left"), [Constant(10)]),
        )
        fn.instructions.insert(
            1,
            Instruction(Opcode.COPY, Variable("right"), [Constant(5)]),
        )
        codegen = FasmCodegen(IRProgram(functions=[fn]))
        codegen.current_frame = StackFrame(fn)
        codegen.generate_instruction(fn.instructions[2])
        rax_lines = [line for line in codegen.lines if line.startswith("  mov rax,")]
        self.assertEqual(len(rax_lines), 1)

    def test_integer_return_places_value_in_rax(self):
        lines = self.lines_for(Instruction(
            Opcode.RETURN, None, [Constant(42)]
        ))
        self.assertIn("  mov rax, 42", lines)

    def test_void_return_preserves_epilogue(self):
        lines = self.lines_for(Instruction(Opcode.RETURN, None, []))
        self.assertIn("  ;epilog", lines)
        self.assertIn("  mov rsp, rbp", lines)
        self.assertIn("  ret", lines)

    def test_unsupported_opcode_raises_compiler_error(self):
        class Unsupported:
            pass

        instruction = Instruction(Unsupported(), None, [])
        codegen = FasmCodegen(IRProgram(functions=[
            IRFunction("main", [], INT, [instruction])
        ]))
        with self.assertRaises(CompilerError):
            codegen.generate_instruction(instruction)

    def test_missing_copy_destination_raises(self):
        codegen = FasmCodegen(IRProgram())
        with self.assertRaises(CompilerError):
            codegen.generate_copy(Instruction(Opcode.COPY, None, [Constant(1)]))

    def test_missing_binary_destination_raises(self):
        codegen = FasmCodegen(IRProgram())
        for opcode in (Opcode.ADD, Opcode.SUB, Opcode.MUL, Opcode.DIV):
            with self.subTest(opcode=opcode):
                instruction = Instruction(opcode, None, [Constant(1), Constant(2)])
                with self.assertRaises(CompilerError):
                    codegen.generate_instruction(instruction)

    def test_copy_requires_exactly_one_operand(self):
        codegen = FasmCodegen(IRProgram())
        with self.assertRaises(CompilerError):
            codegen.generate_copy(Instruction(Opcode.COPY, Temporary(0), []))
        with self.assertRaises(CompilerError):
            codegen.generate_copy(Instruction(
                Opcode.COPY, Temporary(0), [Constant(1), Constant(2)]
            ))

    def test_binary_operations_require_exactly_two_operands(self):
        codegen = FasmCodegen(IRProgram())
        for opcode in (Opcode.ADD, Opcode.SUB, Opcode.MUL, Opcode.DIV):
            for operands in ([], [Constant(1)], [
                Constant(1), Constant(2), Constant(3)
            ]):
                with self.subTest(opcode=opcode, operands=len(operands)):
                    instruction = Instruction(opcode, Temporary(0), operands)
                    with self.assertRaises(CompilerError):
                        codegen.generate_instruction(instruction)

    def test_return_rejects_multiple_operands(self):
        codegen = FasmCodegen(IRProgram())
        instruction = Instruction(
            Opcode.RETURN, None, [Constant(1), Constant(2)]
        )
        with self.assertRaises(CompilerError):
            codegen.generate_return(instruction)

    def test_return_rejects_destination(self):
        codegen = FasmCodegen(IRProgram())
        instruction = Instruction(
            Opcode.RETURN, Variable("x"), [Constant(1)]
        )
        with self.assertRaises(CompilerError):
            codegen.generate_return(instruction)

    def test_unallocated_variable_reference_raises(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.RETURN, None, [Variable("missing")])
        ])
        codegen = FasmCodegen(IRProgram(functions=[fn]))
        codegen.current_frame = StackFrame(fn)
        with self.assertRaises(CompilerError):
            codegen.generate_instruction(fn.instructions[0])

    def test_unallocated_temporary_reference_raises(self):
        fn = IRFunction("main", [], INT, [
            Instruction(Opcode.RETURN, None, [Temporary(99)])
        ])
        codegen = FasmCodegen(IRProgram(functions=[fn]))
        codegen.current_frame = StackFrame(fn)
        with self.assertRaises(CompilerError):
            codegen.generate_instruction(fn.instructions[0])


class TestFasmCallGeneration(unittest.TestCase):
    def codegen_with_frame(self, fn: IRFunction, globals=None) -> FasmCodegen:
        codegen = FasmCodegen(
            IRProgram(globals=globals or [], functions=[fn])
        )
        codegen.current_frame = StackFrame(fn)
        return codegen

    def test_calls_load_zero_one_multiple_and_six_arguments_in_register_order(self):
        registers = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")
        for count in (0, 1, 3, 6):
            with self.subTest(argument_count=count):
                operands = [Constant(value) for value in (71, 23, 49, 8, 37, 16)[:count]]
                instruction = Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    operands,
                    callee=f"target_{count}",
                )
                fn = IRFunction("caller", [], INT, [instruction])
                codegen = self.codegen_with_frame(fn)

                codegen.generate_instruction(instruction)

                expected = [
                    f"  mov {register}, {operand.value}"
                    for register, operand in zip(registers, operands)
                ]
                expected.extend([
                    f"  call _mylang_fn_target_{count}",
                    "  mov [rbp-8], rax",
                ])
                self.assertEqual(codegen.lines, expected)
                self.assertIsInstance(instruction.destination, Temporary)
                self.assertNotIn("  push rbp", codegen.lines)
                self.assertNotIn("  ret", codegen.lines)

    def test_mixed_call_operands_resolve_to_their_stack_and_global_addresses(self):
        global_variable = Variable("shared")
        parameter = Variable("parameter")
        local = Variable("local")
        arithmetic_result = Temporary(0)
        first_call_result = Temporary(1)
        call_destination = Temporary(2)
        worker = IRFunction(
            "worker",
            [parameter],
            INT,
            [
                Instruction(Opcode.COPY, local, [Constant(53)]),
                Instruction(
                    Opcode.ADD,
                    arithmetic_result,
                    [Constant(7), Constant(4)],
                ),
                Instruction(
                    Opcode.CALL,
                    first_call_result,
                    [Constant(29)],
                    callee="seed",
                ),
                Instruction(
                    Opcode.CALL,
                    call_destination,
                    [
                        local,
                        global_variable,
                        parameter,
                        arithmetic_result,
                        first_call_result,
                        Constant(11),
                    ],
                    callee="consume",
                ),
                Instruction(Opcode.RETURN, None, [call_destination]),
            ],
        )
        program = IRProgram(
            globals=[IRGlobal(global_variable, Constant(61))],
            functions=[
                worker,
                IRFunction("main", [], INT, [
                    Instruction(Opcode.RETURN, None, [Constant(0)])
                ]),
            ],
        )
        lines = generate(program)
        consume_call = lines.index("  call _mylang_fn_consume")

        self.assertEqual(
            lines[consume_call - 6:consume_call],
            [
                "  mov rdi, [rbp-16]",
                "  mov rsi, [_mylang_global_shared]",
                "  mov rdx, [rbp-8]",
                "  mov rcx, [rbp-24]",
                "  mov r8, [rbp-32]",
                "  mov r9, 11",
            ],
        )
        self.assertEqual(lines[consume_call + 1], "  mov [rbp-40], rax")
        seed_call = lines.index("  call _mylang_fn_seed")
        self.assertEqual(lines[seed_call + 1], "  mov [rbp-32], rax")
        self.assertLess(seed_call + 1, consume_call - 2)

    def test_variable_call_destination_is_stored_and_reloaded_from_same_slot(self):
        destination = Variable("result")
        instruction = Instruction(
            Opcode.CALL,
            destination,
            [],
            callee="fetch",
        )
        fn = IRFunction(
            "main",
            [],
            INT,
            [
                instruction,
                Instruction(Opcode.RETURN, None, [destination]),
            ],
        )

        lines = generate(IRProgram(functions=[fn]))
        call = lines.index("  call _mylang_fn_fetch")
        self.assertEqual(
            lines[call + 1:call + 3],
            ["  mov [rbp-8], rax", "  mov rax, [rbp-8]"],
        )

    def test_call_frame_is_aligned_before_call_for_odd_and_even_slot_counts(self):
        for slots in (1, 2, 3):
            with self.subTest(slots=slots):
                instructions = [
                    Instruction(
                        Opcode.COPY,
                        Variable(f"local_{index}"),
                        [Constant(index)],
                    )
                    for index in range(slots - 1)
                ]
                instructions.extend([
                    Instruction(
                        Opcode.CALL,
                        Temporary(0),
                        [],
                        callee="callee",
                    ),
                    Instruction(Opcode.RETURN, None, [Temporary(0)]),
                ])
                fn = IRFunction("main", [], INT, instructions)
                frame = StackFrame(fn)
                lines = generate(IRProgram(functions=[fn]))
                call = lines.index("  call _mylang_fn_callee")

                self.assertEqual(frame.get_frame_size(), slots * 8)
                self.assertEqual(frame.get_aligned_frame_size() % 16, 0)
                self.assertLess(lines.index("  push rbp"), call)
                self.assertLess(lines.index("  mov rbp, rsp"), call)
                if frame.get_aligned_frame_size():
                    self.assertLess(
                        lines.index(
                            f"  sub rsp, {frame.get_aligned_frame_size()}"
                        ),
                        call,
                    )

    def test_call_validation_rejects_missing_callee_destination_and_excess_arguments(self):
        codegen = FasmCodegen(IRProgram())
        with self.assertRaisesRegex(CompilerError, "No function to call"):
            codegen.generate_call(
                Instruction(Opcode.CALL, Temporary(0), [])
            )
        with self.assertRaisesRegex(CompilerError, "No destination"):
            codegen.generate_call(
                Instruction(Opcode.CALL, None, [], callee="target")
            )
        with self.assertRaisesRegex(CompilerError, "more than 6 parameters"):
            codegen.generate_call(
                Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    [Constant(index) for index in range(7)],
                    callee="target",
                )
            )

    def test_call_validation_rejects_unresolved_arguments_and_invalid_destinations(self):
        fn = IRFunction("caller", [], INT, [])
        codegen = self.codegen_with_frame(fn)
        with self.assertRaisesRegex(CompilerError, "Unable to resolve operand"):
            codegen.generate_call(
                Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    [Variable("missing")],
                    callee="target",
                )
            )
        with self.assertRaisesRegex(CompilerError, "Invalid store destination"):
            codegen.generate_call(
                Instruction(
                    Opcode.CALL,
                    Constant(1),
                    [],
                    callee="target",
                )
            )

    def test_valid_stack_destination_requires_an_active_function(self):
        codegen = FasmCodegen(IRProgram())
        with self.assertRaisesRegex(CompilerError, "No active stack frame"):
            codegen.generate_call(
                Instruction(
                    Opcode.CALL,
                    Temporary(0),
                    [],
                    callee="target",
                )
            )


def checked_exit_status(returncode: int) -> int:
    if returncode < 0:
        raise AssertionError(
            f"Native program terminated by signal {-returncode}"
        )
    return returncode


class TestNativeExitStatus(unittest.TestCase):
    def test_normal_exit_status_is_preserved(self):
        for status in (0, 1, 42, 245, 255):
            with self.subTest(status=status):
                self.assertEqual(checked_exit_status(status), status)

    def test_signal_termination_is_rejected(self):
        for signal_number in (8, 9, 11):
            with self.subTest(signal=signal_number):
                with self.assertRaisesRegex(
                    AssertionError, f"terminated by signal {signal_number}"
                ):
                    checked_exit_status(-signal_number)


@unittest.skipUnless(
    shutil.which("fasm") is not None,
    "FASM is unavailable",
)
@unittest.skipUnless(
    sys.platform.startswith("linux") and platform.machine() in ("x86_64", "AMD64"),
    "native execution requires Linux x86-64",
)
class TestNativeExecution(unittest.TestCase):
    def compile_and_run(self, source: str) -> int:
        ir = compile_source(source)
        lines = FasmCodegen(ir).generate()
        with tempfile.TemporaryDirectory(prefix="mylang-test-") as tmp:
            tmp_path = Path(tmp)
            asm_path = tmp_path / "program.asm"
            exe_path = tmp_path / "program"
            asm_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            assembler = subprocess.run(
                ["fasm", str(asm_path), str(exe_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if assembler.returncode != 0:
                self.fail(
                    "FASM assembly failed "
                    f"(return code {assembler.returncode}):\n"
                    f"{assembler.stdout}\n{assembler.stderr}"
                )
            exe_path.chmod(exe_path.stat().st_mode | 0o100)

            executed = subprocess.run(
                [str(exe_path)],
                capture_output=True,
                timeout=10,
            )
            return checked_exit_status(executed.returncode)

    def integer_main(self, expression: str) -> str:
        return f"fn main() -> int {{ return {expression} }}"

    def test_constant_return(self):
        self.assertEqual(self.compile_and_run(
            self.integer_main("42")
        ), 42)

    def test_local_variable(self):
        self.assertEqual(self.compile_and_run(
            "fn main() -> int { int x = 42 return x }"
        ), 42)

    def test_variable_copying(self):
        self.assertEqual(self.compile_and_run(
            "fn main() -> int { int x = 42 int y = x return y }"
        ), 42)

    def test_global_variable(self):
        self.assertEqual(self.compile_and_run(
            "int global_value = 42 " + self.integer_main("global_value")
        ), 42)

    def test_arithmetic_table(self):
        cases = (
            ("10 + 5", 15),
            ("10 - 3", 7),
            ("6 * 7", 42),
            ("17 / 5", 3),
            ("10 + 5 * 2", 20),
            ("(10 + 5) * 2", 30),
            ("20 - 4 - 3", 13),
            ("((0 - 17) / 5) + 10", 7),
            ("(17 / (0 - 5)) + 10", 7),
            ("(0 - 17) / (0 - 5)", 3),
            ("0 / 5", 0),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assertEqual(
                    self.compile_and_run(self.integer_main(expression)),
                    expected,
                )

    def test_negative_return_wraps_to_eight_bits(self):
        self.assertEqual(self.compile_and_run(
            self.integer_main("0 - 1")
        ), 255)

    def test_large_return_wraps_to_eight_bits(self):
        self.assertEqual(self.compile_and_run(
            self.integer_main("257")
        ), 1)

    def test_void_main(self):
        self.assertEqual(self.compile_and_run(
            "fn main() -> none {}"
        ), 0)

    def test_multiple_global_declarations(self):
        self.assertEqual(self.compile_and_run(
            "int a = 10 int b = 20 int c = 12 "
            + self.integer_main("c")
        ), 12)

    def test_compile_time_global_arithmetic(self):
        self.assertEqual(self.compile_and_run(
            "int answer = 6 * 7 " + self.integer_main("answer")
        ), 42)

    def test_global_to_global_initialization(self):
        self.assertEqual(self.compile_and_run(
            "int base = 40 int answer = base + 2 "
            + self.integer_main("answer")
        ), 42)

    def test_global_and_local_shadowing(self):
        self.assertEqual(self.compile_and_run(
            "int value = 10 "
            "fn main() -> int { int value = 42 return value }"
        ), 42)

    def test_deeply_nested_arithmetic_expression(self):
        expression = "((((1 + 2) * 3) - 4) * 5) + 6"
        self.assertEqual(self.compile_and_run(
            self.integer_main(expression)
        ), 31)

    def test_multiple_function_declarations(self):
        self.assertEqual(self.compile_and_run(
            "fn helper() -> int { return 99 } "
            "fn other() -> none { return } "
            + self.integer_main("42")
        ), 42)

    def test_function_named_rax_compiles_and_executes(self):
        source = (
            "fn rax() -> int { return 47 } "
            "fn main() -> int { return rax() }"
        )
        self.assertEqual(self.compile_and_run(source), 47)

    def test_function_named_start_does_not_conflict_with_entry_point(self):
        source = (
            "fn _start() -> int { return 38 } "
            "fn main() -> int { return _start() }"
        )
        self.assertEqual(self.compile_and_run(source), 38)

    def test_global_and_function_labels_remain_distinct_after_lowering(self):
        source = (
            "int global = 10 "
            "fn global_0() -> int { return 32 } "
            "fn main() -> int { return global + global_0() }"
        )
        self.assertEqual(self.compile_and_run(source), 42)

    def test_compile_time_and_runtime_signed_division_consistency(self):
        compiled = self.compile_and_run(
            "int compiled = (0 - 17) / 5 "
            + self.integer_main("compiled + 10")
        )
        runtime = self.compile_and_run(
            self.integer_main("((0 - 17) / 5) + 10")
        )
        self.assertEqual(compiled, runtime)
        self.assertEqual(compiled, 7)

    def test_zero_argument_function_call(self):
        source = (
            "fn answer() -> int { return 42 } "
            "fn main() -> int { return answer() }"
        )
        self.assertEqual(self.compile_and_run(source), 42)

    def test_one_argument_function_call(self):
        source = (
            "fn increase(int value) -> int { return value + 9 } "
            "fn main() -> int { return increase(32) }"
        )
        self.assertEqual(self.compile_and_run(source), 41)

    def test_two_argument_subtraction_preserves_argument_order(self):
        source = (
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn main() -> int { return subtract(69, 10) }"
        )
        self.assertEqual(self.compile_and_run(source), 59)

    def test_six_argument_call_uses_all_argument_registers(self):
        source = (
            "fn weighted(int a, int b, int c, int d, int e, int f) -> int { "
            "return a + b * 2 + c * 3 + d * 4 + e * 5 + f * 6 "
            "} "
            "fn main() -> int { return weighted(1, 2, 3, 4, 5, 6) }"
        )
        self.assertEqual(self.compile_and_run(source), 91)

    def test_local_and_global_arguments_survive_calling_function(self):
        source = (
            "int global = 10 "
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn main() -> int { "
            "int local = 69 int saved = 40 "
            "int result = subtract(local, global) "
            "return saved + result + local - 69 "
            "}"
        )
        self.assertEqual(self.compile_and_run(source), 99)

    def test_arithmetic_expressions_are_evaluated_as_call_arguments(self):
        source = (
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn main() -> int { return subtract(100 - 31, 7 * 3) }"
        )
        self.assertEqual(self.compile_and_run(source), 48)

    def test_nested_function_calls_preserve_inner_results(self):
        source = (
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn main() -> int { return subtract(20, subtract(9, 4)) }"
        )
        self.assertEqual(self.compile_and_run(source), 15)

    def test_multiple_sequential_calls_to_different_functions(self):
        source = (
            "fn add(int a, int b) -> int { return a + b } "
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn main() -> int { "
            "int first = add(19, 2) "
            "int second = subtract(50, 13) "
            "return first + second "
            "}"
        )
        self.assertEqual(self.compile_and_run(source), 58)

    def test_arithmetic_expression_can_contain_multiple_function_calls(self):
        source = (
            "fn base() -> int { return 11 } "
            "fn scale() -> int { return 7 } "
            "fn offset() -> int { return 2 } "
            "fn main() -> int { return base() + scale() * 3 - offset() }"
        )
        self.assertEqual(self.compile_and_run(source), 30)

    def test_function_can_call_another_function_with_its_parameters(self):
        source = (
            "fn subtract(int a, int b) -> int { return a - b } "
            "fn outer(int left, int right) -> int { "
            "return subtract(left, right) "
            "} "
            "fn main() -> int { return outer(64, 5) }"
        )
        self.assertEqual(self.compile_and_run(source), 59)

    def test_signed_arithmetic_and_division_inside_called_function(self):
        source = (
            "fn calculate(int left, int right) -> int { "
            "return (left - right) / 5 "
            "} "
            "fn main() -> int { return calculate(3, 20) }"
        )
        self.assertEqual(self.compile_and_run(source), 253)

    def test_none_main_can_call_function_in_local_initializer(self):
        source = (
            "fn answer() -> int { return 73 } "
            "fn main() -> none { int ignored = answer() }"
        )
        self.assertEqual(self.compile_and_run(source), 0)

    def test_specific_global_local_regression(self):
        source = """
        int base = 10

        fn main() -> int {
            int x = base + 5
            int y = x * (base - 2)
            int z = y / 4
            return z - 3
        }
        """
        self.assertEqual(self.compile_and_run(source), 27)


if __name__ == "__main__":
    unittest.main()
