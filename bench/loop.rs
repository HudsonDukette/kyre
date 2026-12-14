use std::io::Read;
use std::time::Instant;

fn work(n: i64) -> i64 {
    let mut s: i64 = 0;
    for _ in 0..5 {
        for i in 0..n {
            s = (s * 31 + i) % 1000000007;
        }
    }
    s
}

fn main() {
    let mut buf = String::new();
    std::io::stdin().read_to_string(&mut buf).unwrap();
    let n: i64 = buf.trim().parse().unwrap();
    let t0 = Instant::now();
    let r = work(n);
    let ms = t0.elapsed().as_secs_f64() * 1000.0;
    println!("{} {:.3}", std::hint::black_box(r), ms);
}
