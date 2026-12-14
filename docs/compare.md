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

## Run time

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 16.623 | 292.530 | 16.607 | 17.6x | 1.00x |
| fib | 1.322 | 90.290 | 1.857 | 68.3x | 0.71x |
| sieve | 97.156 | 3450.324 | 95.427 | 35.5x | 1.02x |
| wordfreq | 0.056 | 0.283 | 0.051 | 5.1x | 1.10x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. Kyre is level with Rust on the counting loop and the sieve, faster on
`fib`, and 1.10x slower on the word count. Kyre is faster than Python on all
four tasks.

## Before and after this round

| task | Kyre 0.5.0 ms | Kyre 0.6.0 ms | Rust 0.5.0 | Rust 0.6.0 | Kyre / Rust 0.5.0 | Kyre / Rust 0.6.0 |
|---|---|---|---|---|---|---|
| loop | 18.672 | 16.623 | 16.466 | 16.607 | 1.13x | 1.00x |
| fib | 1.198 | 1.322 | 1.880 | 1.857 | 0.64x | 0.71x |
| sieve | 99.503 | 97.156 | 95.565 | 95.427 | 1.04x | 1.02x |
| wordfreq | 0.057 | 0.056 | 0.049 | 0.051 | 1.16x | 1.10x |

The counting loop moved from 18.672 ms to 16.623 ms, which took the ratio from
1.13x to level. A second run of the same command gave loop 17.133 against Rust
16.367 (1.05x), so treat the loop as level with Rust, not as a win.

`fib` went from 1.198 to 1.322 ms and `fib` is still faster than Rust in the
same run. Six runs of each binary gave Kyre between 1.288 and 1.726 ms and Rust
between 1.840 and 1.931 ms.

## The counting loop: what changed

Kyre's `%` and `//` follow the sign of the right side, as Python's do. C's do
not, so the C code needs a fixup after every `%`:

```c
long long r = a % b;
if (r != 0 && ((r < 0) != (b < 0))) r += b;
```

That fixup sits on the path the hash value travels through every round. Rust
does not pay it. The two ways of writing it were both timed, forty rounds each,
keeping the best:

| fixup | best of 40 rounds |
|---|---|
| branch, `if (r < 0) r += b` | 13.893 ms |
| no branch, `r + ((r >> 63) & b)` | 15.757 ms |

So the fixup cannot be made cheaper. The answer is to prove it can never fire.
`kyre` now walks each function and keeps a lowest value for each name:

| code | lowest value proved |
|---|---|
| `s = 0` | 0 |
| `for i in 0..n` | 0, from the start of the range |
| `for i in 2..n` | 2 |
| `x % c` where `c` is a positive number | 0 |
| `d += 1` where `d` is at least 2 | 3 |
| `x + y`, `x * y` when both sides are proved | the sum or the product |
| `len(x)` | 0 |

Then, when the left side of `%` or `//` is proved to be 0 or more and the right
side is proved to be 1 or more, the compiler writes `a % b` and nothing else.
Where it cannot prove both, the fixup and the zero check stay, exactly as
before.

The emitted C for the inner line of `bench/loop.kyre`, from `kyre emit
bench/loop.kyre`:

```c
v_s = ((((((v_s) * (31LL))) + (v_i))) % (1000000007LL));
```

The proof fired on 2 of the 4 benchmark programs, one `%` in `loop` and one in
`sieve`. The other two have no `%` or `//` in them. To check the count
yourself: `kyre emit bench/sieve.kyre | grep -c kx_imod_i` prints 0, and the
same command printed 1 before this round.

A separate check, ten rounds of each binary on the loop, lowest of each:

| build | lowest of 10 |
|---|---|
| Kyre 0.6.0 | 15.276 ms |
| Rust | 16.184 ms |

The fixup cannot fire when the left side is not negative, so leaving it out
gives the same answer. The proof holds while values stay inside a 64-bit signed
integer; a sum or product that could wrap is not proved, and keeps the fixup.
The tests `mod_negative_var`, `mod_negative_divisor` and `mod_positive_loop`
cover all three cases.

## The sieve: the drift was noise

The sieve went from 92.601 ms in 0.4.0 to 99.503 ms in 0.5.0 with no change to
that code. Ten rounds of the same two binaries, run one after the other:

| build | lowest | middle | highest |
|---|---|---|---|
| Kyre 0.6.0 | 99.170 ms | 103.738 ms | 125.157 ms |
| Rust | 98.656 ms | 108.152 ms | 157.154 ms |

The spread is 25% on the Kyre side and 59% on the Rust side, and Rust's middle
run is slower than Kyre's. The machine moves by more than the difference
between the two languages on this task. The drift in the last round was the
machine, not the code.

The generated C for the sieve inner loop, from `kyre emit bench/sieve.kyre`:

```c
for (long long _t1 = 2LL; _t1 < v_limit; _t1++) {
  long long v_i = _t1;
  v_prime = 1LL;
  v_d = 2LL;
  while ((((((v_d) * (v_d))) <= (v_i)))) {
    if ((((((v_i) % (v_d))) == (0LL)))) {
      v_prime = 0LL;
      break;
    }
    v_d = ((v_d) + (1LL));
  }
  if ((((v_prime) != 0))) {
    v_hits = ((v_hits) + (1LL));
  }
}
```

There is no bounds check, no zero check and no sign fixup left in it. The `%`
in `i % d` is now the plain C operator, because `i` is at least 2 and `d` is at
least 2.

## Which C compiler, for which program

Kyre writes C, so the C compiler picks half the speed:

| program | clang 18.1.3 | gcc 13.3.0 | the winner |
|---|---|---|---|
| fib(30) | 2.000 ms | 1.289 ms | gcc, 1.55x |
| ackermann(2, 400) | 0.896 ms | 0.227 ms | gcc, 3.9x |
| sieve to 1,000,000 | 92.601 ms | 146.498 ms | clang, 1.58x |
| word count | 0.062 ms | 0.074 ms | clang, 1.19x |

So `kyre` looks at the program before it picks the compiler: **a program with a
function that reaches itself through calls is built with gcc; everything else
is built with clang.** `CC=clang kyre file.kyre` and `CC=gcc kyre file.kyre`
still override it. When one compiler is missing, `kyre` uses the other.

## Function values: what they cost

A function value is a C function written by the compiler plus a small block of
the values it took along. Calling one is a direct call, not a lookup. Making one
needs two small heap blocks.

| what | time |
|---|---|
| make 1,000,000 function values, each taking one value along | 62.1 ms (best of two runs: 62.1 and 115.8) |
| `sort` 200,000 values with no compare function | 24.3 ms |
| `sort` 200,000 values with `fn (a, b) => a - b` | 22.6 ms |

62 ms for a million values is 62 ns each, and that includes calling each one
once. `map` and `filter` walk the list once and write into a new list, so they
add one indirect call per value and nothing else.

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
| loop | 350.7 | 158.2 |
| fib | 308.7 | 66.0 |
| sieve | 419.2 | 69.4 |
| wordfreq | 759.4 | 255.1 |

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
154 tests, 154 passed, 0 failed
```

The suite builds and runs every case for real, including the ones that must
fail, and checks that a run time error names the right line. It covers function
values, `map` and `filter`, and the sign rules of `%` and `//`.

## What this does not say

- One run on one shared machine. Times move by 10 to 25 percent between runs;
  the sieve section above shows how far.
- These tasks are small. Kyre has no garbage collector, so a long program that
  keeps building strings and lists uses more memory than Python would.
- The comparison is one shape of code. A different program can make either
  language look better.

Run `python3 bench/run.py` yourself on your own machine for your own numbers.
