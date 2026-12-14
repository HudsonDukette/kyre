# Two real programs

Both programs read a real file, and both run with `kyre run`. The Python
version of each one is next to it, so you can compare.

The text used for the times below was made from this repository's own docs:

```sh
cat README.md docs/*.md > /tmp/one.txt
for i in $(seq 1 12); do cat /tmp/one.txt; done > /tmp/corpus.txt
wc -c -w /tmp/corpus.txt
#   495720   97764 /tmp/corpus.txt
```

That is 495,720 bytes and 97,764 words.

## A Markov text generator

`examples/markov.kyre` reads a file, learns which word follows which pair of
words, and writes new text from those chains. The chains live in a map: the key
is two words, the value is the list of words seen after them.

```kyre
f pair(a: str, b: str) -> str
  a + " " + b

f build(words: list) -> map
  chain = {}
  m = len(words) - 2
  for i in 0..m
    k = pair(words[i], words[i + 1])
    if has(chain, k) push(chain[k], words[i + 2])
    else chain[k] = [words[i + 2]]
  chain

f talk(chain: map, words: list, want: int) -> str
  a = words[0]
  b = words[1]
  out = pair(a, b)
  seed = 7
  for i in 0..want
    k = pair(a, b)
    if not has(chain, k) break
    nxt = chain[k][seed % len(chain[k])]
    out += " " + nxt
    a = b
    b = nxt
    seed = (seed * 1103515245 + 12345) % 2147483648
  out

args = argv()
if not args
  p "use: kyre run examples/markov.kyre FILE [words]"
else
  text = read(args[0])
  want = 120
  if len(args) > 1 want = int(args[1])
  if is_err(text)
    p "cannot read " + args[0] + ": " + errmsg(text)
  else
    words = split(text)
    p talk(build(words), words, want)
```

```sh
kyre run examples/markov.kyre README.md 60
```

```
# Kyre A small, fast programming language built for code written by AI. By
**Hudson Dukette**. Version 0.9.0. Docs: https://kyre-docs-pmeatg.freebuff.site
Kyre aims at three things: 1. Stay ultra-light and ultra-fast: as fast as Rust.
2. Program text at least 30 % shorter than Python on all four tasks, faster than
Rust on the sieve). `CC=clang` or `CC=gcc` overrides it. ## A first
```

Sixty words come from the README itself, walk by walk through its own chains.
The seed keeps the text the same on every run, so you can compare two versions
of the program.

## A word-frequency CLI

`examples/wordfreq.kyre` counts the words of a file and prints the most used
ones with their counts. `--top N` says how many.

```kyre
f count(text: str) -> map
  c = {}
  for w in split(lower(text)) c[w] = (c[w] if has(c, w) else 0) + 1
  c

f top(c: map, want: int) -> list
  ks = sort(keys(c))
  sort(ks, fn (a, b) => c[b] - c[a])
  ks[0..want]

args = argv()
path = ""
want = 10
i = 0
while i < len(args)
  if args[i] == "--top"
    i += 1
    want = int(args[i])
  else path = args[i]
  i += 1

text = read(path)
if is_err(text)
  p "cannot read " + path + ": " + errmsg(text)
else
  c = count(text)
  for w in top(c, want) p c[w], w
```

```sh
kyre run examples/wordfreq.kyre /tmp/corpus.txt --top 5
```

```
9216 |
4632 the
2988 a
1632 is
1572 and
```

A file that cannot be opened is not a crash. `read` gives back an error value,
and the program prints it:

```sh
kyre run examples/wordfreq.kyre nope.txt
# cannot read nope.txt: cannot open nope.txt
```

## How fast

Best of three runs of each command, on the 495,720 byte file. `kyre build`
writes the binary once, so the Kyre time is the program's own time:

| program | Kyre | Python | Kyre is |
|---|---|---|---|
| markov, 80 words out | 16.3 ms | 61.6 ms | 3.8x faster |
| wordfreq, top 10 | 6.0 ms | 38.8 ms | 6.5x faster |

`kyre run` compiles the C first, so it also pays for the C compiler: markov
1020.1 ms, wordfreq 727.3 ms in the same test. Use `kyre build` once and run the
binary when a start-up of a few hundred milliseconds matters.

Neither program is slow because of the language. Both spend their time in
`split`, the map, and `sort`, which are C.
