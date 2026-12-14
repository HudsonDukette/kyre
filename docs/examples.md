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

## Clean a text file

`examples/clean.kyre` takes a messy file and does what every AI text pipeline
does first: trim each line, drop the empty lines, lower the case, turn tabs into
spaces, split on whitespace, count the word pairs, print the top 20.

```kyre
t0 = now()
raw = read("examples/corpus.txt")
lines = []
for line in splitlines(raw)
    line = replace(lower(trim(line)), "\t", " ")
    if line != "" push(lines, line)
counts = {}
for line in lines
    keep = []
    for w in split(line, " ")
        if w != "" push(keep, w)
    i = 0
    while i + 1 < len(keep)
        k = keep[i] + " " + keep[i+1]
        if has(counts, k) counts[k] = counts[k] + 1
        else counts[k] = 1
        i += 1
rows = []
for k in counts push(rows, {"pair": k, "n": counts[k]})
rows = sort(rows, fn (r) => 0 - r["n"])
i = 0
while i < 20 and i < len(rows)
    p rows[i]["pair"], rows[i]["n"]
    i += 1
p "elapsed ms:", (now() - t0) * 1000
```

`examples/make_corpus.py` writes `examples/corpus.txt`: 760,012 bytes, 25,472
lines, mixed case, extra spaces, tabs and empty lines.

```sh
python3 examples/make_corpus.py
kyre build examples/clean.kyre -o clean && ./clean
python3 examples/clean.py
```

The file and the job are the same in both languages, and the top 20 comes out
identical. Best of five runs of the whole program, timed from outside:

| program | Kyre | Python | Kyre is |
|---|---|---|---|
| clean, 760,012 bytes | 21.7 ms | 48.6 ms | 2.2x faster |

The program's own clock says 22.2 ms for Kyre and 35.6 ms for Python; the rest
of the Kyre number is the start of the binary, and the rest of the Python number
is the start of the interpreter.

## JSONL in, JSONL out: the shape of AI work

`examples/extract.kyre` reads a JSONL file, pulls one field out of each record,
builds a prompt, and writes a JSONL report with the prompt and its length. This
is the smallest real job an AI tool does: rows of JSON in, rows of JSON out.

```kyre
args = argv()
if not args
  p "use: kyre run examples/extract.kyre FILE.jsonl"
else
  text = read(args[0])
  if is_err(text)
    p "cannot read " + args[0] + ": " + errmsg(text)
  else
    out = ""
    for line in split(text, "\n")
      if not len(line) continue
      rec = json_parse(line)
      if is_err(rec) continue
      prompt = "Answer in one sentence. Question: " + str(rec["text"])
      out += json_emit({"id": rec["id"], "len": len(prompt), "prompt": prompt}) + "\n"
    write out
```

The records look like this:

```json
{"id": 0, "user": "u0", "score": 0, "text": "how do I sort a map by value (0)"}
```

```sh
kyre run examples/extract.kyre records.jsonl
```

```
{"id":0,"len":66,"prompt":"Answer in one sentence. Question: how do I sort a map by value (0)"}
{"id":1,"len":65,"prompt":"Answer in one sentence. Question: why does my loop stop early (1)"}
```

The file for the test held 1,000 records, 84,259 bytes. Its output was 1,000
lines, 99,530 bytes, and it was the same as the Python version's output, byte
for byte.

| program, 1,000 records | Kyre | Python | Kyre is |
|---|---|---|---|
| extract.kyre | 3.9 ms | 120.3 ms | 30.8x faster |

`kyre run` pays for the C compiler first: 858.9 ms for the same 1,000 records.
`kyre build` once and the binary is 3.9 ms. The Python side pays for the
interpreter on every run; the number above is what a user sees.

## Talk to a local model

`examples/talk.kyre` sends a prompt to a local model server and prints the
reply. It needs no library: it calls `http_post` and reads the JSON.

```
kyre build examples/talk.kyre -o talk
./talk "why is the sky blue?"
./talk 127.0.0.1 8080 "your prompt"          another address
./talk 127.0.0.1 8080 "hi" /v1/chat/completions
```

The server can be `llama-server` from llama.cpp:

```
llama-server -m model.gguf --port 8080
```

The program reads the `/completion` shape (`{"content": "..."}`) and the
`/v1/chat/completions` shape (`choices[0].message.content`). When no server is
there it says so and stops:

```
$ ./talk 127.0.0.1 8095 "hi"
no answer: cannot connect to 127.0.0.1:8095
is a model server on http://127.0.0.1:8095?
```

There is no model on the machine that built this page, so the demo was tested
against `tools/stub_model.py`: 60 lines of Python that answer the same two
shapes with a fixed body.

```
$ python3 tools/stub_model.py 8080
$ ./talk "why is the sky blue?"
stub reply to: why is the sky blue?
```

That output came from the stub, not from a model. The program itself is the
same one that talks to `llama-server`.


### Any URL, including https

The program takes a URL as its first argument now, so it can reach a local
`llama-server`, a server on another machine, or an https endpoint:

```
./talk http://127.0.0.1:8080/completion "why is the sky blue?"
./talk https://model.example.com/v1/chat/completions "why is the sky blue?"
```

https needs the OpenSSL headers when you build the program. See
[Library](stdlib.md#https).

Real output against a public https echo server, which shows the TLS round trip
but has no model behind it:

```
$ ./talk https://postman-echo.com/post "hi"
no text in the reply: {"args":{},"data":{"n_predict":128,"prompt":"hi",...
```

The body came back, so the request worked. The server is not a model, so it has
no `content` field to print.


## A whole job: ask, then save

`examples/writeup.kyre` does the whole job in one program. It reads a key from
the environment, asks an OpenAI-shaped endpoint one question, reads the answer,
and writes it to a file with a timestamp in the name.

```
export OPENAI_API_KEY=sk-...
kyre build examples/writeup.kyre -o writeup
./writeup "why is the sky blue?"
```

Three names change what it does: `KYRE_API_URL` (default
`https://api.openai.com/v1/chat/completions`), `KYRE_MODEL` (default
`gpt-4o-mini`) and `KYRE_OUT_DIR` (default `.`).

No key was on the machine that built this page. The program was run against
`tools/stub_model.py` with a made-up key, which shows the whole path: request,
answer, file.

```
$ OPENAI_API_KEY=test-key-123 \
  KYRE_API_URL=http://127.0.0.1:8041/v1/chat/completions \
  KYRE_OUT_DIR=/tmp/out13 ./writeup "why is the sky blue?"
saved /tmp/out13/answer-1797236668.md 35 chars
stub reply to: why is the sky blue?

$ cat /tmp/out13/answer-1797236668.md
# why is the sky blue?

stub reply to: why is the sky blue?
```

The answer line says `stub reply to:`, so it came from the stub, not from a
model. With no key the program says so and writes no file.
