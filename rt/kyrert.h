/* Kyre runtime -- the small C support layer used by compiled Kyre programs.
 * Kyre is a coding language built for AI, by Hudson Dukette.
 *
 * Every compiled Kyre program is C that includes this file and is built with
 * cc -O2. Values are tagged, so a variable can hold any type. The compiler
 * uses int and float machine types where a local variable keeps one type.
 */
#ifndef KYRERT_H
#define KYRERT_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <time.h>

typedef struct KVal KVal;
typedef struct KList KList;
typedef struct KMap KMap;

typedef struct {
  char *p;
  long long n;
  long long cap; /* bytes owned at p, including the 0 byte */
} KStr;

struct KList {
  KVal *a;
  long long n, cap;
};

typedef struct {
  char *k;
  long long kn;
  int state; /* 0 empty, 1 used, 2 tombstone */
  KVal *v;
} KEnt;

struct KMap {
  KEnt *e;
  long long cap, n, used;
};

enum { T_NIL = 0, T_INT, T_FLT, T_BOOL, T_STR, T_LIST, T_MAP };

struct KVal {
  int t;
  union {
    long long i;
    double d;
    KStr s;
    KList *l;
    KMap *m;
  } u;
};

/* ---------- memory ---------- */

static void *kx_alloc(size_t n) {
  void *p = malloc(n ? n : 1);
  if (!p) {
    fprintf(stderr, "kyre: runtime error: out of memory\n");
    exit(1);
  }
  return p;
}

static void *kx_realloc(void *p, size_t n) {
  void *q = realloc(p, n ? n : 1);
  if (!q) {
    fprintf(stderr, "kyre: runtime error: out of memory\n");
    exit(1);
  }
  return q;
}

/* ---------- errors ---------- */

static void kx_die(long long line, const char *fmt, ...) {
  va_list ap;
  fprintf(stderr, "kyre: runtime error at line %lld: ", line);
  va_start(ap, fmt);
  vfprintf(stderr, fmt, ap);
  va_end(ap);
  fputc('\n', stderr);
  exit(1);
}

/* ---------- float printing ---------- */

static void kx_fmt_flt(double d, char *out, size_t cap) {
  if (d != d) {
    snprintf(out, cap, "nan");
    return;
  }
  if (d > 1.7976931348623157e308) {
    snprintf(out, cap, "inf");
    return;
  }
  if (d < -1.7976931348623157e308) {
    snprintf(out, cap, "-inf");
    return;
  }
  for (int prec = 15; prec <= 17; prec++) {
    snprintf(out, cap, "%.*g", prec, d);
    if (strtod(out, NULL) == d) break;
  }
  if (!strpbrk(out, ".eEni")) strncat(out, ".0", cap - strlen(out) - 1);
}

/* ---------- constructors ---------- */

static KVal kx_nil(void) {
  KVal v;
  v.t = T_NIL;
  v.u.i = 0;
  return v;
}

static KVal kx_int(long long i) {
  KVal v;
  v.t = T_INT;
  v.u.i = i;
  return v;
}

static KVal kx_flt(double d) {
  KVal v;
  v.t = T_FLT;
  v.u.d = d;
  return v;
}

static KVal kx_bool(int b) {
  KVal v;
  v.t = T_BOOL;
  v.u.i = b ? 1 : 0;
  return v;
}

static KVal kx_str_cap(char *p, long long n, long long cap) {
  KVal v;
  v.t = T_STR;
  v.u.s.p = p;
  v.u.s.n = n;
  v.u.s.cap = cap;
  return v;
}

static KVal kx_str_take(char *p, long long n) {
  p[n] = 0;
  return kx_str_cap(p, n, n + 1);
}

static KVal kx_strn(const char *p, long long n) {
  char *q = (char *)kx_alloc((size_t)n + 1);
  memcpy(q, p, (size_t)n);
  return kx_str_take(q, n);
}

static KVal kx_str(const char *p) { return kx_strn(p, (long long)strlen(p)); }

static KStr kx_str_of_val(KVal v);

static KVal kx_str_val(KVal v) {
  KStr s = kx_str_of_val(v);
  return kx_str_take(s.p, s.n);
}

/* Add b to the end of a. If a still owns spare space it grows in place, so
 * "s += word" in a loop costs one copy per byte instead of one per word.
 * A buffer is never realloc moved, so older strings that point at it stay
 * valid: they only ever read their own n bytes. */
static KVal kx_str_cat(KVal a, KVal b) {
  long long need = a.u.s.n + b.u.s.n;
  if (a.u.s.cap >= need + 1) {
    memcpy(a.u.s.p + a.u.s.n, b.u.s.p, (size_t)b.u.s.n);
    a.u.s.p[need] = 0;
    a.u.s.n = need;
    return a;
  }
  long long cap = a.u.s.n * 2 + 16;
  if (cap < need + 1) cap = need + 1;
  char *p = (char *)kx_alloc((size_t)cap);
  memcpy(p, a.u.s.p, (size_t)a.u.s.n);
  memcpy(p + a.u.s.n, b.u.s.p, (size_t)b.u.s.n);
  p[need] = 0;
  return kx_str_cap(p, need, cap);
}

