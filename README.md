# Mylang a simple language 

## Current Language Spec
```
program = function { function }

function = "fn" identifier "(" [ parameters ] ")" "->" type block

parameters = parameter { "," parameter }

parameter = type identifier

block = "{" { statement } "}"

statement = declaration | return_statement

expression = term { ("+" | "-") term } 

term = factor { ("*" | "/") factor } 

factor = identifier | number | "(" expression ")"

declaration = type identifier "=" expression

return_statement = "return" expression

type = "int" | "None"


```