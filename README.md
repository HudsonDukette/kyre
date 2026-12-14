# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 1.0.0. Docs: https://kyre-docs-pmeatg.freebuff.site

Kyre aims at three things:

1. Stay ultra-light and ultra-fast: as fast as Rust.
2. Program text at least 30 % shorter than Python for the same job.
3. Errors that name the file and the line, so a machine can fix its own code.

The rule when two choices meet: **speed beats size.** If a change makes the
program faster and bigger, take it.

## Install

```
git clone https://github.com/HudsonDukette/kyre
cd kyre
./kyre run hello.kyre
```

`./install.sh` also puts `kyre` on your PATH.

Run the tests:

```
./kyre test
```

Run the benchmarks:

```
python3 bench/run.py
```

You need Python 3.8+ and a C compiler (`clang`, `gcc` or `cc`). Nothing else.
When both clang and gcc are installed, `kyre` reads the program and picks one:
recursion goes to gcc (1.55x faster on `fib`, 3.9x on `ackermann`), everything
else to clang (1.58x faster on the sieve). `CC=clang` or `CC=gcc` overrides it.

## A first program

```
f total(l: list) -> int
  s = 0
  for x in l
    s += x
  s

p total([1, 2, 3])
```

prints `6`. This example was compiled and run before it was written here.

The command `kyre` reads a `.kyre` file, writes one C file, and calls your C
compiler on it. You get a native binary: no virtual machine, no runtime to
install. Whole-number and float variables become machine words, so a counting
loop is the same machine code a C or Rust programmer would write.

Source files end in `.kyre`. Old `.duk` files still run, and `duk` still works
as a short name for `kyre`.

## Measured numbers

`python3 bench/run.py`, measured on 2026-12-14 with clang 18.1.3 and rustc
1.100.1. The script keeps the best of 5 runs and each program times its own
work. Kyre is built with `-O3 -march=native -fwrapv`, Rust with `-C
opt-level=3 -C target-cpu=native`.

| task | Kyre | Python | Rust | Kyre vs Python | Kyre vs Rust |
|---|---|---|---|---|---|
| loop, 5M hash rounds | 16.3 ms | 423.0 ms | 16.0 ms | 26.0x faster | level |
| fib(30) | 1.27 ms | 97.3 ms | 1.92 ms | 76.4x faster | 1.51x faster |
| sieve to 1,000,000 | 134.2 ms | 4802 ms | 123.7 ms | 35.8x faster | 1.08x slower |
| word count | 0.048 ms | 0.300 ms | 0.049 ms | 6.2x faster | level |

Kyre is faster than Python on all four tasks, faster than Rust on `fib` and the
sieve, and level with Rust on the counting loop. The machine moves by 10 to 25
percent between runs, so treat the last column as "level" for anything near
1.0; the same command run twice is in [docs/compare.md](docs/compare.md)
together with every number on this page.

### Code length

The same four programs, counting the lines that are not blank and not a
comment, and the characters with the spaces taken out:

| task | Kyre lines | Kyre chars | Python lines | Python chars | Rust lines | Rust chars |
|---|---|---|---|---|---|---|
| loop | 7 | 99 | 11 | 174 | 20 | 362 |
| fib | 6 | 71 | 8 | 134 | 12 | 173 |
| sieve | 14 | 155 | 17 | 217 | 24 | 285 |
| word count | 9 | 191 | 13 | 242 | 19 | 410 |
| **all four** | **36** | **516** | **49** | **767** | **75** | **1230** |

Against Python: 26.5 % fewer lines and 32.7 % fewer characters. Against Rust:
52.0 % fewer lines and 58.0 % fewer characters.

The goal is 30 % shorter than Python. In lines Kyre is at 26.5 %, so the goal is
not reached. In characters it is at 32.7 %, so it is reached.

Where the lines still go: the sieve, at 14 lines against 17, because the trial
division needs a flag, a divisor and a break. `fib` and the word count are at
25 % and 31 %. The counting loop is at 36 %: three lines of body in Kyre against
six in Python.

## In this repo

| path | what it is |
|---|---|
| `kyre`, `duk` | the commands (`duk` is the old short name, same compiler) |
| `kyre.py` | the whole compiler: 2,565 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,928 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 216 tests, run with `kyre test` |
| `examples/` | a Markov generator, a word-frequency CLI and a JSONL extractor, each with a Python twin |

## Kyre 1.0

Version 1.0 means the language is complete enough to write real programs, and
the parts that are here do not change under you: the syntax, the types, the
library, the error values and the JSON calls. Two real programs at 3.8x and
6.5x Python's speed, and one at 30.8x, are in `examples/`.

What 1.0 includes: structs with plain field reads, named functions as values,
`map`/`filter`, blocks of one statement on one line, error values, `read(path)`,
`json_parse` and `json_emit`, raw strings, `use` with `lib/std.kyre`, and 216
tests.

What 1.0 does not have, and is honest about:

- Memory is never freed. A long-running program grows. There is no arena and no
  collector yet.
- No threads, sockets or HTTP. `read(path)` is the only file call, and there is
  no way to write a file.
- `kyre run` compiles the C first, so it starts in about 0.7 to 0.9 s. Use
  `kyre build` once and run the binary when start-up matters.
- A module cannot keep its own top-level values.

## New in 1.0.0

- **A map key keeps the kind it was stored with.** `keys()` gave text back for
  every key, so number keys sorted as text. Now the table keeps the key as it
  came in:

