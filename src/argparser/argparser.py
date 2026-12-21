import argparse
import sys
import unittest
from pathlib import Path

def valid_extension(ext: str) -> str:
    def validator(filename: str) -> Path:
        file = Path(filename)

        if file.suffix != ext:
            raise argparse.ArgumentTypeError(
                f"Invalid Extension: {file.suffix}, Expected: .my"
            )
        
        if not file.exists():
            raise argparse.ArgumentTypeError(
                f"Provided file {str(file)} does not exist."
            )
        
        return file

    return validator

def run_tests() -> None:
    src_dir = str(Path(__file__).resolve().parent.parent)
    print(src_dir)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=src_dir,
        pattern="test*.py",
        top_level_dir=src_dir,
    )

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)



def get_args():
    parser = argparse.ArgumentParser(
                usage="python3 mylang.py -o <output_file> [filename.my]",
                description="A compiler for mylang (a language developed by me for learning purposes)")
    
    parser.add_argument("files", type=valid_extension(".my"), nargs="*", help="Files to compile into output")
    parser.add_argument("-o", "--output", type=str, help="Name of the output file", default="main")

    parser.add_argument(
        "--test", 
        action="store_true", 
        help="Run the compiler unit test suite and exit",
    )

    args = parser.parse_args()

    # Enforce at least one input file during normal compilation
    if not args.test and not args.files:
        parser.error("The following arguments are required: files")

    return args
        
