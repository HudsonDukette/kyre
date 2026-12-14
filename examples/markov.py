# The same Markov generator in Python, for the speed comparison.
import sys
from collections import defaultdict


def build(words):
    chain = defaultdict(list)
    for i in range(len(words) - 2):
        chain[words[i], words[i + 1]].append(words[i + 2])
    return chain


def talk(chain, words, want):
    a, b = words[0], words[1]
    out = a + " " + b
    seed = 7
    for _ in range(want):
        k = (a, b)
        if k not in chain:
            break
        nxt = chain[k][seed % len(chain[k])]
        out += " " + nxt
        a, b = b, nxt
        seed = (seed * 1103515245 + 12345) % 2147483648
    return out


args = sys.argv[1:]
if not args:
    print("use: python3 examples/markov.py FILE [words]")
else:
    text = open(args[0]).read()
    want = int(args[1]) if len(args) > 1 else 120
    words = text.split()
    print(talk(build(words), words, want))
