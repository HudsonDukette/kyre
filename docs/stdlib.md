# Standard library

Kyre has two layers. The first layer is built into the compiler and is always
there. The second layer is a file, `lib/std.kyre`, and you load it with
`use std`.

## Built into the compiler

| call | gives back | notes |
|---|---|---|
| `p a, b` | nothing | prints the values with spaces and a newline |
| `write a` | nothing | prints with no newline |
| `len(x)` | int | length of a string, list or map |
| `str(x)` | string | the text form of a value |
| `int(x)` | int | reads text or a float as a whole number |
| `num(x)` | float | reads text as a float |
| `type(x)` | string | `int`, `float`, `bool`, `string`, `list`, `map`, `nil` |
| `ms()` | float | milliseconds since the program started |
| `argv()` | list | the words given after the program name |
| `argc()` | int | how many words `argv()` holds |
| `split(s)` | list | cuts on runs of spaces |
| `split(s, sep)` | list | cuts on `sep` |
| `join(l, sep)` | string | joins the items with `sep` |
| `upper(s)`, `lower(s)`, `trim(s)` | string | |
| `sort(l)` | list | sorts in place: numbers or strings |
| `sort(l, cmp)` | list | sorts in place, `cmp(a, b)` says which comes first |
| `map(l, f)` | list | a new list, one `f(x)` for each value in `l` |
| `filter(l, f)` | list | a new list of the values where `f(x)` is true |
| `reverse(l)` | list | turns the list around |
| `push(l, v)` | list | adds to the end |
| `pop(l)` | value | takes from the end |
| `keys(m)` | list | the keys, sorted |
| `vals(m)` | list | the values, sorted |
| `has(m, k)` | bool | is the key there |
| `del(m, k)` | map | removes the key |
| `sum(l)` | number | |
| `min(a, b)`, `max(a, b)`, `abs(x)` | number | |
| `sqrt(x)`, `floor(x)`, `ceil(x)` | number | |
| `list(...)`, `map()` | list, map | empty, or built from the values |
| `input()` | string | one line from the keyboard, without the newline |
| `err(msg)` | an error | a value a function can hand back instead of stopping |
| `read(path)` | string or error | the whole file as text, or an error when it cannot be opened |
| `json_parse(text)` | any value, or error | JSON text in: objects, lists, text, numbers, `true`, `false`, `null` |
| `json_emit(value)` | string | one line of JSON text from a value |
| `is_err(v)` | bool | is this value an error |
| `errmsg(v)` | string | the text inside an error, or `""` |

## `use std`

```kyre
use std

p freq(split("a b a"))          # {a: 2, b: 1}
p words("one  two")             # ["one", "two"]
p topwords("a b b c c c")       # ["c", "b", "a"]
p uniq([1, 2, 1, 3])            # [1, 2, 3]
p repeat("ab", 3)               # ababab
p maxof([3, 9, 2])              # 9
p minof([3, 9, 2])              # 2
p sortdesc([1, 3, 2])           # [3, 2, 1]
p avg([1, 2, 3])                # 2.0
p flat([[1, 2], [3]])           # [1, 2, 3]
p clamp(5, 0, 3)                # 3
p to(4)                         # [0, 1, 2, 3]
```

| function | what it does |
|---|---|
| `freq(words)` | how often each item appears, as a map |
| `words(text)` | the words of the text |
| `topwords(text)` | the words, most used first |
| `uniq(l)` | drops repeats, keeps the first order |
| `repeat(s, n)` | the same text n times |
| `maxof(l)` | the biggest item |
| `minof(l)` | the smallest item |
| `sortdesc(l)` | a copy in descending order |
| `avg(l)` | the mean |
| `flat(l)` | one list from a list of lists |
| `clamp(x, lo, hi)` | keeps x inside lo..hi |
| `to(n)` | the whole numbers 0 up to n-1 |

Every function there is written in Kyre. Read `lib/std.kyre` to see how, or to
copy a function into your own file and change it.

## Write your own library

Make `util.kyre` next to your program:

```kyre
# util.kyre
f shout(s: str) -> str
  upper(s) + "!"
```

Then use it:

```kyre
# main.kyre
use util
p shout("hey")
```

```
HEY!
```

You can keep libraries in one folder and point `KYRE_PATH` at it:

```sh
export KYRE_PATH="$HOME/kyre-lib"
```
