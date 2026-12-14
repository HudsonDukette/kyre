# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Docs: https://kyre-docs-pmeatg.freebuff.site

Kyre aims at three things:

1. Stay ultra-light and ultra-fast: as fast as Rust.
2. Program text at least 30 % shorter than Python for the same job.
3. Errors that name the file and the line, so a machine can fix its own code.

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

You need Python 3.8+ and a C compiler (`cc`, `gcc` or `clang`). Nothing else.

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

Measured on 2026-12-14, best of 5 runs, each program timing its own work.

| task | Kyre | Python | Rust | Kyre vs Python | Kyre vs Rust |
|---|---|---|---|---|---|
| loop, 5M hash rounds | 18.3 ms | 419.0 ms | 19.0 ms | 22.9x faster | about level |
| fib(30) | 1.39 ms | 91.3 ms | 2.03 ms | 65.8x faster | 1.46x faster |
| sieve to 1,000,000 | 177.5 ms | 5405 ms | 125.6 ms | 30.4x faster | 1.41x slower |
| word count | 0.327 ms | 0.298 ms | 0.058 ms | 1.1x slower | 5.64x slower |

Source size for the same four tasks: Kyre 777 characters, Python 1153
characters. That is **32.6 % shorter**.

The 30 % rule holds on three of the four tasks and once as a whole. Word
counting is the weak spot, and it is written down here on purpose.

Cold build time, `kyre build` against `rustc`, best of 5: Kyre 669.7 / 601.3 /
585.4 / 1226.5 ms, Rust 256.3 / 152.8 / 101.2 / 668.6 ms. Kyre compiles slower
because it writes C first.

## In this repo

| path | what it is |
|---|---|
| `kyre`, `duk` | the commands (`duk` is the old short name, same compiler) |
| `kyre.py` | the whole compiler: 1,716 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,131 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 118 tests, run with `kyre test` |

## Roadmap

1. A faster map and string runtime, to close the word-count gap.
2. Closures, so `sort` can take a compare function.
3. Memory is never freed today: add an arena or a collector.
4. Try clang as the C backend, to match Rust on the sieve.
5. Program arguments.

## License

MIT. See `LICENSE`.
