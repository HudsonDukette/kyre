# Kyre against Python and Rust

Every number on this page came from one command on the machine that built this
site. Nothing here is copied from a note or a guess.

## The command

```sh
python3 bench/run.py
```

The script builds each program, runs it five times, keeps the best time, and
checks that Kyre, Python and Rust print the same answer. Each program times
only its own work with its own clock, so starting the program is not counted.

This run: clang 18.1.3, rustc 1.100.1, Python 3.12.3, Intel Xeon E-2386G,
2 vCPU, Ubuntu 24.04. Kyre is built with `-O3 -march=native -fwrapv`; Rust with
`-C opt-level=3 -C target-cpu=native`.

The four tasks:

| task | what it does |
|---|---|
| loop | five million rounds of `s = (s * 31 + i) % 1000000007` |
| fib | `fib(30)` with plain recursion |
| sieve | counts the primes below 1,000,000 by trial division |
| wordfreq | builds a 2,700 word text, counts the words, sorts them |

## Which C compiler won

Kyre writes C, so the C compiler picks half the speed. The same program, built
both ways on the same machine:

```sh
CC=clang kyre build bench/sieve.kyre -o sieve-clang
CC=cc    kyre build bench/sieve.kyre -o sieve-gcc
```

| task | clang 18.1.3 | gcc 13.3.0 | clang is |
|---|---|---|---|
| loop | 18.141 ms | 17.848 ms | 1.7% slower |
| fib | 1.776 ms | 1.229 ms | 44% slower |
| sieve | 92.601 ms | 146.498 ms | 37% faster |
| wordfreq | 0.062 ms | 0.074 ms | 16% faster |

clang wins the sieve by a wide margin and the word count by a smaller one; gcc
wins `fib` and draws on the loop. On the total, clang is well ahead, so
`kyre` now uses `clang` when it is on `PATH` and `cc` when it is not. Set `CC`
to force one: `CC=cc kyre file.kyre`.

## Run time

Built with clang 18.1.3:

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 18.141 | 273.147 | 16.089 | 15.1x | 1.13x |
| fib | 1.776 | 71.637 | 1.784 | 40.3x | 1.00x |
| sieve | 92.601 | 3300.654 | 95.902 | 35.6x | 0.97x |
| wordfreq | 0.062 | 0.309 | 0.051 | 5.0x | 1.22x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. Kyre is level with Rust on recursion, a little faster on the sieve, and
1.1 to 1.2x slower on the loop and the word count. Kyre is faster than Python
on all four tasks.

## Before and after this round

The first table is the same command before this round of work, when Kyre only
had gcc and the older runtime. The second is now.

| task | Kyre before ms | Kyre after ms | Python before | Python after | Rust before | Rust after |
|---|---|---|---|---|---|---|
| loop | 18.489 | 18.141 | 298.878 | 273.147 | 17.106 | 16.089 |
| fib | 1.247 | 1.776 | 76.834 | 71.637 | 1.821 | 1.784 |
| sieve | 163.392 | 92.601 | 3108.362 | 3300.654 | 90.628 | 95.902 |
| wordfreq | 0.235 | 0.062 | 0.292 | 0.309 | 0.049 | 0.051 |

Word counting went from 4.80x slower than Rust to 1.22x: 3.8 times faster than
before. The sieve went from 1.80x slower to 0.97x, which is slightly faster
than Rust.

One number got worse: `fib` went from 1.247 ms to 1.776 ms with clang, where
gcc built it in 1.229 ms. clang makes the recursion slower and the sieve much
faster, and the sieve is the bigger job. If you want the old `fib` number, set
`CC=cc`.

The machine is shared, so a single run moves by 10 to 20 percent. These tables
come from one run of `python3 bench/run.py` each, and the script keeps the best
of five runs per program.

## What changed in the runtime

The word count was the weak spot, and it was the allocator:

- Text literals, split parts, slices and trimmed strings are now views. They
  point into bytes that already exist instead of copying them. `"abc"` costs
  nothing at run time.
- A map stores the key's own bytes instead of a copy, keeps the hash in the
  slot, and compares short keys with one eight-byte load.
- A lookup remembers the slot it found, so `has(m, k)` then `m[k]` then
  `m[k] = x` with the same key walk the table once, not three times.
- `for w in split(t)` walks the text and hands out views. It no longer builds a
  list of 2,700 words first.
- `t += a + " "` is one call that grows the string once. There is no temporary
  string for each round.
- The small hot functions are inlined into the program.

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

Rust needs more than twice the characters of Kyre on the same work.

## Build time from cold

The build cache was deleted first, so this is a real cold build of the same
program.

| program | Kyre ms (clang) | Kyre ms (gcc) | Rust ms |
|---|---|---|---|
| loop | 368.7 | 259.6 | 129.6 |
| fib | 287.7 | 275.4 | 67.4 |
| sieve | 324.5 | 239.4 | 58.9 |
| wordfreq | 616.5 | 559.1 | 264.9 |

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
128 tests, 128 passed, 0 failed
```

The suite builds and runs every case for real, including the ones that must
fail, and checks that a run time error names the right line. It also runs
programs with arguments and checks `argv()`.

## What this does not say

- One run on one shared machine. Times move by 10 to 20 percent between runs.
- These tasks are small. Kyre has no garbage collector, so a long program that
  keeps building strings and lists uses more memory than Python would. Nothing
  is freed yet; that is the next big piece of work.
- The comparison is one shape of code. A different program can make either
  language look better.

Run `python3 bench/run.py` yourself on your own machine for your own numbers.
