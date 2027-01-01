# Mylang: a simple language 

## Example supported program

```
fn subtract(int a, int b) -> int {
    return a - b
}

int x = 69

fn main() -> int {
    return subtract(x, subtract(20, 10))
}
```

## Current Language Spec
```
program = { declaration | function }

function = "fn" identifier "(" [ parameters ] ")" "->" return_type block

parameters = parameter { "," parameter }

parameter = type identifier

block = "{" { statement } "}"

statement = declaration | return_statement

expression = term { ("+" | "-") term } 

term = factor { ("*" | "/") factor } 

factor = function_call | identifier | number | "(" expression ")"

function_call = identifier "(" [arguments] ")"

arguments = expression { "," expression }

declaration = type identifier "=" expression

return_statement = "return" [ expression ]

return_type = type | "none"

type = "int" | "bool"

identifier = (letter | "_") { letter | digit | "_"}

number = digit { digit }

letter = "a"..."z" | "A"..."Z"

digit = "0"..."9"
```

## Dependencies

The compiler requires Python 3 and the FASM command-line assembler (`fasm`) on your `PATH`. It generates ELF64 executables for Linux.

Install FASM using your distribution's package manager:

```bash
# Debian / Ubuntu
sudo apt update
sudo apt install fasm

# Fedora
sudo dnf install fasm

# Arch Linux
sudo pacman -S fasm
```

For other distributions, see the [official FASM downloads](https://flatassembler.net/download.php). Confirm that `fasm` is available:

```bash
command -v fasm
```

From the repository root, compile the example program:

```bash
python3 src/mylang.py testfiles/main.my
```

This writes the assembly to `build/asm/main.asm` and the executable to `build/bin/main`.

## Current Semantic Limitations

- Global variables must be declared before they are referenced.
- Shadowing is permitted, but redeclaration within the same scope is prohibited.
- Function parameters and local variables share a scope.
- Unreachable statements are permitted but still semantically validated.
- Every program requires a parameterless main function.
- An analyzer instance is intended for a single analysis pass. Its symbol tables are not reset between calls to analyze().
