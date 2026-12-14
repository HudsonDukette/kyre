# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 0.4.0. Docs: https://kyre-docs-pmeatg.freebuff.site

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

You need Python 3.8+ and a C compiler (`clang`, `gcc` or `cc`). Nothing else.
Kyre uses `clang` when it is installed, because it builds the sieve 37 % faster
than gcc; set `CC` to pick one yourself.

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
| loop, 5M hash rounds | 18.1 ms | 273.1 ms | 16.1 ms | 15.1x faster | 1.13x slower |
| fib(30) | 1.78 ms | 71.6 ms | 1.78 ms | 40.3x faster | level |
| sieve to 1,000,000 | 92.6 ms | 3301 ms | 95.9 ms | 35.6x faster | 1.04x faster |
| word count | 0.062 ms | 0.309 ms | 0.051 ms | 5.0x faster | 1.22x slower |

Word counting was 4.80x slower than Rust before this round and is 1.22x slower
now. The sieve was 1.80x slower and is slightly faster than Rust. `fib` got
slower with clang (1.25 ms with gcc); `CC=cc kyre file.kyre` gives the old
number back. Full tables, the gcc column and the commands are in
[docs/compare.md](docs/compare.md).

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
| `kyre.py` | the whole compiler: 1,812 lines |
| `rt/kyrert.h` | the C runtime every program uses: 1,367 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 128 tests, run with `kyre test` |

## New in 0.4.0

- A new map and string runtime: views instead of copies, keys that are not
  copied, the hash kept in the slot, and short keys compared with one load.
  Word counting went from 4.80x slower than Rust to 1.22x.
- `for w in split(t)` walks the text and hands out views, with no list built.
- clang is the default C backend when it is installed; it builds the sieve 37 %
  faster than gcc.
- `argv()` and `argc()`: a program can read the words given after its name.

```
p "args:", argv()
```

## Roadmap

1. Closures, so `sort` can take a compare function.
2. Memory is never freed today: add an arena or a collector.
3. Faster `fib` under clang, by giving the compiler a cheaper integer path.

## License

MIT. See `LICENSE`.
