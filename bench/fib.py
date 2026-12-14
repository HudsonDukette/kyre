import time


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


t0 = time.perf_counter()
r = fib(30)
print(r, round((time.perf_counter() - t0) * 1000, 3))
