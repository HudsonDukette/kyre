# Kyre

A small, fast programming language built for code written by AI.

By **Hudson Dukette**.

Version 1.4.0. Docs: https://kyre-docs-pmeatg.freebuff.site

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
| loop, 5M hash rounds | 17.2 ms | 533.3 ms | 17.1 ms | 31.0x faster | level |
| fib(30) | 1.33 ms | 83.8 ms | 1.96 ms | 63.2x faster | 1.48x faster |
| sieve to 1,000,000 | 141.9 ms | 4761 ms | 129.0 ms | 33.5x faster | 1.10x slower |
| word count | 0.051 ms | 0.540 ms | 0.089 ms | 10.6x faster | 1.75x faster |

Kyre is faster than Python on all four tasks, faster than Rust on `fib` and the
sieve in this run, and level with Rust on the counting loop. The machine moves by 10 to 25
percent between runs, so treat the last column as "level" for anything near
1.0; the same command run twice is in [docs/compare.md](docs/compare.md)
together with every number on this page.

### Code length

The same four programs, counting the lines that are not blank and not a
comment, and the characters with the spaces taken out:

| task | Kyre lines | Kyre chars | Python lines | Python chars | Rust lines | Rust chars |
|---|---|---|---|---|---|---|
| loop | 8 | 143 | 15 | 252 | 22 | 509 |
| fib | 7 | 105 | 12 | 185 | 14 | 249 |
| sieve | 15 | 253 | 21 | 390 | 26 | 524 |
| word count | 10 | 257 | 17 | 326 | 22 | 580 |
| **all four** | **40** | **758** | **65** | **1153** | **84** | **1862** |

Against Python: 38.5 % fewer lines and 34.3 % fewer characters. Against Rust:
52.4 % fewer lines and 59.3 % fewer characters.

The goal is 30 % shorter than Python. Both counts pass it in this run.

Where the lines still go: the sieve, at 15 lines against 21, because the trial
division needs a flag, a divisor and a break. `fib` is at 6 lines against 12,
the word count at 9 against 17.

## In this repo

| path | what it is |
|---|---|
| `kyre`, `duk` | the commands (`duk` is the old short name, same compiler) |
| `kyre.py` | the whole compiler: 2,751 lines |
| `rt/kyrert.h` | the C runtime every program uses: 2,881 lines |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | the manual: install, first program, syntax, library, comparison |
| `bench/` | the same four tasks in Kyre, Python and Rust, and `run.py` |
| `tests/` | 294 tests, run with `kyre test` |
| `examples/` | a Markov generator, a word-frequency CLI, a JSONL extractor, a model talker and a job runner |

## Kyre 1.3

Version 1.3 lets one Kyre program do a whole job on its own: read a key from the
environment, call a model, and save the answer to a file.

What 1.3 includes: `write(path, text)` and `append(path, text)` that give back
an error value, `env(name)` and `env(name, default)`, `now()` for a timestamp,
gzip decoding built into the client and as `gunzip(bytes)`, and a `request`
call that takes headers of your own, so a key can be sent. `examples/writeup.kyre`
is the whole job in one file.

What 1.3 does not have, and is honest about:

- No collector. A value stored in a list, a map or a field is kept.
- No cookies, no proxy, no HTTP/2, and no gzip other than the one the client
  decodes (it sends `Accept-Encoding: gzip` and decodes the reply).
- No file delete, rename or directory listing. `write`, `append` and `read`
  only.
- No threads. One request at a time.
- `kyre run` compiles the C first, so it starts in about 0.7 to 0.9 s.

## New in 1.4.0

- **Text and list calls**, built into the compiler, in C:

```
split(s, sep)   splitlines(s)   join(l, sep)      trim(s)
upper(s)        lower(s)        replace(s, a, b)  contains(s, a)
starts(s, a)    ends(s, a)      slice(s, from, to)
find(s, a)      index(l, v)
```

