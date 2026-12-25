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