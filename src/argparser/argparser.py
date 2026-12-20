import argparse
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



def get_args():
    parser = argparse.ArgumentParser(
                usage="python3 mylang.py -o <output_file> <input_file> <input_file> ...",
                description="A compiler for mylang (a language developed by me for learning purposes)")
    
    parser.add_argument("files", type=valid_extension(".my"), nargs="+", help="Files to compile into output")
    parser.add_argument("-o", "--output", type=str, help="Name of the output file", default="main")

    return parser.parse_args()
        
