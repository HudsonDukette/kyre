use std::time::Instant;

fn count(limit: i64) -> i64 {
    let mut hits: i64 = 0;
    for i in 2..limit {
        let mut prime = true;
        let mut d: i64 = 2;
        while d * d <= i {
            if i % d == 0 {
                prime = false;
                break;
            }
            d += 1;
        }
        if prime {
            hits += 1;
        }
    }
    hits
}

fn main() {
    let t0 = Instant::now();
    let r = count(1000000);
    println!("{} {:.3}", r, t0.elapsed().as_secs_f64() * 1000.0);
}
