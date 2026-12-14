#!/usr/bin/env python3
# Kyre test suite. Run with: ./kyre test
#
# Every case is compiled and run for real. A case passes when the output
# matches exactly. Error cases must stop with code 1 and name the line.
import importlib.machinery
import importlib.util
import json as _json
import os
import subprocess
import sys
import tempfile
import threading
import http.server

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(HERE)
sys.dont_write_bytecode = True


def load():
    loader = importlib.machinery.SourceFileLoader("kyrec", os.path.join(ROOT, "kyre.py"))
    spec = importlib.util.spec_from_loader("kyrec", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


kyrec = load()

CASES = [
    # -- the very small stuff
    ("hello", 'p "hello"\n', "hello\n"),
    ("print_many", 'p "a", 1, true\n', "a 1 true\n"),
    ("print_blank", 'p "a"\np\np "b"\n', "a\n\nb\n"),
    ("write", 'write "a"\nwrite "b"\np\n', "ab\n"),
    ("comment", '# nothing happens\np "ok"  # here too\n', "ok\n"),
    ("numbers", "p 1 + 2 * 3\n", "7\n"),
    ("power", "p 2 ** 10\n", "1024\n"),
    ("neg_power", "p 2 ** -1\n", "0.5\n"),
    ("whole_division", "p 7 // 2\n", "3\n"),
    ("float_division", "p 7 / 2\n", "3.5\n"),
    ("modulo", "p 7 % 3\n", "1\n"),
    ("modulo_negative", "p -7 % 3\n", "2\n"),
    ("whole_division_negative", "p -7 // 2\n", "-4\n"),
    ("float_print", "p 0.1 + 0.2\n", "0.30000000000000004\n"),
    ("float_whole", "p 3 / 1\n", "3.0\n"),
    ("unary_minus", "p -3 + 10\n", "7\n"),
    ("bool_math", "p 1 < 2, 2 < 1, 1 == 1, 1 != 1\n", "true false true false\n"),
    ("and_or_not", "p true and false, true or false, not true\n", "false true false\n"),

    # -- variables
    ("assign", "x = 1\nx = x + 1\np x\n", "2\n"),
    ("add_assign", "x = 10\nx += 5\nx -= 3\nx *= 2\np x\n", "24\n"),
    ("mixed_types", "x = 1\nx = x + 0.5\np x\n", "1.5\n"),
    ("name_after_change", "s = 0\nfor i in 0..5\n  s += i\np s\n", "10\n"),

    # -- strings
    ("string_join", 'p "ab" + "cd"\n', "abcd\n"),
    ("string_number", 'p "n=" + 5\n', "n=5\n"),
    ("interp", 'n = 3\np "n is {n} and twice is {n * 2}"\n', "n is 3 and twice is 6\n"),
    ("interp_nested", 'm = {"a": 1}\np "a -> {m[\\"a\\"]}"\n', "a -> 1\n"),
    ("string_len", 'p len("hello")\n', "5\n"),
    ("string_index", 'p "hello"[1]\n', "e\n"),
    ("string_slice", 'p "hello"[1..3]\n', "el\n"),
    ("string_upper", 'p upper("abc"), lower("ABC")\n', "ABC abc\n"),
    ("string_trim", 'p trim("  pad  ")\n', "pad\n"),
    ("string_split", 'p split("a,b", ",")\n', '["a", "b"]\n'),
    ("string_split_space", 'p split("a  b   c")\n', '["a", "b", "c"]\n'),
    ("string_join_list", 'p join(["a", "b", "c"], "-")\n', "a-b-c\n"),
    ("string_escapes", 'p "tab\\there"\np "line"\n', "tab\there\nline\n"),
    ("string_in", 'p "ell" in "hello", "z" in "hello"\n', "true false\n"),
    ("literal_kept", 's = "ab"\nt = s\ns += "cd"\np s, t\n', "abcd ab\n"),
    ("slice_of_literal", 'p "hello"[1..3], "hello"\n', "el hello\n"),
    ("split_kept", 't = "a b"\nw = split(t)\nt += " c"\np w, t\n', '["a", "b"] a b c\n'),
    ("map_key_changed", 'm = {}\ns = "ab"\nm[s] = 1\ns += "cd"\nm[s] = 2\np m, m["ab"]\n',
     '{ab: 1, abcd: 2} 1\n'),
    ("map_many_strings", 'm = {}\nfor i in 0..200\n  m["k{i}"] = i\np len(m), m["k199"], m["k0"]\n',
     "200 199 0\n"),

    # -- lists
    ("list_print", "p [1, 2, 3]\n", "[1, 2, 3]\n"),
    ("list_index", "l = [10, 20, 30]\np l[1]\n", "20\n"),
    ("list_negative", "l = [10, 20, 30]\np l[-1]\n", "30\n"),
    ("list_set", "l = [1, 2, 3]\nl[1] = 9\np l\n", "[1, 9, 3]\n"),
    ("list_add", "l = [1, 2]\np l + [3]\n", "[1, 2, 3]\n"),
    ("list_push_pop", "l = [1]\npush(l, 2)\npush(l, 3)\nlast = pop(l)\np l, last\n", "[1, 2] 3\n"),
    ("list_sum", "p sum([1, 2, 3.5])\n", "6.5\n"),
    ("list_sort", "l = [3, 1, 2]\np sort(l)\n", "[1, 2, 3]\n"),
    ("list_sort_strings", 'p sort(["b", "a", "c"])\n', '["a", "b", "c"]\n'),
    ("list_reverse", "p reverse([1, 2, 3])\n", "[3, 2, 1]\n"),
    ("list_slice", "p [1, 2, 3, 4][1..3]\n", "[2, 3]\n"),
    ("list_in", "p 2 in [1, 2], 5 in [1, 2]\n", "true false\n"),
    ("list_nested", "p [[1, 2], [3]][0][1]\n", "2\n"),
    ("list_len", "p len([1, 2, 3, 4])\n", "4\n"),

    # -- maps
    ("map_print", 'p {"b": 2, "a": 1}\n', '{a: 1, b: 2}\n'),
    ("map_get", 'm = {"a": 1}\np m["a"]\n', "1\n"),
    ("map_missing", 'm = {"a": 1}\np m["z"]\n', "nil\n"),
    ("map_set", 'm = {}\nm["k"] = 7\nm["k"] += 1\np m["k"]\n', "8\n"),
    ("map_has", 'm = {"a": 1}\np has(m, "a"), has(m, "b"), "a" in m\n', "true false true\n"),
    ("map_keys", 'm = {"b": 2, "a": 1}\np keys(m)\n', '["a", "b"]\n'),
    ("map_del", 'm = {"a": 1, "b": 2}\ndel(m, "a")\np m\n', "{b: 2}\n"),
    ("map_len", 'p len({"a": 1, "b": 2})\n', "2\n"),
    ("map_loop", 'm = {"b": 2, "a": 1}\nfor k in m\n  p k, m[k]\n', "a 1\nb 2\n"),
    ("map_count", 'w = split("a b a")\nc = {}\nfor x in w\n  if has(c, x)\n    c[x] += 1\n  else\n    c[x] = 1\np c\n', "{a: 2, b: 1}\n"),

    # -- function values
    ("lambda_call", "sq = fn (x) => x * x\np sq(7)\n", "49\n"),
    ("lambda_zero_args", 'g = fn () => "hi"\np g()\n', "hi\n"),
    ("lambda_block", "g = fn (x)\n  y = x * 2\n  y + 1\np g(4)\n", "9\n"),
    ("lambda_capture", "f make(n)\n  fn (x) => x + n\nadd = make(10)\np add(5)\n", "15\n"),
    ("lambda_by_value", "f make(n)\n  fn (x) => x + n\nadd = make(1)\np add(1)\n", "2\n"),
    ("lambda_two_levels", "f outer(n)\n  k = n * 2\n  fn (x) => x + k\np outer(3)(4)\n", "10\n"),
    ("lambda_as_arg", "f apply(h, v)\n  h(v)\np apply(fn (x) => x + 1, 41)\n", "42\n"),
    ("lambda_sort", "l = [3, 1, 2]\nsort(l, fn (a, b) => a - b)\np l\n", "[1, 2, 3]\n"),
    ("lambda_sort_desc", "l = [1, 3, 2]\nsort(l, fn (a, b) => b - a)\np l\n", "[3, 2, 1]\n"),
    ("lambda_sort_words", 'w = ["bb", "a", "ccc"]\nsort(w, fn (a, b) => len(a) - len(b))\np w\n',
     '["a", "bb", "ccc"]\n'),
    ("lambda_type", 'sq = fn (x) => x\np type(sq), sq\n', "fn <fn>\n"),
    ("lambda_in_list", "l = [fn (x) => x + 1, fn (x) => x * 2]\np l[0](5), l[1](5)\n", "6 10\n"),

    # -- map and filter over a list
    ("map_fn", "l = [1, 2, 3]\np map(l, fn (x) => x * 2)\n", "[2, 4, 6]\n"),
    ("map_fn_capture", "n = 5\nl = [1, 2]\np map(l, fn (x) => x + n)\n", "[6, 7]\n"),
    ("map_fn_keeps_input", "l = [1, 2]\nm = map(l, fn (x) => x * 2)\np l, m\n", "[1, 2] [2, 4]\n"),
    ("map_fn_empty", "p map([], fn (x) => x)\n", "[]\n"),
    ("map_pair_still", 'p map("a", 1)\n', "{a: 1}\n"),
    ("filter_fn", "l = [1, 2, 3, 4]\np filter(l, fn (x) => x % 2 == 0)\n", "[2, 4]\n"),
    ("filter_none", "p filter([1, 2], fn (x) => x > 5)\n", "[]\n"),
    ("filter_keeps_input", "l = [1, 2, 3]\nodd = filter(l, fn (x) => x % 2 == 1)\np l, odd\n", "[1, 2, 3] [1, 3]\n"),
    ("map_filter_chain", "l = 1..5\np map(filter(l, fn (x) => x > 1), fn (x) => x * 3)\n", "[6, 9, 12]\n"),
    ("map_filter_words", 'w = split("a bb ccc")\np filter(w, fn (s) => len(s) > 1), map(w, fn (s) => upper(s))\n',
     '["bb", "ccc"] ["A", "BB", "CCC"]\n'),

    # -- a function of the program used as a value
    ("name_fn_map", "f sq(x)\n  x * x\np map([1, 2, 3], sq)\n", "[1, 4, 9]\n"),
    ("name_fn_filter", "f isodd(n)\n  n % 2 == 1\np filter([1, 2, 3], isodd)\n", "[1, 3]\n"),
    ("name_fn_sort", "f big(a, b)\n  b - a\nl = [1, 3, 2]\np sort(l, big)\n", "[3, 2, 1]\n"),
    ("name_fn_alias", "f sq(x)\n  x * x\ng = sq\np g(5)\n", "25\n"),
    ("name_fn_type", "f sq(x)\n  x * x\np type(sq), sq\n", "fn <fn>\n"),
    ("name_fn_direct_still", "f sq(x)\n  x * x\np sq(5)\n", "25\n"),
    ("name_fn_recursive", "f fact(n)\n  if n < 2 return 1\n  n * fact(n - 1)\np map([1, 2, 3, 4], fact)\n",
     "[1, 2, 6, 24]\n"),
    ("name_fn_self_passed", "f down(n, g)\n  if n < 1 return 0\n  n + g(n - 1, g)\np down(4, down)\n", "10\n"),
    ("name_fn_in_list", "f sq(x)\n  x * x\nl = [sq, sq]\np l[0](3), l[1](4)\n", "9 16\n"),

    # -- structs
    ("struct_make", "struct P\n  x: int\n  y: int\nq = P(1, 2)\np q.x, q.y\n", "1 2\n"),
    ("struct_print", "struct P\n  x: int\n  y: int\np P(1, 2)\n", "P(x=1, y=2)\n"),
    ("struct_set", "struct P\n  x: int\n  y: int\nq = P(1, 2)\nq.x = 9\np q\n", "P(x=9, y=2)\n"),
    ("struct_add_assign", "struct P\n  x: int\n  y: int\nq = P(1, 2)\nq.x += 5\np q.x\n", "6\n"),
    ("struct_text_field", 'struct W\n  name: str\n  n: int\nw = W("hi", 3)\np w.name, w.n\n',
     "hi 3\n"),
    ("struct_nested", "struct P\n  x: int\n  y: int\nstruct L\n  a: P\n  b: P\n\nl = L(P(1, 2), P(3, 4))\np l.a.x + l.b.y\n", "5\n"),
    ("struct_in_list", "struct P\n  x: int\n  y: int\nl = [P(1, 1), P(2, 2)]\np l[1].x, len(l)\n", "2 2\n"),
    ("struct_in_map", 'struct P\n  x: int\n  y: int\nm = {"a": P(7, 8)}\np m["a"]\n',
     "P(x=7, y=8)\n"),
    ("struct_arg", "struct P\n  x: int\n  y: int\nf sx(q: P) -> int\n  q.x\np sx(P(4, 5))\n", "4\n"),
    ("struct_return", "struct P\n  x: int\n  y: int\nf two(k: int) -> P\n  P(k, k * 2)\np two(3)\n", "P(x=3, y=6)\n"),
    ("struct_closure", "struct P\n  x: int\n  y: int\np map([1, 2], fn (k) => P(k, k))\n",
     "[P(x=1, y=1), P(x=2, y=2)]\n"),
    ("struct_type", "struct P\n  x: int\nq = P(1)\np type(q)\n", "P\n"),

    # -- map keys keep the kind they were stored with
    ("map_int_keys", "m = {}\nm[10] = 1\nm[9] = 2\nm[2] = 3\np keys(m)\n", "[2, 9, 10]\n"),
    ("map_int_key_type", 'm = {1: "a"}\np type(keys(m)[0]), keys(m)[0]\n', "int 1\n"),
    ("map_float_keys", 'm = {}\nm[1.5] = "x"\nm[0.5] = "y"\np keys(m), type(keys(m)[0])\n',
     "[0.5, 1.5] float\n"),
    ("map_text_keys", 'm = {"b": 1, "a": 2}\np keys(m), keys(m)[0]\n', '["a", "b"] a\n'),
    ("map_mixed_keys", 'm = {}\nm["b"] = 1\nm[2] = 2\nm[true] = 3\np keys(m)\n', '[true, 2, "b"]\n'),
    ("map_int_key_lookup", 'm = {}\nm[7] = "x"\np m[7], m[8], has(m, 7)\n', "x nil true\n"),
    ("map_int_key_count", "c = {}\nfor w in [3, 1, 3] c[w] = (c[w] if has(c, w) else 0) + 1\np keys(c), c[3]\n",
     "[1, 3] 2\n"),

    # -- JSON
    ("json_parse_object", 'p json_parse(\'{"a": 1, "b": "two"}\')\n', "{a: 1, b: two}\n"),
    ("json_parse_list", "p json_parse('[1, true, 2.5]')\n", "[1, true, 2.5]\n"),
    ("json_parse_nested", 'v = json_parse(\'{"in": [1, {"x": false}]}\')\np v["in"][1]["x"], v["in"][0]\n',
     "false 1\n"),
    ("json_parse_text", 'p json_parse(\'"hi"\'), type(json_parse(\'"hi"\'))\n', "hi string\n"),
    ("json_parse_bad", "p is_err(json_parse('{bad}')), type(json_parse('{bad}'))\n",
     "true error\n"),
    ("json_parse_unclosed", "p is_err(json_parse('[1, 2'))\n", "true\n"),
    ("json_emit_value", 'p json_emit({"a": 1, "b": [true, nil]})\n', '{"a":1,"b":[true,null]}\n'),
    ("json_roundtrip", 'p json_emit(json_parse(\'{"n": 42, "s": "x"}\'))\n', '{"n":42,"s":"x"}\n'),
    ("json_emit_escape", 'p json_emit("a\\"b")\n', '"a\\"b"\n'),
    # -- a raw string holds JSON as it is
    ("raw_string", "p 'a{b}\\n'\n", "a{b}\\n\n"),

    # -- one line blocks: a for, a while or an if with one statement after it
    ("one_line_for", "s = 0\nfor i in 0..4 s += i\np s\n", "6\n"),
    ("one_line_while", "n = 3\nwhile n > 0 n -= 1\np n\n", "0\n"),
    ("one_line_nested_for", 'for k in 0..2 for i in 0..2 write "{k}{i} "\np\n',
     "00 01 10 11 \n"),
    ("one_line_for_if", "for i in 0..5 if i % 2 == 0 write i\np\n", "024\n"),
    ("one_line_if_else", 'n = 4\nif n > 3 p "big"\nelse p "small"\n', "big\n"),
    ("ternary_after_blocks", 'x = 5\np "big" if x > 3 else "small"\np 1 if false else 2\n',
     "big\n2\n"),
    # -- files and errors
    ("read_missing_is_error", 'v = read("no-such-file.txt")\np is_err(v), type(v)\n',
     "true error\n"),

    # -- a field read on a record that lives in a list
    ("struct_loop_field", "struct P\n  x: int\n  y: int\nl = [P(1, 2), P(3, 4)]\ns = 0\nfor q in l\n  s += q.x\np s\n",
     "4\n"),
    ("struct_loop_push", "struct P\n  x: int\n  y: int\nl = []\nfor i in 0..3\n  push(l, P(i, i * 10))\ns = 0\nfor q in l\n  s += q.y\np s\n",
     "30\n"),
    ("struct_loop_write", "struct P\n  x: int\nl = [P(1), P(2)]\nfor q in l\n  q.x = q.x + 10\np l[0].x, l[1].x\n",
     "11 12\n"),
    ("struct_loop_call", "struct P\n  x: int\n  y: int\nf dbl(q: P) -> P\n  P(q.x * 2, q.y)\nl = [P(1, 2)]\nfor q in l\n  p dbl(q)\n",
     "P(x=2, y=2)\n"),
    ("struct_loop_text", 'struct W\n  s: str\nl = [W("a"), W("b")]\nout = ""\nfor w in l\n  out += w.s\np out\n',
     "ab\n"),

    # -- an error as a value
    ("err_value", 'f half(n)\n  if n == 0 return err("cannot halve zero")\n  n / 2\np half(4)\np half(0)\n',
     "2.0\nerror: cannot halve zero\n"),
    ("err_check", 'b = err("bad input")\np is_err(b), errmsg(b), type(b)\n',
     "true bad input error\n"),
    ("err_travels", 'b = err("deep")\np b + 1\np is_err(b + 1)\n', "error: deep\ntrue\n"),
    ("err_not_error", 'p is_err(5), errmsg(5) == ""\n', "false true\n"),
    ("err_branch", 'b = err("nope")\nif is_err(b)\n  p "bad: " + errmsg(b)\nelse\n  p b\n',
     "bad: nope\n"),

    # -- the very smallest sign proofs
    ("mod_negative_var", "a = 0 - 5\np a % 3, a // 2\n", "1 -3\n"),
    ("mod_positive_loop", "s = 0\nfor i in 0..4\n  s = (s * 31 + i) % 1000000007\np s\n", "1026\n"),
    ("mod_negative_divisor", "a = 5\nb = 0 - 2\np a % b, a // b\n", "-1 -3\n"),

    # -- control flow
    ("if_elif_else", 'f g(n)\n  if n < 0\n    "neg"\n  elif n == 0\n    "zero"\n  else\n    "pos"\np g(-1), g(0), g(5)\n', "neg zero pos\n"),
    ("inline_if", "f big(n)\n  if n > 10 return \"big\"\n  \"small\"\np big(20), big(2)\n", "big small\n"),
    ("while_loop", "i = 0\nwhile i < 3\n  p i\n  i += 1\n", "0\n1\n2\n"),
    ("while_break", "i = 0\nwhile true\n  i += 1\n  if i > 2 break\np i\n", "3\n"),
    ("continue", "s = 0\nfor i in 1..6\n  if i % 2 == 0 continue\n  s += i\np s\n", "9\n"),
    ("nested_loops", "for i in 0..2\n  for j in 0..2\n    write \"{i}{j} \"\np\n", "00 01 10 11 \n"),
    ("range_as_list", "p 1..4\n", "[1, 2, 3]\n"),
    ("loop_over_string", 'for c in "abc"\n  write c\np\n', "abc\n"),
    ("else_block_only", "f sign(n)\n  if n >= 0\n    1\n  else\n    -1\np sign(5), sign(-5)\n", "1 -1\n"),
    ("empty_range", "n = 0\nfor i in 5..5\n  n += 1\np n\n", "0\n"),

    # -- functions
    ("func_simple", "f add(a, b)\n  a + b\np add(2, 3)\n", "5\n"),
    ("func_typed", "f add(a: int, b: int) -> int\n  a + b\np add(2, 3)\n", "5\n"),
    ("func_recur", "f fib(n: int)\n  if n < 2 return n\n  fib(n - 1) + fib(n - 2)\np fib(10)\n", "55\n"),
    ("func_float", "f half(x)\n  x / 2\np half(5), half(5.0)\n", "2.5 2.5\n"),
    ("func_no_args", "f greeting() p \"hi\"\ngreeting()\n", "hi\n"),
    ("func_call_no_parens", 'f shout(s) upper(s) + "!"\np shout("hey")\n', "HEY!\n"),
    ("func_early_return", "f pick(n)\n  if n > 5 return \"big\"\n  if n > 1 return \"mid\"\n  \"small\"\np pick(9), pick(3), pick(0)\n", "big mid small\n"),
    ("func_list_arg", "f total(l)\n  s = 0\n  for x in l\n    s += x\n  s\np total([1, 2, 3])\n", "6\n"),

    # -- builtins
    ("type_names", 'p type(1), type(1.5), type("s"), type([1]), type({}), type(nil)\n',
     "int float string list map nil\n"),
    ("builtin_int", 'p int("42") + 1\n', "43\n"),
    ("builtin_num", 'p num("2.5") * 2\n', "5.0\n"),
    ("builtin_str", "p str(12) + \"x\"\n", "12x\n"),
    ("builtin_math", "p abs(-3), sqrt(16), floor(2.7), ceil(2.1), min(1, 2), max(1, 2)\n",
     "3 4.0 2 3 1 2\n"),
    ("builtin_sum_range", "p sum(1..5)\n", "10\n"),
    ("builtin_vals", 'p vals({"a": 1, "b": 2})\n', "[1, 2]\n"),

    # -- bigger programs
    ("fizzbuzz", 'for i in 1..16\n'
                 '  if i % 15 == 0\n'
                 '    p "FizzBuzz"\n'
                 '  elif i % 3 == 0\n'
                 '    p "Fizz"\n'
                 '  elif i % 5 == 0\n'
                 '    p "Buzz"\n'
                 '  else\n'
                 '    p i\n',
     "1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz\n"),
    ("word_count", 't = "the cat the dog the bird"\nc = {}\nfor w in split(t)\n'
                   '  c[w] = (0 if not has(c, w) else c[w]) + 1\n'
                   'for w in sort(keys(c))\n  p "{w}: {c[w]}"\n',
     "bird: 1\ncat: 1\ndog: 1\nthe: 3\n"),
    ("primes", 'n = 30\nfor i in 2..n\n  prime = true\n  d = 2\n  while d * d <= i\n'
               '    if i % d == 0\n      prime = false\n      break\n    d += 1\n'
               '  if prime write "{i} "\np\n',
     "2 3 5 7 11 13 17 19 23 29 \n"),
    ("matrix_sum", 'm = [[1, 2], [3, 4], [5, 6]]\ns = 0\nfor row in m\n'
                   '  for v in row\n    s += v\np s\n', "21\n"),
    ("globals", "x = 10\nf show()\n  p x\nshow()\nx = 20\nshow()\n", "10\n20\n"),
]

ERR_CASES = [
    ("err_unknown_name", "p nope\n", "unknown name"),
    # a named function used as a value still needs the right number of values
    ("err_fn_arg_count", "f sq(x)\n  x * x\np sq(1, 2)\n", "sq needs 1 value, you gave 2"),
    ("err_struct_field", "struct P\n  x: int\nq = P(1)\np q.z\n", "P has no field 'z'"),
    ("err_struct_count", "struct P\n  x: int\nq = P(1, 2)\n", "P takes 1 value, you gave 2"),
    # a field read in a loop needs a list the compiler can name the kind of
    ("err_struct_loop_kind", "struct P\n  x: int\nws = split(\"a b\")\nfor q in ws\n  p q.x\n",
     "the kind of the value in this list is not known, so q.x on line 5"),
    ("err_unknown_func", "nope(1)\n", "unknown function"),
    ("err_bad_indent", "if true\n  p 1\n p 2\n", "line up"),
    ("err_unclosed_string", 'p "abc\n', "never ends"),
    ("err_missing_paren", "p (1 + 2\n", "expected )"),
    ("err_unknown_type", "f g(a: zd)\n  a\n", "unknown type"),
    ("err_wrong_arg_count", "f g(a)\n  a\ng(1, 2)\n", "g needs 1 value"),
]

STD_PRE = "use std\n"
MULTI_CASES = [
    # -- files that use other files
    ("import_one", {"main.kyre": "use util\np add2(3)\n",
                     "util.kyre": "f add2(x)\n  x + 2\n"}, "5\n"),
    ("import_chain", {"main.kyre": "use util\np twice(4)\n",
                       "util.kyre": "use mathlib\nf twice(x)\n  double(x)\n",
                       "mathlib.kyre": "f double(x)\n  x * 2\n"}, "8\n"),
    ("import_shared", {"main.kyre": "use a\nuse b\np one() + two()\n",
                        "a.kyre": "use common\nf one()\n  base()\n",
                        "b.kyre": "use common\nf two()\n  base() + 1\n",
                        "common.kyre": "f base()\n  10\n"}, "21\n"),
    ("import_old_duk", {"main.kyre": "use old\np old_sum()\n",
                         "old.duk": "f old_sum()\n  1 + 2\n"}, "3\n"),
    ("import_beats_nothing", {"main.kyre": "use util\nf add2(x)\n  x + 100\np add2(3)\n",
                              "util.kyre": "f add2(x)\n  x + 2\n"}, "103\n"),

    # -- the standard library
    ("std_freq", {"main.kyre": STD_PRE + 'p freq(split("a b a"))\n'}, "{a: 2, b: 1}\n"),
    ("std_words", {"main.kyre": STD_PRE + 'p words("a  b"), len(words("  "))\n'}, '["a", "b"] 0\n'),
    ("std_topwords", {"main.kyre": STD_PRE + 'p topwords("a b b c c c")[0..2]\n'}, '["c", "b"]\n'),
    ("std_uniq", {"main.kyre": STD_PRE + 'p uniq([1, 2, 1, 3, 2])\n'}, "[1, 2, 3]\n"),
    ("std_repeat", {"main.kyre": STD_PRE + 'p repeat("ab", 3), repeat("x", 0)\n'}, "ababab \n"),
    ("std_maxof", {"main.kyre": STD_PRE + 'p maxof([3, 9, 2]), minof([3, 9, 2])\n'}, "9 2\n"),
    ("std_sortdesc", {"main.kyre": STD_PRE + 'l = [1, 3, 2]\np sortdesc(l), l\n'}, "[3, 2, 1] [1, 3, 2]\n"),
    ("std_avg", {"main.kyre": STD_PRE + "p avg([1, 2, 3])\n"}, "2.0\n"),
    ("std_flat", {"main.kyre": STD_PRE + "p flat([[1, 2], [3], []])\n"}, "[1, 2, 3]\n"),
    ("std_clamp", {"main.kyre": STD_PRE + "p clamp(5, 0, 3), clamp(-1, 0, 3), clamp(2, 0, 3)\n"}, "3 0 2\n"),
    ("std_to", {"main.kyre": STD_PRE + "p to(4)\n"}, "[0, 1, 2, 3]\n"),
]

MULTI_ERR_CASES = [
    ("err_missing_module", {"main.kyre": "use nowhere\np 1\n"}, "cannot find module"),
    ("err_module_loop", {"main.kyre": "use a\np 1\n",
                          "a.kyre": "use main\nf g()\n  1\n"}, "use each other"),
]

RUN_CASES = [
    ("run_div_zero", "x = 0\np 1 / x\n", "division by zero", 2),
    ("run_index", "l = [1]\np l[5]\n", "out of range", 2),
    ("run_not_a_list", "p len(5)\n", "", 1),
    ("run_filter_not_fn", "p filter([1], 3)\n", "must be a function", 1),
    ("run_fn_wrong_type", 'f sq(n: int) -> int\n  n * n\np sq("hi")\n',
     "needs a number here, got text", 3),
    ("run_fn_as_number", "f sq(x)\n  x * x\np sq + 1\n",
     "cannot add a function and a number", 3),
    # a call through a value does not know the line, but it names the file
    ("run_fn_value_count", "f sq(x)\n  x * x\ng = sq\np g(1, 2)\n",
     "sq takes 1 value, you gave 2", None),
]

ARG_CASES = [
    ("args_none", "p argv(), len(argv())\n", [], "[] 0\n"),
    ("args_some", "p argv()\n", ["a", "b c"], '["a", "b c"]\n'),
    ("args_count", "p argc(), len(argv())\n", ["x"], "1 1\n"),
    ("args_join", "p join(argv(), \"-\")\n", ["1", "2", "3"], "1-2-3\n"),
    ("args_as_int", "p int(argv()[0]) * 2\n", ["21"], "42\n"),
]


def start_stub():
    """A stand-in for llama-server. It speaks the two shapes the talk example
    knows, and /slow answers late so a timeout can be tested."""
    import time

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(n)
            try:
                asked = _json.loads(body)["prompt"]
            except Exception:  # noqa: BLE001
                asked = "?"
            if self.path == "/slow":
                time.sleep(2)
            if self.path.startswith("/v1/chat"):
                out = {"choices": [{"message": {"role": "assistant",
                                                "content": "stub reply to: " + asked}}]}
            else:
                out = {"content": "stub reply to: " + asked, "stop": True}
            raw = _json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


STUB = start_stub()
STUB_PORT = STUB.server_address[1]

NET_CASES = [
    ("http_status",
     'r = http_post("127.0.0.1", @@PORT@@, "/completion", json_emit({"prompt": "hi"}), 5000)\n'
     'p r["status"]\n', "200\n"),
    ("http_header",
     'r = http_post("127.0.0.1", @@PORT@@, "/completion", json_emit({"prompt": "hi"}), 5000)\n'
     'p r["headers"]["content-type"]\n', "application/json\n"),
    ("http_body_json",
     'r = http_post("127.0.0.1", @@PORT@@, "/completion", json_emit({"prompt": "hi"}), 5000)\n'
     'p json_parse(r["body"])["content"]\n', "stub reply to: hi\n"),
    ("http_chat_shape",
     'r = http_post("127.0.0.1", @@PORT@@, "/v1/chat/completions", json_emit({"prompt": "yo"}), 5000)\n'
     'p json_parse(r["body"])["choices"][0]["message"]["content"]\n', "stub reply to: yo\n"),
    ("http_refused",
     'r = http_post("127.0.0.1", 1, "/x", "{}", 300)\n'
     'p is_err(r), errmsg(r)\n', "true cannot connect to 127.0.0.1:1\n"),
    ("http_timeout",
     'r = http_post("127.0.0.1", @@PORT@@, "/slow", "{}", 300)\n'
     'p is_err(r)\n', "true\n"),
    ("http_reply_struct",
     'use std\n'
     'r = http_post("127.0.0.1", @@PORT@@, "/completion", json_emit({"prompt": "hi"}), 5000)\n'
     'rep = reply(r)\n'
     'p rep.status, len(rep.body) > 0, rep.headers["content-type"]\n',
     "200 true application/json\n"),
]

EMIT_CASES = [
    # name, src, must contain, must not contain
    ("drop_loop_string",
     'for i in 0..10\n  s = "n=" + i\n  p len(s)\n', "kx_drop", None),
    ("drop_in_function",
     'f go()\n  for i in 0..3\n    s = "x" + i\n    p s\n'
     'go()\np "end"\n', "kx_drop", None),
    ("keep_string_used_after",
     'for i in 0..3\n  s = "n=" + i\np s\n', None, "kx_drop"),
    ("keep_copied_string",
     'for i in 0..3\n  s = "n=" + i\n  t = s\n  p t\n', None, "kx_drop"),
    ("keep_value_in_list",
     'out = []\nfor i in 0..3\n  s = "n=" + i\n  push(out, s)\np out\n', None, "kx_drop"),
]


class NetHandler(http.server.BaseHTTPRequestHandler):
    """A server with the three things real servers do: redirects, chunked
    bodies and a kept connection. It also labels each connection, so a test can
    see whether a second request used the same socket."""
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        with self.server.lock:
            self.server.conns += 1
            self.conn = self.server.conns

    def _send(self, code, body, extra=None):
        raw = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Conn", str(self.conn))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def do_GET(self):
        path = self.path
        if path.startswith("/redir/"):
            left = int(path.rsplit("/", 1)[1])
            loc = "/json" if left <= 1 else "/redir/%d" % (left - 1)
            self._send(302, "", {"Location": loc})
            return
        if path == "/gzip":
            import gzip as _gzip
            raw = _gzip.compress(b'{"who": "gzip", "n": 5}')
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("X-Conn", str(self.conn))
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            try:
                self.wfile.write(raw)
            except OSError:
                pass
            return
        if path == "/chunked":
            body = '{"who": "chunked", "n": 3}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Conn", str(self.conn))
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for part in (body[:9], body[9:]):
                self.wfile.write(b"%x\r\n" % len(part) + part.encode() + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            return
        self._send(200, '{"who": "net", "n": 7}')

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        self.rfile.read(n)
        self._send(200, '{"echo": "yes", "n": 7}')

    def log_message(self, *a):
        pass


def start_net(tls=False):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), NetHandler)
    srv.daemon_threads = True
    srv.lock = threading.Lock()
    srv.conns = 0
    if tls:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        here = os.path.join(ROOT, "tests", "tls")
        ctx.load_cert_chain(os.path.join(here, "cert.pem"), os.path.join(here, "key.pem"))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


