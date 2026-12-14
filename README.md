# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 0.5.0. Docs: https://kyre-docs-pmeatg.freebuff.site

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
| loop, 5M hash rounds | 18.7 ms | 378.5 ms | 16.5 ms | 20.3x faster | 1.13x slower |
| fib(30) | 1.20 ms | 80.0 ms | 1.88 ms | 66.8x faster | 1.57x faster |
| sieve to 1,000,000 | 99.5 ms | 3615 ms | 95.6 ms | 36.3x faster | 1.04x slower |
| word count | 0.057 ms | 0.306 ms | 0.049 ms | 5.4x faster | 1.16x slower |

Kyre is faster than Python on all four tasks. `fib` went from 1.78 ms to
1.20 ms this round because a program with recursion is now built with gcc. The
counting loop is the one task still clearly behind Rust, and the reason is
written down in [docs/compare.md](docs/compare.md) together with the two
measurements that decided it.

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
| `kyre.py` | the whole compiler: 2,040 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,434 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 140 tests, run with `kyre test` |

## New in 0.5.0

- **Function values.** `fn (x) => x * 2` is a value you can hold, pass and put
  in a list, and `sort(l, fn (a, b) => a - b)` sorts with your own order.

```kyre
f make(n)
  fn (x) => x + n

add = make(10)
p add(5)
```

- A function value keeps a copy of the values it reads, taken when it was made.
  A million of them, each with one value along, took 62 ms.
- `kyre` picks the C compiler per program: recursion goes to gcc, the rest to
  clang. `fib` is 1.78 ms to 1.20 ms.
- Small hot runtime functions are marked for inlining, which took the word
  count from 0.062 ms to 0.057 ms.

## Roadmap

1. Prove the left side of `%` is not negative, so the counting loop needs no
   fixup and matches Rust.
2. Memory is never freed today: add an arena or a collector.
3. An arena for function values, so making one is cheaper than two heap blocks.

## License

MIT. See `LICENSE`.