static KStr kx_str_of_val(KVal v) {
  KStr s;
  char buf[64];
  switch (v.t) {
  case T_NIL:
    s.p = (char *)kx_alloc(4);
    memcpy(s.p, "nil", 3);
    s.p[3] = 0;
    s.n = 3;
    return s;
  case T_BOOL:
    s.n = v.u.i ? 4 : 5;
    s.p = (char *)kx_alloc((size_t)s.n + 1);
    memcpy(s.p, v.u.i ? "true" : "false", (size_t)s.n);
    s.p[s.n] = 0;
    return s;
  case T_INT:
    snprintf(buf, sizeof buf, "%lld", v.u.i);
    s.p = (char *)kx_alloc(strlen(buf) + 1);
    strcpy(s.p, buf);
    s.n = (long long)strlen(buf);
    return s;
  case T_FLT:
    kx_fmt_flt(v.u.d, buf, sizeof buf);
    s.p = (char *)kx_alloc(strlen(buf) + 1);
    strcpy(s.p, buf);
    s.n = (long long)strlen(buf);
    return s;
  case T_STR:
    return v.u.s;
  default:
    kx_die(0, "cannot turn a list or map into a string");
    s.p = 0;
    s.n = 0;
    return s;
  }
}

/* Kept for code that wants the length without a copy. */
static long long kx_str_len(KVal v) { return v.u.s.n; }

/* ---------- lists ---------- */

static KList *kx_list_new(void) {
  KList *l = (KList *)kx_alloc(sizeof(KList));
  l->a = 0;
  l->n = 0;
  l->cap = 0;
  return l;
}

static KVal kx_list_val(KList *l) {
  KVal v;
  v.t = T_LIST;
  v.u.l = l;
  return v;
}

static void kx_list_push(KList *l, KVal x) {
  if (l->n == l->cap) {
    l->cap = l->cap ? l->cap * 2 : 8;
    l->a = (KVal *)kx_realloc(l->a, (size_t)l->cap * sizeof(KVal));
  }
  l->a[l->n++] = x;
}

static long long kx_norm_index(long long i, long long n, long long line, const char *what) {
  long long o = i;
  if (i < 0) i += n;
  if (i < 0 || i >= n) kx_die(line, "%s index %lld is out of range (length %lld)", what, o, n);
  return i;
}

static KVal kx_list_get(KList *l, long long i, long long line) {
  return l->a[kx_norm_index(i, l->n, line, "list")];
}

static void kx_list_set(KList *l, long long i, KVal v, long long line) {
  l->a[kx_norm_index(i, l->n, line, "list")] = v;
}

static KVal kx_str_index(KVal s, long long i, long long line) {
  i = kx_norm_index(i, s.u.s.n, line, "string");
  return kx_strn(s.u.s.p + i, 1);
}

/* ---------- maps ---------- */

static uint64_t kx_hash(const char *p, long long n) {
  uint64_t h = 1469598103934665603ULL;
  for (long long i = 0; i < n; i++) {
    h ^= (unsigned char)p[i];
    h *= 1099511628211ULL;
  }
  return h;
}

static KMap *kx_map_new(void) {
  KMap *m = (KMap *)kx_alloc(sizeof(KMap));
  m->cap = 16;
  m->e = (KEnt *)kx_alloc(sizeof(KEnt) * (size_t)m->cap);
  for (long long i = 0; i < m->cap; i++) {
    m->e[i].state = 0;
    m->e[i].k = 0;
    m->e[i].kn = 0;
    m->e[i].v = 0;
  }
  m->n = 0;
  m->used = 0;
  return m;
}

static KVal kx_map_val(KMap *m) {
  KVal v;
  v.t = T_MAP;
  v.u.m = m;
  return v;
}

static KStr kx_key_str(KVal k) {
  if (k.t == T_STR) return k.u.s;
  return kx_str_of_val(k);
}

static void kx_map_grow(KMap *m, long long want);

static KEnt *kx_map_slot(KMap *m, KStr key, uint64_t h) {
  long long mask = m->cap - 1;
  long long i = (long long)(h & (uint64_t)mask);
  KEnt *tomb = 0;
  for (;;) {
    KEnt *e = &m->e[i];
    if (e->state == 0) return tomb ? tomb : e;
    if (e->state == 2) {
      if (!tomb) tomb = e;
    } else if (e->kn == key.n && memcmp(e->k, key.p, (size_t)key.n) == 0) {
      return e;
    }
    i = (i + 1) & mask;
  }
}

