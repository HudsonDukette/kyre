use std::collections::BTreeMap;
use std::time::Instant;

fn count(t: &str) -> Vec<&str> {
    let mut c: BTreeMap<&str, i64> = BTreeMap::new();
    for w in t.split_whitespace() {
        *c.entry(w).or_insert(0) += 1;
    }
    c.keys().take(5).copied().collect()
}

fn main() {
    let line = "the quick brown fox jumps over the lazy dog";
    let t0 = Instant::now();
    let mut t = String::new();
    for _ in 0..300 {
        t.push_str(line);
        t.push(' ');
    }
    let ks = count(&t);
    println!("{} {:.3}", ks.join(","), t0.elapsed().as_secs_f64() * 1000.0);
}
