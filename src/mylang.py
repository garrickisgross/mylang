from pathlib import Path

from argparser.argparser import get_args
from argparser.argparser import run_tests

from lexer.lexer import Lexer
from lexer.tokens import Token


def main():
    args = get_args()
    if args.test:
        run_tests()

    files: list[Path] = args.files

    file_map: dict[Path, list[Token]] = {}

    for file in files:
        tokens = Lexer(file.read_text()).tokenize()
        file_map[file] = tokens

    print(file_map)




    
    


if __name__ == "__main__":
    main()