static void kx_map_set(KMap *m, KVal key, KVal v) {
  KStr k = kx_key_str(key);
  uint64_t h = kx_hash(k.p, k.n);
  KEnt *e = kx_map_slot(m, k, h);
  if (e->state == 0) {
    e->state = 1;
    e->kn = k.n;
    e->k = (char *)kx_alloc((size_t)k.n + 1);
    memcpy(e->k, k.p, (size_t)k.n);
    e->k[k.n] = 0;
    e->v = (KVal *)kx_alloc(sizeof(KVal));
    m->n++;
    m->used++;
  } else if (e->state == 2) {
    e->state = 1;
    e->kn = k.n;
    e->k = (char *)kx_alloc((size_t)k.n + 1);
    memcpy(e->k, k.p, (size_t)k.n);
    e->k[k.n] = 0;
    e->v = (KVal *)kx_alloc(sizeof(KVal));
    m->n++;
  }
  *e->v = v;
  if (m->used * 4 >= m->cap * 3) kx_map_grow(m, m->cap * 2);
}

static void kx_map_grow(KMap *m, long long want) {
  KEnt *old = m->e;
  long long oldcap = m->cap;
  while (m->cap < want) m->cap *= 2;
  m->e = (KEnt *)kx_alloc(sizeof(KEnt) * (size_t)m->cap);
  for (long long i = 0; i < m->cap; i++) {
    m->e[i].state = 0;
    m->e[i].k = 0;
    m->e[i].kn = 0;
    m->e[i].v = 0;
  }
  long long n = m->n;
  m->n = 0;
  m->used = 0;
  for (long long i = 0; i < oldcap; i++) {
    if (old[i].state == 1) {
      KEnt *e = kx_map_slot(m, (KStr){old[i].k, old[i].kn}, kx_hash(old[i].k, old[i].kn));
      e->state = 1;
      e->k = old[i].k;
      e->kn = old[i].kn;
      e->v = old[i].v;
      m->n++;
      m->used++;
    }
  }
  (void)n;
  free(old);
}

static KVal kx_map_get(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  KEnt *e = kx_map_slot(m, k, kx_hash(k.p, k.n));
  if (e->state == 1) return *e->v;
  return kx_nil();
}

static int kx_map_has(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  KEnt *e = kx_map_slot(m, k, kx_hash(k.p, k.n));
  return e->state == 1;
}

static void kx_map_del(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  KEnt *e = kx_map_slot(m, k, kx_hash(k.p, k.n));
  if (e->state == 1) {
    e->state = 2;
    m->n--;
  }
}

static int kx_cmp_val(KVal a, KVal b);

static int kx_cmp_qsort(const void *pa, const void *pb) {
  return kx_cmp_val(*(const KVal *)pa, *(const KVal *)pb);
}

static KVal kx_map_keys(KMap *m) {
  KList *l = kx_list_new();
  for (long long i = 0; i < m->cap; i++) {
    if (m->e[i].state == 1) kx_list_push(l, kx_strn(m->e[i].k, m->e[i].kn));
  }
  qsort(l->a, (size_t)l->n, sizeof(KVal), kx_cmp_qsort);
  return kx_list_val(l);
}

static KVal kx_map_vals(KMap *m) {
  KList *l = kx_list_new();
  for (long long i = 0; i < m->cap; i++) {
    if (m->e[i].state == 1) kx_list_push(l, *m->e[i].v);
  }
  qsort(l->a, (size_t)l->n, sizeof(KVal), kx_cmp_qsort);
  return kx_list_val(l);
}

/* ---------- compare ---------- */

static int kx_rank(KVal v) {
  switch (v.t) {
  case T_NIL: return 0;
  case T_BOOL:
  case T_INT:
  case T_FLT: return 1;
  case T_STR: return 2;
  case T_LIST: return 3;
  case T_MAP: return 4;
  }
  return 4;
}

static int kx_num(KVal v) { return v.t == T_INT || v.t == T_FLT || v.t == T_BOOL; }
static double kx_as_dbl(KVal v) { return v.t == T_FLT ? v.u.d : (double)v.u.i; }

static int kx_cmp_val(KVal a, KVal b) {
  int ra = kx_rank(a), rb = kx_rank(b);
  if (ra != rb) return ra < rb ? -1 : 1;
  if (kx_num(a) && kx_num(b)) {
    if (a.t == T_FLT || b.t == T_FLT) {
      double x = kx_as_dbl(a), y = kx_as_dbl(b);
      return x < y ? -1 : (x > y ? 1 : 0);
    }
    return a.u.i < b.u.i ? -1 : (a.u.i > b.u.i ? 1 : 0);
  }
  if (a.t == T_STR && b.t == T_STR) {
    long long n = a.u.s.n < b.u.s.n ? a.u.s.n : b.u.s.n;
    int c = n ? memcmp(a.u.s.p, b.u.s.p, (size_t)n) : 0;
    if (c) return c < 0 ? -1 : 1;
    return a.u.s.n < b.u.s.n ? -1 : (a.u.s.n > b.u.s.n ? 1 : 0);
  }
  if (a.t == T_NIL) return 0;
  /* lists and maps are equal only to themselves; compare addresses */
  return (a.u.i < b.u.i) ? -1 : (a.u.i > b.u.i ? 1 : 0);
}