```kyre
m = {}
m[10] = "ten"
m[9] = "nine"
m[2] = "two"
p keys(m)          # [2, 9, 10]
p type(keys(m)[0]) # int
```

- **JSON, as two calls.** `json_parse(text)` gives the value or an error value
  that names the byte. `json_emit(value)` gives one line of JSON text. Objects,
  lists, text, numbers, `true`, `false` and `nil` are covered.
- **Raw strings `'...'`** hold text as it is: no escapes and no `{ }` parts, so
  JSON sits in Kyre code as JSON.
- **`examples/extract.kyre`**: reads a JSONL file of 1,000 records, pulls a
  field, builds a prompt, and writes JSONL. 3.9 ms against Python's 120.3 ms:
  30.8x faster. See [docs/examples.md](docs/examples.md).
- 216 tests, run with `kyre test`.

## New in 0.10.0

- **A block of one statement stays on one line.** `for`, `while` and `if` take
  a statement after the header, and they nest, so a double loop over one
  statement is one line:

```kyre
s = 0
for k in 0..5 for i in 0..n s = (s * 31 + i) % 1000000007
for i in 0..10 if i % 2 == 0 write i
```
- **`read(path)`** gives the whole file as text, or an error value when it
  cannot be opened, so a program asks `is_err(v)` instead of stopping.
- **Two real programs in `examples/`**: a Markov text generator and a
  word-frequency CLI with `--top N`. Both read a 495,720 byte file 3.8x and
  6.5x faster than the same program in Python. See
  [docs/examples.md](docs/examples.md).
- 199 tests, run with `kyre test`.

## New in 0.9.0

- **A field read works in a loop over a list.** `for q in points` then `q.x`:
  the list says what `q` is, so the C is still a plain read.

```kyre
struct Point
  x: int
  y: int

points = [Point(1, 2), Point(3, 4)]
s = 0
for q in points
  s += q.x
p s             # 4
```

  The emitted C holds `((S_Point *)g_q.u.o)->f_x`: one load of the record
  pointer and one load at a fixed offset. `push(points, Point(1, 2))` keeps the
  kind too. When the compiler cannot know the kind, it stops and names the line
  and the fix.
- **An error is a value.** `err("...")` makes one, `is_err(v)` asks,
  `errmsg(v)` gives the text. Every operator hands an error back untouched, so
  it travels up to the line that checks it.

```kyre
f half(n)
  if n == 0 return err("cannot halve zero")
  n / 2

p half(4)              # 2.0
b = half(0)
p b                    # error: cannot halve zero
if is_err(b)
  p "bad: " + errmsg(b)
```
- 192 tests, run with `kyre test`.

## New in 0.8.0

- **`struct`: a record with typed fields.** Say what the fields are once, then
  make values, read and write fields, pass them to functions and closures, and
  put them in lists and maps.

```kyre
struct Point
  x: int
  y: int

p1 = Point(1, 2)
p1.x = 5
p p1            # Point(x=5, y=2)
p p1.x, p1.y
```

- A field read is a plain C read at a fixed offset: `((S_Point *)(v_p).u.o)->f_x`
  (from `kyre emit`). No lookup, no name, no hash. One million field reads in a
  loop took 16.656 ms against 16.613 ms for the same loop with a constant, so
  the read itself is below what this machine can show.
- **Building text in a loop is one growth, not a copy per step.** `s += part`
  writes into the end of the string and keeps the spare room, so 10,000 parts
  (100,000 bytes) took 0.261 ms and 20,000 parts 0.532 ms: twice the parts,
  twice the time.
- **Counting in a map does one walk, not three.** `c[w] = (c[w] if has(c, w)
  else 0) + 1` now becomes one call, `kx_map_bump`. Measured on the word count:
  0.062 ms before, 0.058-0.062 ms after, which is inside the noise of this
  machine; the change is in and the C shows one call.
- 181 tests, run with `kyre test`.

## New in 0.7.0

- **A function made with `f` is a value too.** `map(l, sq)`, `filter(l, isodd)`
  and `sort(l, cmp)` take a named function, and `g = sq` works.

```kyre
f sq(x)
  x * x

f isodd(n)
  n % 2 == 1

l = [1, 2, 3, 4]
p map(l, sq)                        # [1, 4, 9, 16]
p filter(l, isodd)                  # [1, 3]
```

- It costs nothing at run time: the value is the same pointer every time, and
  the call inside it goes straight to the compiled function. `map` over
  1,000,000 values took 15.569 ms with a named function and 15.456 ms with
  `fn (x) => x * x`, lowest of ten rounds each.
- A named function passed as a value can still call itself:

```kyre
f fact(n)
  if n < 2 return 1
  n * fact(n - 1)

p map([1, 2, 3, 4], fact)           # [1, 2, 6, 24]
```

- **Errors say what went wrong in one line, with the file.**

```
kyre: error: hello.kyre:3: sq needs 1 value, you gave 2
kyre: runtime error at hello.kyre line 3: needs a number here, got text
kyre: runtime error at hello.kyre line 3: cannot add a function and a number
```

- 167 tests, run with `kyre test`.

## Roadmap

1. Memory is never freed today: add an arena or a collector.
2. A module cannot keep its own top-level values.
3. There is no way to write a file except stdout, and no threads or sockets.
4. `for q in points` needs the compiler to see the kind of the list. A list
   handed back by a function that has no annotation still stops at the field
   read.

## License

MIT. See `LICENSE`.
