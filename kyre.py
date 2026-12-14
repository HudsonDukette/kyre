#!/usr/bin/env python3
# Kyre -- a coding language built for AI, by Hudson Dukette.
#
# This file is the whole compiler. It reads a .kyre file, checks it, turns it
# into C, asks the C compiler for a binary, and runs the binary.
#
#   kyre file.kyre          compile and run
#   kyre build file.kyre    compile to a binary
#   kyre check file.kyre    check only, no binary
#   kyre emit file.kyre     print the C code
#   kyre test               run the test suite
#
# Kyre is small on purpose. There is no garbage collector and no virtual
# machine: the C compiler does the heavy work.

import hashlib
import os
import re
import shutil
import sys
import subprocess

VERSION = "1.4.0"
HERE = os.path.dirname(os.path.realpath(__file__))
RT_DIR = os.path.join(HERE, "rt")
LIB_DIR = os.path.join(HERE, "lib")
CACHE_ROOT = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "kyre")

def pick_cc(recursive=False):
    """The C compiler to use. CC wins. Otherwise the order depends on what the
    program does: recursion builds faster with gcc, everything else with clang.
    Both orders come from timed runs, see docs/compare.md."""
    want = os.environ.get("CC")
    if want:
        return want
    for name in (CC_ORDER_FN if recursive else CC_ORDER):
        if shutil.which(name):
            return name
    return "cc"


# clang wins the loops and the maps; gcc wins recursion (fib 1.4x, ackermann
# 3.9x). Measured with python3 bench/run.py and the tables in docs/compare.md.
CC_ORDER = ["clang", "cc", "gcc"]
CC_ORDER_FN = ["gcc", "cc", "clang"]
CC = pick_cc()
# -O3 with the CPU tuning of the build machine, the same treatment Rust gets
# below. -fwrapv keeps whole numbers wrapping instead of undefined on overflow.
CFLAGS = ["-O3", "-march=native", "-fwrapv", "-std=gnu11", "-w"]


# ---------------------------------------------------------------- errors

class KyreError(Exception):
    def __init__(self, msg, line=None, file=None):
        super().__init__(msg)
        self.msg = msg
        self.line = line
        self.file = file

    def render(self):
        where = ""
        if self.file:
            where = self.file
            if self.line:
                where += ":%d" % self.line
            where += ": "
        elif self.line:
            where = "line %d: " % self.line
        return "kyre: error: %s%s" % (where, self.msg)


# ---------------------------------------------------------------- lexer

KEYWORDS = {
    "f", "if", "elif", "else", "while", "for", "in", "return", "break",
    "continue", "use", "and", "or", "not", "true", "false", "nil", "fn",
    "struct",
}
OPS2 = ("**", "//", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "..", "->", "=>")
OPS1 = "+-*/%<>=()[],:.{};"


def lex(src, fname):
    toks = []
    i, line, n = 0, 1, len(src)
    indents = [0]
    depth = 0
    htok = False
    while i < n:
        c = src[i]
        if c == "\n":
            if depth == 0 and htok:
                toks.append(("nl", None, line))
                htok = False
            line += 1
            i += 1
            if depth == 0:
                j = i
                col = 0
                while j < n and src[j] in " \t":
                    col += 4 if src[j] == "\t" else 1
                    j += 1
                if j < n and src[j] == "#":
                    while j < n and src[j] != "\n":
                        j += 1
                    i = j
                    continue
                if j >= n:
                    i = j
                    break
                if src[j] == "\n":
                    i = j
                    continue
                if col > indents[-1]:
                    indents.append(col)
                    toks.append(("indent", col, line))
                elif col < indents[-1]:
                    while len(indents) > 1 and col < indents[-1]:
                        indents.pop()
                        toks.append(("dedent", col, line))
                    if col != indents[-1]:
                        raise KyreError("this line does not line up with the code above", line, fname)
                i = j
                htok = False
            continue
        if c in " \t\r":
            i += 1
            continue
        if c == "#":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c == "'":
            # 'raw text': no escapes and no { } parts, so JSON and code sit in
            # a Kyre string as they are
            i += 1
            sline = line
            buf = []
            while True:
                if i >= n:
                    raise KyreError("this string never ends", sline, fname)
                ch = src[i]
                if ch == "'":
                    i += 1
                    break
                if ch == "\n":
                    line += 1
                buf.append(ch)
                i += 1
            toks.append(("str", [("lit", "".join(buf))], sline))
            htok = True
            continue
        if c == '"':
            parts = []
            buf = []
            i += 1
            sline = line
            while True:
                if i >= n:
                    raise KyreError("this string never ends", sline, fname)
                ch = src[i]
                if ch == '"':
                    i += 1
                    break
                if ch == "\\":
                    i += 1
                    if i >= n:
                        raise KyreError("this string never ends", sline, fname)
                    e = src[i]
                    if e == "n":
                        buf.append("\n")
                    elif e == "t":
                        buf.append("\t")
                    elif e == "r":
                        buf.append("\r")
                    elif e in '"\\{':
                        buf.append(e)
                    else:
                        raise KyreError("unknown escape \\%s in a string" % e, line, fname)
                    i += 1
                    continue
                if ch == "{":
                    if buf:
                        parts.append(("lit", "".join(buf)))
                        buf = []
                    j = i + 1
                    d = 1
                    while j < n and d > 0:
                        cj = src[j]
                        if cj == "\\":
                            j += 2
                            continue
                        if cj == "{":
                            d += 1
                        elif cj == "}":
                            d -= 1
                        elif cj == '"':
                            j += 1
                            while j < n and src[j] != '"':
                                j += 2 if src[j] == "\\" else 1
                        if d > 0:
                            j += 1
                    if d != 0:
                        raise KyreError("this { in a string never closes", sline, fname)
                    inner = src[i + 1:j].strip().replace('\\"', '"').replace("\\{", "{").replace("\\}", "}")
                    parts.append(("expr", inner, sline))
                    i = j + 1
                    continue
                if ch == "\n":
                    line += 1
                buf.append(ch)
                i += 1
            if buf:
                parts.append(("lit", "".join(buf)))
            toks.append(("str", parts, sline))
            htok = True
            continue
        if c.isdigit():
            j = i
            isf = False
            while j < n and src[j].isdigit():
                j += 1
            if j + 1 < n and src[j] == "." and src[j + 1].isdigit():
                isf = True
                j += 1
                while j < n and src[j].isdigit():
                    j += 1
            if j < n and src[j] in "eE":
                k = j + 1
                if k < n and src[k] in "+-":
                    k += 1
                if k < n and src[k].isdigit():
                    isf = True
                    j = k
                    while j < n and src[j].isdigit():
                        j += 1
            toks.append(("flt" if isf else "int", src[i:j], line))
            i = j
            htok = True
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            w = src[i:j]
            toks.append(("kw" if w in KEYWORDS else "name", w, line))
            i = j
            htok = True
            continue
        two = src[i:i + 2]
        if two in OPS2:
            toks.append(("op", two, line))
            i += 2
            htok = True
            continue
        if c in OPS1:
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth = max(0, depth - 1)
            toks.append(("op", c, line))
            i += 1
            htok = True
            continue
        raise KyreError("unexpected character %r" % c, line, fname)
    if htok:
        toks.append(("nl", None, line))
    while len(indents) > 1:
        indents.pop()
        toks.append(("dedent", 0, line))
    toks.append(("eof", None, line))
    return toks


# ---------------------------------------------------------------- parser
# Every node is a tuple. The line number is the last item of most nodes.

TYPE_WORDS = {
    "int": "int", "i": "int", "num": "int", "whole": "int",
    "float": "float", "f": "float", "dec": "float",
    "str": "dyn", "s": "dyn", "string": "dyn", "text": "dyn",
    "list": "dyn", "l": "dyn", "map": "dyn", "m": "dyn", "bool": "int",
    "b": "int", "any": "dyn", "dyn": "dyn", "nil": "dyn",
}
ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=")
CMP_OPS = ("==", "!=", "<", "<=", ">=", ">")


BUILTIN_NAMES = {
    "p", "write", "println", "pr", "len", "str", "int", "num", "float",
    "type", "ms", "split", "join", "upper", "lower", "trim", "sort",
    "reverse", "push", "pop", "keys", "vals", "has", "del", "sum",
    "min", "max", "abs", "sqrt", "floor", "ceil",     "list", "map", "input",
    "argv", "args", "argc", "filter", "err", "is_err", "errmsg", "read", "json_parse", "json_emit", "http_post", "http_get", "http_send",
    "append", "env", "gunzip", "now", "request",
    "splitlines", "replace", "contains", "starts", "ends", "slice", "find", "index",
}



