from pathlib import Path
import shutil

from argparser.argparser import get_args, run_tests
from lexer.lexer import Lexer
from parser.parser import Parser
from semantics.analyzer import Analyzer
from lower.lower import Lower
from printer.ir import IRPrinter
from codegen.fasm_codegen import FasmCodegen
from assembler.fasm import assemble


def main():
    args = get_args()

    if args.test:
        run_tests()

    build_dir = Path("build")

    if build_dir.exists():
        print("Cleaned up build directory")
        shutil.rmtree(build_dir)

    for file in args.files:
        tokens = Lexer(file.read_text()).tokenize()
        ast = Parser(tokens).parse()
        ast = Analyzer(ast).analyze()
        ir = Lower(ast).lower()

        out_lines = FasmCodegen(ir).generate()

        asm_path = Path("build/asm") / f"{file.stem}.asm"
        bin_path = Path("build/bin") / file.stem

        asm_path.parent.mkdir(parents=True, exist_ok=True)
        asm_path.write_text(
            "\n".join(out_lines) + "\n",
            encoding="utf-8"
        )

        assemble(asm_path, bin_path)

        print(f"Compiled {file} -> {bin_path}")


if __name__ == "__main__":
    main()