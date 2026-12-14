import time


def count(limit):
    hits = 0
    for i in range(2, limit):
        prime = True
        d = 2
        while d * d <= i:
            if i % d == 0:
                prime = False
                break
            d += 1
        if prime:
            hits += 1
    return hits


t0 = time.perf_counter()
r = count(1000000)
print(r, round((time.perf_counter() - t0) * 1000, 3))