static long long kx_eq(KVal a, KVal b) { return kx_cmp_val(a, b) == 0; }
static long long kx_ne(KVal a, KVal b) { return kx_cmp_val(a, b) != 0; }
static long long kx_lt(KVal a, KVal b) { return kx_cmp_val(a, b) < 0; }
static long long kx_le(KVal a, KVal b) { return kx_cmp_val(a, b) <= 0; }
static long long kx_gt(KVal a, KVal b) { return kx_cmp_val(a, b) > 0; }
static long long kx_ge(KVal a, KVal b) { return kx_cmp_val(a, b) >= 0; }

static long long kx_truth(KVal v) {
  switch (v.t) {
  case T_NIL: return 0;
  case T_BOOL:
  case T_INT: return v.u.i != 0;
  case T_FLT: return v.u.d != 0.0;
  case T_STR: return v.u.s.n != 0;
  case T_LIST: return v.u.l->n != 0;
  case T_MAP: return v.u.m->n != 0;
  }
  return 0;
}

/* ---------- arithmetic ---------- */

static KVal kx_add(KVal a, KVal b, long long line) {
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i + b.u.i);
  if (kx_num(a) && kx_num(b)) {
    if (a.t == T_FLT || b.t == T_FLT) return kx_flt(kx_as_dbl(a) + kx_as_dbl(b));
    return kx_int(a.u.i + b.u.i);
  }
  if (a.t == T_STR || b.t == T_STR) {
    KVal av = (a.t == T_STR) ? a : kx_str_val(a);
    KVal bv = (b.t == T_STR) ? b : kx_str_val(b);
    return kx_str_cat(av, bv);
  }
  if (a.t == T_LIST && b.t == T_LIST) {
    KList *l = kx_list_new();
    for (long long i = 0; i < a.u.l->n; i++) kx_list_push(l, a.u.l->a[i]);
    for (long long i = 0; i < b.u.l->n; i++) kx_list_push(l, b.u.l->a[i]);
    return kx_list_val(l);
  }
  kx_die(line, "cannot add these two values");
  return kx_nil();
}

static KVal kx_sub(KVal a, KVal b, long long line) {
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i - b.u.i);
  if (kx_num(a) && kx_num(b)) return kx_flt(kx_as_dbl(a) - kx_as_dbl(b));
  kx_die(line, "cannot subtract these two values");
  return kx_nil();
}

static KVal kx_mul(KVal a, KVal b, long long line) {
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i * b.u.i);
  if (kx_num(a) && kx_num(b)) return kx_flt(kx_as_dbl(a) * kx_as_dbl(b));
  if (a.t == T_STR && b.t == T_INT) {
    KList *l = kx_list_new();
    for (long long i = 0; i < b.u.i; i++) kx_list_push(l, a);
    return kx_list_val(l);
  }
  kx_die(line, "cannot multiply these two values");
  return kx_nil();
}

static KVal kx_div(KVal a, KVal b, long long line) {
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "division needs two numbers");
  double d = kx_as_dbl(b);
  if (d == 0.0) kx_die(line, "division by zero");
  return kx_flt(kx_as_dbl(a) / d);
}

static KVal kx_idiv(KVal a, KVal b, long long line) {
  if (a.t == T_INT && b.t == T_INT) {
    if (b.u.i == 0) kx_die(line, "division by zero");
    long long x = a.u.i, y = b.u.i, q = x / y;
    if ((x % y != 0) && ((x < 0) != (y < 0))) q--;
    return kx_int(q);
  }
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "division needs two numbers");
  if (kx_as_dbl(b) == 0.0) kx_die(line, "division by zero");
  return kx_int((long long)floor(kx_as_dbl(a) / kx_as_dbl(b)));
}

static KVal kx_mod(KVal a, KVal b, long long line) {
  if (a.t == T_INT && b.t == T_INT) {
    if (b.u.i == 0) kx_die(line, "modulo by zero");
    long long r = a.u.i % b.u.i;
    if (r != 0 && ((r < 0) != (b.u.i < 0))) r += b.u.i;
    return kx_int(r);
  }
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "modulo needs two numbers");
  double y = kx_as_dbl(b);
  if (y == 0.0) kx_die(line, "modulo by zero");
  double r = fmod(kx_as_dbl(a), y);
  if (r != 0.0 && ((r < 0) != (y < 0))) r += y;
  return kx_flt(r);
}

static KVal kx_pow(KVal a, KVal b, long long line) {
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "power needs two numbers");
  if (a.t == T_INT && b.t == T_INT && b.u.i >= 0) {
    long long base = a.u.i, e = b.u.i, r = 1;
    while (e > 0) {
      if (e & 1) r *= base;
      base *= base;
      e >>= 1;
    }
    return kx_int(r);
  }
  return kx_flt(pow(kx_as_dbl(a), kx_as_dbl(b)));
}

