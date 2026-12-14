use std::time::Instant;

fn fib(n: i64) -> i64 {
    if n < 2 {
        return n;
    }
    fib(n - 1) + fib(n - 2)
}

fn main() {
    let t0 = Instant::now();
    let r = fib(30);
    println!("{} {:.3}", r, t0.elapsed().as_secs_f64() * 1000.0);
}