```kyre
p replace(lower(trim("  Pipe, Token ,pipe ")), ",", " ")
# pipe  token  pipe
p splitlines("a\r\nb\n")        # ["a", "b"]
p split("abc", ",")              # ["abc"]  (separator not there)
p split("", ",")                 # [""]
p slice("abcdef", 1, 4)          # bcd
p slice("abcdef", -3, -1)        # de
p find("banana", "na")           # 2
p find("banana", "zz")           # -1
p index([5, 6, 7], 6)            # 1
p contains("hello", "ell")       # true
```

- **`sort` is stable, and takes a key function.** `sort(l)` is a merge sort, so
  two equal values keep the order they came in. `sort(l, fn (x) => key)` calls
  the function once for each value and sorts by what it gives back;
  `sort(l, fn (a, b) => ...)` with two names still compares.

```kyre
rows = [{"n": 3, "t": "a"}, {"n": 1, "t": "b"}, {"n": 3, "t": "c"}]
p sort(rows, fn (r) => r["n"])   # 1, then 3 a, then 3 c
```

  `sort` on 1,000,000 numbers: 170.5 ms, best of three runs, against 167.2 ms
  for the old `qsort`. So it is 2 % slower, and it asks for one more array of
  the same size as the list (16 MB for a million values) while it runs. The
  stable order is what 1.4 buys; the old `qsort` was not stable.

- **`examples/clean.kyre`**: a real text job. It reads a 760,012 byte file,
  trims every line, drops the empty lines, lowers the case, turns tabs into
  spaces, splits on whitespace, counts the word pairs and prints the top 20.
  On 25,472 lines it takes 21.7 ms, best of five runs of the whole program;
  `examples/clean.py` does the same in Python and takes 48.6 ms. The Kyre output
  and the Python output are the same 20 lines in the same order.
  `examples/make_corpus.py` writes the file.

- 294 tests, run with `kyre test`.

## New in 1.3.0

- **Files.** `write(path, text)` makes the file or replaces it, `append(path,
  text)` adds to the end. Both give back `nil` or an error value with `errmsg`.
  `read(path)` reads it back. `write` with two values is now a file write;
  `write` with one value still prints with no line end, as before.

```kyre
write("out.txt", "hello\n")
append("out.txt", "more\n")
p read("out.txt")            # hello
```
  A path that cannot be written gives `error: cannot write /nope/x.txt: No such
  file or directory`.

- **Environment.** `env("OPENAI_API_KEY")` gives the text or `nil`;
  `env("KYRE_MODEL", "gpt-4o-mini")` gives the default when the name is unset.
  The key stays in the environment, never in the source.

- **gzip.** The client sends `Accept-Encoding: gzip` and decodes a gzipped body
  itself. `gunzip(bytes)` does the same in a program, and hands plain bytes back
  as they are. The inflater is 200 lines of plain C in the runtime, so nothing
  has to be installed. Checked against `https://api.github.com`, which answers
  `content-encoding: gzip`: the body parsed to the same JSON as the curl call.

- **Headers of your own.** `request(method, url, body, headers, ms)` takes a map
  of headers, so a program can send `Authorization: Bearer …` or anything else.
  `http_get` and `http_send` are the same call without them.

- **`examples/writeup.kyre`**: reads `OPENAI_API_KEY`, asks an OpenAI-shaped
  endpoint one question, reads the answer, and saves it as
  `answer-<timestamp>.md` in `KYRE_OUT_DIR`. No key was on the machine that
  built this release, so it was run against `tools/stub_model.py`, and the
  output says `stub reply to: …`, not a model reply.

- 251 tests, run with `kyre test`.

## New in 1.2.0

- **HTTPS, with the system OpenSSL.** `http_get` and `http_send` take a full
  URL and pick TLS when it says `https://`.

```kyre
r = http_get("https://api.github.com/repos/HudsonDukette/kyre", 20000)
if is_err(r)
  p "error:", errmsg(r)
else
  d = json_parse(r["body"])
  p r["status"], d["full_name"], d["stargazers_count"]
```

  Real output, beside curl on the same machine:

