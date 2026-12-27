import unittest

from codegen.fasm_emitter import FasmEmitter


class TestFasmEmitter(unittest.TestCase):
    def test_new_emitter_has_no_lines(self):
        self.assertEqual(FasmEmitter().lines, [])

    def test_emitter_instances_keep_independent_line_state(self):
        first = FasmEmitter()
        second = FasmEmitter()

        first.emit("first")
        second.emit("second")

        self.assertEqual(first.lines, ["first"])
        self.assertEqual(second.lines, ["second"])

    def test_emit_preserves_contents_and_insertion_order(self):
        emitter = FasmEmitter()
        lines = (
            "; comment",
            "format ELF64 executable 3",
            "",
            "  instruction with  spacing  ",
        )

        for line in lines:
            emitter.emit(line)

        self.assertEqual(emitter.lines, list(lines))

    def test_define_function_main_uses_function_prefix(self):
        emitter = FasmEmitter()

        emitter.define_function("main")

        self.assertEqual(emitter.lines, ["_mylang_fn_main:"])

    def test_define_function_worker_uses_function_prefix(self):
        emitter = FasmEmitter()

        emitter.define_function("worker")

        self.assertEqual(emitter.lines, ["_mylang_fn_worker:"])

    def test_function_names_with_underscores_and_digits_are_deterministic(self):
        emitter = FasmEmitter()

        emitter.define_function("work_unit_27")
        emitter.define_function("work_unit_27")

        self.assertEqual(
            emitter.lines,
            ["_mylang_fn_work_unit_27:", "_mylang_fn_work_unit_27:"],
        )

    def test_reserved_assembly_names_are_mangled_as_function_labels(self):
        emitter = FasmEmitter()
        names = ("add", "mov", "ret", "rax")

        for name in names:
            with self.subTest(name=name):
                emitter.define_function(name)

        self.assertEqual(
            emitter.lines,
            [
                "_mylang_fn_add:",
                "_mylang_fn_mov:",
                "_mylang_fn_ret:",
                "_mylang_fn_rax:",
            ],
        )

    def test_function_named_start_does_not_use_entry_point_label(self):
        emitter = FasmEmitter()

        emitter.define_function("_start")

        self.assertEqual(emitter.lines, ["_mylang_fn__start:"])
        self.assertNotEqual(emitter.lines[0], "_start:")

    def test_call_main_uses_function_prefix(self):
        emitter = FasmEmitter()

        emitter.call("main")

        self.assertEqual(emitter.lines, ["  call _mylang_fn_main"])

    def test_calls_to_different_functions_use_distinct_mangled_targets(self):
        emitter = FasmEmitter()

        emitter.call("first")
        emitter.call("second")

        self.assertEqual(
            emitter.lines,
            ["  call _mylang_fn_first", "  call _mylang_fn_second"],
        )

    def test_repeated_calls_match_their_function_definition(self):
        emitter = FasmEmitter()

        emitter.define_function("worker")
        emitter.call("worker")
        emitter.call("worker")

        self.assertEqual(
            emitter.lines,
            [
                "_mylang_fn_worker:",
                "  call _mylang_fn_worker",
                "  call _mylang_fn_worker",
            ],
        )

    def test_call_emits_only_the_call_instruction(self):
        emitter = FasmEmitter()

        emitter.call("target")

        self.assertEqual(emitter.lines, ["  call _mylang_fn_target"])

    def test_define_global_base_uses_global_prefix(self):
        emitter = FasmEmitter()

        emitter.define_global("base", 10)

        self.assertEqual(emitter.lines, ["_mylang_global_base dq 10"])

    def test_global_definitions_preserve_signed_values(self):
        values = (
            ("zero", 0),
            ("positive", 91),
            ("negative", -37),
            ("minimum", -(2**63)),
            ("maximum", 2**63 - 1),
        )

        for name, value in values:
            with self.subTest(name=name, value=value):
                emitter = FasmEmitter()

                emitter.define_global(name, value)

                self.assertEqual(
                    emitter.lines,
                    [f"_mylang_global_{name} dq {value}"],
                )

    def test_multiple_global_definitions_preserve_order_and_values(self):
        emitter = FasmEmitter()

        emitter.define_global("first", -12)
        emitter.define_global("second_4", 0)
        emitter.define_global("third", 203)

        self.assertEqual(
            emitter.lines,
            [
                "_mylang_global_first dq -12",
                "_mylang_global_second_4 dq 0",
                "_mylang_global_third dq 203",
            ],
        )

    def test_global_names_with_underscores_and_digits_are_preserved(self):
        emitter = FasmEmitter()

        emitter.define_global("counter_value_29", 64)

        self.assertEqual(
            emitter.lines,
            ["_mylang_global_counter_value_29 dq 64"],
        )

    def test_global_address_matches_definition_and_resolution_adds_no_lines(self):
        emitter = FasmEmitter()

        emitter.define_global("base", 10)
        before_resolution = list(emitter.lines)

        first_address = emitter.global_address("base")
        second_address = emitter.global_address("base")

        self.assertEqual(first_address, "[_mylang_global_base]")
        self.assertEqual(second_address, first_address)
        self.assertEqual(emitter.lines, before_resolution)
        self.assertEqual(
            emitter.lines,
            ["_mylang_global_base dq 10"],
        )

    def test_function_and_global_with_same_input_name_use_distinct_labels(self):
        emitter = FasmEmitter()

        emitter.define_function("shared")
        emitter.define_global("shared", 23)

        self.assertEqual(
            emitter.lines,
            ["_mylang_fn_shared:", "_mylang_global_shared dq 23"],
        )

    def test_mangled_looking_names_remain_in_separate_namespaces(self):
        emitter = FasmEmitter()

        emitter.define_function("_mylang_global_base")
        emitter.define_global("_mylang_fn_main", 7)
        emitter.define_function("_start")
        emitter.define_global("_start", 8)

        self.assertEqual(
            emitter.lines,
            [
                "_mylang_fn__mylang_global_base:",
                "_mylang_global__mylang_fn_main dq 7",
                "_mylang_fn__start:",
                "_mylang_global__start dq 8",
            ],
        )
        self.assertNotIn("_start:", emitter.lines)

    def test_mov_formats_register_immediate_and_memory_operands(self):
        emitter = FasmEmitter()
        movements = (
            ("rax", "rdi", "  mov rax, rdi"),
            ("rsi", "37", "  mov rsi, 37"),
            ("r8", "[rbp-16]", "  mov r8, [rbp-16]"),
            ("[rbp-8]", "rcx", "  mov [rbp-8], rcx"),
            ("rdx", "[_mylang_global_count]", "  mov rdx, [_mylang_global_count]"),
            ("[_mylang_global_total]", "rax", "  mov [_mylang_global_total], rax"),
        )

        for destination, source, expected in movements:
            with self.subTest(destination=destination, source=source):
                emitter.mov(destination, source)

        self.assertEqual(emitter.lines, [expected for _, _, expected in movements])

    def test_mixed_emission_methods_keep_labels_and_instruction_order(self):
        emitter = FasmEmitter()

        emitter.emit("format ELF64 executable 3")
        emitter.emit("")
        emitter.define_function("main")
        emitter.mov("rdi", "42")
        emitter.call("worker")
        emitter.emit("  ret")
        emitter.emit("")
        emitter.define_function("worker")
        emitter.mov("rax", "rdi")
        emitter.emit("  ret")
        emitter.define_global("result", 42)

        self.assertEqual(
            emitter.lines,
            [
                "format ELF64 executable 3",
                "",
                "_mylang_fn_main:",
                "  mov rdi, 42",
                "  call _mylang_fn_worker",
                "  ret",
                "",
                "_mylang_fn_worker:",
                "  mov rax, rdi",
                "  ret",
                "_mylang_global_result dq 42",
            ],
        )


if __name__ == "__main__":
    unittest.main()