static KVal kx_neg(KVal a, long long line) {
  if (a.t == T_INT) return kx_int(-a.u.i);
  if (kx_num(a)) return kx_flt(-kx_as_dbl(a));
  kx_die(line, "cannot negate this value");
  return kx_nil();
}

/* ---------- conversions ---------- */

static long long kx_as_int(KVal v, long long line) {
  if (v.t == T_INT || v.t == T_BOOL) return v.u.i;
  if (v.t == T_FLT) return (long long)v.u.d;
  kx_die(line, "expected a number, got something else");
  return 0;
}

static double kx_as_flt(KVal v, long long line) {
  if (kx_num(v)) return kx_as_dbl(v);
  kx_die(line, "expected a number, got something else");
  return 0.0;
}

/* ---------- builtins ---------- */

static KVal kx_len(KVal v) {
  switch (v.t) {
  case T_STR: return kx_int(v.u.s.n);
  case T_LIST: return kx_int(v.u.l->n);
  case T_MAP: return kx_int(v.u.m->n);
  }
  return kx_int(0);
}

static KVal kx_slice(KVal v, long long a, long long b, long long line) {
  long long n = (v.t == T_STR) ? v.u.s.n : (v.t == T_LIST ? v.u.l->n : -1);
  if (n < 0) kx_die(line, "can only slice a string or a list");
  if (a < 0) a += n;
  if (b < 0) b += n;
  if (a < 0) a = 0;
  if (b > n) b = n;
  if (a > b) a = b;
  if (v.t == T_STR) return kx_strn(v.u.s.p + a, b - a);
  KList *l = kx_list_new();
  for (long long i = a; i < b; i++) kx_list_push(l, v.u.l->a[i]);
  return kx_list_val(l);
}

static KVal kx_split(KVal s, KVal sep, long long line) {
  if (s.t != T_STR) kx_die(line, "split needs a string");
  KList *l = kx_list_new();
  if (sep.t != T_STR || sep.u.s.n == 0) {
    /* split on runs of spaces, like Python's .split() */
    long long i = 0;
    while (i < s.u.s.n) {
      while (i < s.u.s.n && (s.u.s.p[i] == ' ' || s.u.s.p[i] == '\t' || s.u.s.p[i] == '\n' || s.u.s.p[i] == '\r')) i++;
      if (i >= s.u.s.n) break;
      long long j = i;
      while (j < s.u.s.n && !(s.u.s.p[j] == ' ' || s.u.s.p[j] == '\t' || s.u.s.p[j] == '\n' || s.u.s.p[j] == '\r')) j++;
      kx_list_push(l, kx_strn(s.u.s.p + i, j - i));
      i = j;
    }
    return kx_list_val(l);
  }
  long long start = 0;
  for (long long i = 0; i + sep.u.s.n <= s.u.s.n;) {
    if (memcmp(s.u.s.p + i, sep.u.s.p, (size_t)sep.u.s.n) == 0) {
      kx_list_push(l, kx_strn(s.u.s.p + start, i - start));
      i += sep.u.s.n;
      start = i;
    } else {
      i++;
    }
  }
  kx_list_push(l, kx_strn(s.u.s.p + start, s.u.s.n - start));
  return kx_list_val(l);
}

static KVal kx_join(KVal lst, KVal sep, long long line) {
  if (lst.t != T_LIST) kx_die(line, "join needs a list");
  KStr sp = sep.t == T_STR ? sep.u.s : kx_str_of_val(sep);
  long long total = 0;
  for (long long i = 0; i < lst.u.l->n; i++) {
    KStr s = kx_str_of_val(lst.u.l->a[i]);
    total += s.n + sp.n;
  }
  char *p = (char *)kx_alloc((size_t)total + 1);
  long long w = 0;
  for (long long i = 0; i < lst.u.l->n; i++) {
    KStr s = kx_str_of_val(lst.u.l->a[i]);
    memcpy(p + w, s.p, (size_t)s.n);
    w += s.n;
    if (i + 1 < lst.u.l->n) {
      memcpy(p + w, sp.p, (size_t)sp.n);
      w += sp.n;
    }
  }
  return kx_str_take(p, w);
}

static KVal kx_upper(KVal s, long long line) {
  if (s.t != T_STR) kx_die(line, "upper needs a string");
  char *p = (char *)kx_alloc((size_t)s.u.s.n + 1);
  for (long long i = 0; i < s.u.s.n; i++) {
    char c = s.u.s.p[i];
    p[i] = (c >= 'a' && c <= 'z') ? (char)(c - 32) : c;
  }
  return kx_str_take(p, s.u.s.n);
}

