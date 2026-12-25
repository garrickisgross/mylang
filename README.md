# Mylang: a simple language 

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

factor = identifier | number | "(" expression ")"

declaration = type identifier "=" expression

return_statement = "return" [ expression ]

return_type = type | "none"

type = "int"

identifier = (letter | "_") { letter | digit | "_"}

number = digit { digit }

letter = "a"..."z" | "A"..."Z"

digit = "0"..."9"
```

## Current Semantic Limitations

- Global variables must be declared before they are referenced.
- Shadowing is permitted, but redeclaration within the same scope is prohibited.
- Function parameters and local variables share a scope.
- Unreachable statements are permitted but still semantically validated.
- Every program requires a parameterless main function.
- An analyzer instance is intended for a single analysis pass. Its symbol tables are not reset between calls to analyze().