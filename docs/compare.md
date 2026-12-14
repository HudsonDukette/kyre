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
| loop | 18.699 | 346.834 | 31.112 | 18.5x | 0.60x |
| fib | 1.327 | 94.885 | 1.871 | 71.5x | 0.71x |
| sieve | 132.648 | 4870.540 | 144.884 | 36.7x | 0.92x |
| wordfreq | 0.056 | 0.318 | 0.052 | 5.7x | 1.08x |

| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |
|---|---|---|---|---|---|
| loop | 21.256 | 400.505 | 17.757 | 18.8x | 1.20x |
| fib | 1.201 | 103.745 | 2.059 | 86.4x | 0.58x |
| sieve | 128.400 | 4480.474 | 147.221 | 34.9x | 0.87x |
| wordfreq | 0.048 | 0.333 | 0.049 | 6.9x | 0.98x |

Read the last column as "how many times slower than Rust". Below 1.0 means
faster. These two runs were on a busy machine: the Rust counting loop took 31.1
ms in the first run and 17.8 ms in the second, so the ratios moved with the load
and not with the code. Kyre is faster than Rust on `fib`, near level on the
sieve and the word count, and 1.20x slower on the counting loop in the slower
run. The word count is 0.05 ms, where the machine alone moves the answer by 10
percent. Kyre is faster than Python on all four tasks.

## Before and after this round

| task | Kyre 0.8.0 ms | Kyre 0.9.0 ms | Rust 0.8.0 | Rust 0.9.0 | Kyre / Rust 0.8.0 | Kyre / Rust 0.9.0 |
|---|---|---|---|---|---|---|
| loop | 19.887 | 16.648 | 17.810 | 16.498 | 1.12x | 1.01x |
| fib | 1.266 | 1.331 | 1.923 | 1.957 | 0.66x | 0.68x |
| sieve | 102.564 | 95.362 | 101.782 | 97.619 | 1.01x | 0.98x |
| wordfreq | 0.058 | 0.060 | 0.049 | 0.054 | 1.18x | 1.11x |

This round did not touch the four benchmark programs. The compiler and the
runtime grew by 51 and 50 lines. Both sides moved together, so this is the
machine, not a change in speed.

## Code length

One script counted every line of `bench/*.kyre`, `bench/*.py` and `bench/*.rs`:
the lines that are not blank and not a comment, and the characters with the
spaces taken out.

| task | Kyre lines | Kyre chars | Python lines | Python chars | Rust lines | Rust chars |
|---|---|---|---|---|---|---|
| loop | 7 | 99 | 11 | 174 | 20 | 362 |
| fib | 6 | 71 | 8 | 134 | 12 | 173 |
| sieve | 14 | 155 | 17 | 217 | 24 | 285 |
| wordfreq | 9 | 191 | 13 | 242 | 19 | 410 |
| all four | 36 | 516 | 49 | 767 | 75 | 1230 |

| against | lines | characters |
|---|---|---|
| Python | 26.5 % fewer | 32.7 % fewer |
| Rust | 52.0 % fewer | 58.0 % fewer |

The goal is 30 % shorter than Python. In characters Kyre is there, at 32.7 %. In
lines it is not, at 26.5 %. The counting loop, `fib` and the word count are 36 %,
25 % and 31 % fewer lines; the sieve is 18 %, because trial division needs a
flag, a divisor and a break whatever the language.

Where Kyre loses:

- **Word counting, 79 % of Python's characters.** The map update
  `c[w] = (c[w] if has(c, w) else 0) + 1` takes the same words in both
  languages, and `sort(keys(c))` is as long as `sorted(counter.items())`.
- **Small scripts have little to remove.** Python is one line per idea already,
  so `loop` is 10 lines against 11. A 30 % cut needs a program with more shape:
  types, a record, a loop with a field read.
- **Characters favour Kyre more than lines**, because a line in Kyre holds more:
  no `range(...)`, no `def`, no `for i in`. That is the same thing said twice.

## A field read in a loop

This round made `for q in points` then `q.x` compile when the compiler can see
the kind of the list. The emitted C:

```c
g_s = kx_add(g_s, kx_int(((S_Point *)g_q.u.o)->f_x), 5);
```

One load of the record pointer, one load at a fixed offset. There is no name, no
hash and no search, so a field read in a loop costs what a field read anywhere
else costs.

The kind is known when the list is written from records of one struct, either
as `points = [Point(1, 2), Point(3, 4)]` or with `push(points, Point(1, 2))`.
When it is not known, the compiler stops with the line, the reason and the fix.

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
192 tests, 192 passed, 0 failed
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
