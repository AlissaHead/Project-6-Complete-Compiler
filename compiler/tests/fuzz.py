#!/usr/bin/env python3
"""Random differential testing:   make fuzz     (or python3 tests/fuzz.py [N])

Generates N random C-minus programs (default 200, seeds 0..N-1, so the run is
the same every time), with globals, arrays, functions, nested if/else
(including unbraced dangling elses), for and while loops with break and
continue, switch with fall-through, and && || !.  Each program is compiled
by minicompiler in five modes (default, -O0, -nopeep, -O0 -nopeep, -nofuse)
and run in SPIM, and also compiled by gcc and run natively.  Every mode must
print exactly what gcc's build prints.  The first three mismatches are saved
as fail1.cm, fail2.cm, fail3.cm for debugging.

Prints  ok=<matched> bad=<mismatched> skipped=<gcc build failed or timed out>
and exits with status 1 if any program mismatched.

Fairness rules, so a difference can only mean a compiler bug:
  * functions called inside expressions are PURE: no print, no global writes.
    C leaves argument order unspecified and short-circuits && / ||; this
    compiler evaluates both sides.  With pure operands, neither is observable.
  * division only by non-zero constants; array indexes always in range;
    loop counters are never assigned inside their own loop.
"""
import random, subprocess, sys, os, tempfile
CC = sys.argv[2] if len(sys.argv) > 2 else os.path.abspath('./minicompiler')
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
PRELUDE = '#include <stdio.h>\n#define print(x) printf("%d\\n",(x))\n'
FILTER = ('SPIM Version', 'Copyright', 'All Rights Reserved', 'See the file README', 'Loaded:')
BIN = ['+', '-', '*', '<', '>', '<=', '>=', '==', '!=', '&&', '||']

class G:
    def __init__(s, r):
        s.r = r; s.funcs = []; s.globals = []; s.garrays = []; s.ctr = 0; s.noprint = False

    def leaf(s, sc):
        r = s.r
        c = [str(r.randint(-3, 9))] + sc['v'] * 2 + sc['ro'] + s.globals
        for a, n in sc['a'] + s.garrays:
            c.append(f"{a}[{r.randint(0, n - 1)}]")
        return r.choice(c)

    def expr(s, sc, d):
        r = s.r
        if d <= 0 or r.random() < .3: return s.leaf(sc)
        k = r.random(); a = s.expr(sc, d - 1)
        if k < .25: return f"({a} {r.choice(BIN)} {s.expr(sc, d - 1)} {r.choice(BIN)} {s.expr(sc, d - 1)})"
        if k < .6:  return f"({a} {r.choice(BIN)} {s.expr(sc, d - 1)})"
        if k < .67: return f"({a} / {r.randint(1, 7)})"
        if k < .74: return f"(- {a})"
        if k < .82: return f"(!{a})"
        pure = [f for f in s.funcs if not f['mut']]
        if pure:
            f = r.choice(pure)
            return f"{f['name']}({', '.join(s.expr(sc, d - 1) for _ in range(f['n']))})"
        return a

    def block(s, sc, d, ind, inloop):
        return ''.join(s.stmt(sc, d, ind, inloop) for _ in range(s.r.randint(1, 4)))

    def newctr(s, sc):
        s.ctr += 1; c = f"c{s.ctr}"; sc['decl'].append(c); return c

    def stmt(s, sc, d, ind, inloop):
        r = s.r; p = ' ' * ind; k = r.random()
        assignable = sc['v'] + s.globals
        if d > 0 and k < .12:                      # for loop with its own counter
            c = s.newctr(sc); n = r.randint(0, 4)
            inner = dict(sc, ro=sc['ro'] + [c])
            return (f"{p}for ({c} = {r.randint(-1, 1)}; {c} < {n}; {c} = {c} + 1) {{\n"
                    f"{s.block(inner, d - 1, ind + 4, True)}{p}}}\n")
        if d > 0 and k < .20:                      # while: counter advanced first
            c = s.newctr(sc); n = r.randint(0, 4)
            inner = dict(sc, ro=sc['ro'] + [c])
            return (f"{p}{c} = 0;\n{p}while ({c} < {n}) {{\n{p}    {c} = {c} + 1;\n"
                    f"{s.block(inner, d - 1, ind + 4, True)}{p}}}\n")
        if d > 0 and k < .34:                      # if / if-else, nested freely
            t = s.block(sc, d - 1, ind + 4, inloop)
            if r.random() < .3:                    # unbraced, to exercise dangling else
                inner = s.stmt(sc, 0, 0, inloop).strip()
                if r.random() < .5:
                    return f"{p}if ({s.expr(sc, 2)}) if ({s.expr(sc, 2)}) {inner} else {s.stmt(sc, 0, 0, inloop).strip()}\n"
                return f"{p}if ({s.expr(sc, 2)}) {inner}\n"
            if r.random() < .5:
                return f"{p}if ({s.expr(sc, 2)}) {{\n{t}{p}}} else {{\n{s.block(sc, d - 1, ind + 4, inloop)}{p}}}\n"
            return f"{p}if ({s.expr(sc, 2)}) {{\n{t}{p}}}\n"
        if d > 0 and k < .42:                      # switch with fall-through
            vals = r.sample(range(-2, 6), r.randint(0, 4))
            clauses = [('case', v) for v in vals]
            if r.random() < .6: clauses.insert(r.randint(0, len(clauses)), ('default', None))
            out = f"{p}switch ({s.expr(sc, 2)}) {{\n"
            for kind, v in clauses:
                out += f"{p}    {'case ' + str(v) if kind == 'case' else 'default'}:\n"
                if r.random() < .8:
                    out += s.block(sc, d - 1, ind + 8, inloop)
                    if r.random() < .6: out += f"{p}        break;\n"
            return out + f"{p}}}\n"
        if inloop and k < .48:
            return f"{p}if ({s.expr(sc, 2)}) {r.choice(['break', 'continue'])};\n"
        if k < .58 and (sc['a'] or s.garrays):
            a, n = r.choice(sc['a'] + s.garrays)
            return f"{p}{a}[{r.randint(0, n - 1)}] = {s.expr(sc, 3)};\n"
        if k < .78 and assignable:
            return f"{p}{r.choice(assignable)} = {s.expr(sc, 3)};\n"
        if k < .84:
            muts = [f for f in s.funcs if f['mut']]
            if muts:
                f = r.choice(muts)
                return f"{p}{f['name']}({', '.join(s.expr(sc, 2) for _ in range(f['n']))});\n"
        if s.noprint:
            return f"{p}{sc['v'][0]} = {s.expr(sc, 3)};\n"
        return f"{p}print({s.expr(sc, 3)});\n"

    def func(s, i):
        r = s.r; mut = r.random() < .4; n = r.randint(0, 3)
        params = [f"p{j}" for j in range(n)]
        sc = {'v': ['acc'], 'ro': list(params), 'a': [], 'decl': []}
        if mut:
            body = s.block(sc, 2, 4, False)
        else:
            saved = (s.globals, s.garrays, s.funcs)
            s.globals, s.garrays = [], []
            s.funcs = [f for f in s.funcs if not f['mut']]
            s.noprint = True
            body = s.block(sc, 2, 4, False)
            s.noprint = False
            s.globals, s.garrays, s.funcs = saved
        body += f"    return {s.expr(sc, 2) if mut else 'acc'};\n"
        head = ''.join(f"    int {v};\n" for v in ['acc'] + sc['decl'])
        return ({'name': f"fn{i}", 'n': n, 'mut': mut},
                f"int fn{i}({', '.join('int ' + q for q in params)}) {{\n{head}    acc = {r.randint(0, 3)};\n{body}}}\n")

    def program(s):
        r = s.r; src = ''
        for i in range(r.randint(0, 2)):
            s.globals.append(f"g{i}"); src += f"int g{i};\n"
        for i in range(r.randint(1, 2)):
            m = r.randint(2, 4); s.garrays.append((f"ga{i}", m)); src += f"int ga{i}[{m}];\n"
        for i in range(r.randint(1, 4)):
            f, code = s.func(i); s.funcs.append(f); src += code
        sc = {'v': ['x', 'y'], 'ro': [], 'a': [], 'decl': []}
        init = ''.join(f"    {g} = {r.randint(-5, 5)};\n" for g in s.globals)
        for a, m in s.garrays:
            init += ''.join(f"    {a}[{i}] = {r.randint(-5, 5)};\n" for i in range(m))
        body = ''.join(s.stmt(sc, 3, 4, False) for _ in range(r.randint(3, 8)))
        head = ''.join(f"    int {v};\n" for v in ['x', 'y'] + sc['decl'])
        pr = ''.join(f"    print({v});\n" for v in ['x', 'y'] + s.globals)
        for a, m in s.garrays: pr += ''.join(f"    print({a}[{i}]);\n" for i in range(m))
        return src + "int main() {\n" + head + "    x = 1;\n    y = 2;\n" + init + body + pr + "    return 0;\n}\n"

