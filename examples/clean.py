import time
t0 = time.perf_counter()
raw = open("examples/corpus.txt").read()
counts = {}
for line in raw.splitlines():
    line = line.strip().lower().replace("\t", " ")
    if not line:
        continue
    ws = [w for w in line.split() if w]
    for i in range(len(ws) - 1):
        k = ws[i] + " " + ws[i+1]
        counts[k] = counts.get(k, 0) + 1
rows = sorted(counts.items(), key=lambda kv: -kv[1])[:20]
for k, n in rows:
    print(k, n)
print("elapsed ms:", (time.perf_counter() - t0) * 1000)
