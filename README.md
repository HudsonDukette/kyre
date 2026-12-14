# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 0.6.0. Docs: https://kyre-docs-pmeatg.freebuff.site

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
| loop, 5M hash rounds | 16.6 ms | 292.5 ms | 16.6 ms | 17.6x faster | level |
| fib(30) | 1.32 ms | 90.3 ms | 1.86 ms | 68.3x faster | 1.41x faster |
| sieve to 1,000,000 | 97.2 ms | 3450 ms | 95.4 ms | 35.5x faster | 1.02x slower |
| word count | 0.056 ms | 0.283 ms | 0.051 ms | 5.1x faster | 1.10x slower |

Kyre is faster than Python on all four tasks, faster than Rust on `fib`, and
level with Rust on the counting loop, which was 1.13x behind before this round.
The loop is level because the compiler now proves when a `%` cannot have a
negative left side and leaves the sign fixup out. The full tables, the
measurement that found the sieve drift was machine noise, and the commands are
in [docs/compare.md](docs/compare.md).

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
| `kyre.py` | the whole compiler: 2,204 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,475 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 154 tests, run with `kyre test` |

## New in 0.6.0

- **The counting loop caught Rust.** The compiler now works out a lowest value
  for each name as it walks a function. When a `%` or a `//` has a left side that
  cannot be negative and a right side that cannot be under one, it writes the
  plain C operator, with no sign fixup and no zero check. The loop went from
  18.672 ms to 16.623 ms. `python3 bench/run.py`.
- **`map` and `filter` over a list, with a function value.**

```kyre
l = [1, 2, 3, 4]
p map(l, fn (x) => x * 10)          # [10, 20, 30, 40]
p filter(l, fn (x) => x % 2 == 0)   # [2, 4]
```

- `map(l, f)` gives a new list, `filter(l, f)` gives the values the function
  says yes to. Neither changes the list you pass in. `map("a", 1)` still makes
  a map with one key, as before.
- The sieve is level with Rust. The 92.6 to 99.5 ms drift in the last round was
  machine noise: ten rounds of the same binary spread from 99.2 to 125.2 ms,
  and Rust spread from 98.7 to 157.2 ms.
- 154 tests, run with `kyre test`.

## Roadmap

1. A name that holds a function made with `f` cannot be passed as a value yet.
2. Memory is never freed today: add an arena or a collector.
3. An arena for function values, so making one is cheaper than two heap blocks.

## License

MIT. See `LICENSE`.
