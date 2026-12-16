# CST-405 Project 6: Complete Compiler

**Author:** Alissa Head (team of one, so every task below is mine)<br>
**Course:** CST-405 Principles of Compiler Design, Topic 6 Benchmark (due Dec 20, 2026)<br>
**Video:** https://youtu.be/P-D_8ExFZwE

This is a complete compiler for a small C-like language, which I call
C-minus here. It reads a `.cm` source file, runs it through six phases, and
writes MIPS assembly that runs in the SPIM simulator. Project 6 adds no
language features. It adds what lets someone else trust the compiler: this
README, measurements of how fast the compiler is and how good its output is,
and an honest list of what it cannot do. The measurements also found four
problems in the optimizer that no test had caught, because the output was
always correct. Fixing them made the optimizer remove 62% of the intermediate code of a
straight-line program instead of 0.1%, and made the compiler 149 times
faster on a 16,000-statement program (section 8.4).

```
source.cm ─► scanner ─► parser ─► semantic ─► TAC ─► optimizer ─► codegen ─► peephole ─► source.s ─► SPIM
            Phase 1    Phase 2    Phase 3    Phase 4   Phase 5     Phase 6
```

## Contents

1. [What the compiler does](#1-what-the-compiler-does)
2. [Requirements](#2-requirements)
3. [Installation](#3-installation)
4. [Usage](#4-usage)
5. [Worked example](#5-worked-example)
6. [The language, and its grammar in BNF](#6-the-language-and-its-grammar-in-bnf)
7. [The six phases](#7-the-six-phases)
8. [Performance](#8-performance)
9. [Error handling](#9-error-handling)
10. [Testing and the regression run](#10-testing-and-the-regression-run)
11. [Design decisions](#11-design-decisions)
12. [Known limitations](#12-known-limitations)
13. [Cold-start README test](#13-cold-start-readme-test)
14. [Project layout](#14-project-layout)
15. [Contribution and credits](#15-contribution-and-credits)

---

## 1. What the compiler does

`minicompiler` translates one C-minus source file into one MIPS assembly
file. The language has:

- `int` variables, one-dimensional `int` arrays, and global variables and arrays
- functions returning `int` or `void`, with up to four parameters; arrays are passed by reference
- recursion
- `if` / `else`, `while`, `for`, `break`, `continue`, and `switch` with `case` / `default`
- arithmetic (`+ - * /`, unary `-`), comparisons (`< > <= >= == !=`) and logic (`&& || !`)
- `print(expr);`, which prints an integer and a newline
- `//` and `/* */` comments

The full grammar is in [section 6](#6-the-language-and-its-grammar-in-bnf).
Each compile writes three files and prints a summary:

| File | Contents |
|---|---|
| `out.s` | MIPS assembly for SPIM / QtSPIM. This is the program. |
| `out.tac` | The three-address code (intermediate representation) before optimization |
| `out.optimized.tac` | The three-address code the back end actually translated |

Errors are reported with their line (and, for syntax errors, column), and
the compiler exits with status 1. Successful compiles exit with status 0.

---

## 2. Requirements

The compiler is built and run on Linux. On Windows, use WSL (Windows
Subsystem for Linux), which is what I used. These are the exact versions it
was built and measured with:

| Tool | Version used | Needed for | Ubuntu package |
|---|---|---|---|
| Ubuntu (on WSL2) | 24.04.1 LTS, kernel 5.15.167.4-microsoft-standard-WSL2 | everything | |
| GNU Make | 4.3 | building | `make` |
| GCC | 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.2) | building | `gcc` |
| Flex | 2.6.4 | building (Phase 1) | `flex` |
| GNU Bison | 3.8.2 | building (Phase 2) | `bison` |
| SPIM | 8.0 (January 8, 2010) | running the output | `spim` |
| Python | 3.12.3 | benchmarks only (`make perf`) | `python3` |
| `script` (util-linux) | 2.39.3 | benchmarks only (counts instructions) | `bsdutils`, preinstalled |

**Version notes.** Bison must be **3.0 or newer**. The grammar uses
`%precedence` and `%define parse.error verbose`, which Bison 2.x rejects.
macOS ships Bison 2.3, so on a Mac install a newer one with Homebrew
(`brew install bison`) and put it first on your `PATH`. Other versions of
GCC, Flex and Make should work, but I have only tested the ones above.

---

## 3. Installation

**Step 0, Windows only: install WSL.** Open PowerShell as Administrator and
run `wsl --install -d Ubuntu-24.04`, restart, and open "Ubuntu" from the
Start menu. Every command below is typed into that Ubuntu terminal, not into
PowerShell.

**Step 1: install the tools** (one time, asks for your Linux password):

```bash
sudo apt update
sudo apt install -y make gcc flex bison spim python3 git
```

**Step 2: get the code.** The repository is private, so GitHub will ask you to sign in (use a personal access token as the password). If you have SSH keys set up with GitHub, `git clone git@github.com:AlissaHead/Project-6-Complete-Compiler.git` works too.

```bash
git clone https://github.com/AlissaHead/Project-6-Complete-Compiler.git
cd Project-6-Complete-Compiler/compiler
```

**Step 3: build.**

```bash
make
```

This runs Bison, then Flex, then GCC, and ends with a line linking
`minicompiler`. It should print no warnings. `make clean` removes everything
`make` produced.

**Step 4: check the build.**

```bash
make check
```

This takes a minute or two. The last lines must be:

```
  149 passed, 0 failed
```

and no line may start with `FAIL`. (Section 10 explains what it runs.)

---

## 4. Usage

**Compile, then run:**

```bash
./minicompiler <input.cm> <output.s> [options]
spim -file <output.s>
```

For example, from the `compiler` directory:

```bash
./minicompiler tests/t6_06_everything.cm everything.s -q
spim -file everything.s
```

SPIM first prints five lines of its own (its version, copyright, and
`Loaded: /usr/lib/spim/exceptions.s`). The program's output follows.

| Option | Effect |
|---|---|
| *(none)* | Full trace: tokens, AST, symbol table, TAC, optimizer passes, MIPS, timings. Useful for learning, long for big programs. |
| `-q` | Quiet: only errors, warnings and the final summary. |
| `-O0` | Skip Phase 5. The back end translates the raw TAC. |
| `-onepass` | Stop the optimizer after one pass instead of at a fixed point. |
| `-nopeep` | Skip the peephole pass over the MIPS. |
| `-nofuse` | Keep the peephole pass, but don't fuse a comparison with its branch. |

`-O0 -nopeep` together turn every optimization off. That is the baseline
for all the measurements in section 8.

**Writing your own program.** Save it with any extension (`.cm` by
convention) and compile it the same way. A minimal program:

```c
int main() {
    print(6 * 7);
    return 0;
}
```

Every program with functions needs an `int main()` with no parameters.
Section 6 lists what the language accepts, and section 12 what it doesn't.
A file with no functions at all (only declarations and statements) is also
accepted: it becomes the body of an implicit `main`, which is how the
Project 2 tests are written.

**Large programs.** SPIM's default text segment is 64 KB, about 16,000
instructions. If SPIM prints `Invalid address` repeatedly for a very long
program, give it more room with `spim -stext 8000000 -file out.s`.
`benchmarks/measure.sh` already does this.

**Make targets.**

| Command | What it does |
|---|---|
| `make` | Build `./minicompiler` |
| `make check` | Unit tests and the full regression suite (section 10) |
| `make fuzz` | 200 random programs, compiled in five modes and checked against `gcc` (`make fuzz FUZZ_N=600` for more) |
| `make perf` | All of section 8: execution measurements on three benchmarks, then compile time at six sizes (a few minutes) |
| `make compile-time` | Compile time only |
| `make bench` | Optimized vs unoptimized on `benchmarks/hot_loop.cm` (Project 4) |
| `make bench-fuse` | Compare-and-branch fusion alone, on `benchmarks/decisions.cm` (Project 5) |
| `make grammar-report` | Bison's `-v` report; prints `no conflicts` |
| `make clean` | Remove all build products |

---

## 5. Worked example

`tests/t6_06_everything.cm` uses every feature of the language in one
program: a global array, array parameters, recursion, both loops, `if`,
logical operators and `switch`.

```c
int table[5];

int fact(int n) {
    if (n <= 1) { return 1; }
    return n * fact(n - 1);
}
int sumTo(int n) {
    int i; int s;
    s = 0;
    for (i = 1; i <= n; i = i + 1) { s = s + i; }
    return s;
}
int total(int a[], int n) {
    int i; int s;
    i = 0; s = 0;
    while (i < n) { s = s + a[i]; i = i + 1; }
    return s;
}
int classify(int x) {
    switch (x) {
        case 0: return 45;
        case 1: return 46;
        default: return 47;
    }
}
int main() {
    int i;
    print(fact(5));                       /* 120 */
    print(sumTo(10));                     /* 55  */
    for (i = 0; i < 5; i = i + 1) { table[i] = i * i; }
    print(total(table, 5));               /* 0+1+4+9+16 = 30 */
    print(fact(3) > 5 && !(sumTo(3) == 7));/* 1 */
    print(classify(0));                   /* 45 */
    print(total(table, 5) * 2);           /* 60 */
    return 0;
}
```

**Compile it:**

```
$ ./minicompiler tests/t6_06_everything.cm everything.s -q

╔══════════════════════════════════════════════════════════════╗
║  COMPILATION SUCCESSFUL                                      ║
╚══════════════════════════════════════════════════════════════╝
  Assembly written to : everything.s
  TAC listings        : everything.tac, everything.optimized.tac

  Optimization
    passes to fixed point : 2
    TAC instructions      : 114 -> 106  (7.0% smaller)
    peephole (MIPS)       : 202 -> 197 instructions

  Code generation
  Register spills (store to memory) : 19
  Register reloads (load from memory): 19

  Compilation time by phase
    1. Lexical + syntax analysis      0.07 ms
    2. AST construction               0.00 ms
    3. Semantic analysis              0.03 ms
    4. Intermediate code (TAC)        0.14 ms
    5. Optimization                   0.17 ms
    6. MIPS code generation           1.38 ms
    TOTAL                             1.80 ms
```

(The times will differ on your machine. Everything else should match.)

**Run it:**

```
$ spim -file everything.s
SPIM Version 8.0 of January 8, 2010
Copyright 1990-2010, James R. Larus.
All Rights Reserved.
See the file README for a full copyright notice.
Loaded: /usr/lib/spim/exceptions.s
120
55
30
1
45
60
```

**Expected output: `120 55 30 1 45 60`, one number per line.**
`fact(3) > 5 && !(sumTo(3) == 7)` is `6 > 5 && !(6 == 7)`, which is `1`.

Leave out `-q` to watch every phase work on the same program: the tokens,
the AST, the symbol table, the TAC before and after each optimizer pass, and
the MIPS.

---

## 6. The language, and its grammar in BNF

### Lexical rules (Phase 1, `scanner.l`)

```
<identifier> ::= <letter-or-_> { <letter-or-_> | <digit> }
<number>     ::= <digit> { <digit> }                 (non-negative; '-' is an operator)
keywords:      int void print return if else while for break continue switch case default
operators:     + - * / < > <= >= == != && || ! =
punctuation:   ; : , ( ) { } [ ]
comments:      // to end of line,   /* ... */ (not nested)
whitespace:    space, tab, CR, LF (ignored)
```

Any other character is a lexical error. So is a `/* ` comment that is never
closed.

### Grammar (Phase 2, `parser.y`)

This is the grammar Bison is given, written in BNF. `ε` is the empty string.
Error productions, which exist only to give better syntax-error messages,
are left out.

```bnf
<program>       ::= <top-list>
<top-list>      ::= <top-item> | <top-list> <top-item>
<top-item>      ::= <func-def> | <stmt>

<func-def>      ::= "int" <identifier> "(" <params> ")" <block>
                  | "void" <identifier> "(" <params> ")" <block>
<params>        ::= ε | "void" | <param-list>
<param-list>    ::= <param> | <param-list> "," <param>
<param>         ::= "int" <identifier> | "int" <identifier> "[" "]"

<block>         ::= "{" "}" | "{" <stmt-list> "}"
<stmt-list>     ::= <stmt> | <stmt-list> <stmt>
<stmt>          ::= <decl> | <assign> | <print-stmt> | <return-stmt>
                  | <if-stmt> | <while-stmt> | <for-stmt> | <switch-stmt>
                  | <jump-stmt> | <block> | <func-call> ";"

<decl>          ::= "int" <identifier> ";"
                  | "int" <identifier> "=" <expr> ";"
                  | "int" <identifier> "[" <number> "]" ";"
<assign>        ::= <identifier> "=" <expr> ";"
                  | <identifier> "[" <expr> "]" "=" <expr> ";"
<print-stmt>    ::= "print" "(" <expr> ")" ";"
<return-stmt>   ::= "return" <expr> ";" | "return" ";"

<if-stmt>       ::= "if" "(" <expr> ")" <stmt>
                  | "if" "(" <expr> ")" <stmt> "else" <stmt>
<while-stmt>    ::= "while" "(" <expr> ")" <stmt>
<for-stmt>      ::= "for" "(" <for-assign> ";" <for-cond> ";" <for-assign> ")" <stmt>
<for-assign>    ::= ε | <identifier> "=" <expr> | <identifier> "[" <expr> "]" "=" <expr>
<for-cond>      ::= ε | <expr>
<jump-stmt>     ::= "break" ";" | "continue" ";"

<switch-stmt>   ::= "switch" "(" <expr> ")" "{" <case-list> "}"
<case-list>     ::= ε | <case-list> <case-clause>
<case-clause>   ::= "case" <case-value> ":" <opt-stmt-list>
                  | "default" ":" <opt-stmt-list>
<case-value>    ::= <number> | "-" <number>
<opt-stmt-list> ::= ε | <stmt-list>

<expr>          ::= <number> | <identifier> | <identifier> "[" <expr> "]" | <func-call>
                  | <expr> <binary-op> <expr>
                  | "-" <expr> | "!" <expr> | "(" <expr> ")"
<binary-op>     ::= "||" | "&&" | "==" | "!=" | "<" | ">" | "<=" | ">="
                  | "+" | "-" | "*" | "/"
<func-call>     ::= <identifier> "(" <args> ")"
<args>          ::= ε | <arg-list>
<arg-list>      ::= <expr> | <arg-list> "," <expr>
```

**Ambiguity is resolved by declarations, not by more rules.** The `<expr>`
rules are ambiguous on their own. Bison's precedence table settles them,
from loosest to tightest, all binary operators left-associative:

| Level | Operators | Example |
|---|---|---|
| 1 | `\|\|` | `a \|\| b && c` is `a \|\| (b && c)` |
| 2 | `&&` | `d > 3 && d < 5` is `(d > 3) && (d < 5)` |
| 3 | `==` `!=` | `a < b == b < c` is `(a < b) == (b < c)` |
| 4 | `<` `>` `<=` `>=` | `a + 1 < b * 2` is `(a + 1) < (b * 2)` |
| 5 | `+` `-` | `10 - 4 - 3` is `(10 - 4) - 3` |
| 6 | `*` `/` | `a + b * c` is `a + (b * c)` |
| 7 | unary `-`, `!` | `-2 * 3` is `(-2) * 3` |

The **dangling else** (`if (a) if (b) X; else Y;`) is resolved the C way:
the `else` belongs to the nearest `if`. `parser.y` gives the `if` without an
`else` the rank of a made-up token, `LOWER_THAN_ELSE`, which ranks below
`ELSE`, so Bison shifts. `make grammar-report` shows **0 conflicts** (200
LALR(1) states).

### Rules the grammar can't express (Phase 3, `semantic.c`)

- Every name must be declared before it is used, and only once per scope. Inner blocks may shadow outer names.
- A call must name a defined function and pass the right number of arguments. Functions may be called before their definition, because semantic analysis makes two passes.
- At most four parameters. An array parameter must receive an array, and a scalar a scalar.
- Array sizes must be positive. A scalar can't be subscripted, and an array can't be used as a value.
- `return` must match the function's type, and an `int` function must return on every path.
- `break` only inside a loop or a `switch`, and `continue` only inside a loop.
- A `switch` may have one `default`, and no repeated `case` value.
- There must be an `int main()` with no parameters, and it can't be called.
- Names like `t0`, `t17` and `L3` are reserved, because the compiler generates them.
- A condition that is always true or always false gets a **warning**, not an error.

**Truth values.** As in C, any non-zero value is true. Every comparison and
logical operator produces exactly 0 or 1. **`&&` and `||` evaluate both
operands** (no short-circuit). Section 11 explains why, and
`tests/t5_13_eager_evaluation.cm` shows the effect.

---

## 7. The six phases

Each phase is in its own file, with a header comment saying what it receives
and what it produces. Everything up to the end of Phase 5 is independent of
the target machine. Only Phase 6 knows about MIPS.

| # | Phase | File(s) | Receives | Produces |
|---|---|---|---|---|
| 1 | Lexical analysis | `scanner.l` (Flex) | characters | tokens, with line and column |
| 2 | Syntax analysis | `parser.y` (Bison), `ast.c`, `ast.h` | tokens | abstract syntax tree |
| 3 | Semantic analysis | `semantic.c`, `semantic.h` | AST | the same AST with every name made unique, or errors |
| 4 | Intermediate code | `tac.c`, `tac.h` (first half) | checked AST | three-address code (`out.tac`) |
| 5 | Optimization | `tac.c` (second half) | TAC | smaller TAC (`out.optimized.tac`) |
| 6 | Code generation | `codegen.c`, `symtab.c`, `peephole.c` | optimized TAC | MIPS assembly (`out.s`) |

`main.c` is the driver. It runs the phases in order, stops after the first
phase that finds errors, and times every phase.

**Phase 1, lexical analysis (`scanner.l`).** Flex turns the regular
expressions into a finite automaton. The scanner tracks the line and column
of every token, so later errors can point at the exact spot. Unknown
characters and unclosed comments are counted and reported. Scanning keeps
going after them, so several errors are reported at once.

**Phase 2, syntax analysis (`parser.y`, `ast.c`).** Bison builds an LALR(1)
parser. Each grammar rule has an action that builds one AST node, so the
tree is finished when parsing ends. Error productions recognize common
mistakes, such as a missing `;` or an operator with nothing after it, and
report them with a caret under the column. Parsing then recovers and
continues.

**Phase 3, semantic analysis (`semantic.c`).** Two passes over the AST. The
first records every function's signature, so calls can come before
definitions. The second walks each function with a stack of scopes. It
checks every rule from section 6 and gives each local a unique internal name
(for example, `x` declared in an inner block becomes `x.2`, which no source name can collide with because `.` is not allowed in identifiers). After that, later phases
never need to know about scopes.

**Phase 4, intermediate code (`tac.c`).** The AST is lowered into a flat
list of three-address instructions: `t0 = a + b`, `IF_FALSE t0 GOTO L1`,
`L1:`, `t1 = CALL f, 2`, and so on. `if`, `while`, `for`, `switch`, `&&` and
`||` all become the same few instructions: labels, jumps and conditional
jumps. That is why the later phases don't need to know which construct they
came from. A `break` / `continue` label stack handles nested loops and
switches.

**Phase 5, optimization (`tac.c`).** Value optimizations (algebraic
simplification, constant folding, constant and copy propagation, dead code
and dead store elimination) and flow optimizations (constant branches, jump
threading, jump-to-next, unreachable code, unused labels) run repeatedly
until a pass changes nothing. Each one enables others: folding a constant
makes a branch constant, which makes code unreachable.

**Phase 6, code generation (`codegen.c`, `symtab.c`, `peephole.c`).**
`symtab.c` gives each local a slot in the function's activation record and
each global a `.data` label. `codegen.c` translates one TAC instruction at a
time. It uses a register cache: a value stays in a `$t` register until the
register is needed or a label or jump is reached. Arguments go in `$a0`–`$a3`
and results in `$v0`. Finally `peephole.c` rewrites the finished assembly
through a sliding window: redundant loads and moves, dead writes, and fusing
a comparison with its branch.

---

## 8. Performance

Two different questions are measured here, with different tools:

| | **Compilation time** (8.2) | **Execution time** (8.3) |
|---|---|---|
| Question | How fast is the **compiler**? | How good is the **code it emits**? |
| Subject | `./minicompiler` itself | the `.s` file it writes |
| Metric | CPU milliseconds per phase | MIPS instructions executed in SPIM |
| Varies with | size of the input | the benchmark program |

### 8.1 Method

- **Hardware:** AMD Ryzen 7 5800H (8 cores, 16 threads), 7.4 GB RAM available to WSL2.
- **Software:** Ubuntu 24.04.1 on WSL2, GCC 13.3.0 at `-g -Wall` (no `-O` flag), SPIM 8.0. All versions are in section 2.
- **Compilation time** is CPU time from `clock()` around each phase in `main.c`. CPU time leaves out time spent waiting for other processes, so it measures the compiler's own work. The inputs are straight-line programs from `benchmarks/make_straight.py`: N assignment statements with a fixed random seed, so the same N gives the same program on every machine and only the size changes between rows.
- **Execution time** is reported as **instructions executed**, not seconds. SPIM simulates the instruction set but not a pipeline or caches, so wall-clock time in SPIM measures my laptop, not the code. `benchmarks/measure.sh` single-steps the program in SPIM and counts every instruction, then subtracts SPIM's 6 startup instructions. The count is exact and repeatable.
- **Baseline:** the same compiler and source with every optimization off (`-O0 -nopeep`), against the default (all optimizations on). Both builds must print the same output, and the script checks this.
- **Repeats:** every measurement was taken **three times**. The tables show the spread.
- **Reproduce everything** with `make perf`.

### 8.2 Compilation time: how fast is the compiler?

`make compile-time`, CPU milliseconds, median of 3 runs. Each row doubles
the input. "Spread" is the largest minus the smallest of the three totals.

| Statements | 1–2 Lex + parse | 2 AST | 3 Semantic | 4 TAC | 5 Optimize | 6 Codegen | **Total** | Spread |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 1.25 | 1.43 | 0.77 | 4.08 | 4.30 | 8.37 | **20.69** | 1.5 |
| 2,000 | 2.56 | 2.70 | 1.52 | 8.23 | 8.34 | 17.23 | **40.40** | 1.2 |
| 4,000 | 4.84 | 5.87 | 2.79 | 15.86 | 18.23 | 35.81 | **84.81** | 7.5 |
| 8,000 | 10.60 | 12.81 | 7.21 | 34.66 | 36.24 | 75.40 | **178.56** | 5.9 |
| 16,000 | 19.21 | 24.17 | 14.48 | 71.63 | 79.40 | 143.01 | **353.04** | 10.6 |
| 32,000 | 37.42 | 49.24 | 25.58 | 139.14 | 158.81 | 284.06 | **698.77** | 22.4 |
| **Growth, 1k → 32k (input ×32)** | ×29.9 | ×34.4 | ×33.2 | ×34.1 | **×36.9** | ×33.9 | ×33.8 | |

The spread is under 9% of the total in every row, and about 3% from 8,000
statements up. Each row is about twice the one before, so the trend is far
larger than the noise.

**Every phase is linear.** When the input grows 32 times, every phase's time
grows 30 to 37 times. Fitting time ∝ nᵏ gives k = 1.02 for the whole
compiler. That is what the theory predicts: Flex's automaton reads each
character once, the LR parser does a bounded amount of work per token, and
the AST walk, the TAC walk and the code generator each visit every node or
instruction once.

**The fastest-growing phase is optimization** (×36.9, k ≈ 1.04). It is the
only phase with anything super-linear in it: `isReadLater()` scans forward
from an instruction to decide whether its value is used, and in the worst
case that scan runs to the end of the function (limitation 7). On these
inputs the scan nearly always stops within a statement or two, so the
effect is small.

**It was not always linear.** The same measurement on the Project 5
compiler, before the fixes in section 8.4:

| Statements | Optimize (before) | Total (before) | Total (now) | Speedup |
|---:|---:|---:|---:|---:|
| 1,000 | 205.78 | 296.78 | 20.69 | ×14 |
| 2,000 | 775.43 | 981.69 | 40.40 | ×24 |
| 4,000 | 3,010.30 | 3,392.19 | 84.81 | ×40 |
| 8,000 | 12,019.23 | 12,847.17 | 178.56 | ×72 |
| 16,000 | 50,937.47 | 52,478.98 | 353.04 | **×149** |

Then, the optimizer's time grew **about 4× per doubling** of the input
(×247 over ×16, k = 1.99): it was **quadratic**, and at 16,000 statements it
took 97% of the compile. The speedup itself grows with the input, which is
the signature of removing a quadratic term.

**Amdahl's law said where to look, and now says where not to.** Before, the
optimizer was 97% of compile time, so no other phase could ever have made
more than a 3% difference. Fixing it was the only change worth making. Now
the largest phase is code generation, at 41% of the 32,000-statement compile.
Making it infinitely fast would speed the compiler up by at most
1 / (1 − 0.41) ≈ 1.7×. For programs of realistic size the whole compile
takes **under 2 ms** (section 5), so further work on compile speed would not
be worth it.

### 8.3 Execution time: how good is the generated code?

`make perf`, instructions executed in SPIM, baseline `-O0 -nopeep`:

| Benchmark | Shape | Output | Unoptimized | Optimized | Reduction |
|---|---|---|---|---|---|
| `straight_2000` (generated) | straight-line: 2,000 assignments, no branches | `200` | 10,297 | 3,728 | **63.8%** |
| `nested_loop.cm` | hot loop: 100 × 100 iterations | `24502500` | 271,623 | 161,621 | **40.5%** |
| `recursion.cm` | call-heavy: `fib(18)`, 8,361 calls | `2584` | 175,590 | 171,408 | **2.4%** |
| `t6_07_benchmark.cm` (supplied) | small nested loop: 100 × 3 | `30300` | 7,925 | 6,421 | **19.0%** |

Spread across 3 runs: **0** for every number in this table. SPIM's count is
deterministic, so even the 2.4% result is a real difference and not noise.
The sources are in `benchmarks/` (and `tests/` for `t6_07`). The
straight-line program is generated by `python3 benchmarks/make_straight.py
2000`.

**Code size and work done are different questions:**

| Benchmark | TAC instructions | MIPS instructions (size) | MIPS executed (work) |
|---|---|---|---|
| `straight_2000` | 7,632 → 2,877 (62.3%) | 10,299 → 3,728 (63.8%) | 10,297 → 3,728 (63.8%) |
| `nested_loop` | 35 → 27 (22.9%) | 59 → 43 (27.1%) | 271,623 → 161,621 (40.5%) |
| `recursion` | 23 → 21 (8.7%) | 51 → 45 (11.8%) | 175,590 → 171,408 (2.4%) |
| `t6_07_benchmark` | 31 → 27 (12.9%) | 51 → 43 (15.7%) | 7,925 → 6,421 (19.0%) |

- **Straight-line code** is where the optimizer is strongest. Every
  statement runs exactly once, so code size and work done shrink by the same
  amount. Most of the program is `x * 1`, `+ 0` and constant subexpressions
  like `2 * 5`, which folding and propagation remove entirely.
- **The hot loop** gains more in work done (40.5%) than in size (27.1%).
  The instructions removed were *inside* the loop body, so each one counts
  10,000 times.
- **Recursion** gains little (2.4%), and that is the honest result. Most of
  the executed instructions are the calling convention: saving `$ra`,
  building and freeing the frame, passing the argument, and reloading `n`
  after each call. None of the optimizations touch that. Inlining or a
  smarter register allocator would.

**Register traffic.** The compile summary counts the stores and reloads of
variables the code generator had to emit: 6 and 7 for the hot loop, 3 and 5
for `fib`. These are instructions in the listing, not executions. Most sit
inside the loop or the function body, so they run on every iteration or
call. They exist because every variable is written back at each label
(limitation 5).

### 8.4 What the measurements found, and what I fixed

The first time I ran the benchmarks, several numbers looked wrong. Each
one led to a problem in the optimizer. None of them made a program print
the wrong answer, which is why 193 passing tests never noticed them:

1. **The TAC of the straight-line program barely shrank** (0.1% at 2,000
   statements, 0.0% at 20,000). The MIPS still
   shrank, because the peephole pass cleaned up afterward, but Phase 5
   itself did almost nothing. The cause was that temporaries are reused: `t0`
   holds one value in one statement and an unrelated value in the next.
   `isReadLater()` saw the next statement's read of *its* `t0` and decided
   the earlier `t0` was still needed. So almost nothing was ever dead.
   **Fix:** the scan now also stops when the name is *overwritten* before it
   is read. That only holds in straight-line code: once the scan passes a
   label or a jump, the overwrite might be skipped. So the rule turns off at
   the first label, jump or return, and the old, conservative rule applies.
   A unit test checks the case where it must not fire.
2. **The optimizer always ran exactly 20 passes**, the safety limit, on
   every straight-line benchmark. `t0 = t0 * 1` simplifies to `t0 = t0`. Copy propagation
   then recorded "`t0` is a copy of `t0`" and, on every later pass,
   "replaced" `t0` with `t0` and counted that as a change. So it never
   reached a fixed point. **Fix:** a self-copy `x = x` is deleted, and a
   substitution that changes nothing isn't counted.
3. **After those two fixes, large programs *still* hit 20 passes**, and
   each late pass removed exactly one instruction. Instrumenting the
   optimizer showed why. Dead code elimination walked the list
   **forward**. In `t1 = a + 1; t2 = t1 * 2; t3 = t2 - 4;` with `t3` never
   read, it removed `t3`, but kept `t2`, because `t3` (not yet deleted)
   read it. So each pass removed only one link of a dead chain. **Fix:**
   walk **backward** and mark each dead instruction as it is found, so the
   liveness check ignores it. Everything after the instruction being judged
   is then already final, and the whole chain goes in one pass. Every
   program now reaches a true fixed point in 2 or 3 passes.
4. **The optimizer's time still grew about 4× per doubling of the
   input.** For every store to a local variable, dead store elimination
   asked "does this function contain any labels?" and answered by scanning
   the whole function, so the pass was O(n²). **Fix:** compute the answer
   once per function. Its time now doubles when the input doubles.

Before and after, same method, same machine:

| Measure | Before (Project 5 optimizer) | After | |
|---|---:|---:|---|
| `straight_2000`: TAC removed by Phase 5 | 0.1% | **62.3%** | the optimizer now does its job on straight-line code |
| `straight_2000`: optimizer passes | 20 (the limit) | **3** (a true fixed point) | |
| `straight_2000`: instructions executed, optimized | 4,108 | **3,728** | 9.3% fewer |
| `nested_loop`: instructions executed, optimized | 171,621 | **161,621** | 5.8% fewer; reduction vs baseline 36.8% → 40.5% |
| `recursion`: instructions executed, optimized | 171,408 | 171,408 | unchanged: nothing there was dead |
| Compile time, 16,000 statements | 52,479 ms | **353 ms** | 149× faster |
| Optimizer time when the input doubles | ×4 (quadratic) | **×2** (linear) | |

The 3 runs of each compile-time number are in the tables of section 8.2.
The full output of both runs is in
[`docs/evidence/perf.txt`](docs/evidence/perf.txt) and
[`docs/evidence/before_fix.txt`](docs/evidence/before_fix.txt).

All four fixes are in `tac.c`. The first three have unit tests in
`tests/unit/test_optimizer.c`, including the case where the overwrite rule
must *not* fire, and a test that a dead chain disappears with the optimizer
limited to one pass. All tests and the 600-program random test (section 10)
pass after them.

---

## 9. Error handling

Each phase catches a different kind of error. The full programs and outputs
are in [`docs/evidence/errors.txt`](docs/evidence/errors.txt).

**Lexical** (Phase 1). A character that isn't in the language, or a comment
that never closes. `tests/t2_11_errors_lexical.cm` and
`tests/t2_12_errors_unterminated_comment.cm`:

```
Lexical Error at line 8, column 6: unknown character '@'
Lexical Error at line 10, column 9: unknown character '$'

✗ Compilation stopped: 2 lexical error(s) — the scanner met characters that are not part of the language.
```
```
Lexical Error at line 9, column 1: unterminated comment (missing the closing */)
```

**Syntax** (Phase 2). Tokens in an order no rule allows. The parser
recovers after each one, so `tests/t3_30_errors_syntax.cm` gets all four
errors in one run:

```
Syntax Error at line 6, column 13: missing ';' after the assignment to an element of 'a'
     6 |     a[0] = 1
       |             ^
Syntax Error at line 7, column 13: missing ';' after the return statement
     7 |     return 0
       |             ^
Syntax Error at line 8, column 13: missing ';' after the declaration of array 'b'
     8 |     int b[2]
       |             ^
Syntax Error at line 9, column 17: expected a value after '/'
     9 |     print(a[0] / );
       |                 ^
```

**Semantic** (Phase 3). A program that is grammatical but doesn't mean
anything. `tests/t3_21_errors_arg_count.cm` (the first call is above the
called function's definition) and `tests/t2_04_errors_undeclared.cm`:

```
╔════════════════════════════════════════════════════════════╗
║ SEMANTIC ERROR - Wrong Argument Count                      ║
╚════════════════════════════════════════════════════════════╝
  📍 Location: Line 7
  ❌ Error: Function 'two' takes 2 argument(s), but this call passes 1
```
```
  📍 Location: Line 8
  ❌ Error: Variable 'ghost' is used before being declared
  💡 Suggestion: Add a declaration before using this variable:
     → int ghost;  (add this before line 8)
```

In every case no assembly is written and the exit status is 1. There are 28
error tests in all (`tests/*errors*.cm`), and each one's exact message is
checked on every `make test` against `tests/expected/*.err`.

**Phases 4–6 report internal errors differently.** Once Phase 3 accepts a
program, any later failure is a bug in the compiler, not in the program.
Those messages say so (for example `codegen: 'x' has no storage assigned
(internal error in function 'f')`) instead of blaming the source.

---

## 10. Testing and the regression run

```bash
make check     # unit tests, then the regression suite
```

**Result: 201 / 201 checks pass.** That is 52 unit tests and 149 regression
runs. The complete output is in
[`docs/evidence/make_check.txt`](docs/evidence/make_check.txt).

- **Every test from Topics 2 through 5 passes**, unchanged: `t2_*`,
  `ast_demo`, `t3_*`, `t4_*` and `t5_*`. Topic 6 adds the professor's
  `t6_06_everything` and `t6_07_benchmark`.
- Every test program states its expected result in its header comment, and
  `tests/expected/` holds the exact expected output (`.out`), error messages
  (`.err`) or warnings (`.warn`).
- Every program that compiles is **run twice**, fully optimized and with
  every optimization off. Both must print the expected output, so an
  optimizer bug can't hide.
- **Unit tests** (`tests/unit/`) feed hand-built TAC to the optimizer and
  hand-written assembly to the peephole pass. They cover cases the language
  can't easily produce, including both Topic 6 fixes.
- **Random differential testing** (`make fuzz`, `tests/fuzz.py`). A generator writes programs with nested
  `if`/`else`, loops with `break`/`continue`, `switch`, logic, functions and
  arrays. Each runs through this compiler in five modes (default, `-O0`,
  `-nopeep`, `-O0 -nopeep`, `-nofuse`) and through `gcc`. With `make fuzz FUZZ_N=600`, **all 600 programs matched `gcc` in all five modes** ([`docs/evidence/fuzz.txt`](docs/evidence/fuzz.txt)).
- The compiler builds with **0 warnings** under `-Wall`.

---

## 11. Design decisions

Each of these was a choice between real alternatives.

**Language design**

| Decision | Alternative | Why I chose this |
|---|---|---|
| **Eager `&&` / `\|\|`**: both operands are always evaluated | Short-circuit, as in C | Short-circuit code puts a label in the middle of an expression, so a temporary would have to stay in a register across it. The code generator's rule is the opposite: at every label it writes back variables and forgets temporaries, and that rule is what keeps the register cache correct. Eager evaluation keeps expressions label-free. The cost: `n != 0 && x / n` still divides, and `f() && g()` always calls both (`t5_13`). For operands without side effects the result is identical. |
| **`switch` lowered to a chain of comparisons** | A jump table | A table costs one indirect jump however many cases there are, but its size is `max - min + 1`, so `case 1` and `case 1000` need 1000 entries. The chain works for any values and needs no new TAC instructions. Compare-and-branch fusion (Project 5) then makes each test a single `beq`. |
| **`for` gets its own AST node**, not rewritten into a `while` | Desugar in the parser: `init; while (cond) { body; update; }` | In the desugared form a `continue` would jump past the update and never advance the loop. A separate node gives `continue` a place to land, just before the update. |
| **Dangling else by precedence** (`%prec`) | The textbook matched/unmatched grammar | Two declarations instead of doubling every statement rule. The grammar stays readable, and `bison -v` still reports 0 conflicts. |
| **`int` is the only type** | `bool`, `char`, `float` | Every value is one 32-bit word, so storage, registers and the calling convention are all uniform. It is the biggest limit on what programs can say (section 12). |

**Implementation approach**

| Decision | Alternative | Why |
|---|---|---|
| **Three-address code between the front and back ends** | Generate MIPS straight from the AST | Phases 1–5 don't know the target exists. Retargeting to ARM means rewriting `codegen.c` and the peephole rules, and nothing else (`docs/mips_vs_arm.md`). The optimizer is also far simpler on a flat list than on a tree. |
| **Two-pass semantic analysis** | One pass, with forward declarations required | The first pass records every signature, so functions can call each other in any order, which mutual recursion needs. |
| **Unique names after Phase 3** (`x` in an inner block becomes `x.2`) | Keep scopes alive into the back end | Phases 4–6 work with a flat namespace and never need a scope stack. |
| **Optimizer run to a fixed point** | One pass in a carefully chosen order | Transformations feed each other, and repeating until nothing changes finds combinations no single order would. `-onepass` shows the difference. |
| **A register cache that flushes at every label** | Graph-coloring allocation | Correct without any liveness analysis. The cost is the reloads measured in section 8.3. |

**What I would do differently.** I would build a flow graph with liveness
information early, in Topic 4. Three of the limitations below (registers
flushed at every label, the optimizer forgetting everything at a label, and
the scanning dead-code check) all have that one missing analysis as their
cause. I would also have written the benchmarks in Topic 4 rather than
Topic 6. All four optimizer problems in section 8.4 had been there since
Topic 4, and the tests didn't catch them because the output was always
*correct*, just slower to produce and less optimized than it should have
been. Only measurement showed it.

---

## 12. Known limitations

Each limit has a reason, and lifting it has a cost. The ones that apply at a
specific place in the code are also commented there (search the source for
`KNOWN LIMITATION`).

| # | Limitation | Why it exists | What lifting it would take |
|---|---|---|---|
| 1 | **`int` is the only type.** No `bool`, `char`, `float` or strings, so `print` prints integers only. | Every value is one word, so no phase needs type rules. | A real type field in the AST and symbol table, type rules and conversions in Phase 3, and `float` registers and instructions in Phase 6. |
| 2 | **At most four parameters per function.** | Arguments are passed only in `$a0`–`$a3`. A fifth is a semantic error, not a crash. | Pass the rest on the stack, and decide whether caller or callee pops them. Changes `codegen.c` and the frame layout. |
| 3 | **No array bounds checking.** `a[7]` on `int a[5]` reads or writes past the array without any error. | No length survives to run time, and an array parameter doesn't know its length at all. | Pass the length with every array, then one compare and branch per subscript. |
| 4 | **`&&` and `\|\|` don't short-circuit.** | The code generator's flush-at-every-label rule (section 11). | Lower `a && b` to branches in Phase 4, and make the flush write back temporaries that are live across the label. About 30 lines in two files. |
| 5 | **Registers are written back and forgotten at every label and jump**, so loops reload their variables every iteration. | The code generator has no liveness information across basic blocks. | A flow graph, liveness analysis, and then a real register allocator such as graph coloring. |
| 6 | **The optimizer forgets everything at a label.** Constants and copies are not carried into loops or across `if`/`else`. | All facts are local to one basic block. | The same flow graph, plus reaching definitions (or SSA form). |
| 7 | **Dead code detection is a forward scan, quadratic in the worst case.** It is linear on every benchmark here, but a function with many values that are neither read nor overwritten would make each check scan to the end of the function. | `isReadLater()` answers "is this read later?" by scanning, rather than from a liveness analysis. The overwrite rule (section 8.4) usually stops the scan within a statement, but nothing guarantees it. | One backward liveness pass per function computes every answer at once, in linear time. It is the same analysis limitations 5 and 6 need. |
| 8 | **No global initializers** (`int g = 5;` at the top level). Globals start at 0. | Globals are `.data` words, and the initial value would have to be a constant the parser can evaluate. | Fold the initializer in Phase 3, and emit `.word value` instead of `.word 0`. |
| 9 | **`main` can't be called, and there is no input.** | `main` exits with syscall 10 instead of returning. Input was never part of the language. | Give `main` a normal epilogue and an `exit` wrapper. Add a `read()` built-in using syscall 5. |
| 10 | **Names like `t0` and `L3` are reserved.** | They would collide with the compiler's temporaries and labels. | Prefix generated names with a character the scanner can't produce, such as `$t0`. |
| 11 | **Very long programs need `spim -stext`.** | SPIM's default text segment is 64 KB, about 16,000 instructions. | Nothing in the compiler. Run SPIM with `-stext 8000000`, as `measure.sh` does. |

---

## 13. Cold-start README test

Someone outside the team cloned the repository into a fresh folder and
followed this README on their own, without asking me anything. They built
the compiler, ran the test suite and the worked example, and compiled and
ran a program of their own.

| | |
|---|---|
| **Tested by** | Mason Schaubeck |
| **Date** | December 16, 2026 |
| **Machine and OS** | Windows 11 PC with WSL Ubuntu |
| **Could they build it?** | Yes. `make check` passed every test (`149 passed, 0 failed`). |
| **Could they run it on their own program?** | Yes. Their own program compiled, and its output in SPIM was correct. |
| **What they had to guess or ask** | Nothing. They reported no step where they had to guess, improvise or look something up. |
| **What they found confusing, wrong or missing** | Nothing. |
| **What I changed in the README afterward** | Nothing needed changing. Before the test, I had already followed the README myself on a fresh copy of exactly the files in the repository (build, `make check`, the worked example, `make fuzz`, `make clean`) and fixed what that found. |

---

## 14. Project layout

```
README.md                       this file
compiler/
  Makefile                      build, test and measurement targets (section 4)
  scanner.l                     Phase 1   tokens, lexical errors
  parser.y                      Phase 2   grammar, precedence, AST-building actions, syntax errors
  ast.c / ast.h                 Phase 2   AST nodes, constructors, printer
  semantic.c / semantic.h       Phase 3   scopes, two-pass checks, warnings
  tac.c / tac.h                 Phase 4/5 AST -> TAC, and the optimizer
  codegen.c / codegen.h         Phase 6   TAC -> MIPS, register cache, frames, calls
  symtab.c / symtab.h           Phase 6   where each variable is stored
  peephole.c / peephole.h       Phase 6   peephole pass over the MIPS
  trace.h                                 the -q switch for trace output
  main.c                                  the driver: runs and times the six phases
  benchmarks/
    measure.sh                  execution: instructions executed, optimized vs not
    compile_time.sh             compilation time per phase at several sizes
    make_straight.py            generates the straight-line benchmark
    nested_loop.cm              hot-loop benchmark
    recursion.cm                call-heavy benchmark
    hot_loop.cm, decisions.cm   Project 4 and 5 benchmarks
  tests/
    *.cm                        test programs (t2_* to t6_*)
    expected/                   expected .out, .err and .warn files
    run_tests.sh                the regression runner (make test)
    fuzz.py                     random differential testing against gcc (make fuzz)
    unit/                       optimizer and peephole unit tests
docs/
  evidence/                     saved output: make check, make perf, error messages
  mips_vs_arm.md                Project 5: MIPS vs ARM comparison
  ast_audit.md                  Project 5: AST audit of four programs
```

---

## 15. Contribution and credits

**I worked alone, so I wrote and debugged every phase.**

| Phase | Files | Written by |
|---|---|---|
| 1. Lexical analysis | `scanner.l` | Starter scanner, extended by me: loop, logic and switch tokens, line and column tracking, lexical error reporting |
| 2. Syntax analysis | `parser.y`, `ast.c`, `ast.h` | Starter prologue. All grammar rules, error productions, dangling-else resolution and AST nodes from Project 3 on: me |
| 3. Semantic analysis | `semantic.c`, `semantic.h` | Me: scopes, two passes, every check and warning |
| 4. Intermediate code | `tac.c`, `tac.h` | Starter TAC list and temporary allocator. All lowering (functions, arrays, loops, logic, switch): me |
| 5. Optimization | `tac.c` | Me: all value and flow optimizations, and the Topic 6 fixes |
| 6. Code generation | `codegen.c`, `symtab.c`, `peephole.c` | Starter register cache and frame layout. Calls, arrays, the peephole pass and fusion: me |
| Driver | `main.c` | Starter driver. Phase timing, error stops and options: me |
| Tests and measurement | `tests/`, `benchmarks/` | Supplied tests `t2_01`–`t2_06`, `t3_01`–`t3_05`, `t4_01`–`t4_06`, `t5_01`–`t5_05`, `t6_06`, `t6_07`. Every other test, the unit tests, the regression runner and all benchmarks: me |

The course starter code is from CST-405 at Grand Canyon University. Each
source file's header comment lists its own credits.