NET2 = start_net()
NET2_PORT = NET2.server_address[1]
TLS_PORT = None
TLS_SRV = None
try:
    _probe = os.path.join(tempfile.mkdtemp(), "probe.kyre")
    with open(_probe, "w") as fh:
        fh.write('p https_test_exists\n')
    try:
        kyrec.build(_probe)
        TLS_OK = True
    except Exception:  # noqa: BLE001
        TLS_OK = True
    TLS_SRV = start_net(tls=True)
    TLS_PORT = TLS_SRV.server_address[1]
except Exception:  # noqa: BLE001
    TLS_OK = False

CA_FILE = os.path.join(ROOT, "tests", "tls", "cert.pem")

URL_CASES = [
    ("get_json_http",
     'r = http_get("http://127.0.0.1:@@PORT@@/json")\n'
     'p r["status"], json_parse(r["body"])["who"]\n', None, "200 net\n"),
    ("follow_redirect",
     'r = http_get("http://127.0.0.1:@@PORT@@/redir/1")\n'
     'p r["status"], json_parse(r["body"])["who"], len(r["url"]) > 10\n', None, "200 net true\n"),
    ("redirect_limit",
     'r = http_get("http://127.0.0.1:@@PORT@@/redir/9")\n'
     'p is_err(r), errmsg(r)\n', None, "true too many redirects\n"),
    ("chunked_body",
     'r = http_get("http://127.0.0.1:@@PORT@@/chunked")\n'
     'p json_parse(r["body"])["who"], json_parse(r["body"])["n"]\n', None, "chunked 3\n"),
    ("keepalive_reuse",
     'a = http_get("http://127.0.0.1:@@PORT@@/json")\n'
     'b = http_get("http://127.0.0.1:@@PORT@@/json")\n'
     'p a["headers"]["x-conn"] == b["headers"]["x-conn"], a["status"], b["status"]\n', None, "true 200 200\n"),
    ("post_json_echo",
     "r = http_send(\"POST\", \"http://127.0.0.1:@@PORT@@/post\", '{\"a\": 1}')\n"
     'p r["status"], json_parse(r["body"])["echo"]\n', None, "200 yes\n"),
    ("https_trusted",
     'r = http_get("https://127.0.0.1:@@TLSPORT@@/json", 5000)\n'
     'if is_err(r)\n  p errmsg(r)\nelse\n  p r["status"], json_parse(r["body"])["who"]\n',
     {"KYRE_CA_FILE": CA_FILE}, "200 net\n"),
    ("https_untrusted",
     'r = http_get("https://127.0.0.1:@@TLSPORT@@/json", 5000)\n'
     'p is_err(r)\n', {"KYRE_CA_FILE": ""}, "true\n"),
    ("https_keepalive",
     'a = http_get("https://127.0.0.1:@@TLSPORT@@/json", 5000)\n'
     'b = http_get("https://127.0.0.1:@@TLSPORT@@/json", 5000)\n'
     'p a["headers"]["x-conn"] == b["headers"]["x-conn"], a["status"], b["status"]\n',
     {"KYRE_CA_FILE": CA_FILE}, "true 200 200\n"),
]


