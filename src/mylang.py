from pathlib import Path

from argparser.argparser import get_args
from argparser.argparser import run_tests

from parser.ast import ASTNode
from lexer.lexer import Lexer
from parser.parser import Parser
from semantics.analyzer import Analyzer
from lower.lower import Lower
from lower.types import IRProgram
from printer.ir import IRPrinter


def main():
    args = get_args()
    if args.test:
        run_tests()

    files: list[Path] = args.files

    file_map: dict[Path, ASTNode] = {}
    IR_program_map: dict[Path, IRProgram] = {}

    for file in files:
        tokens = Lexer(file.read_text()).tokenize()
        file_map[file] = Parser(tokens).parse()
        file_map[file] = Analyzer(file_map[file]).analyze()
        IR_program_map[file] = Lower(file_map[file]).lower()
        IRPrinter(IR_program_map[file]).print()




    for file in file_map.keys():
        print(file_map[file].pretty())

if __name__ == "__main__":
    main()