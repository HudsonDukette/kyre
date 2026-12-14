# Kyre

**A coding language built for AI, by Hudson Dukette.**

Kyre is a small language for code that an AI writes and a person reads. It is
short, it runs at Rust speed, and one file is the whole compiler.

```kyre
f total(l: list) -> int
  s = 0
  for x in l
    s += x
  s

p total([1, 2, 3])
```

```
6
```

## Three promises, and where they stand

| promise | measured | how it was measured |
|---|---|---|
| code at least 30% shorter than Python | 32.6% shorter over four tasks | `python3 bench/run.py` |
| as fast as Rust | 1.15x faster on the sieve, 1.71x faster on `fib`, level on word counting, 1.20x slower on the counting loop | `python3 bench/run.py` |
| small and light | 2,538 line compiler, 1,650 line C runtime (with comments) | `wc -l kyre.py rt/kyrert.h` |
| 199 tests | all pass, on a fresh clone too | `kyre test` |
| short | 32.7 % fewer characters and 26.5 % fewer lines than Python on the four benchmark programs | see [Code length](compare.md#code-length) |

The shortest test program in this repo is 39% shorter than the Python version
of the same work. The word frequency task is only 19% shorter, so the 30% rule
holds on average, not on every single file. [The comparison page](compare.md)
shows every number and the command that made it.

## How it works

1. `kyre` reads your `.kyre` file and checks it.
2. It writes one C file.
3. Your C compiler builds that file, tuned for your CPU.
4. You get a native binary. No virtual machine, no runtime to install.

Whole-number and float variables become machine words, so a counting loop is
the same machine code a C or Rust programmer would write. A variable that holds
a list or a map is a tagged value that carries its own type. The compiler picks
which one by watching what you assign.

## Start

```sh
./install.sh          # puts kyre on your PATH
kyre hello.kyre       # compile and run
```

New to Kyre? Read [install](install.md), then
[your first program](first-program.md). The full list of syntax is in the
[syntax reference](syntax.md), the library is in the
[standard library](stdlib.md), and the numbers are in
[Kyre against Python and Rust](compare.md).

## The name

The language was called Dukette. Hudson renamed it Kyre. The compiler still
reads old `.duk` files, and the `duk` command still works.

---

Kyre is made by Hudson Dukette. This manual is part of the Kyre project.
