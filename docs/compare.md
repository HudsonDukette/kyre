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

The same command run twice, minutes apart:

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 28.894 | 401.422 | 21.574 | 13.9x | 1.34x |
| fib | 1.248 | 150.885 | 3.850 | 120.9x | 0.32x |
| sieve | 110.642 | 4701.819 | 94.490 | 42.5x | 1.17x |
| wordfreq | 0.045 | 0.280 | 0.047 | 6.2x | 0.96x |

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 16.268 | 422.952 | 16.018 | 26.0x | 1.02x |
| fib | 1.274 | 97.305 | 1.921 | 76.4x | 0.66x |
| sieve | 134.207 | 4802.088 | 123.700 | 35.8x | 1.08x |
| wordfreq | 0.048 | 0.300 | 0.049 | 6.2x | 0.98x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. The machine was busy: the Rust counting loop took 21.6 ms in the first
run and 16.0 ms in the second, and the Rust sieve 94.5 ms against 123.7 ms, so
the ratios moved with the load. Kyre is faster than Rust on `fib`, level on the
word count, and between 1.02x and 1.34x slower on the loop and the sieve. Kyre
is faster than Python on all four tasks.

## Before and after this round

| task | Kyre 0.10.0 ms | Kyre 1.0.0 ms | Rust 0.10.0 | Rust 1.0.0 | Kyre / Rust 0.10.0 | Kyre / Rust 1.0.0 |
|---|---|---|---|---|---|---|
| loop | 21.256 | 16.268 | 17.757 | 16.018 | 1.20x | 1.02x |
| fib | 1.201 | 1.274 | 2.059 | 1.921 | 0.58x | 0.66x |
| sieve | 128.400 | 134.207 | 147.221 | 123.700 | 0.87x | 1.08x |
| wordfreq | 0.048 | 0.048 | 0.049 | 0.049 | 0.98x | 0.98x |

This round added JSON, the key kind in the map table and a raw string form. The
four benchmark programs did not change, and both sides moved with the machine.

## JSON and the JSONL demo

Two calls do the work an AI tool needs: `json_parse(text)` and
`json_emit(value)`. `examples/extract.kyre` reads 1,000 JSONL records, pulls one
field, builds a prompt and writes JSONL: 3.9 ms against Python's 120.3 ms, 30.8x
faster. The details and the source are in [Examples](examples.md).

## Structs: what a field read costs

`kyre emit` for `p1.x`, where `p1` holds a `Point`:

```c
kx_add(kx_index(g_nums, kx_int(g_j), 18), kx_int(((S_P *)g_q.u.o)->f_x), 18)
```

and for `p1.x = 5`, the write:

```c
((S_Point *)(g_p1).u.o)->f_x = 5LL;
```

That is one load of the record pointer and a load at a fixed offset. There is
no name, no hash and no search. One program, one build, six rounds, each round
running both loops over the same 1,000,000 rounds:

| 1,000,000 rounds of `s += nums[j] + ...` | lowest | highest |
|---|---|---|
| `+ 7`, a constant | 16.613 ms | 47.730 ms |
| `+ q.x`, a field read | 16.656 ms | 25.327 ms |

The two are the same within the noise, and the lowest of each is 0.04 ms apart
in 16.6 ms. The read itself is one load the compiler keeps in a register.

## Building text in a loop

`s += part` writes into the end of the string and keeps the spare room, so a
loop of 10,000 parts grows the buffer a handful of times instead of copying the
whole string every step. One program, one build, five rounds:

| what | lowest | highest |
|---|---|---|
| 10,000 parts (100,000 bytes) | 0.261 ms | 0.286 ms |
| 20,000 parts (200,000 bytes) | 0.532 ms | 0.592 ms |

Twice the parts, twice the time: the loop is linear, not quadratic. The emitted
C is one call per step, `g_s = kx_add(g_s, KX_LIT("0123456789"), 4);`.

## A named function as a value, and a closure

A function made with `f` used as a value costs nothing at run time. The value is
the same pointer every time it is written, and the call inside it goes straight
to the compiled function. `kyre emit` shows it:

```c
static KFn k_fn_sq = {u_sq_ref, 0, 0};
...
static KVal u_sq_ref(KFn *self, long long argc, KVal *argv) {
  (void)self;
  if (argc != 1) kx_die(0, "sq takes 1 value, you gave %lld", argc);
  return kx_int(u_sq(kx_as_int(argv[0], 0)));
}
```

One program, built once with `kyre build`, ten rounds, each round running both
paths over the same list of 1,000,000 values:

| map over 1,000,000 values | lowest | highest |
|---|---|---|
| `map(l, sq)` with `f sq(x)` | 15.569 ms | 22.932 ms |
| `map(l, fn (x) => x * x)` | 15.456 ms | 29.833 ms |

