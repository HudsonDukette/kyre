# Standard library

Kyre has two layers. The first layer is built into the compiler and is always
there. The second layer is a file, `lib/std.kyre`, and you load it with
`use std`.

## Built into the compiler

| call | gives back | notes |
|---|---|---|
| `p a, b` | nothing | prints the values with spaces and a newline |
| `write a` | nothing | prints with no newline |
| `len(x)` | int | length of a string, list or map |
| `str(x)` | string | the text form of a value |
| `int(x)` | int | reads text or a float as a whole number |
| `num(x)` | float | reads text as a float |
| `type(x)` | string | `int`, `float`, `bool`, `string`, `list`, `map`, `nil` |
| `ms()` | float | milliseconds since the program started |
| `argv()` | list | the words given after the program name |
| `argc()` | int | how many words `argv()` holds |
| `split(s)` | list | cuts on runs of spaces |
| `split(s, sep)` | list | cuts on `sep` |
| `join(l, sep)` | string | joins the items with `sep` |
| `upper(s)`, `lower(s)`, `trim(s)` | string | |
| `splitlines(s)` | list | one item per line; `\n`, `\r\n` and `\r` end a line |
| `replace(s, a, b)` | string | every `a` in `s` becomes `b`; an empty `a` gives `s` back |
| `contains(s, a)` | bool | is `a` inside `s` |
| `starts(s, a)`, `ends(s, a)` | bool | does `s` start or end with `a` |
| `slice(s, from, to)` | string | the text from `from` up to but not `to`; a negative number counts from the end; a range outside gives what is there |
| `find(s, a)` | int | where `a` first starts in `s`, or `-1` |
| `index(l, v)` | int | where `v` first is in `l`, or `-1` |
| `sort(l)` | list | sorts in place, stable: numbers or strings |
| `sort(l, key)` | list | stable, `key(x)` with one name: sorts by what it gives back |
| `sort(l, cmp)` | list | stable, `cmp(a, b)` with two names: a negative number puts `a` first |
| `map(l, f)` | list | a new list, one `f(x)` for each value in `l` |
| `filter(l, f)` | list | a new list of the values where `f(x)` is true |
| `reverse(l)` | list | turns the list around |
| `push(l, v)` | list | adds to the end |
| `pop(l)` | value | takes from the end |
| `keys(m)` | list | the keys, sorted |
| `vals(m)` | list | the values, sorted |
| `has(m, k)` | bool | is the key there |
| `del(m, k)` | map | removes the key |
| `sum(l)` | number | |
| `min(a, b)`, `max(a, b)`, `abs(x)` | number | |
| `sqrt(x)`, `floor(x)`, `ceil(x)` | number | |
| `list(...)`, `map()` | list, map | empty, or built from the values |
| `input()` | string | one line from the keyboard, without the newline |
| `err(msg)` | an error | a value a function can hand back instead of stopping |
| `read(path)` | string or error | the whole file as text, or an error when it cannot be opened |
| `json_parse(text)` | any value, or error | JSON text in: objects, lists, text, numbers, `true`, `false`, `null` |
| `json_emit(value)` | string | one line of JSON text from a value |
| `is_err(v)` | bool | is this value an error |
| `errmsg(v)` | string | the text inside an error, or `""` |

## Text

```
split(s, sep)          split(s)          splitlines(s)     join(l, sep)
trim(s)                upper(s)          lower(s)          replace(s, a, b)
contains(s, a)         starts(s, a)      ends(s, a)        slice(s, from, to)
find(s, a)             index(l, v)
```

```kyre
line = "  Pipe, Token ,pipe "
p replace(lower(trim(line)), ",", " ")   # pipe  token  pipe
p split("a,,b", ",")                     # ["a", "", "b"]
p split("abc", ",")                      # ["abc"]
p splitlines("a\r\nb\n")                # ["a", "b"]
p slice("abcdef", 1, 4)                  # bcd
p find("banana", "na")                   # 2
p index(["x", "y"], "y")                 # 1
p contains("hello", "ell")               # true
```

An empty text gives `[""]` from `split` and `[]` from `splitlines`. A separator
that is not there gives the whole text back as one item. `find` and `index`
give `-1` when they do not find the value.

## Sort

`sort(l)` is stable: two values that compare equal keep the order they came
in. `sort(l, key)` takes a function with one name and sorts by what it gives
back; `sort(l, cmp)` takes a function with two names and compares.

```kyre
rows = [{"n": 3, "t": "a"}, {"n": 1, "t": "b"}, {"n": 3, "t": "c"}]
p sort(rows, fn (r) => r["n"])            # n: 1, then 3 a, then 3 c
p sort([3, 1, 2], fn (a, b) => b - a)     # [3, 2, 1]
```

## `use std`

