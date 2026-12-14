# Syntax reference

## The shape of a file

A file is a list of statements. A block is a group of statements under a
header. The block is indented, like Python. Use spaces or tabs; a tab counts as
four spaces. A line that starts with `#` is a comment.

```kyre
# a comment
n = 3
if n > 2
  p "big"   # another comment
```

## Values

| type | written as | notes |
|---|---|---|
| int | `42`, `-7` | 64-bit whole number, wraps on overflow |
| float | `1.5`, `2e9` | 64-bit float |
| bool | `true`, `false` | |
| string | `"text"` | |
| list | `[1, "a"]` | any values, in order |
| map | `{"a": 1}` | keys are strings, sorted when you list them |
| nil | `nil` | the empty value |

`type(x)` gives the type name as a string.

## Numbers

```kyre
p 7 / 2      # 3.5    always a float
p 7 // 2     # 3      floor division, whole number
p -7 // 2    # -4     floor, not truncation
p 7 % 3      # 1      floor modulo
p 2 ** 10    # 1024
```

Precedence, from tight to loose: `**`, unary `-`, `* / // %`, `+ -`, `..`,
comparisons, `not`, `and`, `or`, then the `a if c else b` form.

## Strings

```kyre
s = "hi"
p s + " there"        # + joins two strings
p "n is " + 5         # a number joins as text
p "n is {5 * 2}"      # { } puts a value in the text
p "quote: \""         # \" \\ \{ \n \t \r
p s[0], s[0..2], len(s)
```

`+` with a string on either side makes a string. `s[i]` gives one character,
`s[a..b]` gives a piece, `len(s)` gives the length.

## Lists

```kyre
l = [3, 1, 2]
p l[0], l[-1]     # 3 2      -1 counts from the end
p l[0..2]         # [3, 1]
l[0] = 9          # change an item
push(l, 4)        # add to the end
last = pop(l)     # take from the end
p sort(l)         # [1, 2, 3]   sorts in place
p reverse(l)      # [3, 2, 1]
p sum(l), len(l)
p 2 in l          # true
```

## Maps

```kyre
m = {}
m["a"] = 1
m["b"] += 2       # a key that is not there starts at nil
p m["a"], m["a b"]   # 1 nil  a missing key gives nil
p has(m, "a")     # true
p keys(m)         # ["a", "b"]   always sorted
p vals(m)
del(m, "a")
for k in m        # walks the keys, sorted
  p k, m[k]
```

A key is turned into text. `m[1]` and `m["1"]` are the same entry.

## Statements

```kyre
x = 1
x += 2            # also -= *= /=
if x > 2
  p "big"
elif x == 2
  p "two"
else
  p "small"

if x > 0 p "one line if"     # one statement after the header

while x > 0
  x -= 1
  if x == 2 continue
  if x == 1 break

for i in 0..10      # 0 up to 9
for x in [1, 2]     # each item
for c in "abc"      # each character
for k in m          # each key of a map
```

`break` leaves a loop. `continue` goes to the next round.

The one-line form of `a if c else b` is a value:

```kyre
label = "yes" if n > 0 else "no"
```

## Functions

```kyre
f add(a, b)
  a + b

f add2(a: int, b: int) -> int
  a + b

p add(1, 2), add2(3, 4)
```

- The last value in the body is the result. `return` also works and leaves at
  once.
- A type after a name (`a: int`) or after the bracket (`-> int`) is a promise.
  It is not needed. Kyre checks it when it builds the program.
- A function with no values can be called by its name alone.
- A call can be written `add(1, 2)` or, as a whole statement, `add 1, 2`.

```kyre
f greet()
  p "hi"

greet
```

## Other files

```kyre
use util        # reads util.kyre next to this file
use std         # the standard library
use "old.kyre"  # a file by path
```

The file is looked for in this order: the folder of the file that says `use`,
then `KYRE_PATH`, then the Kyre `lib/` folder. A module holds functions. A
function defined in your own file wins over an imported one with the same name.
Two imported files that use each other in a loop is an error.

## Function values

`fn (x) => x * 2` makes a function you can hold in a name, put in a list or
pass to another function. A longer body goes on the lines below:

```kyre
double = fn (x) => x * 2
add1 = fn (x)
  y = x + 1
  y

p double(4), add1(4)
```

`sort` takes one to say which value comes first:

```kyre
l = [3, 1, 2]
sort(l, fn (a, b) => b - a)
p l
```

A function value keeps a copy of every value it reads from the code around it,
taken when it was made. A later change to that value cannot reach inside the
function value:

```kyre
f make(n)
  fn (x) => x + n

add = make(10)
p add(5)
```

That prints `15`. Values at the top of a file are globals, so a function value
reads their current value when it runs. A name that a function value gives a
new value to belongs to that function value; it does not change the name
outside.

A function value is a value like any other: `type(f)` is `fn`, `p f` prints
`<fn>`, and `len(f)` is 0.

## struct

A struct names a record and the kind of every field. Say it once, at the top
of a file:

```kyre
struct Point
  x: int
  y: int
```

Then `Point(1, 2)` makes one. A field is read and written with a dot, and the
dot is a plain C read at a fixed place in the record, not a lookup:

```kyre
p1 = Point(1, 2)
p1.x = 5
p p1.x, p1.y
p p1
```

```
5 2
Point(x=5, y=2)
```

A field can hold any type, and another struct:

```kyre
struct Line
  a: Point
  b: Point
  name: str

l = Line(Point(1, 2), Point(3, 4), "wall")
p l.a.x + l.b.y
p l
```

```
5
Line(a=Point(x=1, y=2), b=Point(x=3, y=4), name=wall)
```