```
$ ./get
200 https://api.github.com/repos/HudsonDukette/kyre
HudsonDukette/kyre 0
$ curl -s https://api.github.com/repos/HudsonDukette/kyre | ...
HudsonDukette/kyre 0
```

- **A POST to a real HTTPS echo server** returns the body it got:

```
$ ./post
200 https://postman-echo.com/post
{hello: kyre, n: 12}
$ curl -X POST -d '{"hello":"kyre","n":12}' https://postman-echo.com/post
{'hello': 'kyre', 'n': 12}
```

- **Redirects, chunked bodies and a kept connection.** Five redirect hops, a
  `Location` that is a full URL or a path, chunked decoding, and a second
  request to the same host on the same socket. Each one has a test against a
  local server.
- **The certificate is checked.** A server certificate that the machine does
  not trust stops the call with an error value that says so. `KYRE_CA_FILE`
  adds one more trusted certificate, which is how the tests trust their own
  server.
- **`examples/talk.kyre` takes a URL**, so the model demo can reach an https
  endpoint as well as a local one.
- 238 tests, run with `kyre test`.

## New in 1.1.0

- **HTTP over plain TCP.** `http_post(host, port, path, body, ms)` sends a POST
  with a JSON body. It gives back a map with `status`, `headers` and `body`, or
  an error value that says what went wrong. `use std` gives `reply(v)`, which
  turns that map into a `Reply` struct with `status: int`, `headers: map` and
  `body: str`.

```kyre
use std

r = http_post("127.0.0.1", 8080, "/completion", json_emit({"prompt": "hi"}), 30000)
if is_err(r)
  p "no answer:", errmsg(r)
else
  rep = reply(r)
  p rep.status, json_parse(rep.body)["content"]
```

- **`examples/talk.kyre`**: sends a prompt to a local `llama-server` and prints
  the reply. It reads `/completion` and `/v1/chat/completions`, so it works with
  llama.cpp and with an OpenAI-shaped server. `tools/stub_model.py` answers the
  same two shapes, so the demo runs with no model.
- **A loop hands back the strings it drops.** When a loop body builds a string
  and nothing outside the loop can reach it, Kyre frees it at the end of the
  turn. Joined numbers no longer build a second copy: the text goes into the
  join as it is. One million turns of `s = "n=" + i` peak at **1,876 KB** with
  the freeing on, against **64,404 KB** with `KYRE_NO_DROP=1`.
- 229 tests, run with `kyre test`.

## New in 1.0.0

- **A map key keeps the kind it was stored with.** `keys()` gave text back for
  every key, so number keys sorted as text. Now the table keeps the key as it
  came in:

```kyre
m = {}
m[10] = "ten"
m[9] = "nine"
m[2] = "two"
p keys(m)          # [2, 9, 10]
p type(keys(m)[0]) # int
```

- **JSON, as two calls.** `json_parse(text)` gives the value or an error value
  that names the byte. `json_emit(value)` gives one line of JSON text. Objects,
  lists, text, numbers, `true`, `false` and `nil` are covered.
- **Raw strings `'...'`** hold text as it is: no escapes and no `{ }` parts, so
  JSON sits in Kyre code as JSON.
- **`examples/extract.kyre`**: reads a JSONL file of 1,000 records, pulls a
  field, builds a prompt, and writes JSONL. 3.9 ms against Python's 120.3 ms:
  30.8x faster. See [docs/examples.md](docs/examples.md).
- 216 tests, run with `kyre test` (229 after 1.1.0).

## New in 0.10.0

- **A block of one statement stays on one line.** `for`, `while` and `if` take
  a statement after the header, and they nest, so a double loop over one
  statement is one line:

```kyre
s = 0
for k in 0..5 for i in 0..n s = (s * 31 + i) % 1000000007
for i in 0..10 if i % 2 == 0 write i
```
- **`read(path)`** gives the whole file as text, or an error value when it
  cannot be opened, so a program asks `is_err(v)` instead of stopping.
- **Two real programs in `examples/`**: a Markov text generator and a
  word-frequency CLI with `--top N`. Both read a 495,720 byte file 3.8x and
  6.5x faster than the same program in Python. See
  [docs/examples.md](docs/examples.md).