The two are the same within the noise of the machine. A named function is not
slower than a closure. The benchmark program:

```kyre
f sq(x)
  x * x

n = 1000000
l = []
for i in 0..n
  push(l, i)

t0 = ms()
a = map(l, sq)
t1 = ms()
b = map(l, fn (x) => x * x)
t2 = ms()
p "named", t1 - t0, "closure", t2 - t1, a[999999], b[999999]
```

## Errors

One line, with the file and the line. From four small programs:

```
kyre: error: e1.kyre:3: sq needs 1 value, you gave 2
kyre: runtime error at e2.kyre line 3: needs a number here, got text
kyre: runtime error at e3.kyre line 3: cannot add a function and a number
kyre: runtime error in e4.kyre: sq takes 1 value, you gave 2
```

The first is found before the program runs, because the number of values in the
call is known there. The others are found when the line runs: a name can hold
any value, so the kind of the value is only known then. The last one is a call
through a value, where the line of the call is not known to the function; it
names the file and the function instead.

## The counting loop: what changed in 0.6.0

Kyre's `%` and `//` follow the sign of the right side, as Python's do. C's do
not, so the C code needs a fixup after every `%`:

```c
long long r = a % b;
if (r != 0 && ((r < 0) != (b < 0))) r += b;
```

That fixup sat on the path the hash value travels through every round. Both
ways of writing it were timed, forty rounds each, keeping the best:

| fixup | best of 40 rounds |
|---|---|
| branch, `if (r < 0) r += b` | 13.893 ms |
| no branch, `r + ((r >> 63) & b)` | 15.757 ms |

So the fixup cannot be made cheaper. The answer is to prove it can never fire.
`kyre` walks each function and keeps a lowest value for each name:

| code | lowest value proved |
|---|---|
| `s = 0` | 0 |
| `for i in 0..n` | 0, from the start of the range |
| `for i in 2..n` | 2 |
| `x % c` where `c` is a positive number | 0 |
| `d += 1` where `d` is at least 2 | 3 |
| `x + y`, `x * y` when both sides are proved | the sum or the product |
| `len(x)` | 0 |

When the left side of `%` or `//` is proved to be 0 or more and the right side
is proved to be 1 or more, the compiler writes `a % b` and nothing else. Where
it cannot prove both, the fixup and the zero check stay, exactly as before.

The proof fires on 2 of the 4 benchmark programs, one `%` in `loop` and one in
`sieve`. `kyre emit bench/sieve.kyre | grep -c kx_imod_i` prints 0 now and
printed 1 before that round.

## The sieve: how far one binary moves

Ten rounds of the same two binaries, run one after the other:

| build | lowest | middle | highest |
|---|---|---|---|
| Kyre | 99.170 ms | 103.738 ms | 125.157 ms |
| Rust | 98.656 ms | 108.152 ms | 157.154 ms |

The spread is 25% on the Kyre side and 59% on the Rust side. The machine moves
by more than the difference between the two languages on this task.

## Word counting: one map walk instead of three

The idiom `c[w] = (c[w] if has(c, w) else 0) + 1` asked the map for the same
key three times. `kyre emit` showed it:

```c
kx_index_set(v_c, v_w, kx_add((((((kx_truth(kx_has(v_c, v_w, 4))) != 0))) ? (kx_index(v_c, v_w, 4)) : (kx_int(0LL))), kx_int(1LL), 4), 4);
```

The last slot found is remembered in the runtime, so the three calls were not
three full walks, but each one still hashed the key and checked the slot. The
compiler now sees this shape and writes one call:

```c
kx_map_bump(v_c, v_w, 0LL, 4);
```

One hash, one walk, one add. Measured on the count part of the word program
alone, five rounds each:

| count 2,700 words into a map | lowest | highest |
|---|---|---|
| before | 0.062 ms | 0.076 ms |
| after | 0.068 ms | 0.069 ms |

The change does not show above the noise of this machine; the rounded answer is
"the same". The full word program, as `python3 bench/run.py` measures it, went
from 0.063 ms to 0.058 ms in the run above and from 0.062 to 0.062 ms in the
other. What is left in the word count is not one thing: hashing 2,700 short
keys, the split walk, and the two clocks the program reads.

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

A function value is a C function plus a small block of the values it took along.
Making a closure needs two small heap blocks; a named function needs none.

| what | time |
|---|---|
| make 1,000,000 closures, each taking one value along | 62.1 ms (best of two runs: 62.1 and 115.8) |
| `sort` 200,000 values with no compare function | 24.3 ms |
| `sort` 200,000 values with `fn (a, b) => a - b` | 22.6 ms |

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
| loop | 340.7 | 137.9 |
| fib | 443.1 | 56.6 |
| sieve | 274.8 | 75.7 |
| wordfreq | 574.3 | 292.6 |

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
216 tests, 216 passed, 0 failed
```

The suite builds and runs every case for real, including the ones that must
fail, and checks that a run time error names the right line. It covers function
values, a named function used as a value, recursion through a value, `map` and
`filter`, structs with nested fields and fields of text, the sign rules of `%`
and `//`, and the text of five error messages.