def run_gcc(src, d):
    c = os.path.join(d, 'p.c'); e = os.path.join(d, 'p')
    open(c, 'w').write(PRELUDE + src.replace('int main()', 'int main(void)'))
    if subprocess.run(['gcc', '-w', '-std=gnu89', '-fwrapv', '-o', e, c], capture_output=True).returncode: return None
    try: r = subprocess.run([e], capture_output=True, text=True, timeout=5)
    except subprocess.TimeoutExpired: return None
    return r.stdout if r.returncode == 0 and len(r.stdout) < 200000 else None

def run_mc(src, d, flags):
    m = os.path.join(d, 'p.cm'); s = os.path.join(d, 'p.s'); open(m, 'w').write(src)
    r = subprocess.run([CC, m, s, '-q'] + flags, capture_output=True, text=True)
    if r.returncode: return 'COMPILE FAIL: ' + r.stderr[:500]
    r = subprocess.run(['spim', '-file', s], capture_output=True, text=True, timeout=60)
    return ''.join(l + '\n' for l in r.stdout.splitlines() if not l.startswith(FILTER))

ok = bad = skipped = 0
for seed in range(N):
    src = G(random.Random(seed)).program()
    with tempfile.TemporaryDirectory() as d:
        want = run_gcc(src, d)
        if want is None: skipped += 1; continue
        for fl in ([], ['-O0'], ['-nopeep'], ['-O0', '-nopeep'], ['-nofuse']):
            got = run_mc(src, d, fl)
            if got != want:
                bad += 1
                if bad <= 3:
                    open(f'fail{bad}.cm', 'w').write(src)
                    print(f'--- seed {seed} {fl}\nWANT {want[:200]!r}\nGOT  {got[:400]!r}')
                break
        else: ok += 1
print(f'ok={ok} bad={bad} skipped={skipped}')
sys.exit(1 if bad else 0)
