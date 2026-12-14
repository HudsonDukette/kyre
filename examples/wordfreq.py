# The same word-frequency CLI in Python, for the speed comparison.
import sys
from collections import Counter


def top(c, want):
    return sorted(c, key=lambda w: -c[w])[:want]


args = sys.argv[1:]
path = ""
want = 10
i = 0
while i < len(args):
    if args[i] == "--top":
        i += 1
        want = int(args[i])
    else:
        path = args[i]
    i += 1
try:
    text = open(path).read()
except OSError:
    print("cannot read " + path)
else:
    c = Counter(text.lower().split())
    for w in top(c, want):
        print(c[w], w)