class Parser:
    def __init__(self, toks, fname):
        self.t = toks
        self.i = 0
        self.fname = fname
        # names the file defines, so "name value" at the start of a line
        # can be read as a call
        self.after_block = False   # the last thing read ended with an indented block
        self.fns_seen = set()
        self.structs_seen = {}     # name -> [(field, type)]
        for j, tok in enumerate(toks):
            if tok[0] == "kw" and tok[1] == "f" and j + 1 < len(toks) and toks[j + 1][0] == "name":
                self.fns_seen.add(toks[j + 1][1])

    # -- helpers
    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else self.t[-1]

    def at(self, kind, val=None):
        tok = self.peek()
        return tok[0] == kind and (val is None or tok[1] == val)

    def next(self):
        tok = self.t[self.i]
        if tok[0] != "eof":
            self.i += 1
        return tok

    def accept(self, kind, val=None):
        if self.at(kind, val):
            return self.next()
        return None

    def expect(self, kind, val=None):
        if self.at(kind, val):
            return self.next()
        tok = self.peek()
        want = val if val else kind
        got = tok[1] if tok[1] is not None else tok[0]
        raise KyreError("expected %s, found %s" % (want, got), tok[2], self.fname)

    def endline(self):
        if self.accept("nl"):
            return
        if self.at("dedent") or self.at("eof"):
            return
        tok = self.peek()
        raise KyreError("unexpected %s at the end of this line" % (tok[1] if tok[1] is not None else tok[0]),
                        tok[2], self.fname)

    # -- program
    def program(self):
        uses = []
        stmts = []
        while not self.at("eof"):
            if self.at("nl") or self.at("dedent") or self.at("indent"):
                self.next()
                continue
            s = self.stmt()
            if s[0] == "use":
                uses.append(s)
            else:
                stmts.append(s)
        return uses, stmts

    def stmt(self):
        tok = self.peek()
        if tok[0] == "kw":
            v = tok[1]
            if v == "f":
                return self.func()
            if v == "if":
                return self.ifstmt()
            if v == "while":
                self.next()
                cond = self.expr()
                body = self.suite()
                return ("while", cond, body, tok[2])
            if v == "for":
                self.next()
                name = self.expect("name")[1]
                self.expect("kw", "in")
                it = self.expr()
                body = self.suite()
                return ("for", name, it, body, tok[2])
            if v == "struct":
                return self.struct_decl()
            if v == "return":
                self.next()
                if self.at("nl") or self.at("eof") or self.at("dedent"):
                    self.endline()
                    return ("return", None, tok[2])
                e = self.expr()
                self.endline()
                return ("return", e, tok[2])
            if v == "break":
                self.next()
                self.endline()
                return ("break", tok[2])
            if v == "continue":
                self.next()
                self.endline()
                return ("continue", tok[2])
            if v == "use":
                self.next()
                t = self.next()
                if t[0] not in ("name", "str"):
                    raise KyreError("use needs a module name", tok[2], self.fname)
                self.endline()
                return ("use", t[1], tok[2])
        return self.simple_stmt()

    def simple_stmt(self):
        """A call, an assignment, or a value on its own."""
        tok = self.peek()
        # "name value" or a bare name on its own line is a call when the name
        # is a function or a builtin.   p "hi"   p   shout("x")
        if tok[0] == "name" and (tok[1] in BUILTIN_NAMES or tok[1] in self.fns_seen):
            nxt = self.peek(1)
            is_assign = nxt[0] == "op" and nxt[1] in ASSIGN_OPS
            is_paren = nxt[0] == "op" and nxt[1] == "("
            if not is_assign and not is_paren:
                self.next()
                args = []
                if not (self.at("nl") or self.at("eof") or self.at("dedent")):
                    args.append(self.expr())
                    while self.accept("op", ","):
                        args.append(self.expr())
                if not self.after_block:
                    self.endline()
                return ("expr", ("call", tok[1], args, tok[2]), tok[2])
        return self.expr_stmt()

    def typeref(self):
        """A type word, or the name of a struct declared above this line."""
        tok = self.peek()
        if tok[0] != "name":
            raise KyreError("expected a type here", tok[2], self.fname)
        self.next()
        if tok[1] in TYPE_WORDS:
            return TYPE_WORDS[tok[1]]
        if tok[1] in self.structs_seen:
            return "obj:" + tok[1]
        raise KyreError("unknown type %r (use int, float, str, list, map, any or a struct)" % tok[1],
                        tok[2], self.fname)

    def struct_decl(self):
        """struct Point" and one "name: type" line for each field below it."""
        line = self.next()[2]
        name = self.expect("name")[1]
        if name in self.structs_seen:
            raise KyreError("struct %r is made twice" % name, line, self.fname)
        self.endline()
        if not self.at("indent"):
            raise KyreError("a struct needs a field on the lines below it", line, self.fname)
        self.next()
        fields = []
        while not self.at("dedent") and not self.at("eof"):
            if self.at("nl"):
                self.next()
                continue
            fn_tok = self.expect("name")
            self.expect("op", ":")
            ft = self.typeref()
            for other, _t in fields:
                if other == fn_tok[1]:
                    raise KyreError("field %r is in %s twice" % (fn_tok[1], name), fn_tok[2], self.fname)
            fields.append((fn_tok[1], ft))
            while self.at("nl"):
                self.next()
        self.accept("dedent")
        if not fields:
            raise KyreError("a struct needs at least one field", line, self.fname)
        self.structs_seen[name] = fields
        return ("struct", name, fields, line)

    def func(self):
        line = self.next()[2]
        name = self.expect("name")[1]
        self.expect("op", "(")
        params = []
        if not self.at("op", ")"):
            while True:
                pn = self.expect("name")[1]
                pt = None
                if self.accept("op", ":"):
                    pt = self.typeref()
                params.append((pn, pt))
                if not self.accept("op", ","):
                    break
        self.expect("op", ")")
        ret = None
        if self.accept("op", "->"):
            ret = self.typeref()
        body = self.suite()
        return ("func", name, params, body, line, ret)

    def lambda_expr(self):
        """fn (x) => x * 2      or      fn (x) and an indented body below."""
        line = self.next()[2]
        self.expect("op", "(")
        params = []
        if not self.at("op", ")"):
            while True:
                pn = self.expect("name")[1]
                pt = None
                if self.accept("op", ":"):
                    pt = self.typeref()
                params.append((pn, pt))
                if not self.accept("op", ","):
                    break
        self.expect("op", ")")
        if self.accept("op", "=>"):
            return ("lambda", params, [("expr", self.expr(), line)], line)
        body = self.suite()
        self.after_block = True
        return ("lambda", params, body, line)

    def ifstmt(self):
        line = self.next()[2]
        branches = []
        cond = self.expr()
        branches.append((cond, self.suite()))
        while self.at("kw", "elif"):
            self.next()
            c = self.expr()
            branches.append((c, self.suite()))
        els = None
        if self.at("kw", "else"):
            self.next()
            els = self.suite()
        return ("if", branches, els, line)

    def suite(self):
        if self.at("nl"):
            self.next()
            if not self.at("indent"):
                raise KyreError("expected an indented block", self.peek()[2], self.fname)
            self.next()
            body = []
            while not self.at("dedent") and not self.at("eof"):
                if self.at("nl"):
                    self.next()
                    continue
                body.append(self.stmt())
            self.accept("dedent")
            if not body:
                raise KyreError("this block is empty", self.peek()[2], self.fname)
            return body
        if self.at("indent"):
            self.next()
            body = []
            while not self.at("dedent") and not self.at("eof"):
                if self.at("nl"):
                    self.next()
                    continue
                body.append(self.stmt())
            self.accept("dedent")
            return body
        return [self.inline_stmt()]

    def inline_stmt(self):
        tok = self.peek()
        if tok[0] == "kw":
            # for, while and if can stand on one line, so a nested block of one
            # statement stays on one line:  for k in 0..5 for i in 0..n s += i
            if tok[1] in ("for", "while", "if"):
                return self.stmt()
            if tok[1] == "return":
                self.next()
                if self.at("nl") or self.at("eof"):
                    self.endline()
                    return ("return", None, tok[2])
                e = self.expr()
                self.endline()
                return ("return", e, tok[2])
            if tok[1] == "break":
                self.next()
                self.endline()
                return ("break", tok[2])
            if tok[1] == "continue":
                self.next()
                self.endline()
                return ("continue", tok[2])
        return self.simple_stmt()

    def expr_stmt(self):
        line = self.peek()[2]
        self.after_block = False
        e = self.expr()
        if self.at("op") and self.peek()[1] in ASSIGN_OPS:
            op = self.next()[1]
            if e[0] not in ("name", "index", "field"):
                raise KyreError("the left side of = must be a name, an item or a field", line, self.fname)
            rhs = self.expr()
            if not self.after_block:
                self.endline()
            return ("assign", e, op, rhs, line)
        if not self.after_block:
            self.endline()
        return ("expr", e, line)

    # -- expressions
    def else_ahead(self):
        """True when an else follows on this line, so a later if is the ternary
        kind.  x = 1 if c else 2   but   for i in 0..9 if c write i"""
        j = self.i + 1
        while j < len(self.t):
            k, v = self.t[j][0], self.t[j][1]
            if k in ("nl", "eof", "dedent"):
                return False
            if k == "kw" and v == "else":
                return True
            j += 1
        return False

    def expr(self):
        e = self.or_expr()
        if self.at("kw", "if") and self.else_ahead():
            line = self.next()[2]
            c = self.or_expr()
            self.expect("kw", "else")
            b = self.expr()
            return ("tern", e, c, b, line)
        return e

    def or_expr(self):
        line = self.peek()[2]
        a = self.and_expr()
        while self.at("kw", "or"):
            self.next()
            a = ("or", a, self.and_expr(), line)
        return a

    def and_expr(self):
        line = self.peek()[2]
        a = self.not_expr()
        while self.at("kw", "and"):
            self.next()
            a = ("and", a, self.not_expr(), line)
        return a

    def not_expr(self):
        if self.at("kw", "not"):
            line = self.next()[2]
            return ("not", self.not_expr(), line)
        return self.cmp_expr()

    def cmp_expr(self):
        line = self.peek()[2]
        a = self.range_expr()
        while (self.at("op") and self.peek()[1] in CMP_OPS) or self.at("kw", "in"):
            op = self.next()[1]
            b = self.range_expr()
            a = ("cmp", op, a, b, line)
        return a

    def range_expr(self):
        line = self.peek()[2]
        a = self.add_expr()
        if self.at("op", ".."):
            self.next()
            return ("range", a, self.add_expr(), line)
        return a

    def add_expr(self):
        line = self.peek()[2]
        a = self.mul_expr()
        while self.at("op") and self.peek()[1] in ("+", "-"):
            op = self.next()[1]
            a = ("bin", op, a, self.mul_expr(), line)
        return a

    def mul_expr(self):
        line = self.peek()[2]
        a = self.pow_expr()
        while self.at("op") and self.peek()[1] in ("*", "/", "//", "%"):
            op = self.next()[1]
            a = ("bin", op, a, self.pow_expr(), line)
        return a

    def pow_expr(self):
        line = self.peek()[2]
        a = self.unary()
        if self.at("op", "**"):
            self.next()
            return ("bin", "**", a, self.unary(), line)
        return a

    def unary(self):
        if self.at("op", "-"):
            line = self.next()[2]
            return ("neg", self.unary(), line)
        if self.at("op", "+"):
            self.next()
            return self.unary()
        return self.postfix()

    def postfix(self):
        e = self.atom()
        while True:
            if self.at("op", "."):
                line = self.next()[2]
                nm = self.expect("name")
                e = ("field", e, nm[1], line)
            elif self.at("op", "("):
                line = e[-1]
                self.next()
                args = []
                if not self.at("op", ")"):
                    while True:
                        args.append(self.expr())
                        if not self.accept("op", ","):
                            break
                self.expect("op", ")")
                if e[0] == "name":
                    e = ("call", e[1], args, line)
                else:
                    e = ("callv", e, args, line)
            elif self.at("op", "["):
                line = e[-1]
                self.next()
                lo = self.add_expr()
                if self.at("op", ".."):
                    self.next()
                    hi = self.expr()
                    self.expect("op", "]")
                    e = ("slice", e, lo, hi, line)
                else:
                    self.expect("op", "]")
                    e = ("index", e, lo, line)
            else:
                return e

    def atom(self):
        tok = self.peek()
        if tok[0] == "int":
            self.next()
            return ("num", int(tok[1]), False, tok[2])
        if tok[0] == "flt":
            self.next()
            return ("num", float(tok[1]), True, tok[2])
        if tok[0] == "str":
            self.next()
            parts = []
            for kind, val in [(p[0], p[1]) for p in tok[1]]:
                if kind == "lit":
                    parts.append(("lit", val))
                else:
                    sub = Parser(lex(val if val.strip() else "nil", self.fname), self.fname)
                    while sub.at("nl") or sub.at("indent") or sub.at("dedent"):
                        sub.next()
                    e = sub.expr()
                    while sub.at("nl") or sub.at("dedent") or sub.at("eof"):
                        if sub.at("eof"):
                            break
                        sub.next()
                    if not sub.at("eof"):
                        raise KyreError("cannot read the { } part of this string", tok[2], self.fname)
                    parts.append(("expr", e))
            return ("str", parts, tok[2])
        if tok[0] == "name":
            self.next()
            return ("name", tok[1], tok[2])
        if tok[0] == "kw":
            if tok[1] == "true":
                self.next()
                return ("bool", 1, tok[2])
            if tok[1] == "false":
                self.next()
                return ("bool", 0, tok[2])
            if tok[1] == "nil":
                self.next()
                return ("nil", tok[2])
            if tok[1] == "not":
                self.next()
                return ("not", self.not_expr(), tok[2])
            if tok[1] == "fn":
                return self.lambda_expr()
        if tok[0] == "op":
            if tok[1] == "(":
                self.next()
                e = self.expr()
                self.expect("op", ")")
                return e
            if tok[1] == "[":
                self.next()
                items = []
                while not self.at("op", "]"):
                    items.append(self.expr())
                    if not self.accept("op", ","):
                        break
                    while self.at("nl"):
                        self.next()
                self.expect("op", "]")
                return ("list", items, tok[2])
            if tok[1] == "{":
                self.next()
                pairs = []
                while not self.at("op", "}"):
                    k = self.expr()
                    self.expect("op", ":")
                    v = self.expr()
                    pairs.append((k, v))
                    if not self.accept("op", ","):
                        break
                    while self.at("nl"):
                        self.next()
                self.expect("op", "}")
                return ("map", pairs, tok[2])
        got = tok[1] if tok[1] is not None else tok[0]
        raise KyreError("expected a value, found %s" % got, tok[2], self.fname)


# ---------------------------------------------------------------- types
# Kyre is dynamic. The type pass below only finds the variables that always
# hold a whole number or a float, so those become machine words in C. When the
# pass is not sure, the variable stays KVal and every use is checked at run
# time. A wrong guess can never change what a program does.

INT, FLT, BOOL, DYN = "int", "float", "bool", "dyn"