static KVal kx_lower(KVal s, long long line) {
  if (s.t != T_STR) kx_die(line, "lower needs a string");
  char *p = (char *)kx_alloc((size_t)s.u.s.n + 1);
  for (long long i = 0; i < s.u.s.n; i++) {
    char c = s.u.s.p[i];
    p[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
  }
  return kx_str_take(p, s.u.s.n);
}

static int kx_space(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }

static KVal kx_trim(KVal s, long long line) {
  if (s.t != T_STR) kx_die(line, "trim needs a string");
  long long a = 0, b = s.u.s.n;
  while (a < b && kx_space(s.u.s.p[a])) a++;
  while (b > a && kx_space(s.u.s.p[b - 1])) b--;
  return kx_strn(s.u.s.p + a, b - a);
}

static KVal kx_contains(KVal container, KVal item, long long line) {
  if (container.t == T_STR) {
    KStr n = kx_str_of_val(item);
    if (n.n == 0) return kx_bool(1);
    for (long long i = 0; i + n.n <= container.u.s.n; i++)
      if (memcmp(container.u.s.p + i, n.p, (size_t)n.n) == 0) return kx_bool(1);
    return kx_bool(0);
  }
  if (container.t == T_LIST) {
    for (long long i = 0; i < container.u.l->n; i++)
      if (kx_cmp_val(container.u.l->a[i], item) == 0) return kx_bool(1);
    return kx_bool(0);
  }
  if (container.t == T_MAP) return kx_bool(kx_map_has(container.u.m, item));
  kx_die(line, "'in' needs a string, list or map on the right");
  return kx_bool(0);
}

static KVal kx_push(KVal lst, KVal v, long long line) {
  if (lst.t != T_LIST) kx_die(line, "push needs a list");
  kx_list_push(lst.u.l, v);
  return lst;
}

static KVal kx_pop(KVal lst, long long line) {
  if (lst.t != T_LIST) kx_die(line, "pop needs a list");
  if (lst.u.l->n == 0) kx_die(line, "pop from an empty list");
  return lst.u.l->a[--lst.u.l->n];
}

static KVal kx_sort(KVal lst, long long line) {
  if (lst.t != T_LIST) kx_die(line, "sort needs a list");
  qsort(lst.u.l->a, (size_t)lst.u.l->n, sizeof(KVal), kx_cmp_qsort);
  return lst;
}

static KVal kx_reverse(KVal lst, long long line) {
  if (lst.t != T_LIST) kx_die(line, "reverse needs a list");
  for (long long i = 0, j = lst.u.l->n - 1; i < j; i++, j--) {
    KVal t = lst.u.l->a[i];
    lst.u.l->a[i] = lst.u.l->a[j];
    lst.u.l->a[j] = t;
  }
  return lst;
}

static KVal kx_sum(KVal lst, long long line) {
  if (lst.t != T_LIST) kx_die(line, "sum needs a list");
  long long si = 0;
  double sd = 0.0;
  int isf = 0;
  for (long long i = 0; i < lst.u.l->n; i++) {
    KVal v = lst.u.l->a[i];
    if (v.t == T_FLT) {
      if (!isf) {
        sd = (double)si;
        isf = 1;
      }
      sd += v.u.d;
    } else if (v.t == T_INT || v.t == T_BOOL) {
      if (isf) sd += (double)v.u.i;
      else si += v.u.i;
    } else {
      kx_die(line, "sum needs a list of numbers");
    }
  }
  return isf ? kx_flt(sd) : kx_int(si);
}

static KVal kx_min(KVal a, KVal b, long long line) {
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "min needs two numbers");
  return kx_cmp_val(a, b) <= 0 ? a : b;
}

static KVal kx_max(KVal a, KVal b, long long line) {
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "max needs two numbers");
  return kx_cmp_val(a, b) >= 0 ? a : b;
}

static KVal kx_abs(KVal a, long long line) {
  if (a.t == T_INT) return kx_int(a.u.i < 0 ? -a.u.i : a.u.i);
  if (kx_num(a)) return kx_flt(fabs(kx_as_dbl(a)));
  kx_die(line, "abs needs a number");
  return kx_nil();
}

static KVal kx_floor(KVal a, long long line) {
  if (!kx_num(a)) kx_die(line, "floor needs a number");
  return kx_int((long long)floor(kx_as_dbl(a)));
}

static KVal kx_ceil(KVal a, long long line) {
  if (!kx_num(a)) kx_die(line, "ceil needs a number");
  return kx_int((long long)ceil(kx_as_dbl(a)));
}

static KVal kx_sqrt(KVal a, long long line) {
  if (!kx_num(a)) kx_die(line, "sqrt needs a number");
  if (kx_as_dbl(a) < 0) kx_die(line, "sqrt of a negative number");
  return kx_flt(sqrt(kx_as_dbl(a)));
}