```kyre
use std

p freq(split("a b a"))          # {a: 2, b: 1}
p words("one  two")             # ["one", "two"]
p topwords("a b b c c c")       # ["c", "b", "a"]
p uniq([1, 2, 1, 3])            # [1, 2, 3]
p repeat("ab", 3)               # ababab
p maxof([3, 9, 2])              # 9
p minof([3, 9, 2])              # 2
p sortdesc([1, 3, 2])           # [3, 2, 1]
p avg([1, 2, 3])                # 2.0
p flat([[1, 2], [3]])           # [1, 2, 3]
p clamp(5, 0, 3)                # 3
p to(4)                         # [0, 1, 2, 3]
```

| function | what it does |
|---|---|
| `freq(words)` | how often each item appears, as a map |
| `words(text)` | the words of the text |
| `topwords(text)` | the words, most used first |
| `uniq(l)` | drops repeats, keeps the first order |
| `repeat(s, n)` | the same text n times |
| `maxof(l)` | the biggest item |
| `minof(l)` | the smallest item |
| `sortdesc(l)` | a copy in descending order |
| `avg(l)` | the mean |
| `flat(l)` | one list from a list of lists |
| `clamp(x, lo, hi)` | keeps x inside lo..hi |
| `to(n)` | the whole numbers 0 up to n-1 |

Every function there is written in Kyre. Read `lib/std.kyre` to see how, or to
copy a function into your own file and change it.

## Write your own library

Make `util.kyre` next to your program:

```kyre
# util.kyre
f shout(s: str) -> str
  upper(s) + "!"
```

Then use it:

```kyre
# main.kyre
use util
p shout("hey")
```

```
HEY!
```

You can keep libraries in one folder and point `KYRE_PATH` at it:

```sh
export KYRE_PATH="$HOME/kyre-lib"
```

## HTTP

| call | what it does |
|---|---|
| `write(path, text)` | save text to a file, replacing it; `nil` or an error value |
| `append(path, text)` | add text to the end of a file; `nil` or an error value |
| `env(name)` | the value of an environment name, or `nil` |
| `env(name, default)` | the value, or the default when the name is unset |
| `gunzip(bytes)` | what a gzip body holds; plain bytes come back as they are |
| `now()` | seconds since 1970, as a float |
| `request(method, url, body, headers, ms)` | any method, with a map of headers of your own |
| `http_get(url, ms)` | GET a URL, `http://` or `https://`, wait at most `ms` milliseconds |
| `http_send(method, url, body, ms)` | any method, with a body |
| `http_post(host, port, path, body, ms)` | POST to a plain-TCP host and path |
| `http_post(host, port, path, body)` | the same, waiting 5000 ms |
| `reply(v)` (from `use std`) | turn a good result into a `Reply`: `status`, `headers`, `body` |
| `answer(d)` (from `use std`) | the text inside a model reply |

`http_post` gives back a map with three keys:

- `status`: the status code as a number, such as 200.
- `headers`: a map, with every header name in lower case.
- `body`: the body as text.

When the call fails it gives back an error value with `errmsg`. It fails when
the host is unknown, when nothing listens on the port, when the server does not
take the whole request, or when the reply has no status line.

```kyre
use std

r = http_post("127.0.0.1", 8080, "/completion", json_emit({"prompt": "hi"}), 30000)
if is_err(r)
  p "no answer:", errmsg(r)
else
  rep = reply(r)
  p rep.status
  p json_parse(rep.body)["content"]
```

Plain TCP only. There is no TLS: `http://` works and `https://` does not. The
call reads the whole reply before it parses it, and it closes the connection
after one request.


### https

`https://` needs the OpenSSL headers when you build:

- `sudo apt install libssl-dev` on Debian or Ubuntu
- `sudo dnf install openssl-devel` on Fedora
- `brew install openssl` on macOS

A program that never calls `http_get` or `http_send` does not need OpenSSL. The
build adds `-lssl -lcrypto` only when the program asks for a URL. If the headers
are missing, the build stops and says what to install.

The server certificate is checked. `KYRE_CA_FILE=<file>` adds one more trusted
certificate, which is useful for a server of your own.

Redirects are followed up to 5 hops. A reply may be chunked. A second request to
the same host and port reuses the open socket. There is no gzip and no proxy.


### Files

`write(path, text)` makes the file or replaces what is in it. `append(path,
text)` adds to the end. Both give back `nil` when they worked, and an error value
that `errmsg` explains when they did not. `read(path)` reads the bytes back.

```kyre
p write("out.txt", "one\n")     # nil
p append("out.txt", "two\n")    # nil
p read("out.txt")                # one
```

`write` with one value still prints with no line end, which is what it did
before. With two values it is a file write.

### The environment

`env("NAME")` gives the text, or `nil` when the name is not set. `env("NAME",
"fallback")` gives the fallback instead. This keeps a key out of the source:

```kyre
key = env("OPENAI_API_KEY")
if key == nil p "no key in the environment"
```

### gzip

The HTTP client sends `Accept-Encoding: gzip` and decodes a reply that comes back
gzipped, so `r["body"]` is always plain text. `gunzip(bytes)` does the same by
hand. A value that is not gzip comes back as it is.
