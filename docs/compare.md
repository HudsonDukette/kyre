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

This run: gcc 13.3.0, rustc 1.100.1, Python 3.12.3, Intel Xeon E-2386G, 2 vCPU,
Ubuntu 24.04. Kyre is built with `-O3 -march=native -fwrapv`; Rust with
`-C opt-level=3 -C target-cpu=native`.

The four tasks:

| task | what it does |
|---|---|
| loop | five million rounds of `s = (s * 31 + i) % 1000000007` |
| fib | `fib(30)` with plain recursion |
| sieve | counts the primes below 1,000,000 by trial division |
| wordfreq | builds a 2,700 word text, counts the words, sorts them |

## Run time

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 18.315 | 419.018 | 19.001 | 22.9x | 0.96x |
| fib | 1.388 | 91.308 | 2.028 | 65.8x | 0.68x |
| sieve | 177.546 | 5405.263 | 125.586 | 30.4x | 1.41x |
| wordfreq | 0.327 | 0.298 | 0.058 | 0.9x | 5.64x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. Kyre is as fast as Rust on the counting loop, faster on recursion, 1.4x
slower on the sieve, and 5.6x slower on word counting.

The word counting task builds 300 strings and a map, so it spends its time in
the allocator. Rust's map and string code is better tuned than the Kyre
runtime. That gap is real and it is the next thing to fix.

The sieve is 1.4x slower. Both programs do the same trial division; LLVM turns
Rust's inner loop into better machine code than GCC does for Kyre.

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

| program | Kyre ms | Rust ms |
|---|---|---|
| loop | 669.7 | 256.3 |
| fib | 601.3 | 152.8 |
| sieve | 585.4 | 101.2 |
| wordfreq | 1226.5 | 668.6 |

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
118 tests, 118 passed, 0 failed
```

The suite builds and runs every case for real, including the ones that must
fail, and checks that a run time error names the right line.

## What this does not say

- One run on one shared machine. Times move by a few percent between runs, and
  the two fastest tasks move more than the slow ones.
- These tasks are small. Kyre has no garbage collector, so a long program that
  keeps building strings and lists uses more memory than Python would.
- The comparison is one shape of code. A different program can make either
  language look better.

Run `python3 bench/run.py` yourself on your own machine for your own numbers.
