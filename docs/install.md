# Install

Kyre needs two things:

- Python 3.8 or newer. The compiler is written in Python.
- A C compiler. `cc`, `gcc` or `clang` on your PATH.

Nothing else. There is no virtual machine and no library to download.

## Put the command on your PATH

```sh
./install.sh
```

This links `kyre` and `duk` into `~/.local/bin`. If that folder is not on your
PATH, the script tells you the line to add to your shell profile.

You can pick another folder:

```sh
./install.sh /usr/local/bin
```

You can also run it where it sits, with no install:

```sh
./kyre hello.kyre
```

## Commands

| command | what it does |
|---|---|
| `kyre FILE` | compile and run |
| `kyre run FILE` | the same thing |
| `kyre build FILE` | compile to a binary in the build cache |
| `kyre build FILE -o NAME` | compile to `NAME` |
| `kyre check FILE` | check the file, build nothing |
| `kyre emit FILE` | print the C code that Kyre makes |
| `kyre test` | run the test suite |
| `kyre --version` | print the version |

## Files

- `.kyre` is the source extension.
- `.duk` is the old extension. It still works, and `duk file.kyre` runs the
  same compiler, so older scripts keep going.

## Where things live

| path | what it is |
|---|---|
| `kyre` | the command |
| `kyre.py` | the whole compiler |
| `rt/kyrert.h` | the C runtime that every program uses |
| `lib/std.kyre` | the standard library, written in Kyre |
| `docs/` | this manual |
| `bench/` | the Python and Rust programs used for the comparison |
| `tests/` | the test suite |

## Package name

`pyproject.toml` gives the package the name `kyre`, with the console commands
`kyre` and `duk`. If you want it in a virtual environment:

```sh
pip install .
kyre --version
```

## Build cache

Kyre keeps built programs in `~/.cache/kyre/<hash>/`. The hash covers your
source, every file it imports, the runtime and the compiler version, so you
never run a stale binary. Delete the folder any time to free space.

Set `CC` to choose another C compiler:

```sh
CC=clang kyre hello.kyre
```

Set `KYRE_PATH` to a list of folders (like `PATH`) to find imported files.

## OpenSSL, for https

A program that uses `http_get` or `http_send` may reach an `https://` address, so
it links OpenSSL. The headers must be there when you build it:

```sh
sudo apt install libssl-dev      # Debian, Ubuntu
sudo dnf install openssl-devel   # Fedora
brew install openssl             # macOS
```

Nothing else in Kyre needs OpenSSL. A program that never asks for a URL builds
and runs without it. If the headers are missing, the build stops with a message
that names the packages above.
