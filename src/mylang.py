from pathlib import Path

from argparser.argparser import get_args
from argparser.argparser import run_tests

from parser.ast import ASTNode
from lexer.lexer import Lexer
from parser.parser import Parser


def main():
    args = get_args()
    if args.test:
        run_tests()

    files: list[Path] = args.files

    file_map: dict[Path, ASTNode] = {}

    for file in files:
        tokens = Lexer(file.read_text()).tokenize()
        file_map[file] = Parser(tokens).parse()

    for file in file_map.keys():
        print(file_map[file].pretty())




    
    


if __name__ == "__main__":
    main()