A struct goes anywhere a value goes: into a function, into a function value,
into a list or a map, and out again.

```kyre
f scale(q: Point, k: int) -> Point
  Point(q.x * k, q.y * k)

p map([Point(1, 1), Point(2, 2)], fn (q) => q)
p scale(Point(2, 3), 10)
```

A list of one kind of struct keeps that kind, so `l[0].x` reads a field, and a
loop over the list knows what its values are:

```kyre
points = [Point(1, 2), Point(3, 4)]
s = 0
for q in points
  s += q.x
p s             # 4
```

The emitted C is `((S_Point *)g_q.u.o)->f_x`: one load of the record and one
load at a fixed offset, the same as `q.x` outside a loop. A list built with
`push(points, Point(1, 2))` keeps the kind too.

When the compiler cannot see the kind of the list, it stops with the line and
the fix:

```
kyre: error: w.kyre:5: the kind of the value in this list is not known, so q.x
on line 5 cannot be a plain field read. Make the list from records of one
struct, for example points = [Point(1, 2), Point(3, 4)], or push records of one
struct into it.
```

## Raw strings

A single-quoted string holds text as it is: no escapes and no `{ }` parts. JSON
sits in Kyre code as JSON:

```kyre
rec = json_parse('{"name": "Ann", "n": 2}')
p rec["name"]                    # Ann
p json_emit({"n": [1, 2]})       # {"n":[1,2]}
p 'a{b}\n'                      # a{b}\n
```

JSON text that comes from a file needs no quotes at all: `json_parse` takes the
text. A broken file or a broken line gives an error value, not a crash:

```kyre
v = json_parse("{bad}")
if is_err(v) p errmsg(v)
```

## A block of one statement on one line

`for`, `while` and `if` take one statement after the header, on the same line.
They nest, so a loop inside a loop with one statement is one line:

```kyre
s = 0
for i in 0..4 s += i
p s                 # 10

for k in 0..2 for i in 0..2 write "{k}{i} "
p                   # 00 01 10 11

for i in 0..6 if i % 2 == 0 write i
p                   # 024
```

A taller body still needs the indented block, and both forms can be mixed in
one file. The ternary `a if c else b` still works, because the compiler looks
for the `else` on the same line before it reads an `if` that way.

## An error as a value

A function can hand back an error instead of stopping the program. `err(msg)`
makes one, `is_err(v)` asks, `errmsg(v)` gives the text.

```kyre
f half(n)
  if n == 0 return err("cannot halve zero")
  n / 2

p half(4)              # 2.0
b = half(0)
p b                    # error: cannot halve zero
p type(b)              # error
if is_err(b)
  p "bad: " + errmsg(b)
```

```
2.0
error: cannot halve zero
error
bad: cannot halve zero
```

Every operator hands an error back untouched, so it travels up to the line that
checks it:

```kyre
b = err("deep")
p b + 1                # error: deep
p is_err(b + 1)        # true
```

## A named function as a value

A function made with `f` is a value too. Its name works anywhere a function
value is expected, and the call inside it goes straight to the compiled
function, so it costs nothing at run time.

```kyre
f sq(x)
  x * x

f isodd(n)
  n % 2 == 1

f rev(a, b)
  b - a

l = [1, 2, 3, 4]
p map(l, sq)
p filter(l, isodd)
sort(l, rev)
p l
```

A name that holds one is a value the same way: `g = sq` then `g(5)` is 25. A
named function used as a value can still call itself, because the call inside
its own body does not go through the value:

```kyre
f fact(n)
  if n < 2 return 1
  n * fact(n - 1)

p map([1, 2, 3, 4], fact)
```

```
[1, 2, 6, 24]
```

## map and filter

`map(l, f)` makes a new list with one result for each value in `l`. `filter(l,
f)` makes a new list of the values the function says yes to. Neither one
changes the list you give it.

```kyre
l = [1, 2, 3, 4]
p map(l, fn (x) => x * 10)
p filter(l, fn (x) => x % 2 == 0)
```

```
[10, 20, 30, 40]
[2, 4]
```

They join up, so the result of one goes into the next:

```kyre
p map(filter(l, fn (x) => x > 1), fn (x) => x * 3)
```

`map(a, b)` with two values that are not a list and a function still makes a
map with one key, as it always has.

## Built-in functions

`p`, `write`, `len`, `str`, `int`, `num`, `type`, `ms`, `split`, `join`,
`upper`, `lower`, `trim`, `sort`, `reverse`, `push`, `pop`, `keys`, `vals`,
`has`, `del`, `sum`, `min`, `max`, `abs`, `sqrt`, `floor`, `ceil`, `list`,
`map`, `filter`, `input`, `argv`, `argc`. See the
[standard library page](stdlib.md).

## Errors

All errors name the file and the line, and say what went wrong in one line.

```
kyre: error: hello.kyre:3: unknown name 'nme'
kyre: error: hello.kyre:6: sq needs 1 value, you gave 2
kyre: runtime error at hello.kyre line 4: list index 5 is out of range (length 3)
kyre: runtime error at hello.kyre line 5: needs a number here, got text
kyre: runtime error at hello.kyre line 6: cannot add a function and a number
```

A wrong number of values is found before the program runs. A wrong kind of
value is found when that line runs, because a name can hold any value.

## What Kyre does not have yet

- No classes and no objects.
- A function value copies the values it reads. It cannot change a name in the
  code around it.
- No garbage collector. Memory is not given back during a run, so a program
  that builds millions of strings will grow.
- Integer overflow wraps instead of raising an error.
- A map remembers no order. `keys` hands back sorted keys.
- A module cannot keep its own top-level values; a module holds functions.