- 199 tests, run with `kyre test`.

## New in 0.9.0

- **A field read works in a loop over a list.** `for q in points` then `q.x`:
  the list says what `q` is, so the C is still a plain read.

```kyre
struct Point
  x: int
  y: int

points = [Point(1, 2), Point(3, 4)]
s = 0
for q in points
  s += q.x
p s             # 4
```

  The emitted C holds `((S_Point *)g_q.u.o)->f_x`: one load of the record
  pointer and one load at a fixed offset. `push(points, Point(1, 2))` keeps the
  kind too. When the compiler cannot know the kind, it stops and names the line
  and the fix.
- **An error is a value.** `err("...")` makes one, `is_err(v)` asks,
  `errmsg(v)` gives the text. Every operator hands an error back untouched, so
  it travels up to the line that checks it.

```kyre
f half(n)
  if n == 0 return err("cannot halve zero")
  n / 2

p half(4)              # 2.0
b = half(0)
p b                    # error: cannot halve zero
if is_err(b)
  p "bad: " + errmsg(b)
```
- 192 tests, run with `kyre test`.

## New in 0.8.0

- **`struct`: a record with typed fields.** Say what the fields are once, then
  make values, read and write fields, pass them to functions and closures, and
  put them in lists and maps.

```kyre
struct Point
  x: int
  y: int

p1 = Point(1, 2)
p1.x = 5
p p1            # Point(x=5, y=2)
p p1.x, p1.y
```

- A field read is a plain C read at a fixed offset: `((S_Point *)(v_p).u.o)->f_x`
  (from `kyre emit`). No lookup, no name, no hash. One million field reads in a
  loop took 16.656 ms against 16.613 ms for the same loop with a constant, so
  the read itself is below what this machine can show.
- **Building text in a loop is one growth, not a copy per step.** `s += part`
  writes into the end of the string and keeps the spare room, so 10,000 parts
  (100,000 bytes) took 0.261 ms and 20,000 parts 0.532 ms: twice the parts,
  twice the time.
- **Counting in a map does one walk, not three.** `c[w] = (c[w] if has(c, w)
  else 0) + 1` now becomes one call, `kx_map_bump`. Measured on the word count:
  0.062 ms before, 0.058-0.062 ms after, which is inside the noise of this
  machine; the change is in and the C shows one call.
- 181 tests, run with `kyre test`.

## New in 0.7.0

- **A function made with `f` is a value too.** `map(l, sq)`, `filter(l, isodd)`
  and `sort(l, cmp)` take a named function, and `g = sq` works.

```kyre
f sq(x)
  x * x

f isodd(n)
  n % 2 == 1

l = [1, 2, 3, 4]
p map(l, sq)                        # [1, 4, 9, 16]
p filter(l, isodd)                  # [1, 3]
```

- It costs nothing at run time: the value is the same pointer every time, and
  the call inside it goes straight to the compiled function. `map` over
  1,000,000 values took 15.569 ms with a named function and 15.456 ms with
  `fn (x) => x * x`, lowest of ten rounds each.
- A named function passed as a value can still call itself:

```kyre
f fact(n)
  if n < 2 return 1
  n * fact(n - 1)

p map([1, 2, 3, 4], fact)           # [1, 2, 6, 24]
```

- **Errors say what went wrong in one line, with the file.**

```
kyre: error: hello.kyre:3: sq needs 1 value, you gave 2
kyre: runtime error at hello.kyre line 3: needs a number here, got text
kyre: runtime error at hello.kyre line 3: cannot add a function and a number
```

- 167 tests, run with `kyre test`.

## Roadmap

1. Memory is never freed today: add an arena or a collector.
2. A module cannot keep its own top-level values.
3. There is no way to write a file except stdout, and no threads or sockets.
4. `for q in points` needs the compiler to see the kind of the list. A list
   handed back by a function that has no annotation still stops at the field
   read.

## License

MIT. See `LICENSE`.
