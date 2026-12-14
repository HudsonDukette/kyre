import time


def work(n):
    s = 0
    for k in range(5):
        for i in range(n):
            s = (s * 31 + i) % 1000000007
    return s


n = int(input())
t0 = time.perf_counter()
r = work(n)
print(r, round((time.perf_counter() - t0) * 1000, 3))
