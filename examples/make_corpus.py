"""Write examples/corpus.txt: 760,012 bytes of messy text for clean.kyre."""
import random

random.seed(7)
vocab = ["Pipe", "flow", "  the ", "Data", "stream", "MAP", "filter", "Value",
         "  reduce", "batch", "queue", "Shard", "token", "Cache", "merge",
         "agent", "Prompt", "model", "ctx", "Row", "Shard", "token", "Cell",
         "pipe"]
out, size = [], 0
while size < 760000:
    words = [random.choice(vocab) for _ in range(random.randint(2, 9))]
    line = ""
    for w in words:
        line += w + random.choice([" ", "  ", " ", "\t", "   "])
    out.append(line.rstrip())
    if random.random() < 0.18:
        out.append(random.choice(["", "   ", "\t"]))
    size = sum(len(x) + 1 for x in out)
open("examples/corpus.txt", "w").write("\n".join(out) + "\n")
print(len(out), "lines")