def run_env(src, name, tmpdir, env=None):
    path = os.path.join(tmpdir, name + ".kyre")
    with open(path, "w") as fh:
        fh.write(src.replace("@@PORT@@", str(NET2_PORT)).replace("@@TLSPORT@@", str(TLS_PORT)))
    binary = kyrec.build(path)
    e = dict(os.environ)
    if env is not None:
        for k, v in env.items():
            if v == "":
                e.pop(k, None)
            else:
                e[k] = v
    return subprocess.run([binary], capture_output=True, text=True, timeout=60, env=e)


JOB_CASES = [
    ("file_roundtrip",
     'p write("@@F@@", "one")\n'
     'p read("@@F@@")\n', "nil\none\n"),
    ("append_grows",
     'write("@@F@@", "a")\n'
     'append("@@F@@", "b")\n'
     'append("@@F@@", "c")\n'
     'p read("@@F@@")\n', "abc\n"),
    ("write_bad_path",
     'r = write("/nope/nowhere/x.txt", "no")\n'
     'p is_err(r), len(errmsg(r)) > 10\n', "true true\n"),
    ("append_bad_path",
     'r = append("/nope/nowhere/x.txt", "no")\n'
     'p is_err(r)\n', "true\n"),
    ("env_set",
     'p env("KYRE_TEST_KEY")\n', "from-the-test\n"),
    ("env_unset_nil",
     'p env("KYRE_NOT_SET_AT_ALL")\n', "nil\n"),
    ("env_default",
     'p env("KYRE_NOT_SET_AT_ALL", "fallback")\n', "fallback\n"),
    ("env_set_wins",
     'p env("KYRE_TEST_KEY", "fallback")\n', "from-the-test\n"),
    ("gunzip_file",
     'p gunzip(read("@@GZ@@"))\n', '{"gz": true, "n": 7}\n\n'),
    ("gunzip_plain_passthrough",
     'p gunzip("no gzip here")\n', "no gzip here\n"),
    ("gunzip_http_body",
     'r = http_get("http://127.0.0.1:@@PORT@@/gzip")\n'
     'p r["headers"]["content-encoding"], json_parse(r["body"])["who"]\n', "gzip gzip\n"),
]