def is_num(t):
    return t in (INT, FLT, BOOL)


def num_kind(t):
    """int, float, or None when the value is not a number."""
    if t == FLT:
        return FLT
    if t in (INT, BOOL):
        return INT
    return None


def is_obj(t):
    """True when the type is a struct of the program."""
    return isinstance(t, str) and t.startswith("obj:")


def obj_kind(t):
    return t[4:]


def ctype(t):
    return CTYPE.get(t or DYN, "KVal")


def zero(t):
    return ZERO.get(t or DYN, "kx_nil()")


def list_elem(t):
    """The kind of the values inside a list of one kind of struct, else dyn."""
    if isinstance(t, str) and t.startswith("list:obj:"):
        return t[5:]
    return DYN


def join_t(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a == b:
        return a
    if is_num(a) and is_num(b):
        return FLT if FLT in (a, b) else INT
    return DYN


BUILTIN_RET = {
    "p": DYN, "write": DYN, "println": DYN, "pr": DYN,
    "len": INT, "str": DYN, "int": INT, "num": FLT, "float": FLT,
    "type": DYN, "ms": FLT,
    "split": DYN, "join": DYN, "upper": DYN, "lower": DYN, "trim": DYN,
    "sort": DYN, "reverse": DYN, "push": DYN, "pop": DYN,
    "keys": DYN, "vals": DYN, "has": BOOL, "del": DYN,
    "sum": DYN, "min": DYN, "max": DYN, "abs": DYN,
    "sqrt": FLT, "floor": INT, "ceil": INT,
    "list": DYN, "map": DYN, "input": DYN, "in": INT, "filter": DYN,
    "argv": DYN, "args": DYN, "argc": INT,
    "err": DYN, "is_err": BOOL, "errmsg": DYN, "read": DYN,
    "json_parse": DYN, "json_emit": DYN, "http_post": DYN, "http_get": DYN, "http_send": DYN, "append": DYN, "env": DYN, "gunzip": DYN, "now": FLT, "request": DYN,
    "splitlines": DYN, "replace": DYN, "contains": BOOL, "starts": BOOL, "ends": BOOL,
    "slice": DYN, "find": INT, "index": INT,
}


def field_read_on(node, name):
    """The first name.f in a piece of code: (field, line), or None."""
    if isinstance(node, tuple):
        if (node and node[0] == "field" and isinstance(node[1], tuple)
                and node[1][0] == "name" and node[1][1] == name):
            return (node[2], node[3])
        for x in node[1:]:
            r = field_read_on(x, name)
            if r is not None:
                return r
    elif isinstance(node, list):
        for x in node:
            r = field_read_on(x, name)
            if r is not None:
                return r
    return None


class Program:
    def __init__(self, main_file, uses, stmts, modules=None):
        self.main_file = main_file
        self.uses = uses
        self.stmts = stmts
        self.modules = modules or {}

    def module_functions(self):
        """Every function from every imported file, each one only once."""
        seen = set()
        out = []

        def walk(p):
            for sub in p.modules.values():
                walk(sub)
                for f in sub.local_funcs:
                    if id(f) not in seen:
                        seen.add(id(f))
                        out.append(f)

        walk(self)
        return out

    def split(self):
        self.local_funcs = []
        self.structs = {}
        self.top = []
        for s in self.stmts:
            if s[0] == "func":
                self.local_funcs.append(s)
            elif s[0] == "struct":
                self.structs[s[1]] = s[2]
            else:
                self.top.append(s)


class Checker:
    """Works out the type of every variable and every function result."""

    def __init__(self, prog):
        self.prog = prog
        self.fns = {}
        for f in prog.module_functions():
            if f[1] in self.fns:
                raise KyreError("function %r is defined twice by two imported files" % f[1], f[4], prog.main_file)
            self.fns[f[1]] = f
        for f in prog.local_funcs:
            # a function in this file wins over an imported one with the same name
            self.fns[f[1]] = f
        self.psig = {}
        self.rsig = {}
        for name, f in self.fns.items():
            ann = tuple(p[1] for p in f[2])
            self.psig[name] = list(ann)
            self.rsig[name] = f[5] if len(f) > 5 else None
        self.gtypes = {}
        self.module_consts = {}
        self.structs = dict(getattr(prog, "structs", {}))
        for sub in prog.modules.values():
            self.structs.update(getattr(sub, "structs", {}))

    def run(self):
        for _ in range(8):
            before = (dict(self.psig), dict(self.rsig))
            self.gtypes = {}
            self.top_env = dict(self.gtypes)
            self.analyze(self.prog.top, self.top_env, None)
            self.gtypes = dict(self.top_env)
            for name, f in self.fns.items():
                env = {}
                for i, (pn, pt) in enumerate(f[2]):
                    t = pt if pt else self.psig[name][i]
                    env[pn] = t if t else DYN
                self.cur_fn = name
                self.analyze(f[3], env, name)
            after = (dict(self.psig), dict(self.rsig))
            if before == after:
                break
        return self

    # env: name -> type. None value means "not known yet".
    def analyze(self, body, env, fn, tail=False):
        for _ in range(2):
            for i, s in enumerate(body):
                self.a_stmt(s, env, fn, tail and i == len(body) - 1)

    def note(self, env, name, t):
        env[name] = join_t(env.get(name), t if t is not None else DYN)

    def a_stmt(self, s, env, fn, is_tail=False):
        k = s[0]
        if k == "assign":
            tgt, op, rhs = s[1], s[2], s[3]
            t = self.a_expr(rhs, env, fn)
            if tgt[0] == "field":
                self.a_expr(tgt, env, fn)
            elif tgt[0] == "name":
                n = tgt[1]
                if op != "=":
                    t = join_t(env.get(n), t)
                    if env.get(n) is None:
                        t = t if t is not None else DYN
                self.note(env, n, t)
            else:
                self.a_expr(tgt[1], env, fn)
                self.a_expr(tgt[2], env, fn)
        elif k == "expr":
            t = self.a_expr(s[1], env, fn)
            if is_tail and fn:
                # the last value in a function is the result of the function
                self.rsig[fn] = join_t(self.rsig[fn], t if t is not None else DYN) if self.rsig[fn] else (t or DYN)
        elif k == "return":
            t = self.a_expr(s[1], env, fn) if s[1] is not None else None
            if fn:
                self.rsig[fn] = join_t(self.rsig[fn], t if t is not None else DYN) if self.rsig[fn] else t
        elif k == "if":
            for c, b in s[1]:
                self.a_expr(c, env, fn)
                self.analyze(b, env, fn, tail=is_tail)
            if s[2]:
                self.analyze(s[2], env, fn, tail=is_tail)
        elif k == "while":
            self.a_expr(s[1], env, fn)
            self.analyze(s[2], env, fn)
        elif k == "for":
            it = s[2]
            t = "dyn"
            if it[0] == "range":
                ta = self.a_expr(it[1], env, fn)
                tb = self.a_expr(it[2], env, fn)
                t = INT if (ta == INT and tb == INT) else DYN
            else:
                # for p in points: the list says what p is. A list of records
                # of one struct gives p that struct, so p.x is a plain read.
                tt = self.a_expr(it, env, fn)
                t = list_elem(tt)
                if not is_obj(t):
                    bad = field_read_on(s[3], s[1])
                    if bad is not None:
                        raise KyreError(
                            "the kind of the value in this list is not known, so %s.%s on line %d "
                            "cannot be a plain field read. Make the list from records of one struct, "
                            "for example %s = [Point(1, 2), Point(3, 4)], or push records of one "
                            "struct into it." % (s[1], bad[0], bad[1],
                                                  it[1] if it[0] == "name" else "points"),
                            bad[1], self.prog.main_file)
            self.note(env, s[1], t)
            self.analyze(s[3], env, fn)

    def a_expr(self, e, env, fn):
        k = e[0]
        if k == "num":
            return FLT if e[2] else INT
        if k == "bool":
            return BOOL
        if k == "nil":
            return None
        if k == "str":
            for p in e[1]:
                if p[0] == "expr":
                    self.a_expr(p[1], env, fn)
            return DYN
        if k == "field":
            t = self.a_expr(e[1], env, fn)
            if not is_obj(t):
                raise KyreError("this value has no field %r: give the name a struct type" % e[2],
                                e[3], self.prog.main_file)
            for fnm, ft in self.structs.get(obj_kind(t)) or ():
                if fnm == e[2]:
                    return ft
            raise KyreError("%s has no field %r" % (obj_kind(t), e[2]), e[3], self.prog.main_file)
        if k == "name":
            if e[1] in env:
                return env[e[1]]
            if e[1] in self.gtypes:
                return self.gtypes[e[1]]
            if e[1] in self.fns:
                return DYN      # a function of this program, used as a value
            raise KyreError("unknown name %r" % e[1], e[2], self.prog.main_file)
        if k == "bin":
            ta = self.a_expr(e[2], env, fn)
            tb = self.a_expr(e[3], env, fn)
            op = e[1]
            if op == "**":
                return DYN
            if op in ("+", "-", "*") and ta == INT and tb == INT:
                return INT
            if op in ("+", "-", "*") and is_num(ta) and is_num(tb):
                return FLT
            if op == "/" and is_num(ta) and is_num(tb):
                return FLT
            if op in ("//", "%") and ta == INT and tb == INT:
                return INT
            return DYN
        if k == "tern":
            ta = self.a_expr(e[1], env, fn)
            self.a_expr(e[2], env, fn)
            tb = self.a_expr(e[3], env, fn)
            return join_t(ta, tb)
        if k == "neg":
            t = self.a_expr(e[1], env, fn)
            return t if is_num(t) else DYN
        if k == "cmp":
            self.a_expr(e[2], env, fn)
            self.a_expr(e[3], env, fn)
            return BOOL
        if k == "and" or k == "or":
            self.a_expr(e[1], env, fn)
            self.a_expr(e[2], env, fn)
            return BOOL
        if k == "not":
            self.a_expr(e[1], env, fn)
            return BOOL
        if k == "lambda":
            env2 = dict(env)
            for pn, pt in e[1]:
                env2[pn] = pt if pt else DYN
            self.analyze(e[2], env2, fn)
            return DYN
        if k == "call":
            name = e[1]
            argts = [self.a_expr(a, env, fn) for a in e[2]]
            # push(points, Point(1, 2)) says what the list holds from here on
            if (name == "push" and len(e[2]) == 2 and e[2][0][0] == "name"
                    and is_obj(argts[1])):
                n0 = e[2][0][1]
                want = "list:" + argts[1]
                cur = env.get(n0)
                if cur is None or cur == DYN or cur == "list":
                    env[n0] = want
                elif cur != want:
                    env[n0] = DYN
            if name not in self.fns and name not in BUILTIN_RET and (name in env or name in self.gtypes):
                # a name that holds a function value
                return DYN
            if name in self.fns:
                sig = self.psig[name]
                for i, t in enumerate(argts):
                    if i < len(sig) and t is not None:
                        sig[i] = join_t(sig[i], t)
                want = len(self.fns[name][2])
                if len(e[2]) != want:
                    raise KyreError("%s needs %d value%s, you gave %d" %
                                    (name, want, "" if want == 1 else "s", len(e[2])), e[3], self.prog.main_file)
                r = self.rsig.get(name)
                return r if r is not None else None
            if name in self.structs:
                fields = self.structs[name]
                if len(e[2]) != len(fields):
                    raise KyreError("%s takes %d value%s, you gave %d" %
                                    (name, len(fields), "" if len(fields) == 1 else "s", len(e[2])),
                                    e[3], self.prog.main_file)
                return "obj:" + name
            if name in BUILTIN_RET:
                if name in ("p", "write", "println", "pr"):
                    return None
                return BUILTIN_RET[name]
            raise KyreError("unknown function %r" % name, e[3], self.prog.main_file)
        if k == "callv":
            self.a_expr(e[1], env, fn)
            for a in e[2]:
                self.a_expr(a, env, fn)
            return DYN
        if k == "index":
            t = self.a_expr(e[1], env, fn)
            self.a_expr(e[2], env, fn)
            return list_elem(t)
        if k == "slice":
            self.a_expr(e[1], env, fn)
            self.a_expr(e[2], env, fn)
            self.a_expr(e[3], env, fn)
            return DYN
        if k == "range":
            self.a_expr(e[1], env, fn)
            self.a_expr(e[2], env, fn)
            return DYN
        if k == "list":
            ts = [self.a_expr(x, env, fn) for x in e[1]]
            # a list of one kind of struct keeps that kind, so l[0].x reads a
            # field straight away
            if not ts:
                return DYN
            first = ts[0]
            if is_obj(first) and all(t == first for t in ts):
                return "list:" + first
            return DYN
        if k == "map":
            for a, b in e[1]:
                self.a_expr(a, env, fn)
                self.a_expr(b, env, fn)
            return DYN
        return DYN


# ---------------------------------------------------------------- codegen

def concat_spine(e):
    """The parts of "a + b + c", walking the left side only, so the meaning
    stays the same. None unless the leftmost part is sure to be text."""
    parts = []
    while e[0] == "bin" and e[1] == "+":
        parts.append(e[3])
        e = e[2]
    parts.append(e)
    parts.reverse()
    if len(parts) < 2:
        return None
    # Text is sure when it starts the chain ("a" + x + y) or when there are
    # two parts and the second is text (x + "a"). Any other shape could hold
    # numbers that must add up first, so it stays as it is.
    if parts[0][0] == "str":
        return parts
    if len(parts) == 2 and parts[1][0] == "str":
        return parts
    return None


def str_pieces(e):
    """The parts of "a{x}b" as separate values, so they can be added in one
    call instead of building the whole piece first."""
    out = []
    for p in e[1]:
        if p[0] == "lit":
            out.append(("str", [[p], e[2]]))
        else:
            out.append(p[1])
    return out if len(out) > 1 else None


def walk_names(node, out):
    """Every name a piece of code mentions. A function value inside it has its
    own names, so the walk stops there."""
    if isinstance(node, tuple):
        if node and node[0] == "name":
            out.add(node[1])
            return
        if node and node[0] == "lambda":
            return
        for x in node:
            walk_names(x, out)
    elif isinstance(node, list):
        for x in node:
            walk_names(x, out)


def assigned_names(node, out):
    """Every name a piece of code gives a new value to."""
    if isinstance(node, tuple):
        if node and node[0] == "assign" and node[1][0] == "name":
            out.add(node[1][1])
        if node and node[0] == "for":
            out.add(node[1])
        if node and node[0] == "lambda":
            return
        for x in node:
            assigned_names(x, out)
    elif isinstance(node, list):
        for x in node:
            assigned_names(x, out)


def cstr(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif 32 <= o < 127:
            out.append(ch)
        else:
            out.append("".join("\\%03o" % b for b in ch.encode("utf-8")))
    out.append('"')
    return "".join(out)


CTYPE = {INT: "long long", FLT: "double", BOOL: "long long", DYN: "KVal"}
ZERO = {INT: "0", FLT: "0.0", BOOL: "0", DYN: "kx_nil()"}


# ------------------------------------------------------------ range analysis
# A small proof that keeps the sign fixup off the hot path. Kyre's `%` and
# `//` follow the sign of the right side, as Python's do, so the C code needs a
# fixup after them. When the left side is proved to be zero or more and the
# right side is proved to be one or more, C's own operator gives the same
# answer, so the compiler writes the plain operator with no fixup and no zero
# check.
#
# The proof reads a lowest value for an expression. It holds while values stay
# inside a 64-bit signed integer, which is what a program without overflow
# does; a sum or a product that could wrap is not proved.

INT64_MAX = (1 << 63) - 1
INT64_MIN = -(1 << 63)


def lo_bound(e, lo):
    """A value e can never be less than, or None when there is no proof."""
    k = e[0]
    if k == "num":
        return e[1] if not e[2] else None
    if k == "name":
        return lo.get(e[1])
    if k == "bin":
        op = e[1]
        if op == "+":
            a = lo_bound(e[2], lo)
            b = lo_bound(e[3], lo)
            if a is None or b is None:
                return None
            s = a + b
            return s if INT64_MIN <= s <= INT64_MAX else None
        if op == "*":
            a = lo_bound(e[2], lo)
            b = lo_bound(e[3], lo)
            if a is None or b is None or a < 0 or b < 0:
                return None
            p = a * b
            return p if p <= INT64_MAX else None
        if op == "%":
            # a floored modulo by a positive number keeps the sign of the
            # right side, so the answer is never less than zero
            d = e[3]
            if d[0] == "num" and not d[2] and d[1] > 0:
                return 0
            b = lo_bound(d, lo)
            return 0 if b is not None and b >= 1 else None
        if op == "//":
            a = lo_bound(e[2], lo)
            b = lo_bound(e[3], lo)
            if a is not None and a >= 0 and b is not None and b >= 1:
                return 0
            return None
        return None
    if k == "call" and e[1] == "len":
        return 0
    return None


def assigned_in(body):
    """Every name the code in body may give a new value to."""
    out = set()

    def walk(b):
        for s in b:
            k = s[0]
            if k == "assign" and s[1][0] == "name":
                out.add(s[1][1])
            elif k == "if":
                for _c, bb in s[1]:
                    walk(bb)
                if s[2]:
                    walk(s[2])
            elif k == "while":
                walk(s[2])
            elif k == "for":
                out.add(s[1])
                walk(s[3])

    walk(body)
    return out


def keep_bound(entry, end):
    """The bound a name keeps across a loop: the entry bound if the end of the
    body still holds it, else None."""
    if entry is None or end is None:
        return None
    return entry if end >= entry else None


SAFE_ARG_FUNCS = {"p", "write", "len", "str", "int", "float", "upper", "lower",
                  "trim", "is_err", "errmsg"}


def count_name(node, name):
    """How many times one name is mentioned in a piece of code."""
    n = [0]
    if isinstance(node, tuple):
        if node and node[0] == "name":
            if node[1] == name:
                n[0] += 1
            return n[0]
        if node and node[0] == "lambda":
            return 0
        for x in node:
            n[0] += count_name(x, name)
    elif isinstance(node, list):
        for x in node:
            n[0] += count_name(x, name)
    return n[0]


def count_all(node, out):
    """How often every name is mentioned, over the whole program."""
    if isinstance(node, tuple):
        if node and node[0] == "name":
            out[node[1]] = out.get(node[1], 0) + 1
        for x in node:
            count_all(x, out)
    elif isinstance(node, list):
        for x in node:
            count_all(x, out)


def safe_use(node, priv, inside=False):
    """True when every mention of a private name is a read that cannot keep it:
    the target of its own assignment, an argument of a plain printer or a size
    call, or a part of a string that is made out of it."""
    if not isinstance(node, (tuple, list)):
        return True
    if isinstance(node, tuple):
        if not node:
            return True
        if node[0] == "name":
            return node[1] not in priv
        if node[0] == "lambda":
            names = set()
            walk_names(node, names)
            return not (names & priv)
        if node[0] == "assign" and node[1] and node[1][0] == "name" and node[1][1] in priv:
            if node[3] and node[3][0] == "name" and node[3][1] in priv and node[3][1] != node[1][1]:
                return False      # t = s puts the same bytes under two names
            return safe_use(node[3], priv, True)
        if node[0] == "call" and node[1] in SAFE_ARG_FUNCS:
            return True
        for x in node:
            if not safe_use(x, priv, inside):
                return False
        return True
    for x in node:
        if not safe_use(x, priv, inside):
            return False
    return True


def drop_names(body, loop_name, global_counts):
    """Names this loop body builds that nothing else can reach."""
    made = set()
    assigned_names(body, made)
    out = []
    for n in sorted(made):
        if n == loop_name:
            continue
        if global_counts.get(n, 0) != count_name(body, n):
            continue
        out.append(n)
    return [n for n in out if safe_use(body, set(out))]

def walk_bounds(body, lo=None):
    """For each statement in body: the lowest values known just before it runs,
    and the lowest values known after the whole body."""
    lo = dict(lo or {})
    states = {}
    for s in body:
        states[id(s)] = dict(lo)
        k = s[0]
        if k == "assign" and s[1][0] == "name":
            name, op = s[1][1], s[2]
            nxt = dict(lo)
            if op == "=":
                nxt[name] = lo_bound(s[3], lo)
            elif op == "+=":
                a = lo.get(name)
                b = lo_bound(s[3], lo)
                nxt[name] = None if a is None or b is None else a + b
            else:
                nxt[name] = None
            lo = nxt
        elif k == "if":
            branches = [b for _c, b in s[1]] + ([s[2]] if s[2] else [])
            for b in branches:
                states.update(walk_bounds(b, lo)[0])
            nxt = dict(lo)
            for b in branches:
                for n in assigned_in(b):
                    nxt[n] = None
            lo = nxt
        elif k == "while":
            states.update(walk_bounds(s[2], lo)[0])
            nxt = dict(lo)
            for n in assigned_in(s[2]):
                nxt[n] = None
            lo = nxt
        elif k == "for":
            start = s[2]
            entry = dict(lo)
            entry[s[1]] = (lo_bound(start[1], lo) if start[0] == "range"
                           else None)
            cur = dict(entry)
            sub, after = walk_bounds(s[3], cur)
            for _ in range(6):
                nxt = {n: keep_bound(cur[n], after.get(n)) for n in cur}
                if nxt == cur:
                    break
                cur = nxt
                sub, after = walk_bounds(s[3], cur)
            states.update(sub)
            lo = dict(cur)
            lo[s[1]] = None
    return states, lo


class Gen:
    def __init__(self, prog, checker):
        self.prog = prog
        self.ck = checker
        self.out = []
        self.ind = 0
        self.tmpn = 0
        self.cur_types = {}
        self.cur_fn = None
        self.in_main = False
        self.lams = []          # function values found while writing the code
        self.lam_caps = {}      # name -> place in the values it took along
        self.lam_ctype = {}
        self.fnrefs = []        # program functions used as a value
        self.bounds = {}        # statement -> lowest values known there
        self.lo = {}            # lowest values known at the statement in hand
        self.gcounts = {}       # name -> how often this function says it
        self.tls = False        # the program asked for a URL, so it may need OpenSSL

    # -- output
    def line(self, s=""):
        self.out.append("  " * self.ind + s)

    def tmp(self):
        self.tmpn += 1
        return "_t%d" % self.tmpn

    # -- names
    def vname(self, name, line):
        if name in self.lam_caps:
            return "self->env[%d]" % self.lam_caps[name]
        if self.in_main:
            if name in self.ck.gtypes:
                return "g_" + name
            raise KyreError("unknown name %r" % name, line, self.prog.main_file)
        if name in self.cur_types:
            return "v_" + name
        if name in self.ck.gtypes:
            return "g_" + name
        raise KyreError("unknown name %r" % name, line, self.prog.main_file)

    def vtype(self, name):
        if name in self.lam_ctype:
            return self.lam_ctype[name]
        if not self.in_main and name in self.cur_types:
            return self.cur_types[name]
        return self.ck.gtypes.get(name, DYN)

    # -- coercion
    def coerce(self, code, ft, tt, line):
        ft = ft or DYN
        tt = tt or DYN
        if ft == tt:
            return code
        if is_obj(ft) or is_obj(tt):
            # a struct is a value at the C level, so nothing to convert
            return code
        if tt == INT:
            if ft in (FLT, BOOL):
                return "(long long)(%s)" % code
            return "kx_as_int(%s, %d)" % (code, line)
        if tt == BOOL:
            if ft in (INT, BOOL):
                return "((%s) != 0)" % code
            if ft == FLT:
                return "((%s) != 0.0)" % code
            return "kx_truth(%s)" % code
        if tt == FLT:
            if ft in (INT, BOOL):
                return "(double)(%s)" % code
            return "kx_as_flt(%s, %d)" % (code, line)
        if ft == INT:
            return "kx_int(%s)" % code
        if ft == BOOL:
            return "kx_bool(%s)" % code
        if ft == FLT:
            return "kx_flt(%s)" % code
        return code

    def as_dyn(self, code, t, line):
        return self.coerce(code, t, DYN, line)

    def cond_int(self, e):
        """A C value that is true or false, with no boxing where possible."""
        k = e[0]
        if k == "cmp":
            op = e[1]
            if op == "in":
                cc, tc = self.gen(e[2])
                cn, tn = self.gen(e[3])
                return "kx_truth(kx_has_key(%s, %s, %d))" % (
                    self.as_dyn(cn, tn, e[4]), self.as_dyn(cc, tc, e[4]), e[4])
            ca, ta = self.gen(e[2])
            cb, tb = self.gen(e[3])
            if ta == INT and tb == INT:
                return "((%s) %s (%s))" % (ca, op, cb)
            if is_num(ta) and is_num(tb):
                return "((%s) %s (%s))" % (self.coerce(ca, ta, FLT, e[4]), op,
                                          self.coerce(cb, tb, FLT, e[4]))
            fn = {"==": "kx_eq", "!=": "kx_ne", "<": "kx_lt", "<=": "kx_le",
                  ">": "kx_gt", ">=": "kx_ge"}[op]
            return "%s(%s, %s)" % (fn, self.as_dyn(ca, ta, e[4]), self.as_dyn(cb, tb, e[4]))
        if k == "and":
            return "((%s) && (%s))" % (self.cond_int(e[1]), self.cond_int(e[2]))
        if k == "or":
            return "((%s) || (%s))" % (self.cond_int(e[1]), self.cond_int(e[2]))
        if k == "not":
            return "(!(%s))" % self.cond_int(e[1])
        c, t = self.gen(e)
        if t in (INT, BOOL):
            return "((%s) != 0)" % c
        if t == FLT:
            return "((%s) != 0.0)" % c
        return "kx_truth(%s)" % c

    def cond(self, e):
        return "(%s)" % self.cond_int(e)

    # -- arithmetic used by both expressions and +=
    def arith(self, op, ca, ta, cb, tb, line):
        ta = ta or DYN
        tb = tb or DYN
        ka, kb = num_kind(ta), num_kind(tb)
        if ka and kb:
            if op in ("+", "-", "*"):
                if ka == FLT or kb == FLT:
                    return "(%s %s %s)" % (self.coerce(ca, ta, FLT, line), op,
                                           self.coerce(cb, tb, FLT, line)), FLT
                return "((%s) %s (%s))" % (ca, op, cb), INT
            if op == "/" and ka == INT and kb == INT:
                return "kx_fdiv_i(%s, %s, %d)" % (ca, cb, line), FLT
            if op == "/":
                return "kx_fdiv_d(%s, %s, %d)" % (
                    self.coerce(ca, ta, FLT, line), self.coerce(cb, tb, FLT, line), line), FLT
            if op == "//" and ka == INT and kb == INT:
                return "kx_idiv_i(%s, %s, %d)" % (ca, cb, line), INT
            if op == "%" and ka == INT and kb == INT:
                return "kx_imod_i(%s, %s, %d)" % (ca, cb, line), INT
        da = self.as_dyn(ca, ta, line)
        db = self.as_dyn(cb, tb, line)
        fn = {"+": "kx_add", "-": "kx_sub", "*": "kx_mul", "/": "kx_div",
              "//": "kx_idiv", "%": "kx_mod", "**": "kx_pow"}[op]
        return "%s(%s, %s, %d)" % (fn, da, db, line), DYN

    # -- statements
    def gen_block(self, body):
        self.ind += 1
        for s in body:
            self.gen_stmt(s)
        self.ind -= 1

    def gen_stmt(self, s):
        self.lo = self.bounds.get(id(s), {})
        k = s[0]
        if k == "expr":
            c, t = self.gen(s[1])
            self.line("%s;" % c)
        elif k == "assign":
            self.gen_assign(s[1], s[2], s[3], s[4])
        elif k == "return":
            self.gen_return(s)
        elif k == "break":
            self.line("break;")
        elif k == "continue":
            self.line("continue;")
        elif k == "if":
            first = True
            for cond, body in s[1]:
                cc = self.cond(cond)
                self.line(("if (%s) {" if first else "} else if (%s) {") % cc)
                first = False
                self.gen_block(body)
            if s[2] is not None:
                self.line("} else {")
                self.gen_block(s[2])
            self.line("}")
        elif k == "while":
            self.line("while (%s) {" % self.cond(s[1]))
            self.gen_block(s[2])
            self.line("}")
        elif k == "for":
            self.gen_for(s)
        elif k == "func":
            pass
        else:
            raise KyreError("cannot compile %r" % (k,), None, self.prog.main_file)

    def rtype(self):
        if self.in_main:
            return DYN
        t = self.ck.rsig.get(self.cur_fn)
        return t if t else DYN

    def gen_return(self, s):
        rt = self.rtype()
        if s[1] is None:
            self.line("return %s;" % ("kx_nil()" if rt == DYN else zero(rt)))
            return
        c, t = self.gen(s[1])
        self.line("return %s;" % self.coerce(c, t, rt, s[2]))

    def count_idiom(self, tgt, op, rhs):
        """c[k] = (c[k] if has(c, k) else 0) + 1 -- counting in a map. The
        three map calls become one walk. Returns the base value, or None."""
        if op != "=" or tgt[0] != "index":
            return None
        if rhs[0] != "bin" or rhs[1] != "+":
            return None
        one = rhs[3]
        if not (one[0] == "num" and not one[2] and one[1] == 1):
            return None
        t = rhs[2]
        if t[0] != "tern":
            return None
        yes, cond, no = t[1], t[2], t[3]
        if not (cond[0] == "call" and cond[1] == "has" and len(cond[2]) == 2):
            return None
        if cond[2][0] != tgt[1] or cond[2][1] != tgt[2]:
            return None
        if yes[0] != "index" or yes[1] != tgt[1] or yes[2] != tgt[2]:
            return None
        if not (no[0] == "num" and not no[2]):
            return None
        return no[1]

    def gen_assign(self, tgt, op, rhs, line):
        base = self.count_idiom(tgt, op, rhs)
        if base is not None:
            co, to = self.gen(tgt[1])
            ci, ti = self.gen(tgt[2])
            self.line("kx_map_bump(%s, %s, %dLL, %d);" %
                      (self.as_dyn(co, to, line), self.as_dyn(ci, ti, line), base, line))
            return
        cr, tr = self.gen(rhs)
        if tgt[0] == "name":
            name = tgt[1]
            v = self.vname(name, line)
            lt = self.vtype(name)
            if op == "+=" and lt not in (INT, FLT, BOOL):
                # t += a + b joins the parts in one go: no temporary string
                parts = str_pieces(rhs) if rhs[0] == "str" and len(rhs[1]) > 1 else concat_spine(rhs)
                if parts is not None:
                    dyn = []
                    for p in parts:
                        c, t = self.gen(p)
                        dyn.append(self.as_dyn(c, t, line))
                    if len(dyn) == 2:
                        self.line("%s = kx_app2(%s, %s, %s);" % (v, v, dyn[0], dyn[1]))
                    else:
                        self.line("%s = kx_app(%s, %d, %s);" %
                                 (v, v, len(dyn), ", ".join(dyn)))
                    return
            code = self.coerce(cr, tr, lt, line)
            if op == "=":
                self.line("%s = %s;" % (v, code))
            else:
                ac, at = self.arith(op[0], v, lt, code, tr, line)
                self.line("%s = %s;" % (v, self.coerce(ac, at, lt, line)))
            return
        # field assignment: p.x = value
        if tgt[0] == "field":
            co, to = self.gen(tgt[1])
            if not is_obj(to):
                raise KyreError("this value has no field %r: give the name a struct type" % tgt[2],
                                line, self.prog.main_file)
            kind = obj_kind(to)
            ft = self.field_type(kind, tgt[2], line)
            slot = "((S_%s *)(%s).u.o)->f_%s" % (kind, co, tgt[2])
            if op == "=":
                self.line("%s = %s;" % (slot, self.coerce(cr, tr, ft, line)))
            else:
                ac, at = self.arith(op[0], slot, ft, cr, tr, line)
                self.line("%s = %s;" % (slot, self.coerce(ac, at, ft, line)))
            return
        # item assignment: obj[i] = value
        co, to = self.gen(tgt[1])
        ci, ti = self.gen(tgt[2])
        vo = self.tmp()
        vi = self.tmp()
        self.line("{")
        self.ind += 1
        self.line("KVal %s = %s;" % (vo, self.as_dyn(co, to, line)))
        self.line("KVal %s = %s;" % (vi, self.as_dyn(ci, ti, line)))
        if op == "=":
            self.line("kx_index_set(%s, %s, %s, %d);" % (vo, vi, self.as_dyn(cr, tr, line), line))
        else:
            self.line("kx_index_set(%s, %s, %s, %d);" % (
                vo, vi,
                self.as_dyn(self.arith(op[0],
                                       "kx_index(%s, %s, %d)" % (vo, vi, line), DYN,
                                       cr, tr, line)[0], DYN, line),
                line))
        self.ind -= 1
        self.line("}")

    def field_type(self, kind, name, line):
        for fnm, ft in self.ck.structs.get(kind) or ():
            if fnm == name:
                return ft
        raise KyreError("%s has no field %r" % (kind, name), line, self.prog.main_file)

    def gen_field(self, e):
        """p.x is a plain C read of a field at a fixed offset."""
        co, to = self.gen(e[1])
        if not is_obj(to):
            raise KyreError("this value has no field %r: give the name a struct type" % e[2],
                            e[3], self.prog.main_file)
        kind = obj_kind(to)
        ft = self.field_type(kind, e[2], e[3])
        acc = "((S_%s *)%%s.u.o)->f_%s" % (kind, e[2])
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|self->env\[[0-9]+\]", co or ""):
            return acc % co, ft
        t = self.tmp()
        return "({ KVal %s = %s; %s; })" % (t, co, acc % t), ft

    def gen_structs(self):
        """The C for every struct: a plain C struct, a kind, a constructor and
        the code that turns one into text."""
        if not self.ck.structs:
            return
        for name, fields in self.ck.structs.items():
            mem = ["const KKind *k"] + ["%s f_%s" % (ctype(ft), fn) for fn, ft in fields]
            self.line("typedef struct { %s; } S_%s;" % ("; ".join(mem), name))
        self.line("")
        for name, fields in self.ck.structs.items():
            self.line("static KStr u_show_%s(void *o);" % name)
            self.line('static const KKind kk_%s = {"%s", u_show_%s};' % (name, name, name))
            ps = ", ".join("%s f_%s" % (ctype(ft), fn) for fn, ft in fields)
            self.line("static KVal c_%s(%s) {" % (name, ps))
            self.ind += 1
            self.line("S_%s *o = (S_%s *)kx_alloc(sizeof(S_%s));" % (name, name, name))
            self.line("o->k = &kk_%s;" % name)
            for fn, ft in fields:
                self.line("o->f_%s = f_%s;" % (fn, fn))
            self.line("return kx_obj_val(o);")
            self.ind -= 1
            self.line("}")
        for name, fields in self.ck.structs.items():
            self.line("static KStr u_show_%s(void *p) {" % name)
            self.ind += 1
            self.line("S_%s *o = (S_%s *)p;" % (name, name))
            parts = ['KX_LIT("%s(")' % name]
            for i, (fn, ft) in enumerate(fields):
                if i:
                    parts.append('KX_LIT(", ")')
                parts.append('KX_LIT("%s=")' % fn)
                if ft in (INT, BOOL):
                    parts.append("kx_int(o->f_%s)" % fn)
                elif ft == FLT:
                    parts.append("kx_flt(o->f_%s)" % fn)
                else:
                    parts.append("o->f_%s" % fn)
            parts.append('KX_LIT(")")')
            self.line("return kx_str_of_val(kx_concat(%d, %s));" % (len(parts), ", ".join(parts)))
            self.ind -= 1
            self.line("}")
        self.line("")

    def drop_here(self, body, loop_name):
        """Strings this loop body builds and drops, so each turn can hand its
        memory back. Names that can reach anything outside the loop are left
        alone."""
        if os.environ.get("KYRE_NO_DROP"):
            return []
        out = []
        for n in drop_names(body, loop_name, getattr(self, "scope_counts", {})):
            if self.vtype(n) in ("str", DYN):
                out.append(n)
        return out

    def gen_for(self, s):
        name, it, body, line = s[1], s[2], s[3], s[4]
        v = self.vname(name, line)
        vt = self.vtype(name)
        if it[0] == "range":
            ca, ta = self.gen(it[1])
            cb, tb = self.gen(it[2])
            if ta == INT and tb == INT:
                iv = self.tmp()
                self.line("for (long long %s = %s; %s < %s; %s++) {" % (iv, ca, iv, cb, iv))
                self.ind += 1
                self.line("%s %s = %s;" % (ctype(vt), v, self.coerce(iv, INT, vt, line)))
                drops = self.drop_here(body, name)
                for st in body:
                    self.gen_stmt(st)
                for d in drops:
                    self.line("kx_drop(&%s);" % self.vname(d, line))
                self.ind -= 1
                self.line("}")
                return
        # for w in split(t): walk the string and hand out parts. Building the
        # whole list first costs one value per word for nothing.
        if it[0] == "call" and it[1] == "split" and len(it[2]) in (1, 2):
            ca, ta = self.gen(it[2][0])
            if len(it[2]) == 2:
                cb, tb = self.gen(it[2][1])
            else:
                cb, tb = 'KX_LIT("")', DYN
            sv, sepv, iv, wv = self.tmp(), self.tmp(), self.tmp(), self.tmp()
            self.line("{")
            self.ind += 1
            self.line("KVal %s = %s;" % (sv, self.as_dyn(ca, ta, line)))
            self.line("KVal %s = %s;" % (sepv, self.as_dyn(cb, tb, line)))
            self.line("KSplit %s = kx_split_iter(%s, %s, %d);" % (iv, sv, sepv, line))
            self.line("KVal %s;" % wv)
            self.line("while (kx_split_next(&%s, &%s)) {" % (iv, wv))
            self.ind += 1
            self.line("%s %s = %s;" % (ctype(vt), v, self.coerce(wv, DYN, vt, line)))
            drops = self.drop_here(body, name)
            for st in body:
                self.gen_stmt(st)
            for d in drops:
                self.line("kx_drop(&%s);" % self.vname(d, line))
            self.ind -= 1
            self.line("}")
            self.ind -= 1
            self.line("}")
            return
        cv, tv = self.gen(it)
        lst = self.tmp()
        ix = self.tmp()
        self.line("{")
        self.ind += 1
        self.line("KVal %s = kx_iter_list(%s, %d);" % (lst, self.as_dyn(cv, tv, line), line))
        self.line("for (long long %s = 0; %s < %s.u.l->n; %s++) {" % (ix, ix, lst, ix))
        self.ind += 1
        self.line("%s %s = %s;" % (ctype(vt), v, self.coerce("%s.u.l->a[%s]" % (lst, ix), DYN, vt, line)))
        drops = self.drop_here(body, name)
        for st in body:
            self.gen_stmt(st)
        for d in drops:
            self.line("kx_drop(&%s);" % self.vname(d, line))
        self.ind -= 1
        self.line("}")
        self.ind -= 1
        self.line("}")

    # -- expressions
    def gen(self, e):
        k = e[0]
        if k == "num":
            if e[2]:
                return "%.17g" % e[1], FLT
            return "%dLL" % e[1], INT
        if k == "bool":
            return ("1LL" if e[1] else "0LL"), BOOL
        if k == "nil":
            return "kx_nil()", DYN
        if k == "str":
            parts = e[1]
            if not parts:
                return "KX_LIT(\"\")", DYN
            if len(parts) == 1 and parts[0][0] == "lit":
                return "KX_LIT(%s)" % cstr(parts[0][1]), DYN
            if all(p[0] == "lit" for p in parts):
                return "KX_LIT(%s)" % cstr("".join(p[1] for p in parts)), DYN
            args = []
            for p in parts:
                if p[0] == "lit":
                    args.append("KX_LIT(%s)" % cstr(p[1]))
                else:
                    c, t = self.gen(p[1])
                    args.append(self.as_dyn(c, t, e[2]))
            return "kx_concat(%d, %s)" % (len(args), ", ".join(args)), DYN
        if k == "name":
            n = e[1]
            # A function of this program used as a value. Its C wrapper is the
            # same pointer every time, so this costs nothing at run time.
            if (n in self.ck.fns and n not in self.cur_types
                    and n not in self.lam_caps and n not in self.ck.gtypes):
                if n not in self.fnrefs:
                    self.fnrefs.append(n)
                return "kx_fn_ref(&k_fn_%s)" % n, DYN
            return self.vname(n, e[2]), self.vtype(n)
        if k == "field":
            return self.gen_field(e)
        if k == "lambda":
            return self.gen_lambda(e)
        if k == "bin":
            ca, ta = self.gen(e[2])
            cb, tb = self.gen(e[3])
            if e[1] in ("%", "//") and ta == INT and tb == INT:
                a = lo_bound(e[2], self.lo)
                b = lo_bound(e[3], self.lo)
                if a is not None and a >= 0 and b is not None and b >= 1:
                    # the fixup can never fire, so leave it out
                    op = "%" if e[1] == "%" else "/"
                    return "((%s) %s (%s))" % (ca, op, cb), INT
            return self.arith(e[1], ca, ta, cb, tb, e[4])
        if k == "neg":
            c, t = self.gen(e[1])
            if t == INT:
                return "(-(%s))" % c, INT
            if t == FLT:
                return "(-(%s))" % c, FLT
            return "kx_neg(%s, %d)" % (c, e[2]), DYN
        if k in ("cmp", "and", "or", "not"):
            return self.cond_int(e), BOOL
        if k == "tern":
            ca, ta = self.gen(e[1])
            cc = self.cond(e[2])
            cb, tb = self.gen(e[3])
            t = join_t(ta, tb)
            if t in (INT, BOOL):
                return "((%s) ? (%s) : (%s))" % (
                    cc, self.coerce(ca, ta, INT, e[4]), self.coerce(cb, tb, INT, e[4])), INT
            if t == FLT:
                return "((%s) ? (%s) : (%s))" % (
                    cc, self.coerce(ca, ta, FLT, e[4]), self.coerce(cb, tb, FLT, e[4])), FLT
            return "((%s) ? (%s) : (%s))" % (
                cc, self.as_dyn(ca, ta, e[4]), self.as_dyn(cb, tb, e[4])), DYN
        if k == "index":
            co, to = self.gen(e[1])
            ci, ti = self.gen(e[2])
            return ("kx_index(%s, %s, %d)" % (self.as_dyn(co, to, e[3]), self.as_dyn(ci, ti, e[3]), e[3]),
                    list_elem(to))
        if k == "slice":
            co, to = self.gen(e[1])
            ca, ta = self.gen(e[2])
            cb, tb = self.gen(e[3])
            return "kx_slice(%s, %s, %s, %d)" % (
                self.as_dyn(co, to, e[4]),
                self.coerce(ca, ta or DYN, INT, e[4]),
                self.coerce(cb, tb or DYN, INT, e[4]), e[4]), DYN
        if k == "range":
            ca, ta = self.gen(e[1])
            cb, tb = self.gen(e[2])
            return "kx_range(%s, %s, %d)" % (
                self.coerce(ca, ta or DYN, INT, e[3]),
                self.coerce(cb, tb or DYN, INT, e[3]), e[3]), DYN
        if k == "list":
            if not e[1]:
                return "kx_list_of(0)", DYN
            items = []
            for x in e[1]:
                c, t = self.gen(x)
                items.append(self.as_dyn(c, t, e[2]))
            return "kx_list_of(%d, %s)" % (len(items), ", ".join(items)), DYN
        if k == "map":
            if not e[1]:
                return "kx_map_of(0)", DYN
            args = []
            for a, b in e[1]:
                ca, ta = self.gen(a)
                cb, tb = self.gen(b)
                args.append(self.as_dyn(ca, ta, e[2]))
                args.append(self.as_dyn(cb, tb, e[2]))
            return "kx_map_of(%d, %s)" % (len(e[1]), ", ".join(args)), DYN
        if k == "call":
            return self.gen_call(e)
        if k == "callv":
            cf, tf = self.gen(e[1])
            args = []
            for a in e[2]:
                c, t = self.gen(a)
                args.append(self.as_dyn(c, t, e[3]))
            fn = self.as_dyn(cf, tf, e[3])
            if args:
                return ("kx_call(%s, %d, (KVal[]){%s}, %d)" %
                        (fn, len(args), ", ".join(args), e[3]), DYN)
            return "kx_call(%s, 0, 0, %d)" % (fn, e[3]), DYN
        raise KyreError("cannot compile this value", e[-1] if isinstance(e[-1], int) else None,
                        self.prog.main_file)

    def gen_call(self, e):
        name = e[1]
        line = e[3]
        args = []
        types = []
        for a in e[2]:
            c, t = self.gen(a)
            args.append(c)
            types.append(t)
        if name in self.ck.structs:
            fields = self.ck.structs[name]
            if len(args) != len(fields):
                raise KyreError("%s takes %d value%s, you gave %d"
                                % (name, len(fields), "" if len(fields) == 1 else "s", len(args)),
                                line, self.prog.main_file)
            vals = [self.coerce(args[i], types[i], ft, line) for i, (_fnm, ft) in enumerate(fields)]
            return "c_%s(%s)" % (name, ", ".join(vals)), "obj:" + name
        if name in self.ck.fns:
            fn = self.ck.fns[name]
            want = [t if t else (self.ck.psig[name][i] if i < len(self.ck.psig[name]) else DYN)
                    for i, (pn, t) in enumerate(fn[2])]
            call_args = [self.coerce(args[i], types[i] or DYN, want[i] or DYN, line)
                         for i in range(len(args))]
            rt = self.ck.rsig.get(name) or DYN
            return "u_%s(%s)" % (name, ", ".join(call_args)), rt
        d = [self.as_dyn(args[i], types[i] or DYN, line) for i in range(len(args))]
        if name in self.cur_types or name in self.ck.gtypes:
            # a name that holds a function value
            v = self.vname(name, line)
            if d:
                return ("kx_call(%s, %d, (KVal[]){%s}, %d)" % (v, len(d), ", ".join(d), line), DYN)
            return "kx_call(%s, 0, 0, %d)" % (v, line), DYN

        def need(n):
            if len(args) != n:
                raise KyreError("%s needs %d value%s, you gave %d" %
                                (name, n, "" if n == 1 else "s", len(args)), line, self.prog.main_file)

        if name in ("p", "println", "pr"):
            if not args:
                return "(kx_ln(), kx_nil())", DYN
            return "(kx_println(%d, %s), kx_nil())" % (len(d), ", ".join(d)), DYN
        if name == "write" and len(d) == 2:
            # two values: a path and the text to save there. One value stays
            # "print it with no line end", which is what write always did.
            return "kx_write_file(%s, %s, 0, %d)" % (d[0], d[1], line), DYN
        if name == "write":
            return "(kx_write(%d, %s), kx_nil())" % (len(d), ", ".join(d)), DYN
        if name == "len":
            need(1)
            return "kx_len_i(%s, %d)" % (d[0], line), INT
        if name == "str":
            need(1)
            return "kx_str_val(%s)" % d[0], DYN
        if name == "int":
            need(1)
            return "kx_int_i(%s, %d)" % (d[0], line), INT
        if name in ("num", "float"):
            need(1)
            return "kx_flt_d(%s, %d)" % (d[0], line), FLT
        if name == "type":
            need(1)
            return "kx_type(%s)" % d[0], DYN
        if name == "err":
            need(1)
            return "kx_err(%s, %d)" % (d[0], line), DYN
        if name == "is_err":
            need(1)
            return "kx_is_err(%s)" % d[0], BOOL
        if name == "errmsg":
            need(1)
            return "kx_errmsg(%s)" % d[0], DYN
        if name == "read":
            need(1)
            return "kx_read(%s, %d)" % (d[0], line), DYN
        if name == "json_parse":
            need(1)
            return "kx_json_parse(%s, %d)" % (d[0], line), DYN
        if name == "json_emit":
            need(1)
            return "kx_json_emit(%s, %d)" % (d[0], line), DYN
        if name == "http_post":
            # host, port, path, body and an optional timeout in milliseconds
            if len(d) not in (4, 5):
                raise CompileError(line, "http_post takes 4 or 5 arguments: host, port, path, body, milliseconds")
            if len(d) == 4:
                return "kx_http_post(%s, %s, %s, %s, kx_int(5000), %d)" % (d[0], d[1], d[2], d[3], line), DYN
            return "kx_http_post(%s, %s, %s, %s, %s, %d)" % (d[0], d[1], d[2], d[3], d[4], line), DYN
        if name == "append":
            need(2)
            return "kx_write_file(%s, %s, 1, %d)" % (d[0], d[1], line), DYN
        if name == "env":
            if len(d) == 1:
                return "kx_env(%s, kx_nil(), 0)" % d[0], DYN
            need(2)
            return "kx_env(%s, %s, 1)" % (d[0], d[1]), DYN
        if name == "gunzip":
            need(1)
            return "kx_gunzip(%s, %d)" % (d[0], line), DYN
        if name == "now":
            need(0)
            return "kx_now_secs()", FLT
        if name == "request":
            if len(d) not in (4, 5):
                raise CompileError(line, "request takes a method, a URL, a body, a map of headers, and a wait if you want one")
            self.tls = True
            if len(d) == 4:
                return "kx_http_request(%s, %s, %s, %s, kx_nil(), %d)" % (d[0], d[1], d[2], d[3], line), DYN
            return "kx_http_request(%s, %s, %s, %s, %s, %d)" % (d[0], d[1], d[2], d[3], d[4], line), DYN
        if name == "http_get":
            if len(d) not in (1, 2):
                raise CompileError(line, "http_get takes a URL, and a wait in milliseconds if you want one")
            self.tls = True
            if len(d) == 1:
                return "kx_http_get(%s, kx_nil(), %d)" % (d[0], line), DYN
            return "kx_http_get(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "http_send":
            if len(d) not in (3, 4):
                raise CompileError(line, "http_send takes a method, a URL, a body, and a wait in milliseconds if you want one")
            self.tls = True
            if len(d) == 3:
                return "kx_http_send(%s, %s, %s, kx_nil(), %d)" % (d[0], d[1], d[2], line), DYN
            return "kx_http_send(%s, %s, %s, %s, %d)" % (d[0], d[1], d[2], d[3], line), DYN
        if name == "ms":
            need(0)
            return "kx_ms()", FLT
        if name in ("argv", "args"):
            need(0)
            return "kx_argv_list()", DYN
        if name == "argc":
            need(0)
            return "kx_argc_val()", INT
        if name == "split":
            if len(args) == 1:
                return "kx_split(%s, KX_LIT(\"\"), %d)" % (d[0], line), DYN
            need(2)
            return "kx_split(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "join":
            need(2)
            return "kx_join(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "upper":
            need(1)
            return "kx_upper(%s, %d)" % (d[0], line), DYN
        if name == "lower":
            need(1)
            return "kx_lower(%s, %d)" % (d[0], line), DYN
        if name == "trim":
            need(1)
            return "kx_trim(%s, %d)" % (d[0], line), DYN
        if name == "splitlines":
            need(1)
            return "kx_tx_splitlines(%s, %d)" % (d[0], line), DYN
        if name == "replace":
            need(3)
            return "kx_tx_replace(%s, %s, %s, %d)" % (d[0], d[1], d[2], line), DYN
        if name == "contains":
            need(2)
            return "kx_tx_contains(%s, %s)" % (d[0], d[1]), BOOL
        if name == "starts":
            need(2)
            return "kx_tx_starts(%s, %s)" % (d[0], d[1]), BOOL
        if name == "ends":
            need(2)
            return "kx_tx_ends(%s, %s)" % (d[0], d[1]), BOOL
        if name == "slice":
            need(3)
            return "kx_tx_slice(%s, %s, %s, %d)" % (d[0], d[1], d[2], line), DYN
        if name == "find":
            need(2)
            return "kx_tx_find(%s, %s)" % (d[0], d[1]), INT
        if name == "index":
            need(2)
            return "kx_tx_index(%s, %s, %d)" % (d[0], d[1], line), INT
        if name == "sort":
            if len(args) == 2:
                # sort(l, fn (x) => key) calls the function once per item and
                # sorts by what it gives back; two-argument functions compare
                second = e[2][1] if len(e[2]) > 1 else None
                if second and second[0] == "lambda" and len(second[1]) == 1:
                    return "kx_tx_sort_key(%s, %s, %d)" % (d[0], d[1], line), DYN
                return "kx_sort_by(%s, %s, %d)" % (d[0], d[1], line), DYN
            need(1)
            return "kx_sort(%s, %d)" % (d[0], line), DYN
        if name == "reverse":
            need(1)
            return "kx_reverse(%s, %d)" % (d[0], line), DYN
        if name == "push":
            need(2)
            return "kx_push(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "pop":
            need(1)
            return "kx_pop(%s, %d)" % (d[0], line), DYN
        if name == "keys":
            need(1)
            return "kx_keys(%s, %d)" % (d[0], line), DYN
        if name == "vals":
            need(1)
            return "kx_vals(%s, %d)" % (d[0], line), DYN
        if name == "has":
            need(2)
            return "kx_truth(kx_has(%s, %s, %d))" % (d[0], d[1], line), BOOL
        if name == "del":
            need(2)
            return "kx_del(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "sum":
            need(1)
            return "kx_sum(%s, %d)" % (d[0], line), DYN
        if name == "min":
            need(2)
            return "kx_min(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "max":
            need(2)
            return "kx_max(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "abs":
            need(1)
            return "kx_abs(%s, %d)" % (d[0], line), DYN
        if name == "sqrt":
            need(1)
            return "kx_sqrt_f(%s, %d)" % (d[0], line), FLT
        if name == "floor":
            need(1)
            return "kx_floor_i(%s, %d)" % (d[0], line), INT
        if name == "ceil":
            need(1)
            return "kx_ceil_i(%s, %d)" % (d[0], line), INT
        if name == "list":
            return "kx_list_of(%d, %s)" % (len(d), ", ".join(d) if d else ""), DYN
        if name == "map" and len(d) == 2:
            # a map with one key and one value, unless the second value is a
            # function: then it is a list and its results
            return "kx_map2(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "filter" and len(d) == 2:
            return "kx_list_filter(%s, %s, %d)" % (d[0], d[1], line), DYN
        if name == "map":
            return "kx_map_of(%d, %s)" % (len(d), ", ".join(d) if d else ""), DYN
        if name == "input":
            return "kx_input(%s)" % (d[0] if d else "kx_nil()"), DYN
        raise KyreError("unknown function %r" % name, line, self.prog.main_file)

    # -- whole program
    def run(self):
        for _name, f in self.ck.fns.items():
            self.bounds.update(walk_bounds(f[3])[0])
        self.bounds.update(walk_bounds(self.prog.top)[0])
        self.line('#include "kyrert.h"')
        self.line("")
        self.gen_structs()
        for g, t in self.ck.gtypes.items():
            self.line("static %s g_%s;" % (ctype(t), g))
        if self.ck.gtypes:
            self.line("")
        for name, f in self.ck.fns.items():
            rt = self.ck.rsig.get(name) or DYN
            ps = []
            for i, (pn, pt) in enumerate(f[2]):
                t = pt if pt else (self.ck.psig[name][i] if i < len(self.ck.psig[name]) else DYN)
                ps.append("%s v_%s" % (ctype(t or DYN), pn))
            self.line("static %s u_%s(%s);" % (ctype(rt), name, ", ".join(ps)))
        if self.ck.fns:
            self.line("")
        for name, f in self.ck.fns.items():
            self.gen_func(name, f)
            self.line("")
        self.gen_main()
        # Function values found while writing all of the above. Their bodies go
        # last, and their names are announced right under the include line.
        saved = (self.out, self.ind, self.cur_types, self.cur_fn, self.in_main,
                 self.lam_caps, self.lam_ctype)
        self.out = []
        i = 0
        while i < len(self.lams):
            self.gen_lambda_body(self.lams[i])
            i += 1
        lam_out = self.out
        (self.out, self.ind, self.cur_types, self.cur_fn, self.in_main,
         self.lam_caps, self.lam_ctype) = saved
        if self.lams:
            protos = ["static KVal %s(KFn *self, long long argc, KVal *argv);" % l[0]
                      for l in self.lams]
            self.out[2:2] = protos + [""]
        self.out.extend(lam_out)
        if self.tls:
            self.out[0:0] = ["#define KX_NEEDS_TLS 1"]
        self.out.extend(self.gen_fnrefs())
        if self.fnrefs:
            heads = []
            for n in self.fnrefs:
                heads.append("static KVal u_%s_ref(KFn *self, long long argc, KVal *argv);" % n)
                heads.append("static KFn k_fn_%s;" % n)
            self.out[2:2] = heads + [""]
        return "\n".join(self.out) + "\n"

    def gen_fnrefs(self):
        """For each function of this program used as a value: a C function with
        the shape a function value has, which calls the real function straight
        and puts the answer back in a value."""
        out = []
        for n in self.fnrefs:
            f = self.ck.fns[n]
            rt = self.ck.rsig.get(n) or DYN
            ps = []
            for i, (pn, pt) in enumerate(f[2]):
                t = pt or (self.ck.psig[n][i] if i < len(self.ck.psig[n]) else DYN) or DYN
                ps.append(self.coerce("argv[%d]" % i, DYN, t, 0))
            call = "u_%s(%s)" % (n, ", ".join(ps))
            out.append("")
            out.append("static KFn k_fn_%s = {u_%s_ref, 0, 0};" % (n, n))
            out.append("static KVal u_%s_ref(KFn *self, long long argc, KVal *argv) {" % n)
            out.append("  (void)self;")
            np = len(f[2])
            out.append("  if (argc != %d) kx_die(0, \"%s takes %d value%s, you gave %%lld\", argc);"
                       % (np, n, np, "" if np == 1 else "s"))
            out.append("  return %s;" % self.as_dyn(call, rt, 0))
            out.append("}")
        return out

    def gen_lambda(self, e):
        """Make a function value. It keeps copies of the outside values it
        reads, taken now, so a later change to those values cannot reach in."""
        params, body, line = e[1], e[2], e[3]
        pnames = set(p[0] for p in params)
        used, made = set(), set()
        walk_names(body, used)
        assigned_names(body, made)
        outer = set()
        if not self.in_main:
            outer |= set(self.cur_types)
        outer |= set(self.lam_caps)
        caps = [n for n in sorted(used)
                if n in outer and n not in pnames and n not in made]
        name = "u_lam%d" % (len(self.lams) + 1)
        # what it takes along is kept as a plain value, whatever its type was
        self.lams.append((name, params, body, [(n, DYN) for n in caps]))
        if not caps:
            return "kx_mkfn_n(%s, 0, 0)" % name, DYN
        vals = ", ".join(self.as_dyn(self.vname(n, line), self.vtype(n), line) for n in caps)
        return "kx_mkfn_n(%s, %d, (KVal[]){%s})" % (name, len(caps), vals), DYN

    def gen_lambda_body(self, lam):
        name, params, body, caps = lam
        self.ind = 0
        self.in_main = False
        self.cur_fn = None
        self.lam_caps = {n: i for i, (n, t) in enumerate(caps)}
        self.lam_ctype = {n: t for n, t in caps}
        pnames = [p[0] for p in params]
        self.cur_types = {}
        for pn, pt in params:
            self.cur_types[pn] = pt if pt else DYN
        made = set()
        assigned_names(body, made)
        for n in sorted(made):
            if n not in self.cur_types and n not in self.lam_caps:
                self.cur_types[n] = DYN
        self.line("static KVal %s(KFn *self, long long argc, KVal *argv) {" % name)
        self.ind += 1
        self.line("(void)argc;")
        self.line("(void)self;")
        for i, (pn, pt) in enumerate(params):
            self.line("KVal v_%s = argv[%d];" % (pn, i))
        for n in self.cur_types:
            if n not in pnames:
                self.line("KVal v_%s = kx_nil();" % n)
        self.gen_body_tail(body, DYN)
        self.line("return kx_nil();")
        self.ind -= 1
        self.line("}")
        self.line("")

    def func_ret_ann(self, f):
        return f[5] if len(f) > 5 else None

    def gen_func(self, name, f):
        cur = self.ck
        env = {}
        ptypes = []
        pnames = [p[0] for p in f[2]]
        for i, (pn, pt) in enumerate(f[2]):
            t = pt if pt else (cur.psig[name][i] if i < len(cur.psig[name]) else None)
            t = t or DYN
            ptypes.append(t)
            env[pn] = t
        # Work out local types with the signatures held still, so the C
        # prototypes above always match the C below.
        saved_p, saved_r = dict(cur.psig), dict(cur.rsig)
        cur.analyze(f[3], env, name, tail=True)
        cur.psig, cur.rsig = saved_p, saved_r
        for i, pn in enumerate(pnames):
            env[pn] = ptypes[i]
        locals_t = {k: v for k, v in env.items() if k not in pnames}
        self.cur_types = env
        self.cur_fn = name
        self.in_main = False
        self.scope_counts = {}
        count_all(f[3], self.scope_counts)
        rt = self.rtype()
        ps = []
        for i, (pn, pt) in enumerate(f[2]):
            t = pt if pt else (cur.psig[name][i] if i < len(cur.psig[name]) else DYN)
            ps.append("%s v_%s" % (ctype(t or DYN), pn))
        self.line("static %s u_%s(%s) {" % (ctype(rt), name, ", ".join(ps)))
        self.ind += 1
        for k, t in locals_t.items():
            self.line("%s v_%s = %s;" % (ctype(t), k, zero(t)))
        self.gen_body_tail(f[3], rt)
        self.line("return %s;" % zero(rt))
        self.ind -= 1
        self.line("}")

    def gen_body_tail(self, body, rt):
        for s in body[:-1]:
            self.gen_stmt(s)
        self.gen_tail(body[-1], rt)

    def gen_tail(self, s, rt):
        """The last statement of a function gives back the result."""
        if s[0] == "expr":
            c, t = self.gen(s[1])
            self.line("return %s;" % self.coerce(c, t, rt, s[2]))
            return
        if s[0] == "return":
            self.gen_return(s)
            return
        if s[0] == "if":
            first = True
            for cond, body in s[1]:
                self.line(("if (%s) {" if first else "} else if (%s) {") % self.cond(cond))
                first = False
                self.ind += 1
                self.gen_body_tail(body, rt)
                self.ind -= 1
            self.line("} else {")
            self.ind += 1
            if s[2]:
                self.gen_body_tail(s[2], rt)
            else:
                self.line("return %s;" % zero(rt))
            self.ind -= 1
            self.line("}")
            return
        self.gen_stmt(s)
        self.line("return %s;" % zero(rt))

    def gen_main(self):
        self.in_main = True
        self.cur_types = dict(self.ck.gtypes)
        self.cur_fn = None
        self.scope_counts = {}
        for st in self.prog.top:
            count_all(st, self.scope_counts)
        self.line("int main(int argc, char **argv) {")
        self.ind += 1
        self.line("kx_file = %s;" % cstr(os.path.basename(self.prog.main_file)))
        self.line("kx_args_init(argc, argv);")
        for s in self.prog.top:
            self.gen_stmt(s)
        self.line("fflush(stdout);")
        self.line("return 0;")
        self.ind -= 1
        self.line("}")


# ---------------------------------------------------------------- driver

def read_source(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def parse_file(path):
    src = read_source(path)
    toks = lex(src, path)
    uses, stmts = Parser(toks, path).program()
    prog = Program(path, uses, stmts)
    prog.split()
    return prog


def find_module(name, base_dir):
    """Find the file for `use name`."""
    if name.endswith(".kyre") or name.endswith(".duk"):
        cands = [os.path.join(base_dir, name)]
    else:
        dirs = [base_dir, LIB_DIR]
        dirs += [p for p in os.environ.get("KYRE_PATH", "").split(os.pathsep) if p]
        cands = []
        for d in dirs:
            cands.append(os.path.join(d, name + ".kyre"))
            cands.append(os.path.join(d, name + ".duk"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def walk_calls(node, out):
    """Every named function a piece of code calls."""
    if isinstance(node, tuple):
        if node and node[0] == "call":
            out.add(node[1])
        if node and node[0] == "lambda":
            return
        for x in node:
            walk_calls(x, out)
    elif isinstance(node, list):
        for x in node:
            walk_calls(x, out)


def has_recursion(ck):
    """True when a function can reach itself by calling other functions."""
    calls = {}
    for name, f in ck.fns.items():
        got = set()
        walk_calls(f[3], got)
        calls[name] = [n for n in got if n in ck.fns]
    state = {}

    def visit(name, path):
        if name in path:
            return True
        if state.get(name):
            return False
        state[name] = 1
        for nxt in calls.get(name, ()):
            if visit(nxt, path | {name}):
                return True
        state[name] = 2
        return False

    for n in list(calls):
        if visit(n, set()):
            return True
    return False


def compile_program(path):
    """Read the file and every file it uses, then make the C code. Also says
    whether the program calls itself, which picks the C compiler."""
    loaded = {}
    loading = []

    def load(p):
        real = os.path.realpath(p)
        if real in loading:
            raise KyreError("these files use each other in a loop: %s" % " -> ".join(
                os.path.basename(x) for x in loading[loading.index(real):] + [real]), 1, p)
        if real in loaded:
            return loaded[real]
        prog = parse_file(p)
        loaded[real] = prog
        loading.append(real)
        for u in prog.uses:
            name = u[1]
            where = find_module(name, os.path.dirname(os.path.abspath(p)))
            if where is None:
                raise KyreError("cannot find module %r: looked for %s.kyre next to the file and in %s" %
                                (name, name, LIB_DIR), u[2], p)
            prog.modules[name] = load(where)
        loading.pop()
        return prog

    root = load(path)
    checker = Checker(root).run()
    return Gen(root, checker).run(), has_recursion(checker)


def compile_file(path):
    return compile_program(path)[0]


def build(src_path, out_path=None):
    csrc, recursive = compile_program(src_path)
    cc = pick_cc(recursive)
    os.makedirs(CACHE_ROOT, exist_ok=True)
    key = hashlib.sha256(
        (VERSION + cc + " ".join(CFLAGS) + csrc +
         read_source(os.path.join(RT_DIR, "kyrert.h"))).encode("utf-8")
    ).hexdigest()[:16]
    work = os.path.join(CACHE_ROOT, key)
    os.makedirs(work, exist_ok=True)
    cpath = os.path.join(work, "prog.c")
    with open(cpath, "w", encoding="utf-8") as fh:
        fh.write(csrc)
    binary = out_path or os.path.join(work, "prog")
    # A program that asks for a URL may reach https, so it links OpenSSL. The
    # headers and the library are found the usual way; KYRE_SSL_INC and
    # KYRE_SSL_LIB point at them when they live somewhere else.
    tls = "KX_NEEDS_TLS" in csrc
    extra = []
    if tls:
        extra = ["-DKX_TLS"]
        inc = os.environ.get("KYRE_SSL_INC")
        lib = os.environ.get("KYRE_SSL_LIB")
        if inc:
            for d in inc.split(os.pathsep):
                if d:
                    extra = ["-I" + d] + extra
        if lib:
            for d in lib.split(os.pathsep):
                if d:
                    extra += ["-L" + d]
    libs = []
    if tls:
        libs = os.environ.get("KYRE_SSL_LIBS", "-lssl -lcrypto").split()
    cmd = [cc] + CFLAGS + extra + ["-I", RT_DIR, cpath, "-o", binary, "-lm"] + libs
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 and "-march=native" in cmd:
        # this machine's C compiler said no to native tuning; build plainly
        cmd = [c for c in cmd if c != "-march=native"]
        res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        err = res.stderr.strip()
        if tls and ("openssl/ssl.h" in err or "openssl" in err):
            raise KyreError(
                "this program uses http_get or http_send, so it needs OpenSSL.\n"
                "The OpenSSL headers or library were not found on this machine.\n"
                "Install them: sudo apt install libssl-dev   (Debian, Ubuntu)\n"
                "                sudo dnf install openssl-devel  (Fedora)\n"
                "                brew install openssl            (macOS)\n"
                "Then run kyre again. If they live in another folder, set\n"
                "KYRE_SSL_INC=<include dir> and KYRE_SSL_LIB=<lib dir>.\n\n"
                + err, None, src_path)
        raise KyreError("the C compiler failed:\n" + err, None, src_path)
    return binary


def usage():
    return """kyre %s -- a coding language built for AI, by Hudson Dukette.

usage:
  kyre FILE                 compile and run a .kyre file
  kyre run FILE [ARGS..]    the same thing
  kyre build FILE [-o OUT]  compile to a binary
  kyre check FILE           check the file, build nothing
  kyre emit FILE            print the C code Kyre makes
  kyre test                 run the test suite
  kyre --version            print the version
""" % VERSION


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(usage())
        return 2
    a = argv[1]
    if a in ("-h", "--help", "help"):
        sys.stdout.write(usage())
        return 0
    if a in ("--version", "-v", "version"):
        sys.stdout.write("kyre %s\n" % VERSION)
        return 0
    if a == "test":
        runner = os.path.join(HERE, "tests", "run_tests.py")
        return subprocess.call([sys.executable, runner] + argv[2:])
    cmd = "run"
    if a in ("run", "build", "check", "emit"):
        cmd = a
        argv = argv[1:]
        if len(argv) < 2:
            sys.stderr.write("kyre: error: %s needs a file\n" % cmd)
            return 2
        src = argv[1]
    else:
        src = a
    if not os.path.exists(src):
        sys.stderr.write("kyre: error: no such file: %s\n" % src)
        return 2
    try:
        if cmd == "check":
            compile_file(src)
            return 0
        if cmd == "emit":
            sys.stdout.write(compile_file(src))
            return 0
        if cmd == "build":
            out = None
            rest = argv[2:]
            if rest and rest[0] == "-o":
                if len(rest) < 2:
                    sys.stderr.write("kyre: error: -o needs a name\n")
                    return 2
                out = rest[1]
            binary = build(src, out)
            if out is None:
                pass
            return 0
        binary = build(src)
        return subprocess.call([binary] + argv[2:])
    except KyreError as e:
        sys.stderr.write(e.render() + "\n")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

def cli():
    sys.exit(main(sys.argv))
