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
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netdb.h>
#include <unistd.h>
#include <stdint.h>
#include <errno.h>
#include <sys/time.h>
#include <time.h>

/* Hot, small functions are inlined into the program: a map lookup is a few
 * calls deep, and the calls cost more than the work inside them. */
#define KX_HOT static inline __attribute__((always_inline))

typedef struct KVal KVal;
typedef struct KList KList;
typedef struct KMap KMap;
typedef struct KFn KFn;

typedef struct {
  char *p;
  long long n;
  long long cap; /* bytes owned at p, including the 0 byte */
} KStr;

struct KList {
  KVal *a;
  long long n, cap;
};

enum { T_NIL = 0, T_INT, T_FLT, T_BOOL, T_STR, T_LIST, T_MAP, T_FN, T_OBJ, T_ERR };

struct KVal {
  int t;
  union {
    long long i;
    double d;
    KStr s;
    KList *l;
    KMap *m;
    KFn *f;
    void *o;   /* a struct of the program: the kind pointer is its first word */
  } u;
};

/* A kind of struct, made by the compiler. A struct of the program starts with
 * this pointer, so a field read is the plain C read ((S_Point *)v.u.o)->x. */
typedef struct KKind KKind;
struct KKind {
  const char *name;
  KStr (*show)(void *o);   /* used by p, by string building and by map keys */
};

/* The first word of a struct of the program points at its kind. */
#define KX_KIND(o) (*(const KKind **)(o))

/* A function value: a plain C function pointer plus the values it took from
 * the code around it when it was made. Calling one is a direct call, not a
 * lookup, and the pointed to code is written by the compiler. */
struct KFn {
  KVal (*call)(KFn *self, long long argc, KVal *argv);
  long long n;
  KVal *env;
};

typedef struct {
  uint64_t h;   /* 0 empty, 1 tombstone, else the key's hash (never 0 or 1) */
  long long kn; /* key length in bytes */
  uint64_t k8;  /* the first eight key bytes, zero padded: short keys compare
                 * with one load instead of a walk along the bytes */
  char *k;      /* the key's bytes, borrowed, never copied */
  KVal v;       /* the value, stored here: no second allocation */
  KVal k0;      /* the key as it came in, so keys() gives back a number as a
                 * number and sorts it as a number */
} KEnt;

