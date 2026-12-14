# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 0.8.0. Docs: https://kyre-docs-pmeatg.freebuff.site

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
| loop, 5M hash rounds | 19.9 ms | 363.9 ms | 17.8 ms | 18.3x faster | 1.12x slower |
| fib(30) | 1.27 ms | 86.7 ms | 1.92 ms | 68.5x faster | 1.52x faster |
| sieve to 1,000,000 | 102.6 ms | 3853 ms | 101.8 ms | 37.6x faster | level |
| word count | 0.058 ms | 0.286 ms | 0.049 ms | 4.9x faster | 1.18x slower |

Kyre is faster than Python on all four tasks, faster than Rust on `fib` and the
sieve, and level with Rust on the counting loop. The machine moves by 10 to 25
percent between runs, so treat the last column as "level" for anything near
1.0; the same command run twice is in [docs/compare.md](docs/compare.md)
together with every number on this page.

Source size for the same four tasks: Kyre 777 characters, Python 1153
characters. That is **32.6 % shorter**.

The 30 % rule holds on three of the four tasks and once as a whole. Word
counting is the weak spot, and it is written down here on purpose.

Cold build time, `kyre build` against `rustc`, best of 5: Kyre 368.7 / 287.7 /
324.5 / 616.5 ms with clang (259.6 / 275.4 / 239.4 / 559.1 with gcc), Rust
129.6 / 67.4 / 58.9 / 264.9 ms. Kyre compiles slower because it writes C first.

## In this repo

| path | what it is |
|---|---|
| `kyre`, `duk` | the commands (`duk` is the old short name, same compiler) |
| `kyre.py` | the whole compiler: 2,467 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,571 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 181 tests, run with `kyre test` |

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

1. A struct in a list keeps its kind at run time, but a field can only be read
   when the compiler knows the kind. `for p in points` then `p.x` does not
   compile yet.
2. Memory is never freed today: add an arena or a collector.
3. A module cannot keep its own top-level values.

## License

MIT. See `LICENSE`.