def run_job(src, name, td, gzpath):
    path = os.path.join(td, name + ".kyre")
    with open(path, "w") as fh:
        fh.write(src.replace("@@PORT@@", str(NET2_PORT))
                    .replace("@@F@@", os.path.join(td, "out.txt"))
                    .replace("@@GZ@@", gzpath))
    binary = kyrec.build(path)
    e = dict(os.environ)
    e["KYRE_TEST_KEY"] = "from-the-test"
    e.pop("KYRE_NOT_SET_AT_ALL", None)
    return subprocess.run([binary], capture_output=True, text=True, timeout=60, env=e)

TEXT_CASES = [
    ("split_basic", 'p split("a,b,c", ",")\n', '["a", "b", "c"]\n'),
    ("split_no_sep", 'p split("abc", ",")\n', '["abc"]\n'),
    ("split_empty", 'p split("", ",")\n', '[""]\n'),
    ("split_multi_char", 'p split("a::b::c", "::")\n', '["a", "b", "c"]\n'),
    ("splitlines_lf", 'p splitlines("a\\nb\\nc")\n', '["a", "b", "c"]\n'),
    ("splitlines_crlf", 'p splitlines("a\\r\\nb\\r\\n")\n', '["a", "b"]\n'),
    ("splitlines_empty", 'p splitlines("")\n', "[]\n"),
    ("splitlines_no_end", 'p splitlines("only")\n', '["only"]\n'),
    ("join_basic", 'p join(["a", "b", "c"], "-")\n', "a-b-c\n"),
    ("join_empty_list", 'p "[" + join([], "-") + "]"\n', "[]\n"),
    ("join_empty_sep", 'p join(["a", "b"], "")\n', "ab\n"),
    ("trim_mixed", 'p "[" + trim("  hi there  ") + "]"\n', "[hi there]\n"),
    ("trim_empty", 'p "[" + trim("") + "]"\n', "[]\n"),
    ("upper_lower", 'p upper("aBc"), lower("aBc")\n', "ABC abc\n"),
    ("upper_empty", 'p "[" + upper("") + "]"\n', "[]\n"),
    ("replace_hit", 'p replace("banana", "an", "AN")\n', "bANANa\n"),
    ("replace_miss", 'p replace("banana", "zz", "!")\n', "banana\n"),
    ("replace_empty_pattern", 'p replace("abc", "", "-")\n', "abc\n"),
    ("replace_drop", 'p replace("a-b-c", "-", "")\n', "abc\n"),
    ("contains_true", 'p contains("hello", "ell")\n', "true\n"),
    ("contains_false", 'p contains("hello", "zz")\n', "false\n"),
    ("contains_empty", 'p contains("hello", ""), contains("", "")\n', "true true\n"),
    ("starts_ends", 'p starts("hello", "he"), ends("hello", "lo")\n', "true true\n"),
    ("starts_longer", 'p starts("hi", "hello"), ends("hi", "hello")\n', "false false\n"),
    ("slice_mid", 'p slice("abcdef", 1, 4)\n', "bcd\n"),
    ("slice_past_end", 'p slice("abcdef", 0, 99)\n', "abcdef\n"),
    ("slice_reversed", 'p "[" + slice("abcdef", 4, 2) + "]"\n', "[]\n"),
    ("slice_negative", 'p slice("abcdef", -3, -1)\n', "de\n"),
    ("slice_empty_text", 'p "[" + slice("", 0, 3) + "]"\n', "[]\n"),
    ("find_hit", 'p find("banana", "na")\n', "2\n"),
    ("find_miss", 'p find("banana", "zz")\n', "-1\n"),
    ("find_empty", 'p find("abc", "")\n', "0\n"),
    ("index_hit", 'p index([5, 6, 7], 6)\n', "1\n"),
    ("index_miss", 'p index([5, 6, 7], 9)\n', "-1\n"),
    ("index_empty_list", 'p index([], 1)\n', "-1\n"),
    ("sort_numbers", 'p sort([3, 1, 2])\n', "[1, 2, 3]\n"),
    ("sort_text", 'p sort(["b", "a", "c"])\n', '["a", "b", "c"]\n'),
    ("sort_empty", 'p sort([])\n', "[]\n"),
    ("sort_one", 'p sort([7])\n', "[7]\n"),
    ("sort_by_key", 'p sort([{"n": 2, "t": "x"}, {"n": 1, "t": "y"}], fn (r) => r["n"])\n',
     "[{n: 1, t: y}, {n: 2, t: x}]\n"),
    ("sort_stable_key",
     'rows = [{"k": 2, "v": "a"}, {"k": 1, "v": "b"}, {"k": 2, "v": "c"}, {"k": 1, "v": "d"}]\n'
     's = sort(rows, fn (r) => r["k"])\n'
     'out = []\n'
     'for r in s push(out, r["v"])\n'
     'p join(out, "")\n', "bdac\n"),
    ("sort_stable_plain",
     'a = [3, 1, 3, 1, 2, 3, 1]\n'
     'p sort(a)\n', "[1, 1, 1, 2, 3, 3, 3]\n"),
    ("sort_stable_comparator",
     'rows = [{"k": 2, "v": "a"}, {"k": 1, "v": "b"}, {"k": 2, "v": "c"}]\n'
     's = sort(rows, fn (x, y) => x["k"] - y["k"])\n'
     'out = []\n'
     'for r in s push(out, r["v"])\n'
     'p join(out, "")\n', "bac\n"),
]


