# Your first program

Make a file called `hello.kyre`:

```kyre
p "Hello from Kyre"
```

Run it:

```sh
kyre hello.kyre
```

```
Hello from Kyre
```

`p` prints a line. It takes one or more values and puts a space between them.
You can also write `p("Hello from Kyre")` with brackets. Both work; the short
form is the usual one.

## Values

```kyre
n = 41          # a whole number
x = 1.5         # a float
name = "Hudson" # a string
ok = true       # true or false
l = [1, 2, 3]   # a list
m = {"a": 1}    # a map
p n + 1, x, name, ok, l, m
```

```
42 1.5 Hudson true [1, 2, 3] {a: 1}
```

A name does not need a type. Kyre works out the type of each name by itself.
When a name always holds a whole number, it becomes a machine word in the
binary. When it can hold more than one kind of value, it becomes a tagged
value with a run time check. You never write the type unless you want to.

## A loop and a condition

```kyre
for i in 1..6
  if i % 2 == 0
    p "{i} is even"
  else
    p "{i} is odd"
```

`1..6` counts 1, 2, 3, 4, 5. The end is not included. `"{i} is even"` puts the
value of `i` into the string.

## A function

```kyre
f greet(name: str) -> str
  "Hello, " + name + "!"

p greet("Hudson")
```

```
Hello, Hudson!
```

The last value in a function is the result. `return` works too, for leaving
early:

```kyre
f sign(n)
  if n < 0 return "neg"
  if n == 0 return "zero"
  "pos"
```

## One more: count words

```kyre
use std

t = "the cat the dog the bird the fox"
for w in topwords(t)
  p w
```

`use std` loads the standard library. `topwords` counts the words and puts the
most used first.

## Where to go next

- [Syntax reference](syntax.md) for every rule.
- [Standard library](stdlib.md) for the built-in functions.
- [Kyre against Python and Rust](compare.md) for the measured numbers.