static KVal kx_int_of(KVal a, long long line) {
  if (a.t == T_STR) {
    char *end = 0;
    long long v = strtoll(a.u.s.p, &end, 10);
    if (end == a.u.s.p) {
      double d = strtod(a.u.s.p, &end);
      if (end == a.u.s.p) kx_die(line, "cannot read this string as a number");
      return kx_int((long long)d);
    }
    return kx_int(v);
  }
  if (kx_num(a)) return kx_int(kx_as_int(a, line));
  kx_die(line, "cannot turn this value into a number");
  return kx_nil();
}

static KVal kx_flt_of(KVal a, long long line) {
  if (a.t == T_STR) {
    char *end = 0;
    double d = strtod(a.u.s.p, &end);
    if (end == a.u.s.p) kx_die(line, "cannot read this string as a number");
    return kx_flt(d);
  }
  if (kx_num(a)) return kx_flt(kx_as_flt(a, line));
  kx_die(line, "cannot turn this value into a number");
  return kx_nil();
}

/* ---------- printing ---------- */

static void kx_print(KVal v) {
  if (v.t == T_STR) {
    fwrite(v.u.s.p, 1, (size_t)v.u.s.n, stdout);
    return;
  }
  if (v.t == T_LIST) {
    fputc('[', stdout);
    for (long long i = 0; i < v.u.l->n; i++) {
      if (i) fputs(", ", stdout);
      KVal e = v.u.l->a[i];
      if (e.t == T_STR) {
        fputc('"', stdout);
        fwrite(e.u.s.p, 1, (size_t)e.u.s.n, stdout);
        fputc('"', stdout);
      } else {
        kx_print(e);
      }
    }
    fputc(']', stdout);
    return;
  }
  if (v.t == T_MAP) {
    fputc('{', stdout);
    KVal ks = kx_map_keys(v.u.m);
    for (long long i = 0; i < ks.u.l->n; i++) {
      if (i) fputs(", ", stdout);
      KVal k = ks.u.l->a[i];
      fwrite(k.u.s.p, 1, (size_t)k.u.s.n, stdout);
      fputs(": ", stdout);
      kx_print(kx_map_get(v.u.m, k));
    }
    fputc('}', stdout);
    return;
  }
  KStr s = kx_str_of_val(v);
  fwrite(s.p, 1, (size_t)s.n, stdout);
}

static void kx_ln(void) {
  fputc('\n', stdout);
  fflush(stdout);
}

/* p "a" 1 -> "a 1" */
static void kx_println(long long n, ...) {
  va_list ap;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) {
    if (i) fputc(' ', stdout);
    kx_print(va_arg(ap, KVal));
  }
  va_end(ap);
  kx_ln();
}

static void kx_write(long long n, ...) {
  va_list ap;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) kx_print(va_arg(ap, KVal));
  va_end(ap);
  fflush(stdout);
}

/* Build a string from parts: kx_concat(3, a, b, c) */
static KVal kx_concat(long long n, ...) {
  va_list ap;
  long long total = 0;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) {
    KStr s = kx_str_of_val(va_arg(ap, KVal));
    total += s.n;
  }
  va_end(ap);
  char *p = (char *)kx_alloc((size_t)total + 1);
  long long w = 0;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) {
    KStr s = kx_str_of_val(va_arg(ap, KVal));
    memcpy(p + w, s.p, (size_t)s.n);
    w += s.n;
  }
  va_end(ap);
  return kx_str_take(p, w);
}

/* ---------- indexing ---------- */

static KVal kx_index(KVal o, KVal i, long long line) {
  if (o.t == T_LIST) {
    return kx_list_get(o.u.l, kx_as_int(i, line), line);
  }
  if (o.t == T_STR) {
    return kx_str_index(o, kx_as_int(i, line), line);
  }
  if (o.t == T_MAP) {
    return kx_map_get(o.u.m, i);
  }
  kx_die(line, "cannot use [ ] on this value");
  return kx_nil();
}

static void kx_index_set(KVal o, KVal i, KVal v, long long line) {
  if (o.t == T_LIST) {
    kx_list_set(o.u.l, kx_as_int(i, line), v, line);
    return;
  }
  if (o.t == T_MAP) {
    kx_map_set(o.u.m, i, v);
    return;
  }
  kx_die(line, "cannot assign into this value with [ ]");
}

static KVal kx_iter_list(KVal v, long long line) {
  if (v.t == T_LIST) return v;
  if (v.t == T_MAP) return kx_map_keys(v.u.m);
  if (v.t == T_STR) {
    KList *l = kx_list_new();
    for (long long i = 0; i < v.u.s.n; i++) kx_list_push(l, kx_strn(v.u.s.p + i, 1));
    return kx_list_val(l);
  }
  kx_die(line, "for needs a list, a map or a string");
  return kx_nil();
}

/* ---------- literals built at run time ---------- */

static KVal kx_list_of(long long n, ...) {
  KList *l = kx_list_new();
  va_list ap;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) kx_list_push(l, va_arg(ap, KVal));
  va_end(ap);
  return kx_list_val(l);
}