struct KMap {
  KEnt *e;
  long long cap, n, used;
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

/* The file the program came from. The compiler sets this in main. */
static const char *kx_file = "kyre";

static void kx_die(long long line, const char *fmt, ...) {
  va_list ap;
  if (line > 0)
    fprintf(stderr, "kyre: runtime error at %s line %lld: ", kx_file, line);
  else
    fprintf(stderr, "kyre: runtime error in %s: ", kx_file);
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

KX_HOT KVal kx_nil(void) {
  KVal v;
  v.t = T_NIL;
  v.u.i = 0;
  return v;
}

KX_HOT KVal kx_int(long long i) {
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

KX_HOT KVal kx_bool(int b) {
  KVal v;
  v.t = T_BOOL;
  v.u.i = b ? 1 : 0;
  return v;
}

KX_HOT KVal kx_str_cap(char *p, long long n, long long cap) {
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

/* A string that points at bytes it does not own. Kyre only ever changes a
 * string by adding to its end, so a part of an older string stays correct for
 * as long as the program runs. cap 0 says "do not write here": adding to this
 * string copies it first. Text literals and split parts are made this way, so
 * neither costs an allocation. */
KX_HOT KVal kx_str_view(char *p, long long n) {
  KVal v;
  v.t = T_STR;
  v.u.s.p = p;
  v.u.s.n = n;
  v.u.s.cap = 0;
  return v;
}

/* KX_LIT("text") -- a literal that costs nothing at run time. */
#define KX_LIT(s) kx_str_view((char *)(s), (long long)(sizeof(s) - 1))

static KStr kx_str_of_val(KVal v);

static KVal kx_str_val(KVal v) {
  if (v.t == T_STR) return v; /* may point at text it does not own: do not write */
  KStr s = kx_str_of_val(v);
  return kx_str_cap(s.p, s.n, s.n + 1);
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

/* The two-part case of kx_app, written out: no varargs, so the call itself is
 * cheap. "t += word + \" \"" becomes one grow and two copies. */
static KVal kx_app2(KVal d, KVal a, KVal b) {
  if (d.t != T_STR) kx_die(0, "cannot add these two values");
  KStr x = kx_str_of_val(a);
  KStr y = kx_str_of_val(b);
  long long need = d.u.s.n + x.n + y.n;
  char *p;
  long long cap = d.u.s.cap;
  if (cap < need + 1) {
    cap = d.u.s.n * 2 + 16;
    if (cap < need + 1) cap = need + 1;
    p = (char *)kx_alloc((size_t)cap);
    memcpy(p, d.u.s.p, (size_t)d.u.s.n);
  } else {
    p = d.u.s.p;
  }
  memcpy(p + d.u.s.n, x.p, (size_t)x.n);
  memcpy(p + d.u.s.n + x.n, y.p, (size_t)y.n);
  p[need] = 0;
  return kx_str_cap(p, need, cap);
}

/* s = kx_app(s, n, a, b, ...) adds several values to the end of s with one
 * grow and one copy each. "t += word + \" \"" costs no temporary string. */
static KVal kx_app(KVal dst, long long n, ...) {
  if (dst.t != T_STR) kx_die(0, "cannot add these two values");
  va_list ap;
  long long total = dst.u.s.n;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) total += kx_str_of_val(va_arg(ap, KVal)).n;
  va_end(ap);
  char *p;
  long long cap;
  if (dst.u.s.cap >= total + 1) {
    p = dst.u.s.p;
    cap = dst.u.s.cap;
  } else {
    cap = dst.u.s.n * 2 + 16;
    if (cap < total + 1) cap = total + 1;
    p = (char *)kx_alloc((size_t)cap);
    memcpy(p, dst.u.s.p, (size_t)dst.u.s.n);
  }
  long long w = dst.u.s.n;
  va_start(ap, n);
  for (long long i = 0; i < n; i++) {
    KStr s = kx_str_of_val(va_arg(ap, KVal));
    memcpy(p + w, s.p, (size_t)s.n);
    w += s.n;
  }
  va_end(ap);
  p[w] = 0;
  return kx_str_cap(p, w, cap);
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
  case T_OBJ:
    return KX_KIND(v.u.o)->show(v.u.o);
  case T_ERR: {
    KStr m = v.u.s;
    long long n = 7 + m.n;
    s.p = (char *)kx_alloc((size_t)n + 1);
    memcpy(s.p, "error: ", 7);
    if (m.n) memcpy(s.p + 7, m.p, (size_t)m.n);
    s.p[n] = 0;
    s.n = n;
    return s;
  }
  case T_FN: {
    char *p = (char *)kx_alloc(5);
    memcpy(p, "<fn>", 4);
    p[4] = 0;
    s.p = p;
    s.n = 4;
    return s;
  }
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
  return kx_str_view(s.u.s.p + i, 1);
}

/* ---------- maps ---------- */

/* One pass gives the key a hash and its first eight bytes. Eight bytes at a
 * time, one multiply each, then a final mix. The hash is never 0 or 1: those
 * two numbers are kept for "this slot is empty" and "this slot was used". */
static void kx_hash_w(const char *p, long long n, uint64_t *hout, uint64_t *wout) {
  uint64_t h = 0x9E3779B97F4A7C15ULL ^ (uint64_t)n;
  uint64_t w = 0;
  if (n >= 8) {
    memcpy(&w, p, 8);
    while (n >= 8) {
      uint64_t x;
      memcpy(&x, p, 8);
      h = (h ^ x) * 0xff51afd7ed558ccdULL;
      h ^= h >> 29;
      p += 8;
      n -= 8;
    }
    if (n > 0) {
      uint64_t x = 0;
      memcpy(&x, p, (size_t)n);
      h = (h ^ x) * 0xff51afd7ed558ccdULL;
    }
  } else {
    for (long long i = 0; i < n; i++) w |= (uint64_t)(unsigned char)p[i] << (8 * i);
    h = (h ^ w) * 0xff51afd7ed558ccdULL;
  }
  h ^= h >> 32;
  h *= 0xC4CEB9FE1A85EC53ULL;
  h ^= h >> 29;
  if (h < 2) h += 2;
  *hout = h;
  *wout = w;
}

/* has(k) and m[k] and m[k] = x ask for the same key one after another. Keep
 * the last (bytes, length) with its hash and first bytes, so a word is hashed
 * once, not three times. Bytes already inside a string never change, so the
 * cache stays right. */
static const char *kx_hp = 0;
static long long kx_hn = -1;
static uint64_t kx_hh = 0, kx_hw = 0;

KX_HOT void kx_hash_key(const char *p, long long n, uint64_t *h, uint64_t *w) {
  if (p == kx_hp && n == kx_hn) {
    *h = kx_hh;
    *w = kx_hw;
    return;
  }
  kx_hash_w(p, n, h, w);
  kx_hp = p;
  kx_hn = n;
  kx_hh = *h;
  kx_hw = *w;
}

static void kx_map_blank(KMap *m) {
  for (long long i = 0; i < m->cap; i++) {
    m->e[i].h = 0;
    m->e[i].kn = 0;
    m->e[i].k8 = 0;
    m->e[i].k = 0;
    m->e[i].v = kx_nil();
  }
}

/* Same bytes? Read eight at a time. Keys are a few bytes long, so a call
 * into memcmp costs more than the compare itself. */
static int kx_key_eq(const char *a, const char *b, long long n) {
  while (n >= 8) {
    uint64_t x, y;
    memcpy(&x, a, 8);
    memcpy(&y, b, 8);
    if (x != y) return 0;
    a += 8;
    b += 8;
    n -= 8;
  }
  while (n-- > 0) {
    if (*a++ != *b++) return 0;
  }
  return 1;
}

static KMap *kx_map_new(void) {
  KMap *m = (KMap *)kx_alloc(sizeof(KMap));
  m->cap = 16;
  m->e = (KEnt *)kx_alloc(sizeof(KEnt) * (size_t)m->cap);
  kx_map_blank(m);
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

KX_HOT KStr kx_key_str(KVal k) {
  if (k.t == T_STR) return k.u.s;
  return kx_str_of_val(k);
}

static void kx_map_grow(KMap *m, long long want);

/* The last slot found, so that has(k) then m[k] then m[k] = x, which ask for
 * the same key with the same hash, do the walk once instead of three times.
 * A new table (other size) or another key drops the memory at once. */
static KMap *kx_lmap = 0;
static long long kx_lcap = -1, kx_li = 0;
static uint64_t kx_lh = 0;

KX_HOT KEnt *kx_map_slot(KMap *m, const char *p, long long n, uint64_t h, uint64_t w) {
  if (m == kx_lmap && m->cap == kx_lcap && h == kx_lh) {
    KEnt *e = &m->e[kx_li];
    if (e->h == h && e->kn == n && (n <= 8 ? e->k8 == w : kx_key_eq(e->k, p, n))) return e;
  }
  long long mask = m->cap - 1;
  long long i = (long long)(h & (uint64_t)mask);
  long long tomb = -1;
  for (;;) {
    KEnt *e = &m->e[i];
    uint64_t eh = e->h;
    if (eh == h) {
      if (e->kn == n && (n <= 8 ? e->k8 == w : kx_key_eq(e->k, p, n))) {
        kx_lmap = m; kx_lcap = m->cap; kx_li = i; kx_lh = h;
        return e;
      }
    } else if (eh == 0) {
      long long pick = tomb >= 0 ? tomb : i;
      kx_lmap = m; kx_lcap = m->cap; kx_li = pick; kx_lh = h;
      return &m->e[pick];
    } else if (eh == 1) {
      if (tomb < 0) tomb = i;
    }
    i = (i + 1) & mask;
  }
}

KX_HOT void kx_map_set(KMap *m, KVal key, KVal v) {
  KStr k = kx_key_str(key);
  uint64_t h, w;
  kx_hash_key(k.p, k.n, &h, &w);
  KEnt *e = kx_map_slot(m, k.p, k.n, h, w);
  if (e->h != h) {
    if (e->h == 0) m->used++;
    e->h = h;
    e->kn = k.n;
    e->k8 = w;
    e->k = k.p; /* the key's own bytes, not a copy of them */
    e->k0 = key;
    m->n++;
  }
  e->v = v;
  /* grow at half full: short probes, and 9 keys still fit one cache line of
   * probes instead of walking a crowded table */
  if (m->used * 2 >= m->cap) kx_map_grow(m, m->cap * 2);
}

static void kx_map_grow(KMap *m, long long want) {
  KEnt *old = m->e;
  long long oldcap = m->cap;
  while (m->cap < want) m->cap *= 2;
  m->e = (KEnt *)kx_alloc(sizeof(KEnt) * (size_t)m->cap);
  kx_map_blank(m);
  m->n = 0;
  m->used = 0;
  for (long long i = 0; i < oldcap; i++) {
    if (old[i].h > 1) {
      KEnt *e = kx_map_slot(m, old[i].k, old[i].kn, old[i].h, old[i].k8);
      e->h = old[i].h;
      e->k = old[i].k;
      e->kn = old[i].kn;
      e->k8 = old[i].k8;
      e->v = old[i].v;
      e->k0 = old[i].k0;
      m->n++;
      m->used++;
    }
  }
  free(old);
}

KX_HOT KVal kx_add(KVal a, KVal b, long long line);
KX_HOT KVal kx_index(KVal o, KVal i, long long line);
KX_HOT void kx_index_set(KVal o, KVal i, KVal v, long long line);
KX_HOT long long kx_truth(KVal v);
static KVal kx_has(KVal m, KVal k, long long line);

/* m[k] = (m[k] if has(m, k) else base) + 1, with one walk instead of three.
 * Counting things in a map is the common job, so it gets its own path. */
KX_HOT void kx_map_bump(KVal mv, KVal key, long long base, long long line) {
  if (mv.t != T_MAP) {
    /* a list or a string: do exactly what the three calls would have done */
    KVal cur = kx_truth(kx_has(mv, key, line)) ? kx_index(mv, key, line) : kx_int(base);
    kx_index_set(mv, key, kx_add(cur, kx_int(1), line), line);
    return;
  }
  KMap *m = mv.u.m;
  KStr k = kx_key_str(key);
  uint64_t h, w;
  kx_hash_key(k.p, k.n, &h, &w);
  KEnt *e = kx_map_slot(m, k.p, k.n, h, w);
  KVal cur;
  if (e->h == h) {
    cur = e->v;
  } else {
    if (e->h == 0) m->used++;
    e->h = h;
    e->kn = k.n;
    e->k8 = w;
    e->k = k.p;
    e->k0 = key;
    m->n++;
    cur = kx_int(base);
  }
  e->v = kx_add(cur, kx_int(1), line);
  if (m->used * 2 >= m->cap) kx_map_grow(m, m->cap * 2);
}

KX_HOT KVal kx_map_get(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  uint64_t h, w;
  kx_hash_key(k.p, k.n, &h, &w);
  KEnt *e = kx_map_slot(m, k.p, k.n, h, w);
  if (e->h == h) return e->v;
  return kx_nil();
}

KX_HOT int kx_map_has(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  uint64_t h, w;
  kx_hash_key(k.p, k.n, &h, &w);
  KEnt *e = kx_map_slot(m, k.p, k.n, h, w);
  return e->h == h;
}

static void kx_map_del(KMap *m, KVal key) {
  KStr k = kx_key_str(key);
  uint64_t h, w;
  kx_hash_key(k.p, k.n, &h, &w);
  KEnt *e = kx_map_slot(m, k.p, k.n, h, w);
  if (e->h == h) {
    e->h = 1;
    m->n--;
  }
}

KX_HOT int kx_cmp_val(KVal a, KVal b);

/* ---------- text: splitlines, replace, contains, starts, ends, slice, find,
 * index, and a stable sort with a key function ---------- */

static long long kx_as_int(KVal v, long long line);

/* a stable merge sort over values; cmp < 0 means "a goes first". Equal values
 * keep the order they came in. */
static void kx_merge(KVal *a, KVal *tmp, long long n, int (*cmp)(const void *, const void *)) {
  if (n < 2) return;
  long long mid = n / 2;
  kx_merge(a, tmp, mid, cmp);
  kx_merge(a + mid, tmp, n - mid, cmp);
  long long i = 0, j = mid, k = 0;
  while (i < mid && j < n) {
    if (cmp(&a[j], &a[i]) < 0) tmp[k++] = a[j++];
    else tmp[k++] = a[i++];
  }
  while (i < mid) tmp[k++] = a[i++];
  while (j < n) tmp[k++] = a[j++];
  memcpy(a, tmp, (size_t)n * sizeof(KVal));
}

/* one line per element; a \\r before the \\n is dropped, and a last empty line
 * is not counted, the way splitlines works in Python. */
KX_HOT KVal kx_tx_splitlines(KVal v, long long line) {
  KStr s = kx_str_of_val(v);
  KList *out = kx_list_new();
  if (s.n == 0) return kx_list_val(out);
  long long start = 0;
  for (long long i = 0; i <= s.n; i++) {
    if (i == s.n || s.p[i] == '\n') {
      long long end = i;
      if (end > start && s.p[end - 1] == '\r') end--;
      if (i == s.n && end == start) break;   /* the empty piece after the last \n */
      kx_list_push(out, kx_strn(s.p + start, end - start));
      start = i + 1;
    }
  }
  return kx_list_val(out);
}

KX_HOT KVal kx_tx_replace(KVal sv, KVal av, KVal bv, long long line) {
  KStr s = kx_str_of_val(sv);
  KStr a = kx_str_of_val(av);
  KStr b = kx_str_of_val(bv);
  if (a.n <= 0) return kx_strn(s.p, s.n);
  long long hits = 0;
  for (long long i = 0; i + a.n <= s.n;) {
    if (memcmp(s.p + i, a.p, (size_t)a.n) == 0) {
      hits++;
      i += a.n;
    } else {
      i++;
    }
  }
  if (hits == 0) return kx_strn(s.p, s.n);
  long long need = s.n + hits * (b.n - a.n);
  if (need < 0) need = 0;
  char *p = (char *)kx_alloc((size_t)need + 1);
  long long w = 0;
  for (long long i = 0; i < s.n;) {
    if (i + a.n <= s.n && memcmp(s.p + i, a.p, (size_t)a.n) == 0) {
      if (b.n) memcpy(p + w, b.p, (size_t)b.n);
      w += b.n;
      i += a.n;
    } else {
      p[w++] = s.p[i++];
    }
  }
  return kx_str_take(p, w);
}

KX_HOT long long kx_tx_contains(KVal sv, KVal av) {
  KStr s = kx_str_of_val(sv);
  KStr a = kx_str_of_val(av);
  if (a.n == 0) return 1;
  if (a.n > s.n) return 0;
  for (long long i = 0; i + a.n <= s.n; i++)
    if (memcmp(s.p + i, a.p, (size_t)a.n) == 0) return 1;
  return 0;
}

KX_HOT long long kx_tx_starts(KVal sv, KVal av) {
  KStr s = kx_str_of_val(sv);
  KStr a = kx_str_of_val(av);
  if (a.n > s.n) return 0;
  return a.n == 0 || memcmp(s.p, a.p, (size_t)a.n) == 0;
}

KX_HOT long long kx_tx_ends(KVal sv, KVal av) {
  KStr s = kx_str_of_val(sv);
  KStr a = kx_str_of_val(av);
  if (a.n > s.n) return 0;
  return a.n == 0 || memcmp(s.p + (s.n - a.n), a.p, (size_t)a.n) == 0;
}

/* slice(s, from, to): the text from one place to another, clamped to the text.
 * A negative place counts back from the end. */
KX_HOT KVal kx_tx_slice(KVal sv, KVal fv, KVal tv, long long line) {
  KStr s = kx_str_of_val(sv);
  long long from = kx_as_int(fv, line);
  long long to = kx_as_int(tv, line);
  if (from < 0) from += s.n;
  if (to < 0) to += s.n;
  if (from < 0) from = 0;
  if (to > s.n) to = s.n;
  if (to <= from) return kx_str("");
  return kx_strn(s.p + from, to - from);
}

/* find(s, a): where a first sits in s, or -1 */
KX_HOT long long kx_tx_find(KVal sv, KVal av) {
  KStr s = kx_str_of_val(sv);
  KStr a = kx_str_of_val(av);
  if (a.n == 0) return 0;
  if (a.n > s.n) return -1;
  for (long long i = 0; i + a.n <= s.n; i++)
    if (memcmp(s.p + i, a.p, (size_t)a.n) == 0) return i;
  return -1;
}

/* index(l, v): where v first sits in l, or -1 */
KX_HOT long long kx_tx_index(KVal lv, KVal v, long long line) {
  if (lv.t != T_LIST) kx_die(line, "index needs a list");
  for (long long i = 0; i < lv.u.l->n; i++)
    if (kx_cmp_val(lv.u.l->a[i], v) == 0) return i;
  return -1;
}

/* sort(l, fn (item) => key): one call per item, then a stable sort of the keys */
KX_HOT KVal kx_tx_sort_key(KVal lst, KVal fn, long long line) {
  if (lst.t != T_LIST) kx_die(line, "sort needs a list");
  if (fn.t != T_FN) kx_die(line, "the second value of sort must be a function");
  long long n = lst.u.l->n;
  if (n < 2) return lst;
  KVal *keys = (KVal *)kx_alloc((size_t)n * sizeof(KVal));
  for (long long i = 0; i < n; i++) {
    KVal one[1];
    one[0] = lst.u.l->a[i];
    keys[i] = fn.u.f->call(fn.u.f, 1, one);
  }
  /* sort the places, comparing their keys: equal keys keep the first order */
  long long *idx = (long long *)kx_alloc((size_t)n * sizeof(long long));
  long long *tmp = (long long *)kx_alloc((size_t)n * sizeof(long long));
  for (long long i = 0; i < n; i++) idx[i] = i;
  for (long long width = 1; width < n; width *= 2) {
    for (long long lo = 0; lo < n; lo += 2 * width) {
      long long mid = lo + width < n ? lo + width : n;
      long long hi = lo + 2 * width < n ? lo + 2 * width : n;
      long long i = lo, j = mid, k = lo;
      while (i < mid && j < hi) {
        if (kx_cmp_val(keys[idx[j]], keys[idx[i]]) < 0) tmp[k++] = idx[j++];
        else tmp[k++] = idx[i++];
      }
      while (i < mid) tmp[k++] = idx[i++];
      while (j < hi) tmp[k++] = idx[j++];
    }
    memcpy(idx, tmp, (size_t)n * sizeof(long long));
  }
  KList *out = kx_list_new();
  out->n = 0;
  out->cap = n;
  out->a = (KVal *)kx_realloc(out->a, (size_t)n * sizeof(KVal));
  for (long long i = 0; i < n; i++) out->a[i] = lst.u.l->a[idx[i]];
  out->n = n;
  return kx_list_val(out);
}

static int kx_cmp_qsort(const void *pa, const void *pb) {
  return kx_cmp_val(*(const KVal *)pa, *(const KVal *)pb);
}

static KVal kx_map_keys(KMap *m) {
  KList *l = kx_list_new();
  for (long long i = 0; i < m->cap; i++) {
    if (m->e[i].h > 1) kx_list_push(l, m->e[i].k0);
  }
  qsort(l->a, (size_t)l->n, sizeof(KVal), kx_cmp_qsort);
  return kx_list_val(l);
}

static KVal kx_map_vals(KMap *m) {
  KList *l = kx_list_new();
  for (long long i = 0; i < m->cap; i++) {
    if (m->e[i].h > 1) kx_list_push(l, m->e[i].v);
  }
  qsort(l->a, (size_t)l->n, sizeof(KVal), kx_cmp_qsort);
  return kx_list_val(l);
}

/* ---------- compare ---------- */

KX_HOT int kx_rank(KVal v) {
  switch (v.t) {
  case T_NIL: return 0;
  case T_BOOL:
  case T_INT:
  case T_FLT: return 1;
  case T_STR: return 2;
  case T_LIST: return 3;
  case T_MAP: return 4;
  case T_FN: return 5;
  case T_OBJ: return 6;
  case T_ERR: return 7;
  }
  return 4;
}

KX_HOT int kx_num(KVal v) { return v.t == T_INT || v.t == T_FLT || v.t == T_BOOL; }
KX_HOT double kx_as_dbl(KVal v) { return v.t == T_FLT ? v.u.d : (double)v.u.i; }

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
  if ((a.t == T_STR && b.t == T_STR) || (a.t == T_ERR && b.t == T_ERR)) {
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

KX_HOT long long kx_truth(KVal v) {
  switch (v.t) {
  case T_NIL: return 0;
  case T_BOOL:
  case T_INT: return v.u.i != 0;
  case T_FLT: return v.u.d != 0.0;
  case T_STR: return v.u.s.n != 0;
  case T_LIST: return v.u.l->n != 0;
  case T_MAP: return v.u.m->n != 0;
  case T_FN: return 1;
  case T_OBJ: return 1;
  case T_ERR: return 1;
  }
  return 0;
}

/* ---------- arithmetic ---------- */

static const char *kx_kind(KVal v);

/* Write a value into the caller's buffer when it has no text of its own. The
 * result points at that buffer and owns nothing, so joining costs no
 * allocation for the number, the bool or nil. */
static KStr kx_str_tmp(KVal v, char *buf, size_t cap) {
  KStr s;
  if (v.t == T_STR) return v.u.s;
  s.cap = 0;
  if (v.t == T_INT) {
    snprintf(buf, cap, "%lld", v.u.i);
  } else if (v.t == T_FLT) {
    kx_fmt_flt(v.u.d, buf, cap);
  } else if (v.t == T_BOOL) {
    memcpy(buf, v.u.i ? "true" : "false", v.u.i ? 4 : 5);
    buf[v.u.i ? 4 : 5] = 0;
  } else if (v.t == T_NIL) {
    memcpy(buf, "nil", 4);
  } else {
    return kx_str_of_val(v);
  }
  s.p = buf;
  s.n = (long long)strlen(buf);
  return s;
}

KX_HOT KVal kx_add(KVal a, KVal b, long long line) {
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i + b.u.i);
  if (kx_num(a) && kx_num(b)) {
    if (a.t == T_FLT || b.t == T_FLT) return kx_flt(kx_as_dbl(a) + kx_as_dbl(b));
    return kx_int(a.u.i + b.u.i);
  }
  if (a.t == T_STR || b.t == T_STR) {
    char ba[64], bb[64];
    KStr av = kx_str_tmp(a, ba, sizeof ba);
    KStr bv = kx_str_tmp(b, bb, sizeof bb);
    return kx_str_cat(kx_str_cap(av.p, av.n, av.cap), kx_str_cap(bv.p, bv.n, bv.cap));
  }
  if (a.t == T_LIST && b.t == T_LIST) {
    KList *l = kx_list_new();
    for (long long i = 0; i < a.u.l->n; i++) kx_list_push(l, a.u.l->a[i]);
    for (long long i = 0; i < b.u.l->n; i++) kx_list_push(l, b.u.l->a[i]);
    return kx_list_val(l);
  }
  kx_die(line, "cannot add %s and %s", kx_kind(a), kx_kind(b));
  return kx_nil();
}

static KVal kx_sub(KVal a, KVal b, long long line) {
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i - b.u.i);
  if (kx_num(a) && kx_num(b)) return kx_flt(kx_as_dbl(a) - kx_as_dbl(b));
  kx_die(line, "cannot subtract %s from %s", kx_kind(b), kx_kind(a));
  return kx_nil();
}

static KVal kx_mul(KVal a, KVal b, long long line) {
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
  if (a.t == T_INT && b.t == T_INT) return kx_int(a.u.i * b.u.i);
  if (kx_num(a) && kx_num(b)) return kx_flt(kx_as_dbl(a) * kx_as_dbl(b));
  if (a.t == T_STR && b.t == T_INT) {
    KList *l = kx_list_new();
    for (long long i = 0; i < b.u.i; i++) kx_list_push(l, a);
    return kx_list_val(l);
  }
  kx_die(line, "cannot multiply %s by %s", kx_kind(a), kx_kind(b));
  return kx_nil();
}

static KVal kx_div(KVal a, KVal b, long long line) {
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
  if (!kx_num(a) || !kx_num(b)) kx_die(line, "division needs two numbers");
  double d = kx_as_dbl(b);
  if (d == 0.0) kx_die(line, "division by zero");
  return kx_flt(kx_as_dbl(a) / d);
}

static KVal kx_idiv(KVal a, KVal b, long long line) {
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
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
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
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
  if (a.t == T_ERR) return a;
  if (b.t == T_ERR) return b;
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
  if (a.t == T_ERR) return a;
  if (a.t == T_INT) return kx_int(-a.u.i);
  if (kx_num(a)) return kx_flt(-kx_as_dbl(a));
  kx_die(line, "cannot negate this value");
  return kx_nil();
}

/* ---------- conversions ---------- */

/* A short name for the kind of a value, for error messages. */
static const char *kx_kind(KVal v) {
  switch (v.t) {
  case T_NIL: return "nothing";
  case T_BOOL: return "true or false";
  case T_INT: return "a number";
  case T_FLT: return "a number";
  case T_STR: return "text";
  case T_LIST: return "a list";
  case T_MAP: return "a map";
  case T_FN: return "a function";
  case T_OBJ: return KX_KIND(v.u.o)->name;
  case T_ERR: return "an error";
  }
  return "a value";
}

static long long kx_as_int(KVal v, long long line) {
  if (v.t == T_INT || v.t == T_BOOL) return v.u.i;
  if (v.t == T_FLT) return (long long)v.u.d;
  kx_die(line, "needs a number here, got %s", kx_kind(v));
  return 0;
}

static double kx_as_flt(KVal v, long long line) {
  if (kx_num(v)) return kx_as_dbl(v);
  kx_die(line, "expected a number, got something else");
  return 0.0;
}

/* ---------- builtins ---------- */

KX_HOT KVal kx_len(KVal v) {
  switch (v.t) {
  case T_STR: return kx_int(v.u.s.n);
  case T_LIST: return kx_int(v.u.l->n);
  case T_MAP: return kx_int(v.u.m->n);
  case T_FN: return kx_int(0);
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
  if (v.t == T_STR) return kx_str_view(v.u.s.p + a, b - a);
  KList *l = kx_list_new();
  for (long long i = a; i < b; i++) kx_list_push(l, v.u.l->a[i]);
  return kx_list_val(l);
}

/* for x in split(s) walks the string and hands out views, so nothing is
 * copied and no list is made. kx_split() below still exists for code that
 * keeps the whole list. */
typedef struct {
  const char *p;
  long long n;
  long long i;
  const char *sep;
  long long seplen;
} KSplit;

static int kx_sp(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }

static KSplit kx_split_iter(KVal s, KVal sep, long long line) {
  KSplit it;
  if (s.t != T_STR) kx_die(line, "split needs a string");
  it.p = s.u.s.p;
  it.n = s.u.s.n;
  it.i = 0;
  if (sep.t == T_STR) {
    it.sep = sep.u.s.p;
    it.seplen = sep.u.s.n;
  } else {
    it.sep = 0;
    it.seplen = 0;
  }
  return it;
}

static int kx_split_next(KSplit *it, KVal *out) {
  if (it->seplen == 0) {
    while (it->i < it->n && kx_sp(it->p[it->i])) it->i++;
    if (it->i >= it->n) return 0;
    long long j = it->i;
    while (j < it->n && !kx_sp(it->p[j])) j++;
    *out = kx_str_view((char *)it->p + it->i, j - it->i);
    it->i = j;
    return 1;
  }
  if (it->i > it->n) return 0;
  long long i = it->i, start = it->i;
  while (i + it->seplen <= it->n &&
         memcmp(it->p + i, it->sep, (size_t)it->seplen) != 0) i++;
  if (i + it->seplen <= it->n) {
    *out = kx_str_view((char *)it->p + start, i - start);
    it->i = i + it->seplen;
    return 1;
  }
  *out = kx_str_view((char *)it->p + start, it->n - start);
  it->i = it->n + 1;
  return 1;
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
      kx_list_push(l, kx_str_view(s.u.s.p + i, j - i));
      i = j;
    }
    return kx_list_val(l);
  }
  long long start = 0;
  for (long long i = 0; i + sep.u.s.n <= s.u.s.n;) {
    if (memcmp(s.u.s.p + i, sep.u.s.p, (size_t)sep.u.s.n) == 0) {
      kx_list_push(l, kx_str_view(s.u.s.p + start, i - start));
      i += sep.u.s.n;
      start = i;
    } else {
      i++;
    }
  }
  kx_list_push(l, kx_str_view(s.u.s.p + start, s.u.s.n - start));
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

static int kx_space(char c) { return kx_sp(c); }

static KVal kx_trim(KVal s, long long line) {
  if (s.t != T_STR) kx_die(line, "trim needs a string");
  long long a = 0, b = s.u.s.n;
  while (a < b && kx_space(s.u.s.p[a])) a++;
  while (b > a && kx_space(s.u.s.p[b - 1])) b--;
  return kx_str_view(s.u.s.p + a, b - a);
}

static KVal kx_has_key(KVal container, KVal item, long long line) {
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

/* ---------- structs of the program ---------- */

/* Wrap a struct the compiler made in a value. No allocation and no copy. */
KX_HOT KVal kx_obj_val(void *o) {
  KVal v;
  v.t = T_OBJ;
  v.u.o = o;
  return v;
}

/* ---------- functions as values ---------- */

/* A program function used as a value: the same pointer every time, so a
   repeated use costs nothing. */
KX_HOT KVal kx_fn_ref(KFn *f) {
  KVal v;
  v.t = T_FN;
  v.u.f = f;
  return v;
}

KX_HOT KVal kx_mkfn_n(KVal (*call)(KFn *, long long, KVal *), long long n, const KVal *env) {
  KFn *f = (KFn *)kx_alloc(sizeof(KFn));
  f->call = call;
  f->n = n;
  f->env = 0;
  KVal v;
  v.t = T_FN;
  if (n > 0) {
    f->env = (KVal *)kx_alloc(sizeof(KVal) * (size_t)n);
    memcpy(f->env, env, sizeof(KVal) * (size_t)n);
  }
  v.u.f = f;
  return v;
}

KX_HOT KVal kx_call(KVal fn, long long n, KVal *args, long long line) {
  if (fn.t != T_FN) kx_die(line, "this value is not a function");
  return fn.u.f->call(fn.u.f, n, args);
}

static KFn *kx_sortcmp = 0;

static int kx_cmp_by(const void *pa, const void *pb) {
  KVal a[2];
  a[0] = *(const KVal *)pa;
  a[1] = *(const KVal *)pb;
  KVal r = kx_sortcmp->call(kx_sortcmp, 2, a);
  return (int)kx_as_int(r, 0);
}

/* sort(list, fn (a, b) => ...) -- the function says which value comes first. */
static KVal kx_sort_by(KVal lst, KVal cmp, long long line) {
  if (lst.t != T_LIST) kx_die(line, "sort needs a list");
  if (cmp.t != T_FN) kx_die(line, "the second value of sort must be a function");
  KFn *save = kx_sortcmp;
  kx_sortcmp = cmp.u.f;
  long long n = lst.u.l->n;
  if (n > 1) {
    KVal *tmp = (KVal *)kx_alloc((size_t)n * sizeof(KVal));
    kx_merge(lst.u.l->a, tmp, n, kx_cmp_by);
    free(tmp);
  }
  kx_sortcmp = save;
  return lst;
}

/* map(l, fn (x) => ...): a new list, one result for each value. */
KX_HOT KVal kx_list_map(KVal lst, KVal fn, long long line) {
  if (lst.t != T_LIST) kx_die(line, "map needs a list");
  if (fn.t != T_FN) kx_die(line, "the second value of map must be a function");
  long long n = lst.u.l->n;
  KList *out = kx_list_new();
  out->n = 0;
  out->cap = n ? n : 1;   /* room for every result, so no growth inside */
  out->a = (KVal *)kx_realloc(out->a, (size_t)out->cap * sizeof(KVal));
  KVal one[1];
  for (long long i = 0; i < n; i++) {
    one[0] = lst.u.l->a[i];
    kx_list_push(out, fn.u.f->call(fn.u.f, 1, one));
  }
  return kx_list_val(out);
}

/* filter(l, fn (x) => ...): a new list of the values the function says yes to. */
KX_HOT KVal kx_list_filter(KVal lst, KVal fn, long long line) {
  if (lst.t != T_LIST) kx_die(line, "filter needs a list");
  if (fn.t != T_FN) kx_die(line, "the second value of filter must be a function");
  long long n = lst.u.l->n;
  KList *out = kx_list_new();
  out->n = 0;
  KVal one[1];
  for (long long i = 0; i < n; i++) {
    one[0] = lst.u.l->a[i];
    if (kx_truth(fn.u.f->call(fn.u.f, 1, one))) kx_list_push(out, one[0]);
  }
  return kx_list_val(out);
}

/* map(a, b) with a function as b is the list map above; otherwise it is a map
   with one key and one value, which is what map has always done. */
KX_HOT KVal kx_map2(KVal a, KVal b, long long line) {
  if (b.t == T_FN) return kx_list_map(a, b, line);
  KMap *m = kx_map_new();
  kx_map_set(m, a, b);
  return kx_map_val(m);
}

static KVal kx_sort(KVal lst, long long line) {
  if (lst.t != T_LIST) kx_die(line, "sort needs a list");
  long long n = lst.u.l->n;
  if (n > 1) {
    KVal *tmp = (KVal *)kx_alloc((size_t)n * sizeof(KVal));
    kx_merge(lst.u.l->a, tmp, n, kx_cmp_qsort);
    free(tmp);
  }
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
      /* a key can be any value: text prints bare, a number as a number */
      if (k.t == T_STR) fwrite(k.u.s.p, 1, (size_t)k.u.s.n, stdout);
      else kx_print(k);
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

KX_HOT KVal kx_index(KVal o, KVal i, long long line) {
  if (o.t == T_ERR) return o;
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

KX_HOT void kx_index_set(KVal o, KVal i, KVal v, long long line) {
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

KX_HOT double kx_fdiv_d(double a, double b, long long line) {
  if (b == 0.0) kx_die(line, "division by zero");
  return a / b;
}

KX_HOT long long kx_idiv_i(long long a, long long b, long long line) {
  if (b == 0) kx_die(line, "division by zero");
  long long q = a / b;
  if ((a % b) != 0 && ((a < 0) != (b < 0))) q--;
  return q;
}

KX_HOT long long kx_imod_i(long long a, long long b, long long line) {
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

KX_HOT long long kx_len_i(KVal v, long long line) {
  switch (v.t) {
  case T_STR: return v.u.s.n;
  case T_LIST: return v.u.l->n;
  case T_MAP: return v.u.m->n;
  case T_FN: return 0;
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

KX_HOT long long kx_floor_i(KVal v, long long line) {
  if (!kx_num(v)) kx_die(line, "floor needs a number");
  return (long long)floor(kx_as_dbl(v));
}

KX_HOT long long kx_ceil_i(KVal v, long long line) {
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
  case T_FN: return kx_str("fn");
  case T_OBJ: return kx_str(KX_KIND(v.u.o)->name);
  case T_ERR: return kx_str("error");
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
  if (m.t == T_LIST) return kx_has_key(m, k, line);
  if (m.t == T_STR) return kx_has_key(m, k, line);
  kx_die(line, "has needs a map, a list or a string");
  return kx_bool(0);
}

static KVal kx_del(KVal m, KVal k, long long line) {
  if (m.t != T_MAP) kx_die(line, "del needs a map");
  kx_map_del(m.u.m, k);
  return m;
}

/* ---------- program arguments ---------- */

static int kx_argn = 0;
static char **kx_argp = 0;
static KVal kx_arglist;
static int kx_argready = 0;

static void kx_args_init(int argc, char **argv) {
  kx_argn = argc > 0 ? argc - 1 : 0;
  kx_argp = argv + (argc > 0 ? 1 : 0);
}

/* argv() -- the words given after the program name, as a list of strings. */
static KVal kx_argv_list(void) {
  if (!kx_argready) {
    KList *l = kx_list_new();
    for (int i = 0; i < kx_argn; i++) kx_list_push(l, kx_str(kx_argp[i]));
    kx_arglist = kx_list_val(l);
    kx_argready = 1;
  }
  return kx_arglist;
}

static long long kx_argc_val(void) { return (long long)kx_argn; }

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

/* ---------- an error as a value ---------- */

/* err("no such file: " + name) makes a value a function can hand back. Every
 * operator passes it on, so it travels up without a check on every line, and
 * is_err(v) is the one question a caller asks. */
KX_HOT KVal kx_err(KVal msg, long long line) {
  (void)line;
  KVal v;
  v.t = T_ERR;
  v.u.s = kx_str_of_val(msg);
  return v;
}

KX_HOT long long kx_is_err(KVal v) { return v.t == T_ERR; }

KX_HOT KVal kx_errmsg(KVal v) {
  if (v.t != T_ERR) return kx_str("");
  return kx_str(v.u.s.p);
}

/* ---------- a file as text ---------- */

/* read("book.txt") is the whole file, or an error value when it cannot be
 * opened, so a program asks is_err(v) instead of stopping. */
KX_HOT KVal kx_read(KVal path, long long line) {
  KStr ps = kx_str_of_val(path);
  FILE *f = fopen(ps.p, "rb");
  if (!f) return kx_err(kx_concat(2, kx_str("cannot open "), kx_str(ps.p)), line);
  long long cap = 1 << 16, n = 0;
  char *buf = (char *)kx_alloc((size_t)cap + 1);
  for (;;) {
    if (n == cap) {
      cap *= 2;
      char *nb = (char *)kx_alloc((size_t)cap + 1);
      memcpy(nb, buf, (size_t)n);
      free(buf);
      buf = nb;
    }
    size_t got = fread(buf + n, 1, (size_t)(cap - n), f);
    n += (long long)got;
    if (got == 0) break;
  }
  int bad = ferror(f);
  fclose(f);
  if (bad) return kx_err(kx_concat(2, kx_str("cannot read "), kx_str(ps.p)), line);
  buf[n] = 0;
  return kx_str_take(buf, n);
}

/* ---------- JSON ---------- */

/* A small buffer that grows, for text this program is about to make. */
typedef struct { char *p; long long n, cap; } KBuf;

static void kb_need(KBuf *b, long long more) {
  if (b->n + more <= b->cap) return;
  long long cap = b->cap ? b->cap : 64;
  while (cap < b->n + more) cap *= 2;
  char *np = (char *)kx_alloc((size_t)cap);
  if (b->n) memcpy(np, b->p, (size_t)b->n);
  if (b->p) free(b->p);
  b->p = np;
  b->cap = cap;
}

static void kb_add(KBuf *b, const char *p, long long n) {
  kb_need(b, n);
  memcpy(b->p + b->n, p, (size_t)n);
  b->n += n;
}

static void kb_adds(KBuf *b, const char *s) {
  kb_add(b, s, (long long)strlen(s));
}

static void kb_c(KBuf *b, char c) { kb_need(b, 1); b->p[b->n++] = c; }

typedef struct { const char *p; long long n, i; int bad; } KJson;

static void kx_j_ws(KJson *j) {
  while (j->i < j->n) {
    char c = j->p[j->i];
    if (c == ' ' || c == '\t' || c == '\n' || c == '\r') j->i++;
    else break;
  }
}

static int kx_j_lit(KJson *j, const char *w) {
  long long k = (long long)strlen(w);
  if (j->i + k <= j->n && memcmp(j->p + j->i, w, (size_t)k) == 0) {
    j->i += k;
    return 1;
  }
  return 0;
}

static void kx_j_utf8(KBuf *b, unsigned cp) {
  if (cp < 0x80) kb_c(b, (char)cp);
  else if (cp < 0x800) {
    kb_c(b, (char)(0xC0 | (cp >> 6)));
    kb_c(b, (char)(0x80 | (cp & 0x3F)));
  } else {
    kb_c(b, (char)(0xE0 | (cp >> 12)));
    kb_c(b, (char)(0x80 | ((cp >> 6) & 0x3F)));
    kb_c(b, (char)(0x80 | (cp & 0x3F)));
  }
}

static int kx_j_hex4(KJson *j, unsigned *out) {
  unsigned v = 0;
  for (int k = 0; k < 4; k++) {
    if (j->i >= j->n) return 0;
    char c = j->p[j->i++];
    v <<= 4;
    if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
    else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
    else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
    else return 0;
  }
  *out = v;
  return 1;
}

static KVal kx_j_value(KJson *j);

static KVal kx_j_string(KJson *j) {
  KBuf b = {0};
  j->i++; /* the opening quote */
  for (;;) {
    if (j->i >= j->n) { j->bad = 1; break; }
    char c = j->p[j->i++];
    if (c == '"') break;
    if (c != '\\') { kb_c(&b, c); continue; }
    if (j->i >= j->n) { j->bad = 1; break; }
    char e = j->p[j->i++];
    switch (e) {
    case '"': kb_c(&b, '"'); break;
    case '\\': kb_c(&b, '\\'); break;
    case '/': kb_c(&b, '/'); break;
    case 'b': kb_c(&b, '\b'); break;
    case 'f': kb_c(&b, '\f'); break;
    case 'n': kb_c(&b, '\n'); break;
    case 'r': kb_c(&b, '\r'); break;
    case 't': kb_c(&b, '\t'); break;
    case 'u': {
      unsigned cp;
      if (!kx_j_hex4(j, &cp)) { j->bad = 1; break; }
      if (cp >= 0xD800 && cp <= 0xDBFF && j->i + 1 < j->n &&
          j->p[j->i] == '\\' && j->p[j->i + 1] == 'u') {
        long long save = j->i;
        j->i += 2;
        unsigned lo;
        if (kx_j_hex4(j, &lo) && lo >= 0xDC00 && lo <= 0xDFFF)
          cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
        else j->i = save;
      }
      kx_j_utf8(&b, cp);
      break;
    }
    default: j->bad = 1; break;
    }
    if (j->bad) break;
  }
  if (j->bad) { if (b.p) free(b.p); return kx_nil(); }
  if (!b.p) return kx_str("");
  return kx_str_take(b.p, b.n);
}

static KVal kx_j_number(KJson *j) {
  long long start = j->i;
  int flt = 0;
  if (j->i < j->n && (j->p[j->i] == '-' || j->p[j->i] == '+')) j->i++;
  while (j->i < j->n) {
    char c = j->p[j->i];
    if (c >= '0' && c <= '9') j->i++;
    else if (c == '.' || c == 'e' || c == 'E' || c == '+' || c == '-') {
      if (c == '.' || c == 'e' || c == 'E') flt = 1;
      j->i++;
    } else break;
  }
  if (j->i == start) { j->bad = 1; return kx_nil(); }
  char buf[64];
  long long len = j->i - start;
  if (len > 63) { j->bad = 1; return kx_nil(); }
  memcpy(buf, j->p + start, (size_t)len);
  buf[len] = 0;
  if (flt) return kx_flt(strtod(buf, 0));
  return kx_int(strtoll(buf, 0, 10));
}

static KVal kx_j_value(KJson *j) {
  kx_j_ws(j);
  if (j->i >= j->n) { j->bad = 1; return kx_nil(); }
  char c = j->p[j->i];
  if (c == '{') {
    j->i++;
    KMap *m = kx_map_new();
    kx_j_ws(j);
    if (j->i < j->n && j->p[j->i] == '}') { j->i++; return kx_map_val(m); }
    for (;;) {
      kx_j_ws(j);
      if (j->i >= j->n || j->p[j->i] != '"') { j->bad = 1; return kx_nil(); }
      KVal k = kx_j_string(j);
      if (j->bad) return kx_nil();
      kx_j_ws(j);
      if (j->i >= j->n || j->p[j->i] != ':') { j->bad = 1; return kx_nil(); }
      j->i++;
      KVal v = kx_j_value(j);
      if (j->bad) return kx_nil();
      kx_map_set(m, k, v);
      kx_j_ws(j);
      if (j->i < j->n && j->p[j->i] == ',') { j->i++; continue; }
      if (j->i < j->n && j->p[j->i] == '}') { j->i++; break; }
      j->bad = 1;
      return kx_nil();
    }
    return kx_map_val(m);
  }
  if (c == '[') {
    j->i++;
    KList *l = kx_list_new();
    kx_j_ws(j);
    if (j->i < j->n && j->p[j->i] == ']') { j->i++; return kx_list_val(l); }
    for (;;) {
      KVal v = kx_j_value(j);
      if (j->bad) return kx_nil();
      kx_list_push(l, v);
      kx_j_ws(j);
      if (j->i < j->n && j->p[j->i] == ',') { j->i++; continue; }
      if (j->i < j->n && j->p[j->i] == ']') { j->i++; break; }
      j->bad = 1;
      return kx_nil();
    }
    return kx_list_val(l);
  }
  if (c == '"') return kx_j_string(j);
  if (kx_j_lit(j, "true")) return kx_bool(1);
  if (kx_j_lit(j, "false")) return kx_bool(0);
  if (kx_j_lit(j, "null")) return kx_nil();
  return kx_j_number(j);
}

/* json_parse(text) -- the value, or an error value that names the byte. */
KX_HOT KVal kx_json_parse(KVal text, long long line) {
  (void)line;
  KStr s = kx_key_str(text);
  KJson j = { s.p, s.n, 0, 0 };
  KVal v = kx_j_value(&j);
  if (!j.bad) {
    kx_j_ws(&j);
    if (j.i != j.n) j.bad = 1;
  }
  if (j.bad) {
    char buf[80];
    snprintf(buf, sizeof buf, "json: bad input near byte %lld", j.i);
    return kx_err(kx_str(buf), 0);
  }
  return v;
}

static void kx_j_emit_into(KBuf *b, KVal v);

static void kx_j_emit_text(KBuf *b, KStr s) {
  static const char *hex = "0123456789abcdef";
  kb_c(b, '"');
  for (long long i = 0; i < s.n; i++) {
    unsigned char c = (unsigned char)s.p[i];
    if (c == '"') kb_add(b, "\\\"", 2);
    else if (c == '\\') kb_add(b, "\\\\", 2);
    else if (c == '\n') kb_add(b, "\\n", 2);
    else if (c == '\r') kb_add(b, "\\r", 2);
    else if (c == '\t') kb_add(b, "\\t", 2);
    else if (c < 0x20) {
      char e[6] = { '\\', 'u', '0', '0', hex[(c >> 4) & 15], hex[c & 15] };
      kb_add(b, e, 6);
    } else kb_c(b, (char)c);
  }
  kb_c(b, '"');
}

static void kx_j_emit_into(KBuf *b, KVal v) {
  char buf[64];
  switch (v.t) {
  case T_NIL: kb_add(b, "null", 4); return;
  case T_ERR: kb_add(b, "null", 4); return;
  case T_BOOL: kb_add(b, v.u.i ? "true" : "false", v.u.i ? 4 : 5); return;
  case T_INT: snprintf(buf, sizeof buf, "%lld", v.u.i); kb_add(b, buf, (long long)strlen(buf)); return;
  case T_FLT: kx_fmt_flt(v.u.d, buf, sizeof buf); kb_add(b, buf, (long long)strlen(buf)); return;
  case T_STR: kx_j_emit_text(b, v.u.s); return;
  case T_LIST:
    kb_c(b, '[');
    for (long long i = 0; i < v.u.l->n; i++) {
      if (i) kb_c(b, ',');
      kx_j_emit_into(b, v.u.l->a[i]);
    }
    kb_c(b, ']');
    return;
  case T_MAP: {
    kb_c(b, '{');
    KVal ks = kx_map_keys(v.u.m);
    for (long long i = 0; i < ks.u.l->n; i++) {
      if (i) kb_c(b, ',');
      KVal k = ks.u.l->a[i];
      if (k.t == T_STR) kx_j_emit_text(b, k.u.s);
      else kx_j_emit_text(b, kx_str_of_val(k));
      kb_c(b, ':');
      kx_j_emit_into(b, kx_map_get(v.u.m, k));
    }
    kb_c(b, '}');
    return;
  }
  default: kb_add(b, "null", 4); return;
  }
}

/* json_emit(value) -- one line of JSON text. */
KX_HOT KVal kx_json_emit(KVal v, long long line) {
  (void)line;
  KBuf b = {0};
  kx_j_emit_into(&b, v);
  if (!b.p) return kx_str("");
  return kx_str_take(b.p, b.n);
}


/* ---------- giving a value back ---------- */

/* A loop that builds a string and never lets it out can hand the memory back
 * at the end of each turn. kx_drop only touches what this program made: a
 * string with no room of its own (cap 0) points into another string, so it is
 * left alone. */
static void kx_drop(KVal *v) {
  if (!v) return;
  if (v->t == T_STR && v->u.s.cap > 0 && v->u.s.p) free(v->u.s.p);
  v->t = T_NIL;
  v->u.s.p = 0;
  v->u.s.n = 0;
  v->u.s.cap = 0;
}

/* ---------- HTTP over plain TCP ---------- */

/* http_post(host, port, path, body, ms) sends a POST with a JSON body and
 * waits up to ms milliseconds. The reply is a map: status, headers, body.
 * Anything that goes wrong is an error value, never a crash. Plain TCP only:
 * no TLS, so a local model server on http://127.0.0.1 works and https does
 * not. */
KX_HOT KVal kx_http_post(KVal host, KVal port, KVal path, KVal body, KVal ms_limit, long long line) {
  KStr h = kx_str_of_val(host);
  KStr pa = kx_str_of_val(path);
  KStr bo = kx_str_of_val(body);
  long long portn = kx_as_int(port, line);
  long long limit = ms_limit.t == T_FLT ? (long long)ms_limit.u.d : kx_as_int(ms_limit, line);
  if (limit <= 0) limit = 5000;

  struct addrinfo hints, *res = 0;
  memset(&hints, 0, sizeof hints);
  hints.ai_family = AF_UNSPEC;
  hints.ai_socktype = SOCK_STREAM;
  char portbuf[16];
  snprintf(portbuf, sizeof portbuf, "%lld", portn);
  int gai = getaddrinfo(h.p, portbuf, &hints, &res);
  if (gai != 0) return kx_err(kx_concat(2, kx_str("cannot find host "), kx_str(h.p)), line);

  int fd = -1;
  for (struct addrinfo *ai = res; ai; ai = ai->ai_next) {
    fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    if (fd < 0) continue;
    /* a connect that hangs must not hang the program */
    struct timeval tv;
    tv.tv_sec = limit / 1000;
    tv.tv_usec = (limit % 1000) * 1000;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    if (connect(fd, ai->ai_addr, ai->ai_addrlen) == 0) break;
    close(fd);
    fd = -1;
  }
  freeaddrinfo(res);
  if (fd < 0) {
    char buf[160];
    snprintf(buf, sizeof buf, "cannot connect to %s:%lld", h.p, portn);
    return kx_err(kx_str(buf), line);
  }

  KBuf req = {0};
  kb_adds(&req, "POST ");
  kb_add(&req, pa.p, pa.n);
  kb_adds(&req, " HTTP/1.0\r\nHost: ");
  kb_add(&req, h.p, h.n);
  kb_adds(&req, "\r\nContent-Type: application/json\r\nContent-Length: ");
  char lenbuf[32];
  snprintf(lenbuf, sizeof lenbuf, "%lld", bo.n);
  kb_add(&req, lenbuf, (long long)strlen(lenbuf));
  kb_adds(&req, "\r\nConnection: close\r\n\r\n");
  kb_add(&req, bo.p, bo.n);

  long long sent = 0;
  while (sent < req.n) {
    ssize_t w = send(fd, req.p + sent, (size_t)(req.n - sent), 0);
    if (w <= 0) break;
    sent += (long long)w;
  }
  if (req.p) free(req.p);
  if (sent < req.n) {
    close(fd);
    return kx_err(kx_str("the server did not take the whole request"), line);
  }

  /* read the whole reply, then split it: headers first, body after */
  KBuf in = {0};
  char buf[8192];
  for (;;) {
    ssize_t got = recv(fd, buf, sizeof buf, 0);
    if (got <= 0) break;
    kb_add(&in, buf, (long long)got);
  }
  close(fd);
  if (!in.p) return kx_err(kx_str("the server sent nothing back"), line);

  long long head_end = -1;
  for (long long i = 0; i + 3 < in.n; i++) {
    if (in.p[i] == '\r' && in.p[i+1] == '\n' && in.p[i+2] == '\r' && in.p[i+3] == '\n') {
      head_end = i;
      break;
    }
  }
  if (head_end < 0) return kx_err(kx_str("the reply has no header end"), line);

  long long status = 0;
  long long sp = -1;
  for (long long i = 0; i < head_end && i < 64; i++) {
    if (in.p[i] == ' ') { sp = i; break; }
  }
  if (sp > 0) status = strtoll(in.p + sp + 1, 0, 10);
  if (status < 100 || status > 599) return kx_err(kx_str("the reply has no status code"), line);

  KMap *hm = kx_map_new();
  long long i = sp + 4;
  if (i < 0) i = 0;
  while (i < head_end) {
    long long e = i;
    while (e + 1 < head_end && !(in.p[e] == '\r' && in.p[e+1] == '\n')) e++;
    long long colon = -1;
    for (long long k = i; k < e; k++) if (in.p[k] == ':') { colon = k; break; }
    if (colon > i) {
      long long v = colon + 1;
      while (v < e && in.p[v] == ' ') v++;
      KVal key = kx_strn(in.p + i, colon - i);
      for (long long k = 0; k < key.u.s.n; k++) {
        char c = key.u.s.p[k];
        if (c >= 'A' && c <= 'Z') key.u.s.p[k] = (char)(c - 'A' + 'a');
      }
      kx_map_set(hm, key, kx_strn(in.p + v, e - v));
    }
    i = e + 2;
  }

  KVal out = kx_map_of(3,
    kx_str("status"), kx_int(status),
    kx_str("headers"), kx_map_val(hm),
    kx_str("body"), kx_strn(in.p + head_end + 4, in.n - head_end - 4));
  free(in.p);
  return out;
}
/* ---------- files, the environment, and gzip ---------- */

/* write(path, text) and append(path, text). Both give back nil or an error
 * value, so a program can save its work and say what went wrong. */
KX_HOT KVal kx_write_file(KVal path, KVal text, int adding, long long line) {
  KStr p = kx_str_of_val(path);
  KStr t = kx_str_of_val(text);
  char name[4096];
  if (p.n >= (long long)sizeof name) return kx_err(kx_str("the path is too long"), line);
  memcpy(name, p.p, (size_t)p.n);
  name[p.n] = 0;
  FILE *f = fopen(name, adding ? "ab" : "wb");
  if (!f) {
    char buf[4200];
    snprintf(buf, sizeof buf, "cannot %s %s: %s", adding ? "append to" : "write", name,
             strerror(errno));
    return kx_err(kx_str(buf), line);
  }
  if (t.n > 0 && fwrite(t.p, 1, (size_t)t.n, f) != (size_t)t.n) {
    char buf[4200];
    snprintf(buf, sizeof buf, "cannot %s %s: %s", adding ? "append to" : "write", name,
             strerror(errno));
    fclose(f);
    return kx_err(kx_str(buf), line);
  }
  if (fclose(f) != 0) {
    char buf[4200];
    snprintf(buf, sizeof buf, "cannot finish writing %s: %s", name, strerror(errno));
    return kx_err(kx_str(buf), line);
  }
  return kx_nil();
}

/* env(name) and env(name, default). An unset name gives nil, or the default. */
KX_HOT KVal kx_env(KVal name, KVal dflt, int has_default) {
  KStr n = kx_str_of_val(name);
  char key[512];
  if (n.n >= (long long)sizeof key) return has_default ? dflt : kx_nil();
  memcpy(key, n.p, (size_t)n.n);
  key[n.n] = 0;
  const char *v = getenv(key);
  if (!v) return has_default ? dflt : kx_nil();
  return kx_strn(v, (long long)strlen(v));
}

/* ---------- gzip, in plain C, so no library has to be installed ---------- */

typedef struct {
  const unsigned char *in;
  long long n, at;
  unsigned long long bits;
  int got;
  int bad;
} KInflate;

static unsigned kx_fl_get(KInflate *z, int need) {
  while (z->got < need) {
    if (z->at >= z->n) {
      z->bad = 1;
      return 0;
    }
    z->bits |= (unsigned long long)z->in[z->at++] << z->got;
    z->got += 8;
  }
  unsigned v = (unsigned)(z->bits & ((1ULL << need) - 1));
  z->bits >>= need;
  z->got -= need;
  return v;
}

typedef struct { short count[16]; short sym[288]; } KHuff;

static void kx_fl_build(KHuff *h, const unsigned char *lens, int n) {
  short offs[16];
  for (int i = 0; i < 16; i++) h->count[i] = 0;
  for (int i = 0; i < n; i++) h->count[lens[i]]++;
  h->count[0] = 0;
  offs[0] = 0;
  for (int i = 1; i < 16; i++) offs[i] = (short)(offs[i - 1] + h->count[i - 1]);
  for (int i = 0; i < n; i++)
    if (lens[i]) h->sym[offs[lens[i]]++] = (short)i;
}

static int kx_fl_decode(KInflate *z, const KHuff *h) {
  int code = 0, first = 0, index = 0;
  for (int len = 1; len < 16; len++) {
    code |= (int)kx_fl_get(z, 1);
    if (z->bad) return -1;
    int count = h->count[len];
    if (code - count < first) return h->sym[index + (code - first)];
    index += count;
    first = (first + count) << 1;
    code <<= 1;
  }
  z->bad = 1;
  return -1;
}

static const short KX_LBASE[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
                                   35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
static const short KX_LEXT[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
                                  3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
static const short KX_DBASE[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129,
                                   193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097,
                                   6145, 8193, 12289, 16385, 24577};
static const short KX_DEXT[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6,
                                  6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};

/* one deflate stream into out; gives 1 on success */
static int kx_inflate(KInflate *z, KBuf *out) {
  int last = 0;
  while (!last && !z->bad) {
    last = (int)kx_fl_get(z, 1);
    int type = (int)kx_fl_get(z, 2);
    if (z->bad) break;
    if (type == 0) {
      z->bits >>= z->got & 7;
      z->got -= z->got & 7;
      int len = (int)kx_fl_get(z, 16);
      int nlen = (int)kx_fl_get(z, 16);
      if ((len ^ 0xFFFF) != nlen) {
        z->bad = 1;
        break;
      }
      while (len-- > 0) {
        unsigned c = kx_fl_get(z, 8);
        if (z->bad) break;
        char ch = (char)c;
        kb_add(out, &ch, 1);
      }
      continue;
    }
    KHuff lit, dist;
    if (type == 1) {
      unsigned char lens[288];
      for (int i = 0; i < 144; i++) lens[i] = 8;
      for (int i = 144; i < 256; i++) lens[i] = 9;
      for (int i = 256; i < 280; i++) lens[i] = 7;
      for (int i = 280; i < 288; i++) lens[i] = 8;
      kx_fl_build(&lit, lens, 288);
      for (int i = 0; i < 30; i++) lens[i] = 5;
      kx_fl_build(&dist, lens, 30);
    } else if (type == 2) {
      static const unsigned char order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
      int hlit = (int)kx_fl_get(z, 5) + 257;
      int hdist = (int)kx_fl_get(z, 5) + 1;
      int hclen = (int)kx_fl_get(z, 4) + 4;
      if (z->bad) break;
      unsigned char cl[19];
      memset(cl, 0, sizeof cl);
      for (int i = 0; i < hclen; i++) cl[order[i]] = (unsigned char)kx_fl_get(z, 3);
      KHuff clh;
      kx_fl_build(&clh, cl, 19);
      unsigned char lens[320];
      int i = 0;
      while (i < hlit + hdist) {
        int sym = kx_fl_decode(z, &clh);
        if (sym < 0) break;
        if (sym < 16) {
          lens[i++] = (unsigned char)sym;
        } else if (sym == 16) {
          if (i == 0) {
            z->bad = 1;
            break;
          }
          int rep = 3 + (int)kx_fl_get(z, 2);
          unsigned char prev = lens[i - 1];
          while (rep-- > 0 && i < 320) lens[i++] = prev;
        } else if (sym == 17) {
          int rep = 3 + (int)kx_fl_get(z, 3);
          while (rep-- > 0 && i < 320) lens[i++] = 0;
        } else {
          int rep = 11 + (int)kx_fl_get(z, 7);
          while (rep-- > 0 && i < 320) lens[i++] = 0;
        }
      }
      if (z->bad) break;
      kx_fl_build(&lit, lens, hlit);
      kx_fl_build(&dist, lens + hlit, hdist);
    } else {
      z->bad = 1;
      break;
    }
    for (;;) {
      int sym = kx_fl_decode(z, &lit);
      if (sym < 0) break;
      if (sym < 256) {
        char ch = (char)sym;
        kb_add(out, &ch, 1);
      } else if (sym == 256) {
        break;
      } else {
        sym -= 257;
        if (sym >= 29) {
          z->bad = 1;
          break;
        }
        int len = KX_LBASE[sym] + (int)kx_fl_get(z, KX_LEXT[sym]);
        int dsym = kx_fl_decode(z, &dist);
        if (dsym < 0 || dsym >= 30) {
          z->bad = 1;
          break;
        }
        int back = KX_DBASE[dsym] + (int)kx_fl_get(z, KX_DEXT[dsym]);
        if (back <= 0 || back > out->n) {
          z->bad = 1;
          break;
        }
        for (int k = 0; k < len; k++) {
          char ch = out->p[out->n - back];
          kb_add(out, &ch, 1);
        }
      }
    }
  }
  return z->bad ? 0 : 1;
}

/* gunzip(text): the bytes a gzip body holds. A gzip file starts with 1f 8b;
 * plain bytes are handed back as they are, so a body may be tried blindly. */
static KVal kx_gunzip(KVal v, long long line) {
  KStr s = kx_str_of_val(v);
  const unsigned char *in = (const unsigned char *)s.p;
  long long n = s.n;
  if (n == 0) return kx_str("");
  if (n < 18 || in[0] != 0x1f || in[1] != 0x8b) return kx_strn(s.p, s.n);
  int flags = in[3];
  long long at = 10;
  if (flags & 4) {                                  /* an extra field */
    if (at + 2 > n) return kx_err(kx_str("this gzip body is cut short"), line);
    long long xlen = in[at] | ((long long)in[at + 1] << 8);
    at += 2 + xlen;
  }
  if (flags & 8) {                                  /* a file name */
    while (at < n && in[at]) at++;
    at++;
  }
  if (flags & 16) {                                 /* a comment */
    while (at < n && in[at]) at++;
    at++;
  }
  if (flags & 2) at += 2;                           /* a header check */
  if (at >= n) return kx_err(kx_str("this gzip body is cut short"), line);
  KInflate z;
  z.in = in;
  z.n = n;
  z.at = at;
  z.bits = 0;
  z.got = 0;
  z.bad = 0;
  KBuf out = {0};
  int ok = kx_inflate(&z, &out);
  if (!ok) {
    if (out.p) free(out.p);
    return kx_err(kx_str("this gzip body is not readable"), line);
  }
  KVal res = kx_strn(out.p ? out.p : "", out.n);
  if (out.p) free(out.p);
  return res;
}

/* ---------- HTTP and HTTPS: URLs, redirects, chunked, keep-alive ---------- */

#ifdef KX_TLS
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/x509v3.h>
#endif

#define KX_MAX_REDIRECT 5

/* One kept connection: a second request to the same host and port reuses the
 * socket instead of opening another one. */
typedef struct {
  int fd;
  int https;
  int port;
  char host[256];
  void *ssl;
} KConn;

static KConn kx_ka = {-1, 0, 0, {0}, 0};

typedef struct {
  KConn *c;
  char buf[8192];
  long long n, at;
  long long used;   /* bytes taken off the socket, for the body readers */
} KReader;

static void kx_conn_close(KConn *c) {
#ifdef KX_TLS
  if (c->ssl) {
    SSL_shutdown((SSL *)c->ssl);
    SSL_free((SSL *)c->ssl);
    c->ssl = 0;
  }
#endif
  if (c->fd >= 0) close(c->fd);
  c->fd = -1;
  c->host[0] = 0;
}

static long long kx_conn_read(KConn *c, char *p, long long n) {
#ifdef KX_TLS
  if (c->ssl) {
    int k = SSL_read((SSL *)c->ssl, p, (int)n);
    if (k <= 0) return -1;
    return k;
  }
#endif
  return recv(c->fd, p, (size_t)n, 0);
}

static long long kx_conn_write(KConn *c, const char *p, long long n) {
#ifdef KX_TLS
  if (c->ssl) {
    int k = SSL_write((SSL *)c->ssl, p, (int)n);
    if (k <= 0) return -1;
    return k;
  }
#endif
  return send(c->fd, p, (size_t)n, 0);
}

/* a URL as its parts. Defaults the port from the scheme. */
static KVal kx_url_parts(const char *u, long long n, char *host, int *port,
                         char *path, long long cap, int *https, long long line) {
  long long i = 0;
  *https = 0;
  if (n >= 8 && memcmp(u, "https://", 8) == 0) {
    *https = 1;
    i = 8;
  } else if (n >= 7 && memcmp(u, "http://", 7) == 0) {
    i = 7;
  } else {
    return kx_err(kx_str("give a URL that starts with http:// or https://"), line);
  }
  *port = *https ? 443 : 80;
  long long h = 0;
  while (i < n && u[i] != ':' && u[i] != '/' && u[i] != '?' && h < 255) host[h++] = u[i++];
  host[h] = 0;
  if (h == 0) return kx_err(kx_str("the URL has no host"), line);
  if (i < n && u[i] == ':') {
    long long p = 0;
    i++;
    while (i < n && u[i] >= '0' && u[i] <= '9') {
      p = p * 10 + (u[i] - '0');
      i++;
    }
    if (p <= 0 || p > 65535) return kx_err(kx_str("the URL has a bad port"), line);
    *port = (int)p;
  }
  long long q = 0;
  if (i < n && u[i] == '/') {
    while (i < n && q < cap - 1) path[q++] = u[i++];
  } else if (i < n && u[i] == '?') {
    path[q++] = '/';
    while (i < n && q < cap - 1) path[q++] = u[i++];
  } else {
    path[q++] = '/';
  }
  path[q] = 0;
  return kx_nil();
}

#ifdef KX_TLS
static SSL_CTX *kx_ssl_ctx = 0;

static SSL_CTX *kx_ssl_get_ctx(void) {
  if (kx_ssl_ctx) return kx_ssl_ctx;
  SSL_library_init();
  SSL_load_error_strings();
  const SSL_METHOD *m = TLS_client_method();
  SSL_CTX *ctx = SSL_CTX_new(m);
  if (!ctx) return 0;
  /* A server certificate is checked by default. A CA file in KYRE_CA_FILE is
   * added to the ones the machine already trusts. */
  SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, 0);
  SSL_CTX_set_default_verify_paths(ctx);
  const char *ca = getenv("KYRE_CA_FILE");
  if (ca && *ca) SSL_CTX_load_verify_locations(ctx, ca, 0);
  SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
  kx_ssl_ctx = ctx;
  return ctx;
}
#endif

static KVal kx_http_dial(KConn *c, const char *host, int port, int https, long long ms,
                         long long line) {
  if (c->fd >= 0 && c->https == https && c->port == port && strcmp(c->host, host) == 0)
    return kx_nil();      /* the kept connection is the one we want */
  kx_conn_close(c);
  struct addrinfo hints, *res = 0;
  memset(&hints, 0, sizeof hints);
  hints.ai_family = AF_UNSPEC;
  hints.ai_socktype = SOCK_STREAM;
  char portbuf[16];
  snprintf(portbuf, sizeof portbuf, "%d", port);
  if (getaddrinfo(host, portbuf, &hints, &res) != 0)
    return kx_err(kx_concat(2, kx_str("cannot find host "), kx_str(host)), line);
  int fd = -1;
  for (struct addrinfo *ai = res; ai; ai = ai->ai_next) {
    fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    if (fd < 0) continue;
    struct timeval tv;
    tv.tv_sec = ms / 1000;
    tv.tv_usec = (ms % 1000) * 1000;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    if (connect(fd, ai->ai_addr, ai->ai_addrlen) == 0) break;
    close(fd);
    fd = -1;
  }
  freeaddrinfo(res);
  if (fd < 0) {
    char buf[300];
    snprintf(buf, sizeof buf, "cannot connect to %s:%d", host, port);
    return kx_err(kx_str(buf), line);
  }
  c->fd = fd;
  c->https = https;
  c->port = port;
  snprintf(c->host, sizeof c->host, "%s", host);
  c->ssl = 0;
  if (https) {
#ifndef KX_TLS
    kx_conn_close(c);
    return kx_err(kx_str("https needs a build with OpenSSL: run kyre again"), line);
#else
    SSL_CTX *ctx = kx_ssl_get_ctx();
    if (!ctx) {
      kx_conn_close(c);
      return kx_err(kx_str("cannot start TLS"), line);
    }
    SSL *ssl = SSL_new(ctx);
    if (!ssl) {
      kx_conn_close(c);
      return kx_err(kx_str("cannot start TLS"), line);
    }
    SSL_set_tlsext_host_name(ssl, host);
    SSL_set_fd(ssl, fd);
    SSL_set1_host(ssl, host);
    if (SSL_connect(ssl) != 1) {
      long long vr = SSL_get_verify_result(ssl);
      char buf[400];
      if (vr != X509_V_OK) {
        snprintf(buf, sizeof buf, "the certificate of %s is not trusted: %s",
                 host, X509_verify_cert_error_string(vr));
      } else {
        unsigned long e = ERR_get_error();
        snprintf(buf, sizeof buf, "TLS with %s failed: %s", host,
                 e ? ERR_error_string(e, 0) : "the server closed the connection");
      }
      SSL_free(ssl);
      kx_conn_close(c);
      return kx_err(kx_str(buf), line);
    }
    if (SSL_get_verify_result(ssl) != X509_V_OK) {
      char buf[400];
      snprintf(buf, sizeof buf, "the certificate of %s is not trusted: %s", host,
               X509_verify_cert_error_string(SSL_get_verify_result(ssl)));
      SSL_free(ssl);
      kx_conn_close(c);
      return kx_err(kx_str(buf), line);
    }
    c->ssl = ssl;
#endif
  }
  return kx_nil();
}

/* fill the reader's buffer; 0 means the other side is done */
static int kx_rd_fill(KReader *r) {
  long long got = kx_conn_read(r->c, r->buf, (long long)sizeof r->buf);
  if (got <= 0) {
    r->n = 0;
    r->at = 0;
    return 0;
  }
  r->n = got;
  r->at = 0;
  return 1;
}

/* one byte at a time until CRLF, keeping the rest of the buffer */
static int kx_rd_line(KReader *r, KBuf *out) {
  for (;;) {
    if (r->at >= r->n && !kx_rd_fill(r)) return 0;
    char c = r->buf[r->at++];
    if (c == '\n') {
      if (out->n && out->p[out->n - 1] == '\r') out->n--;
      if (!out->p) kb_add(out, "", 0);
      return 1;
    }
    kb_add(out, &c, 1);
  }
}

/* take exactly n bytes from the reader, whatever the buffer holds */
static int kx_rd_bytes(KReader *r, KBuf *out, long long n) {
  while (n > 0) {
    if (r->at >= r->n && !kx_rd_fill(r)) return 0;
    long long take = r->n - r->at;
    if (take > n) take = n;
    kb_add(out, r->buf + r->at, take);
    r->at += take;
    n -= take;
  }
  return 1;
}

static int kx_rd_rest(KReader *r, KBuf *out) {
  for (;;) {
    if (r->at < r->n) {
      kb_add(out, r->buf + r->at, r->n - r->at);
      r->at = r->n;
    }
    if (!kx_rd_fill(r)) return 1;
  }
}

/* chunked transfer decoding: sizes in hex, then the data, until a 0 chunk */
static int kx_rd_chunked(KReader *r, KBuf *out) {
  for (;;) {
    KBuf line = {0};
    if (!kx_rd_line(r, &line)) return 0;
    long long size = 0;
    long long i = 0;
    while (i < line.n && line.p[i] != ';') {
      char c = line.p[i];
      long long d;
      if (c >= '0' && c <= '9') d = c - '0';
      else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
      else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
      else break;
      size = size * 16 + d;
      i++;
    }
    if (line.p) free(line.p);
    if (size <= 0) {
      KBuf last = {0};
      kx_rd_line(r, &last);   /* the empty line after the last chunk */
      if (last.p) free(last.p);
      return 1;
    }
    if (!kx_rd_bytes(r, out, size)) return 0;
    KBuf crlf = {0};
    if (!kx_rd_line(r, &crlf)) return 0;
    if (crlf.p) free(crlf.p);
  }
}

/* host header text */
static void kx_host_header(char *out, long long cap, const char *host, int port, int https) {
  if ((https && port == 443) || (!https && port == 80)) snprintf(out, (size_t)cap, "%s", host);
  else snprintf(out, (size_t)cap, "%s:%d", host, port);
}

static void kx_h_lower(char *p, long long n) {
  for (long long i = 0; i < n; i++)
    if (p[i] >= 'A' && p[i] <= 'Z') p[i] = (char)(p[i] - 'A' + 'a');
}

/* seconds since 1970, as a float, so a program can stamp its own files */
KX_HOT double kx_now_secs(void) {
  struct timeval tv;
  gettimeofday(&tv, 0);
  return (double)tv.tv_sec + (double)tv.tv_usec / 1000000.0;
}

/* One request, following redirects and decoding chunked bodies. The reply is a
 * map: status, headers, body, url. A map of extra headers may carry a key. */
static KVal kx_http_do(KVal method_v, KVal url_v, KVal body_v, KVal extra_h,
                       long long ms, long long line) {
  KStr method = kx_str_of_val(method_v);
  KStr body = kx_str_of_val(body_v);
  KStr url = kx_str_of_val(url_v);
  if (ms <= 0) ms = 30000;
  char cur[4096];
  if (url.n >= (long long)sizeof cur) return kx_err(kx_str("the URL is too long"), line);
  memcpy(cur, url.p, (size_t)url.n);
  cur[url.n] = 0;

  for (int hop = 0; hop <= KX_MAX_REDIRECT; hop++) {
    char host[256], path[3072];
    int port, https;
    KVal bad = kx_url_parts(cur, (long long)strlen(cur), host, &port, path,
                            (long long)sizeof path, &https, line);
    if (kx_is_err(bad)) return bad;
    bad = kx_http_dial(&kx_ka, host, port, https, ms, line);
    if (kx_is_err(bad)) return bad;

    char hosth[300];
    kx_host_header(hosth, (long long)sizeof hosth, host, port, https);
    KBuf req = {0};
    kb_add(&req, method.p, method.n);
    kb_adds(&req, " ");
    kb_add(&req, path, (long long)strlen(path));
    kb_adds(&req, " HTTP/1.1\r\nHost: ");
    kb_add(&req, hosth, (long long)strlen(hosth));
    kb_adds(&req, "\r\nConnection: keep-alive\r\nAccept: application/json\r\n");
    kb_adds(&req, "User-Agent: kyre\r\n");
    kb_adds(&req, "Accept-Encoding: gzip\r\n");
    if (extra_h.t == T_MAP) {
      KVal ks = kx_map_keys(extra_h.u.m);
      for (long long hi = 0; hi < ks.u.l->n; hi++) {
        KVal k = ks.u.l->a[hi];
        KVal v = kx_map_get(extra_h.u.m, k);
        if (k.t != T_STR || v.t != T_STR) continue;
        /* a header added by hand wins over the one above */
        kb_add(&req, k.u.s.p, k.u.s.n);
        kb_adds(&req, ": ");
        kb_add(&req, v.u.s.p, v.u.s.n);
        kb_adds(&req, "\r\n");
      }
    }
    if (body.n) {
      char lenbuf[32];
      snprintf(lenbuf, sizeof lenbuf, "%lld", body.n);
      kb_adds(&req, "Content-Type: application/json\r\nContent-Length: ");
      kb_add(&req, lenbuf, (long long)strlen(lenbuf));
      kb_adds(&req, "\r\n");
    } else if (method.n == 4 && memcmp(method.p, "POST", 4) == 0) {
      kb_adds(&req, "Content-Length: 0\r\n");
    }
    kb_adds(&req, "\r\n");
    if (body.n) kb_add(&req, body.p, body.n);

    long long sent = 0;
    while (sent < req.n) {
      long long w = kx_conn_write(&kx_ka, req.p + sent, req.n - sent);
      if (w <= 0) break;
      sent += w;
    }
    if (req.p) free(req.p);
    if (sent < req.n) {
      kx_conn_close(&kx_ka);
      return kx_err(kx_str("the server did not take the whole request"), line);
    }

    KReader rd;
    memset(&rd, 0, sizeof rd);
    rd.c = &kx_ka;
    KBuf lineb = {0};
    if (!kx_rd_line(&rd, &lineb)) {
      kx_conn_close(&kx_ka);
      return kx_err(kx_str("the server sent nothing back"), line);
    }
    long long status = 0;
    for (long long i = 0; i < lineb.n; i++) {
      if (lineb.p[i] == ' ') {
        status = strtoll(lineb.p + i + 1, 0, 10);
        break;
      }
    }
    if (lineb.p) free(lineb.p);
    if (status < 100 || status > 599) {
      kx_conn_close(&kx_ka);
      return kx_err(kx_str("the reply has no status code"), line);
    }

    KMap *hm = kx_map_new();
    long long clen = -1, chunked = 0, closeit = 0;
    for (;;) {
      KBuf h = {0};
      if (!kx_rd_line(&rd, &h)) {
        if (h.p) free(h.p);
        kx_conn_close(&kx_ka);
        return kx_err(kx_str("the reply stopped in its headers"), line);
      }
      if (h.n == 0) {
        if (h.p) free(h.p);
        break;
      }
      long long colon = -1;
      for (long long i = 0; i < h.n; i++)
        if (h.p[i] == ':') {
          colon = i;
          break;
        }
      if (colon > 0) {
        long long v = colon + 1;
        while (v < h.n && h.p[v] == ' ') v++;
        kx_h_lower(h.p, colon);
        KVal key = kx_strn(h.p, colon);
        KVal val = kx_strn(h.p + v, h.n - v);
        kx_map_set(hm, key, val);
        if (colon == 14 && memcmp(h.p, "content-length", 14) == 0)
          clen = strtoll(h.p + v, 0, 10);
        else if (colon == 17 && memcmp(h.p, "transfer-encoding", 17) == 0) {
          for (long long i = v; i + 7 <= h.n; i++)
            if (memcmp(h.p + i, "chunked", 7) == 0) chunked = 1;
        } else if (colon == 10 && memcmp(h.p, "connection", 10) == 0) {
          for (long long i = v; i + 5 <= h.n; i++)
            if (memcmp(h.p + i, "close", 5) == 0) closeit = 1;
        }
      }
      if (h.p) free(h.p);
    }

    int keep = !closeit;
    KBuf out = {0};
    kx_rd_bytes(&rd, &out, 0);      /* nothing, but keeps the shape clear */
    if (chunked) {
      if (!kx_rd_chunked(&rd, &out)) keep = 0;
    } else if (clen >= 0) {
      if (!kx_rd_bytes(&rd, &out, clen)) keep = 0;
    } else {
      kx_rd_rest(&rd, &out);
      keep = 0;                     /* no length: the end of the body is the end of the socket */
    }
    if (!keep) kx_conn_close(&kx_ka);

    /* a redirect: read Location and go again */
    int is_redir = (status == 301 || status == 302 || status == 303 || status == 307 || status == 308);
    if (is_redir && hop < KX_MAX_REDIRECT) {
      KVal loc = kx_map_get(hm, kx_str("location"));
      if (loc.t == T_STR) {
        char next[4096];
        snprintf(next, (size_t)sizeof next, "%.*s", (int)loc.u.s.n, loc.u.s.p);
        if (next[0] == '/') {
          char base[1024];
          kx_host_header(base, (long long)sizeof base, host, port, https);
          snprintf(cur, sizeof cur, "%s://%s%s", https ? "https" : "http", base, next);
        } else {
          memcpy(cur, next, strlen(next) + 1);
        }
        if (out.p) free(out.p);
        continue;
      }
    }
    if (is_redir && hop == KX_MAX_REDIRECT) {
      if (out.p) free(out.p);
      return kx_err(kx_str("too many redirects"), line);
    }

    KVal bodyv = kx_strn(out.p ? out.p : "", out.n);
    KVal enc = kx_map_get(hm, kx_str("content-encoding"));
    if (enc.t == T_STR && enc.u.s.n >= 4) {
      char e[16];
      long long k = enc.u.s.n < 15 ? enc.u.s.n : 15;
      memcpy(e, enc.u.s.p, (size_t)k);
      e[k] = 0;
      for (long long i = 0; i < k; i++)
        if (e[i] >= 'A' && e[i] <= 'Z') e[i] = (char)(e[i] - 'A' + 'a');
      if (strstr(e, "gzip")) bodyv = kx_gunzip(bodyv, line);
    }
    KVal res = kx_map_of(4,
      kx_str("status"), kx_int(status),
      kx_str("headers"), kx_map_val(hm),
      kx_str("body"), bodyv,
      kx_str("url"), kx_strn(cur, (long long)strlen(cur)));
    if (out.p) free(out.p);
    return res;
  }
  return kx_err(kx_str("too many redirects"), line);
}

/* http_get(url, ms) and http_send(method, url, body, ms) */
KX_HOT KVal kx_http_get(KVal url, KVal ms, long long line) {
  long long limit = ms.t == T_NIL ? 30000 : (ms.t == T_FLT ? (long long)ms.u.d : kx_as_int(ms, line));
  return kx_http_do(kx_str("GET"), url, kx_str(""), kx_nil(), limit, line);
}

KX_HOT KVal kx_http_send(KVal method, KVal url, KVal body, KVal ms, long long line) {
  long long limit = ms.t == T_NIL ? 30000 : (ms.t == T_FLT ? (long long)ms.u.d : kx_as_int(ms, line));
  return kx_http_do(method, url, body, kx_nil(), limit, line);
}

/* request(method, url, body, headers, ms): the same, with headers of your own */
KX_HOT KVal kx_http_request(KVal method, KVal url, KVal body, KVal headers, KVal ms, long long line) {
  long long limit = ms.t == T_NIL ? 30000 : (ms.t == T_FLT ? (long long)ms.u.d : kx_as_int(ms, line));
  return kx_http_do(method, url, body, headers, limit, line);
}
