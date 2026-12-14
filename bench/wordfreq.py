import time


def count(t):
    c = {}
    for w in t.split():
        c[w] = c.get(w, 0) + 1
    return sorted(c)[:5]


line = "the quick brown fox jumps over the lazy dog"
t0 = time.perf_counter()
t = ""
for i in range(300):
    t += line + " "
ks = count(t)
print(",".join(ks), round((time.perf_counter() - t0) * 1000, 3))