static KVal kx_map_of(long long n, ...) {
  KMap *m = kx_map_new();
  va_list ap;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) {
    KVal k = va_arg(ap, KVal);
    KVal v = va_arg(ap, KVal);
    kx_map_set(m, k, v);
  }
  va_end(ap);
  return kx_map_val(m);
}

static KVal kx_range(long long a, long long b, long long line) {
  KList *l = kx_list_new();
  if (b > a + 100000000LL) kx_die(line, "range is too large to make as a list");
  for (long long i = a; i < b; i++) kx_list_push(l, kx_int(i));
  return kx_list_val(l);
}

/* ---------- int fast path ---------- */

static double kx_fdiv_i(long long a, long long b, long long line) {
  if (b == 0) kx_die(line, "division by zero");
  return (double)a / (double)b;
}

static double kx_fdiv_d(double a, double b, long long line) {
  if (b == 0.0) kx_die(line, "division by zero");
  return a / b;
}

static long long kx_idiv_i(long long a, long long b, long long line) {
  if (b == 0) kx_die(line, "division by zero");
  long long q = a / b;
  if ((a % b) != 0 && ((a < 0) != (b < 0))) q--;
  return q;
}

static long long kx_imod_i(long long a, long long b, long long line) {
  if (b == 0) kx_die(line, "modulo by zero");
  long long r = a % b;
  if (r != 0 && ((r < 0) != (b < 0))) r += b;
  return r;
}

static long long kx_ipow_i(long long a, long long e, long long line) {
  if (e < 0) kx_die(line, "a whole number power cannot be negative");
  long long r = 1;
  while (e > 0) {
    if (e & 1) r *= a;
    a *= a;
    e >>= 1;
  }
  return r;
}

static long long kx_len_i(KVal v, long long line) {
  switch (v.t) {
  case T_STR: return v.u.s.n;
  case T_LIST: return v.u.l->n;
  case T_MAP: return v.u.m->n;
  }
  kx_die(line, "len needs a string, a list or a map");
  return 0;
}

static long long kx_int_i(KVal v, long long line) { return kx_as_int(kx_int_of(v, line), line); }
static double kx_flt_d(KVal v, long long line) { return kx_as_flt(kx_flt_of(v, line), line); }

static double kx_sqrt_f(KVal v, long long line) {
  if (!kx_num(v)) kx_die(line, "sqrt needs a number");
  if (kx_as_dbl(v) < 0) kx_die(line, "sqrt of a negative number");
  return sqrt(kx_as_dbl(v));
}

static long long kx_floor_i(KVal v, long long line) {
  if (!kx_num(v)) kx_die(line, "floor needs a number");
  return (long long)floor(kx_as_dbl(v));
}

static long long kx_ceil_i(KVal v, long long line) {
  if (!kx_num(v)) kx_die(line, "ceil needs a number");
  return (long long)ceil(kx_as_dbl(v));
}

/* ---------- small builtins ---------- */

static KVal kx_type(KVal v) {
  switch (v.t) {
  case T_NIL: return kx_str("nil");
  case T_INT: return kx_str("int");
  case T_FLT: return kx_str("float");
  case T_BOOL: return kx_str("bool");
  case T_STR: return kx_str("string");
  case T_LIST: return kx_str("list");
  case T_MAP: return kx_str("map");
  }
  return kx_str("?");
}

static double kx_ms(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
}

static KVal kx_keys(KVal m, long long line) {
  if (m.t != T_MAP) kx_die(line, "keys needs a map");
  return kx_map_keys(m.u.m);
}

static KVal kx_vals(KVal m, long long line) {
  if (m.t != T_MAP) kx_die(line, "vals needs a map");
  return kx_map_vals(m.u.m);
}

static KVal kx_has(KVal m, KVal k, long long line) {
  if (m.t == T_MAP) return kx_bool(kx_map_has(m.u.m, k));
  if (m.t == T_LIST) return kx_contains(m, k, line);
  if (m.t == T_STR) return kx_contains(m, k, line);
  kx_die(line, "has needs a map, a list or a string");
  return kx_bool(0);
}

static KVal kx_del(KVal m, KVal k, long long line) {
  if (m.t != T_MAP) kx_die(line, "del needs a map");
  kx_map_del(m.u.m, k);
  return m;
}

/* ---------- input ---------- */

static KVal kx_input(KVal prompt) {
  if (prompt.t != T_NIL) kx_print(prompt);
  fflush(stdout);
  char *line = 0;
  size_t cap = 0;
  ssize_t got = getline(&line, &cap, stdin);
  if (got < 0) {
    free(line);
    return kx_str("");
  }
  while (got > 0 && (line[got - 1] == '\n' || line[got - 1] == '\r')) got--;
  KVal v = kx_strn(line, got);
  free(line);
  return v;
}

#endif /* KYRERT_H */