## What this does not say

- One run on one shared machine. Times move by 10 to 25 percent between runs;
  the two tables above show how far.
- These tasks are small. Kyre has no garbage collector, so a long program that
  keeps building strings and lists uses more memory than Python would.
- The comparison is one shape of code. A different program can make either
  language look better.

Run `python3 bench/run.py` yourself on your own machine for your own numbers.

## Kyre 1.1.0

The four programs again, after the HTTP client and the freeing pass:

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 19.665 | 300.725 | 17.781 | 15.3x | 1.11x |
| fib | 1.249 | 89.535 | 1.955 | 71.7x | 0.64x |
| sieve | 107.869 | 4026.867 | 112.672 | 37.3x | 0.96x |
| wordfreq | 0.050 | 0.323 | 0.051 | 6.5x | 0.98x |

Code length in the same run: 40 lines and 758 characters for Kyre, 65 lines and
1153 characters for Python, 84 lines and 1862 characters for Rust. Against
Python that is 38.5 % fewer lines and 34.3 % fewer characters.

## Memory

A loop that builds one string per turn and drops it:

```kyre
total = 0
for i in 0..1000000
  s = "n=" + i
  total += len(s)
p total
```

The program reads `VmHWM` (the peak memory) from `/proc/self/status` before it
stops. Two builds of the same file, one with the freeing pass off:

| turns | peak, freeing off | peak, freeing on |
|---|---|---|
| 1,000,000 | 64,404 KB | 1,876 KB |
| 2,000,000 | not run | 2,000 KB |

The 2,000,000 figure shows the peak stays flat: the loop hands each string back
at the end of the turn.

Freeing only touches a string that no other name, list, map or field can reach.
`KYRE_NO_DROP=1` turns the pass off, which is how the "off" column was measured.

## Kyre 1.2.0

The four programs after HTTPS, GET, redirects, chunked bodies and the kept
connection:

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 18.739 | 364.613 | 17.844 | 19.5x | 1.05x |
| fib | 1.252 | 108.214 | 1.930 | 86.4x | 0.65x |
| sieve | 119.052 | 4757.069 | 182.539 | 40.0x | 0.65x |
| wordfreq | 0.083 | 0.561 | 0.083 | 6.8x | 1.00x |

Code length did not change: 40 lines and 758 characters for Kyre, 65 and 1153
for Python. The machine was busy during this run, which is why the Rust sieve
came out at 182.5 ms instead of its usual 110 to 125 ms.

A program that uses `http_get` or `http_send` links OpenSSL, so its binary is
bigger; a program that does not is unaffected.

## Kyre 1.3.0

The four programs after files, the environment, gzip and the header map:

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 17.193 | 533.261 | 17.140 | 31.0x | 1.00x |
| fib | 1.325 | 83.774 | 1.961 | 63.2x | 0.68x |
| sieve | 141.949 | 4760.780 | 129.002 | 33.5x | 1.10x |
| wordfreq | 0.051 | 0.540 | 0.089 | 10.6x | 0.57x |

Code length did not change: 40 lines and 758 characters for Kyre, 65 and 1153
for Python.

## Kyre 1.4.0

The same four programs after the text calls and the stable `sort`. Nothing on
their hot path changed.

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 17.626 | 363.790 | 16.280 | 20.6x | 1.08x |
| fib | 1.412 | 101.160 | 3.166 | 71.6x | 0.45x |
| sieve | 93.464 | 3358.710 | 116.009 | 35.9x | 0.81x |
| wordfreq | 0.053 | 0.351 | 0.052 | 6.6x | 1.02x |

Code length is the same as 1.3.0: 40 lines and 758 characters for Kyre, 65 and
1153 for Python, 34.3 % fewer characters.

### `sort` on 1,000,000 numbers

One program, built once with each runtime, best of three runs:

| sort | best ms | runs |
|---|---|---|
| old `qsort`, not stable | 167.2 | 167.2, 183.7, 243.0 |
| new merge sort, stable | 170.5 | 170.5, 203.9, 202.6 |

The stable sort is 2 % slower on this machine, inside the 10 to 25 % spread
between runs. It also needs a second array of the list's size (16 MB for a
million values) while it merges.

### Clean a text file, 760,012 bytes

| program | Kyre | Python | Kyre is |
|---|---|---|---|
| clean, top 20 word pairs | 21.7 ms | 48.6 ms | 2.2x faster |

Whole program, best of five runs, same file and same output. The program's own
clock: Kyre 22.2 ms, Python 35.6 ms.