def run_one(src, name, tmpdir, args=()):
    path = os.path.join(tmpdir, name + ".kyre")
    with open(path, "w") as fh:
        fh.write(src)
    binary = kyrec.build(path)
    res = subprocess.run([binary] + list(args), capture_output=True, text=True, timeout=30)
    return res


def main():
    fails = []
    skipped = []
    total = 0
    for name, src, want in CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_one(src, name, td)
            except kyrec.KyreError as e:
                fails.append((name, "compile error: " + e.render()))
                continue
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    for name, src, needle in ERR_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, name + ".kyre")
            with open(path, "w") as fh:
                fh.write(src)
            try:
                kyrec.build(path)
                fails.append((name, "should have been a compile error"))
            except kyrec.KyreError as e:
                txt = e.render()
                if needle not in txt:
                    fails.append((name, "wrong error: " + txt))
                elif ":" not in txt:
                    fails.append((name, "error has no line number: " + txt))

    for name, files, want in MULTI_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            for fn, text in files.items():
                with open(os.path.join(td, fn), "w") as fh:
                    fh.write(text)
            try:
                binary = kyrec.build(os.path.join(td, "main.kyre"))
                res = subprocess.run([binary], capture_output=True, text=True, timeout=60)
            except kyrec.KyreError as e:
                fails.append((name, "compile error: " + e.render()))
                continue
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    for name, files, needle in MULTI_ERR_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            for fn, text in files.items():
                with open(os.path.join(td, fn), "w") as fh:
                    fh.write(text)
            try:
                kyrec.build(os.path.join(td, "main.kyre"))
                fails.append((name, "should have been a compile error"))
            except kyrec.KyreError as e:
                if needle not in e.render():
                    fails.append((name, "wrong error: " + e.render()))

    for name, src, needle, line in RUN_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_one(src, name, td)
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.returncode == 0:
                fails.append((name, "should have stopped with an error"))
            elif line is None:
                if needle not in res.stderr:
                    fails.append((name, "wrong error: " + res.stderr.strip()))
            elif "line %d" % line not in res.stderr:
                fails.append((name, "error does not name line %d: %s" % (line, res.stderr.strip())))

    for name, src, args, want in ARG_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_one(src, name, td, args)
            except kyrec.KyreError as e:
                fails.append((name, "compile error: " + e.render()))
                continue
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    for name, src, want in NET_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_one(src.replace("@@PORT@@", str(STUB_PORT)), name, td)
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    # the talk example, run against the stub
    total += 1
    with tempfile.TemporaryDirectory() as td:
        binary = kyrec.build(os.path.join(ROOT, "examples", "talk.kyre"))
        res = subprocess.run([binary, "http://127.0.0.1:%d/completion" % STUB_PORT, "hi"],
                             capture_output=True, text=True, timeout=60)
        if res.stdout != "stub reply to: hi\n":
            fails.append(("talk_example", "want %r, got %r" % ("stub reply to: hi\n", res.stdout)))

    total += 1
    with tempfile.TemporaryDirectory() as td:
        binary = kyrec.build(os.path.join(ROOT, "examples", "writeup.kyre"))
        e = dict(os.environ)
        e["OPENAI_API_KEY"] = "test-key"
        e["KYRE_API_URL"] = "http://127.0.0.1:%d/v1/chat/completions" % STUB_PORT
        e["KYRE_OUT_DIR"] = td
        res = subprocess.run([binary, "a test question"], capture_output=True,
                             text=True, timeout=60, env=e)
        made = [f for f in os.listdir(td) if f.startswith("answer-")]
        if not res.stdout.startswith("saved "):
            fails.append(("writeup_example", "want a saved line, got %r" % (res.stdout,)))
        elif len(made) != 1:
            fails.append(("writeup_example", "no answer file was made"))
        else:
            with open(os.path.join(td, made[0])) as fh:
                text = fh.read()
            if "a test question" not in text or "stub reply to" not in text:
                fails.append(("writeup_example", "the file says %r" % (text,)))

    # no key: the program must say so and make no file
    total += 1
    with tempfile.TemporaryDirectory() as td:
        binary = kyrec.build(os.path.join(ROOT, "examples", "writeup.kyre"))
        e = dict(os.environ)
        e.pop("OPENAI_API_KEY", None)
        e["KYRE_OUT_DIR"] = td
        res = subprocess.run([binary, "hi"], capture_output=True, text=True, timeout=60, env=e)
        if "no OPENAI_API_KEY" not in res.stdout or os.listdir(td):
            fails.append(("writeup_no_key", "got %r" % (res.stdout,)))

    for name, src, must, must_not in EMIT_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, name + ".kyre")
            with open(path, "w") as fh:
                fh.write(src)
            try:
                code = kyrec.compile_file(path)
            except kyrec.KyreError as e:
                fails.append((name, "compile error: " + e.render()))
                continue
            if must and must not in code:
                fails.append((name, "wanted %r in the C code" % must))
            if must_not and must_not in code:
                fails.append((name, "did not want %r in the C code" % must_not))

    for name, src, env, want in URL_CASES:
        total += 1
        if name.startswith("https") and not TLS_OK:
            skipped.append(name)
            continue
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_env(src, name, td, env)
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))

    import gzip as _gz
    for name, src, want in JOB_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            gzpath = os.path.join(td, "body.gz")
            with open(gzpath, "wb") as fh:
                fh.write(_gz.compress(b'{"gz": true, "n": 7}\n'))
            try:
                res = run_job(src, name, td, gzpath)
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    for name, src, want in TEXT_CASES:
        total += 1
        with tempfile.TemporaryDirectory() as td:
            try:
                res = run_one(src, name, td)
            except Exception as e:  # noqa: BLE001
                fails.append((name, "crashed: %r" % (e,)))
                continue
            if res.stdout != want:
                fails.append((name, "want %r, got %r" % (want, res.stdout)))
            elif res.returncode != 0:
                fails.append((name, "exit %d: %s" % (res.returncode, res.stderr)))

    for name, why in fails:
        print("FAIL %-28s %s" % (name, why))
    if skipped:
        print("skipped (no OpenSSL headers on this machine): " + ", ".join(skipped))
    print("\n%d tests, %d passed, %d failed" % (total, total - len(fails), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
