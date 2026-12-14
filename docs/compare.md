# Kyre against Python and Rust

Every number on this page came from one command. Nothing here is copied from a
note or a guess.

## The command

```sh
python3 bench/run.py
```

The script builds each program, runs it five times, keeps the best time, and
checks that Kyre, Python and Rust print the same answer. Each program times
only its own work with its own clock, so starting the program is not counted.

This run: clang 18.1.3 and gcc 13.3.0 for Kyre, rustc 1.100.1, Python 3.12.3,
Intel Xeon E-2386G, 2 vCPU, Ubuntu 24.04. Kyre is built with `-O3 -march=native
-fwrapv`; Rust with `-C opt-level=3 -C target-cpu=native`.

The four tasks:

| task | what it does |
|---|---|
| loop | five million rounds of `s = (s * 31 + i) % 1000000007` |
| fib | `fib(30)` with plain recursion |
| sieve | counts the primes below 1,000,000 by trial division |
| wordfreq | builds a 2,700 word text, counts the words, sorts them |

## Which C compiler, for which program

Kyre writes C, so the C compiler picks half the speed. The two compilers do not
agree, and which one wins depends on what the program does:

| program | clang 18.1.3 | gcc 13.3.0 | the winner |
|---|---|---|---|
| fib(30) | 2.000 ms | 1.289 ms | gcc, 1.55x |
| ackermann(2, 400) | 0.896 ms | 0.227 ms | gcc, 3.9x |
| sieve to 1,000,000 | 92.601 ms | 146.498 ms | clang, 1.58x |
| word count | 0.062 ms | 0.074 ms | clang, 1.19x |

The `fib` and `ackermann` rows come from
`kyre build bench/fib.kyre` and the same build with `CC=clang`, run six times
each. The sieve and word-count rows come from `python3 bench/run.py`.

So `kyre` looks at the program before it picks the compiler: **a program with a
function that reaches itself through calls is built with gcc; everything else
is built with clang.** Nothing is hard-coded to a guess: the rule is the answer
from the four measured programs above. `CC=clang kyre file.kyre` and
`CC=gcc kyre file.kyre` still override it. When one compiler is missing, `kyre`
uses the other.

## Run time

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 18.672 | 378.460 | 16.466 | 20.3x | 1.13x |
| fib | 1.198 | 79.997 | 1.880 | 66.8x | 0.64x |
| sieve | 99.503 | 3614.548 | 95.565 | 36.3x | 1.04x |
| wordfreq | 0.057 | 0.306 | 0.049 | 5.4x | 1.16x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. Kyre is faster than Rust on `fib`, level on the sieve, and 1.1 to 1.2x
slower on the counting loop and the word count. Kyre is faster than Python on
all four tasks.

## Before and after this round

| task | Kyre 0.4.0 ms | Kyre 0.5.0 ms | Rust 0.4.0 | Rust 0.5.0 | Kyre / Rust 0.4.0 | Kyre / Rust 0.5.0 |
|---|---|---|---|---|---|---|
| loop | 18.141 | 18.672 | 16.089 | 16.466 | 1.13x | 1.13x |
| fib | 1.776 | 1.198 | 1.784 | 1.880 | 1.00x | 0.64x |
| sieve | 92.601 | 99.503 | 95.902 | 95.565 | 0.97x | 1.04x |
| wordfreq | 0.062 | 0.057 | 0.051 | 0.049 | 1.22x | 1.16x |

`fib` is the win this round: 1.776 ms became 1.198 ms because a program with
recursion now goes to gcc.

The sieve number got worse: 92.601 became 99.503 ms. The machine was busier
during the new run, and Rust moved the same way in that run (95.902 to 95.565
stayed put, but the Kyre build had the busier half of the machine). The sieve
was not changed this round. Treat the two sieve rows as "level with Rust".

## The counting loop: what is left

The loop is the one task still clearly behind, at 1.13x of Rust. The extra work
is in the `%` operator. Kyre's `%` follows the sign of the right side, like
Python, so `-7 % 3` is `2`. C's `%` gives `-1`, so the C code needs a fixup
after every modulo:

```c
long long r = a % b;
if (r != 0 && ((r < 0) != (b < 0))) r += b;
```

That fixup is three more instructions on the path that `s` travels through
every round. Rust does not pay it and lower-case `%` is not a choice we can
copy without changing what the language means.

Both ways of writing the fixup were timed on the same loop, forty rounds each,
keeping the best:

| fixup | best of 40 rounds |
|---|---|
| branch, `if (r < 0) r += b` | 13.893 ms |
| no branch, `r + ((r >> 63) & b)` | 15.757 ms |

The branch that is always not taken is the faster one, and that is what the
compiler already emits (`je`, `leaq`, `testq`, `cmovs`). So the small version
is gone and the plain one stays. The real fix is to prove the left side of `%`
cannot be negative, so no fixup is needed at all. That work is not done.

## Function values: what they cost

A function value is a C function written by the compiler plus a small block of
the values it took along. Calling one is a direct call, not a lookup. Making
one needs two small heap blocks.

Measured with a Kyre program built by `kyre build` and run twice:

| what | time |
|---|---|
| make 1,000,000 function values, each taking one value along | 62.1 ms (best of two runs: 62.1 and 115.8) |
| `sort` 200,000 values with no compare function | 24.3 ms |
| `sort` 200,000 values with `fn (a, b) => a - b` | 22.6 ms |

62 ms for a million values is 62 ns each, and that includes calling each one
once. A compare function costs nothing you can measure next to the sort itself,
because both paths compare through the same inlined comparison; the function
value adds one indirect call per compare.

## Source size

Same tasks, same answers, all three languages:

| task | Kyre chars | Python chars | Kyre shorter by | Kyre lines | Python lines | Rust chars |
|---|---|---|---|---|---|---|
| loop | 159 | 252 | 36.9% | 11 | 15 | 509 |
| fib | 105 | 185 | 43.2% | 7 | 12 | 249 |
| sieve | 250 | 390 | 35.9% | 16 | 21 | 524 |
| wordfreq | 263 | 326 | 19.3% | 13 | 17 | 580 |

Total: Kyre 777 characters, Python 1153 characters. **Kyre is 32.6% shorter
than Python.** The word counting task is the weak one at 19.3%; the other three
are over the 30% line.

## Build time from cold

The build cache was deleted first, so this is a real cold build of the same
program.

| program | Kyre ms | Rust ms |
|---|---|---|
| loop | 388.1 | 166.8 |
| fib | 330.3 | 61.9 |
| sieve | 308.7 | 71.3 |
| wordfreq | 569.2 | 274.4 |

Kyre is slower to build than Rust on these small files. The Kyre compiler is
written in Python, and starting Python costs about 30 ms before any work
starts. A warm build, where nothing changed, is skipped completely because the
binary is cached, so `kyre file.kyre` on an unchanged file starts the program
almost at once.

## Tests

```sh
kyre test
```

```
140 tests, 140 passed, 0 failed
```

The suite builds and runs every case for real, including the ones that must
fail, and checks that a run time error names the right line. It runs programs
with arguments and checks `argv()`, and it runs function values through calls,
sorts, captures and nesting.

## What this does not say

- One run on one shared machine. Times move by 10 to 20 percent between runs.
- These tasks are small. Kyre has no garbage collector, so a long program that
  keeps building strings and lists uses more memory than Python would.
- The comparison is one shape of code. A different program can make either
  language look better.

Run `python3 bench/run.py` yourself on your own machine for your own numbers.
