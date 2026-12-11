# CST-405 Project 5: Logic and Decisions

**Author:** Alissa Head (worked alone, so every task below is mine)<br>
**Course:** CST-405 Principles of Compiler Design, Topic 5 (due Dec 13, 2026)

This project extends the Project 4 compiler with decisions: `if`, `if-else`,
nested `if` with the dangling else resolved explicitly, the logical operators
`&&`, `||` and `!`, and `switch` (the optional extension). It also adds one
new optimization, measured before and after. The compiler takes a C-like
language through six phases into MIPS assembly that runs in SPIM / QtSPIM.

```
source.cm ──► scanner ──► parser ──► semantic ──► TAC ──► optimizer ──► codegen ──► peephole ──► source.s
             (tokens)     (AST)      (verdict)   (.tac)  (.optimized.tac)  (MIPS)               (file)
```

### ▶ Video walkthrough

[![Video: the compiler running, the dangling else, logic, switch, fusion and MIPS vs ARM](https://img.youtube.com/vi/l7qnUetOKHI/hqdefault.jpg)](https://youtu.be/l7qnUetOKHI)

**Watch on YouTube: https://youtu.be/l7qnUetOKHI**

**Companion documents:**
[MIPS vs ARM comparison](docs/mips_vs_arm.md) ·
[AST audit of four programs](docs/ast_audit.md)

---

## 1. Quick start

Everything builds and runs on Linux. On Windows I use **WSL (Ubuntu 24.04)**.

```bash
sudo apt install flex bison gcc make spim     # one time

cd compiler
make                  # build ./minicompiler
make check            # unit tests + regression tests (all must PASS)
make grammar-report   # bison -v: writes parser.output, proves 0 conflicts
make bench            # all optimizations vs none, on benchmarks/hot_loop.cm
make bench-fuse       # the new optimization alone, on benchmarks/decisions.cm

./minicompiler tests/t5_15_readme_example.cm out.s      # full trace of all six phases
./minicompiler tests/t5_15_readme_example.cm out.s -q   # quiet: errors + summary only
spim -file out.s                                        # run the generated MIPS
```

| Option     | Effect |
|------------|--------|
| `-q`       | Quiet. Prints only errors, warnings and the final summary. |
| `-O0`      | Skips Phase 5 (TAC optimizer). The back end translates the raw TAC. |
| `-onepass` | Stops the TAC optimizer after one pass, to show what a fixed point adds. |
| `-nopeep`  | Skips the peephole pass over the generated MIPS. |
| `-nofuse`  | Keeps the peephole pass but turns off compare-and-branch fusion (new in Project 5, used to measure it). |

Each compile writes `out.s`, `out.tac` (the IR before optimization) and
`out.optimized.tac` (the IR the back end used). The exit status is **0** on
success and **1** if any phase reports an error. Warnings don't change the
exit status.

---

## 2. What this milestone adds

| Requirement | How | Test |
|---|---|---|
| `if` and `if-else` through all six phases | `IF_FALSE` to the else label, `GOTO` over it | `t5_01`, `t5_15` |
| Nested `if`, at least three levels | four levels, every path taken once | `t5_06` |
| Dangling else resolved explicitly, with no conflicts | `%prec LOWER_THAN_ELSE`; `bison -v` reports 0 conflicts | section 5 |
| `if (a) if (b) X else Y` with all four combinations | expected output documented for both readings | `t5_07`, `t5_02` |
| `&&`, `\|\|`, `!` with C truthiness, results exactly 0 or 1 | operands normalized with `sne`/`seq` | `t5_08`, `t5_03` |
| `2 && 1` is 1 (not the bitwise `2 & 1 = 0`) | the same normalization | `t5_08` |
| Logical precedence, demonstrated | `\|\|` < `&&` < `==` < … < `!` | `t5_09` |
| README says whether `&&`/`\|\|` short-circuit, and why | they don't: eager evaluation, explained in section 6 | `t5_13` |
| Warning for a compile-time-constant condition | `constantValue()` in `semantic.c` | `t5_14` (+ `.warn` file) |
| AST audit of at least three non-trivial programs | four programs, node by node | [docs/ast_audit.md](docs/ast_audit.md) |
| MIPS vs ARM comparison: listings, counts, file-by-file changes | one function, four listings | [docs/mips_vs_arm.md](docs/mips_vs_arm.md) |
| One optimization beyond Project 4, measured | compare-and-branch fusion: **4.2%** fewer instructions executed | section 10 |
| All Topic 2, 3 and 4 tests still pass | unchanged; 111 regression runs | section 14 |

**Optional extension claimed: `switch`**, with every rule the assignment
lists:

| `switch` rule | How | Test |
|---|---|---|
| Controlling expression evaluated once | copied into a hidden variable `__swN` first | `t5_11` (`switch (next())` prints `1` once) |
| Fall-through | bodies laid out in source order, with no jump between them | `t5_04`, `t5_11` |
| `default` anywhere, tested last | dispatch jumps to it only after every case fails | `t5_11` (`g`) |
| `break` leaves the switch, not the loop | the switch pushes its end label onto the break stack | `t5_12` |
| `continue` inside a switch continues the enclosing loop | the switch inherits the loop's continue label | `t5_12` |
| At most one `default` (semantic error) | `checkSwitch()` | `t5_20` |
| No duplicate case values (semantic error) | `checkSwitch()` | `t5_20` |
| Nested switches | each has its own label and `__swN` | `t5_05`, `t5_12` |

Earlier milestones' features are unchanged: arrays, functions, recursion,
scope, activation records, `while`/`for`/`break`/`continue`, the TAC
optimizer and the peephole optimizer.

---

## 3. The language

New and changed rules in **bold**:

```
stmt         ->  decl | assign | print_stmt | return_stmt | if_stmt
              |  while_stmt | for_stmt | jump_stmt | switch_stmt | block | func_call ';'
if_stmt      ->  'if' '(' expr ')' stmt                 %prec LOWER_THAN_ELSE
              |  'if' '(' expr ')' stmt 'else' stmt
switch_stmt  ->  'switch' '(' expr ')' '{' case_list '}'
case_list    ->  (empty) | case_list case_clause
case_clause  ->  'case' case_value ':' opt_stmt_list
              |  'default' ':' opt_stmt_list
case_value   ->  NUM | '-' NUM                         (a constant, as in C)
expr         ->  expr '||' expr | expr '&&' expr
              |  expr ('==' | '!=') expr | expr ('<' | '>' | '<=' | '>=') expr
              |  expr ('+' | '-') expr | expr ('*' | '/') expr
              |  '-' expr | '!' expr | '(' expr ')' | NUM | ID | ID '[' expr ']' | func_call
```

The full grammar is documented at the top of `compiler/parser.y`.

**Order of operations**, loosest to tightest. Binary operators are
left-associative:

| Level | Operators | Example |
|---|---|---|
| 1 | `\|\|` | `a \|\| b && c` is `a \|\| (b && c)` |
| 2 | `&&` | `d > 3 && d < 5` is `(d > 3) && (d < 5)` |
| 3 | `==` `!=` | `a < b == b < c` is `(a < b) == (b < c)` |
| 4 | `<` `>` `<=` `>=` | `a + 1 < b * 2` is `(a + 1) < (b * 2)` |
| 5 | `+` `-` | `10 - 4 - 3` is `(10 - 4) - 3` |
| 6 | `*` `/` | `a + b * c` is `a + (b * c)` |
| 7 | unary `-`, `!` | `!b == d` is `(!b) == d`; `!d + 1` is `(!d) + 1` |

`t5_09` checks eight logical expressions, using parameters so the logic runs
on the machine. Each one prints a different value if the grouping is wrong.
For example, with `b = 0, d = 5`, `!b == d` prints 0, but would print 1 if
`!` applied to `b == d`.

---

## 4. A decision through the whole pipeline

`tests/t5_15_readme_example.cm`:
```c
int sign(int a, int b) {
    if (a > 0 && b > 0) return 1;
    else if (!a || !b) return 0;
    return -1;
}
/* main prints sign(3,4) sign(0,4) sign(-2,4) sign(3,0):  1 0 -1 0 */
```

**AST (Phase 2).** `else if` is just an `ELSE` whose statement is another `IF`:
```
IF
  BINOP '&&'
    BINOP '>'  (VAR a, NUM 0)
    BINOP '>'  (VAR b, NUM 0)
  RETURN NUM 1
ELSE
  IF
    BINOP '||'
      BINOP '!'  (VAR a)
      BINOP '!'  (VAR b)
    RETURN NUM 0
RETURN  BINOP 'unary -' (NUM 1)
```

**TAC (Phase 4, after optimization).** An `if` is a test, an `IF_FALSE` to
the else label, and a jump over the else. Here the optimizer removed the
jumps, because `RETURN` never falls through:
```
    t0 = a > 0
    t1 = b > 0
    t2 = t0 && t1
    IF_FALSE t2 GOTO L0       <- condition false: go to the else part
    RETURN 1                  <- (the "GOTO L1" over the else was unreachable)
L0:
    t2 = !a
    t1 = !b
    t0 = t2 || t1
    IF_FALSE t0 GOTO L2
    RETURN 0
L2:
    RETURN -1
```

**MIPS (Phase 6):**
```asm
    lw   $t0, 0($sp)          # a
    li   $t1, 0
    sgt  $t2, $t0, $t1        # t0 = a > 0
    lw   $t3, 4($sp)          # b
    sgt  $t4, $t3, $t1        # t1 = b > 0
    sne  $t6, $t2, $zero      # normalize t0 to 0/1
    sne  $t5, $t4, $zero      # normalize t1 to 0/1
    and  $t5, $t6, $t5        # t2 = t0 && t1
    beqz $t5, L0
    li   $v0, 1               # return 1
    j    fn_sign__epilogue
L0:
    lw   $t0, 0($sp)          # a
    seq  $t1, $t0, $zero      # t2 = !a
    lw   $t2, 4($sp)          # b
    seq  $t3, $t2, $zero      # t1 = !b
    or   $t4, $t1, $t3
    sne  $t4, $t4, $zero      # t0 = t2 || t1
    beqz $t4, L2
    li   $v0, 0               # return 0
    j    fn_sign__epilogue
L2:
    li   $v0, -1              # return -1
```

**Lowering patterns:**
```
if (C) S                 if (C) S1 else S2           switch (E) { case 1: A  case 2: B  default: D }
    t = C                    t = C                       __sw = E                 (evaluated ONCE)
    IF_FALSE t GOTO Lend     IF_FALSE t GOTO Lelse       t = __sw == 1;  IF_TRUE t GOTO L1
    S                        S1                          t = __sw == 2;  IF_TRUE t GOTO L2
Lend:                        GOTO Lend                   GOTO Ld                  (or Lend if no default)
                         Lelse:                      L1: A                        (no jump: falls into L2)
                             S2                      L2: B
                         Lend:                       Ld: D
                                                     Lend:                    <- break jumps here
```

---

## 5. The dangling else

**The problem.** In `if (a) if (b) X; else Y;` the grammar allows two trees:
the `else` can belong to the inner `if` or to the outer one. When the parser
has read `if (a) if (b) X` and sees `else`, it can either **shift** the `else`
(attach it to the inner `if`) or **reduce** `if (b) X` to a finished
statement (which leaves the `else` for the outer `if`). That is a
shift/reduce conflict.

**The resolution.** C's rule is that `else` belongs to the nearest unmatched
`if`, which means shift. I state that explicitly in `parser.y` instead of
leaving it to Bison's default:

```yacc
%precedence LOWER_THAN_ELSE      /* a made-up token, used only for its rank  */
%precedence ELSE                 /* listed later, so it ranks higher         */
...
if_stmt: IF '(' expr ')' stmt  %prec LOWER_THAN_ELSE
       | IF '(' expr ')' stmt ELSE stmt
```

The plain-`if` rule takes the rank of `LOWER_THAN_ELSE`. When the conflict
comes up, Bison compares the rule's rank with the `ELSE` token's rank. The
token ranks higher, so Bison shifts, and the conflict is resolved by a
declared rule instead of reported.

**Evidence: `bison -v` is clean** (`make grammar-report`):

```
$ bison -v -d -o parser.tab.c parser.y
$ echo $?
0
$ grep -i conflict parser.output
$                                  (no output: 0 conflicts, 200 states)
```

I tested both ways the fix can go wrong:

| Variant | Bison says | Effect |
|---|---|---|
| **As written** | nothing | `else` binds to the nearest `if` |
| `%prec` removed | `1 shift/reduce conflict` | Same behavior (Bison shifts by default), but a warning that's always there hides the next real conflict |
| The two `%precedence` lines swapped | `rule useless in parser due to conflicts` on the if-else rule | Bison always reduces, so every `else` in every program is a syntax error |

**Evidence: all four combinations run** (`t5_07`). `f(a, b)` runs
`if (a) if (b) print(1); else print(2);`, and `main` prints -1 after each
call:

| a | b | Else on the inner `if` (C, and this compiler) | Else on the outer `if` |
|---|---|---|---|
| 1 | 1 | `1` | `1` |
| 1 | 0 | `2` | nothing |
| 0 | 1 | nothing | `2` |
| 0 | 0 | nothing | `2` |
| **Output** | | **`1 -1 2 -1 -1 -1`** | `1 -1 -1 2 -1 2 -1` |

Only the `a=1, b=1` row is the same under both readings, which is why a
test that only tries "everything true" proves nothing. The AST audit shows
the tree itself: `ELSE` is a child of the inner `IF`.

---

## 6. Logical operators

**Truthiness.** As in C, any non-zero value is true and 0 is false, and
every logical result is exactly 1 or 0. MIPS has `and` and `or`, but they are
**bitwise**: `2 and 1` is `0`. So the code generator first normalizes each
operand to 0/1 with "set if not equal to zero":

| TAC | MIPS | Why |
|---|---|---|
| `d = a && b` | `sne $s, $a, $zero` / `sne $d, $b, $zero` / `and $d, $s, $d` | normalize both operands, then bitwise AND is logical AND |
| `d = a \|\| b` | `or $d, $a, $b` / `sne $d, $d, $zero` | the OR of two values is non-zero exactly when either is, so one normalization at the end is enough |
| `d = !a` | `seq $d, $a, $zero` | 1 if a is 0, else 0 |

`t5_08` tests the full truth tables, plus `2 && 1` = 1, `2 && 4` = 1 (bitwise
gives 0), `-3 || 0` = 1, `!!7` = 1 and `!(-1)` = 0. The TAC optimizer also
folds logical operators on constants: `!5` becomes `0`, and a unit test
checks `2 && 1` folds to `1`.

**Do `&&` and `||` short-circuit? No. This compiler evaluates both operands
(eager evaluation).** This is a deliberate choice, and it differs from C:

- **Why.** Short-circuit code puts a label in the *middle* of an expression,
  `t = a; IF_FALSE t GOTO Lskip; t = b; Lskip:`, so a temporary must stay
  live across that label. The Project 4 code generator relies on the
  opposite: at every label it writes back variables and drops temporaries
  (`flushAtBranch` and `tempReadAhead` in `codegen.c`). That rule is what
  makes the register cache correct, and random testing in Project 4 showed
  how easy it is to break. Eager evaluation keeps every expression
  label-free, so the rule still holds.
- **The cost.** In `f() && g()`, both calls always run, and
  `n != 0 && x / n` divides even when `n` is 0. `t5_13` documents this: it
  prints `7 8 0 7 8 1` where C would print `7 0 7 1`.
- **When it matters.** Only when the right operand has a side effect or can
  fail. For pure operands, which is every case in the course tests, the
  result is the same. The random tests compare against `gcc` using pure
  operands for exactly this reason.
- **The alternative, and what it would take.** Lower `a && b` in the TAC
  generator as a small `if`: `t = 0; IF_FALSE a GOTO L; IF_FALSE b GOTO L;
  t = 1; L:`. Here `t` is a *variable-like* temporary that is live across
  `L`, so the code generator's flush would have to write such temporaries
  back to the stack instead of dropping them. It's about 30 lines in two
  files and the first thing I would add next (section 13).

---

## 7. `switch`

**Lowering (see the pattern in section 4).** The dispatch comes first, then
the bodies:

1. The controlling expression is computed **once** into a hidden local
   `__swN` (N counts switches in the program, so nested switches don't share
   one). `t5_11` calls `switch (next())` where `next()` prints 1. The output
   shows `1` once, although the dispatch tests three cases.
2. For each `case v`: `t = __swN == v; IF_TRUE t GOTO Lcase`.
3. After the last test: `GOTO` the default's label, or the end if there is no
   default. This is why a `default` written first is still tested last.
4. The bodies, in source order, each with its label. There is no jump between
   them, so **fall-through needs no code**: a body without `break` just
   continues into the next one.
5. `break` jumps to the end label. The switch pushes that label on the same
   stack loops use, so the nearest enclosing switch *or* loop wins. A switch
   has no "next iteration", so it pushes the enclosing loop's `continue`
   label unchanged, and a `continue` inside a switch continues the loop
   (`t5_12`).

**Why a chain of comparisons and not a jump table.** A jump table is an
array of label addresses indexed by `E - min`. It costs one bounds check and
one indirect jump, however many cases there are, but its size is
`max - min + 1`, so cases 1 and 1000 need 1000 entries. The compare chain is
linear in the number of cases, works for any values, and needs no new TAC
instructions. A real compiler picks per switch, using a table when the cases
are dense. The case tests in the chain are what compare-and-branch fusion
turns into single `beq` instructions (section 10).

**Semantic checks.** Neither can be a grammar rule, because `case 1:` is
grammatical however often it appears. `checkSwitch()` in `semantic.c` reports:

```
  📍 Location: Line 11
  ❌ Error: duplicate case value 1 (first used on line 10)
  📍 Location: Line 13
  ❌ Error: This switch already has a default (line 12)
```

Each switch has its own scope for these checks, so a nested switch may reuse
the outer one's values (`t5_20`). `break` is legal inside a loop *or* a switch,
and `continue` only inside a loop (`t5_21`). A non-constant case label is a
syntax error, because `case_value` only accepts a number (`t5_22`).

---

## 8. Constant-condition warnings

A condition that is a compile-time constant is almost always a mistake: one
branch can never run. Semantic analysis evaluates conditions made only of
constants. That covers numbers, `!`, unary `-`, arithmetic, comparisons,
`&&` and `||`, with 32-bit wraparound, and it refuses to evaluate a division
by zero. It then warns:

```
Warning at line 14: the if condition is always false, so the then branch can never run
Warning at line 15: the if condition is always true, so the else branch can never run
Warning at line 16: the if condition is always true, so the test is pointless
Warning at line 17: the loop condition is always false, so the loop body can never run
```

`while (1)` with a `break` is a normal idiom, so a loop is warned about only
when its condition is always **false** (`t5_14`, line 18, no warning). These
are warnings, not errors: the program still compiles, and the optimizer
removes the dead branch. The test runner now supports a `.warn` file, so the
exact warning text is checked on every `make test`.

---

## 9. Language design choices

| # | Choice | What it simplified | What it gave up / the alternative |
|---|---|---|---|
| 1 | **Eager `&&` / `\|\|`** (section 6) | Expressions stay label-free, so the code generator's temporary rule still holds. | C semantics for side effects and guards like `n != 0 && x / n`. Alternative: short-circuit lowering, which needs the flush change described above. |
| 2 | **Dangling else by `%prec`, not by grammar rewriting** | Two lines and one annotation. The grammar stays readable. | The alternative is the textbook *matched/unmatched* grammar (`stmt -> matched \| unmatched`), which is conflict-free with no precedence at all but doubles the statement rules. Mine depends on Bison's precedence feature. |
| 3 | **No boolean type: conditions are `int`** | `if (n)` works, and the logical operators need no type checking. | No compile-time check that a condition is really a condition (`if (x = 1)` can't happen anyway, because assignment is a statement). |
| 4 | **Case labels must be literal numbers** | `case_value -> NUM \| '-' NUM` means the duplicate check compares integers directly. | C allows constant *expressions* (`case 2 * 3:`). `constantValue()` already exists, so this would be a small extension. |
| 5 | **Switch lowered to a compare chain** (section 7) | No new TAC instructions. Works for any case values. | Speed with many dense cases, where a jump table would win. |
| 6 | **`continue` in a switch reaches the loop** | Matches C, and needed no new mechanism: the switch reuses the loop's label. | Nothing. Rejecting it would have been simpler, but wrong. |

---

## 10. The new optimization: compare-and-branch fusion

**What it does.** The code generator turns `IF_FALSE t GOTO L` with
`t = a > b` into two instructions: one makes a 0/1 value and one tests it.
MIPS can compare two registers and branch in a single instruction. The new
peephole rule merges the pair:

```asm
    slt  $t2, $t0, $t1            ->      bge  $t0, $t1, L1   # peephole: fused slt + beqz
    beqz $t2, L1
```

The rule covers all six comparisons and both branch senses: `beqz` takes the
inverse comparison, `bnez` the same one. Switch dispatch (`seq` + `bnez`)
becomes `beq`.

**Why it's safe.** The 0/1 value disappears, so the rule fires only when
nothing reads it afterward on **either** path: the fall-through and the
branch target. It reuses the peephole pass's dead-register scan, which
treats anything it can't follow as "still live." For this project, that scan
now follows an unconditional `j` to its target (at most 16 hops), because
every case body in a switch ends in `j Lend`. Without that, the dispatch was
never fused. The rule also doesn't fire when the comparison overwrites one of
its own operands (`slt $t0, $t0, $t1`). Six unit tests cover when it fires
and when it must not.

**Measured.** The method is the same as in Project 4 (`benchmarks/measure.sh`):

- **Metric:** MIPS instructions executed, counted with SPIM's `step`.
- **Startup:** SPIM's 6 startup instructions are subtracted.
- **Repeats:** three runs of each build.
- **Baseline:** the only difference is `-nofuse`.
- **Benchmark:** `benchmarks/decisions.cm`, 3,000 iterations of an else-if chain, a nested `if` with `&&`/`||`/`!`, and a 4-way switch.

`make bench-fuse`:

| `decisions.cm` | Before (`-nofuse`) | After (default) | Reduction |
|---|---|---|---|
| Code size: MIPS instructions | 149 | 144 | 3.4% |
| **Work done: MIPS instructions executed** | **229,786** | **220,036** | **4.2%** |
| Runs | 229,786 · 229,786 · 229,786 | 220,036 · 220,036 · 220,036 | spread 0 |

The output is identical (`1000 1000 1000 1500 4500`, which matches `gcc`).
4.2% is above the 1% threshold I set in Project 4, which is meaningful
because the simulator's count has zero spread.

**Where the 9,750 instructions come from. The answer surprised me.** Five
pairs are fused: three `slt + beqz → bge` (the loop test and the else-if
chain) and two `seq + bnez → beq` (the switch dispatch). But SPIM counts
*real* machine instructions, and several of these mnemonics are
pseudo-instructions that the assembler expands:

| Pair | Real instructions before | After | Saved per execution |
|---|---|---|---|
| `slt` + `beqz` → `bge` | 1 + 1 | 2 (MIPS hardware has no `bge`: it becomes `slt $at` + `bne`) | **0** |
| `seq` + `bnez` → `beq` | 2–3 + 1 (`seq` is built from a branch and `ori`s) | 1 (`beq` is real) | **2–3** |

So the three `slt` fusions make the listing shorter and easier to read but
save nothing at run time. **All 9,750 come from the two switch-dispatch
fusions**, and the arithmetic matches exactly. `case 1` is tested 2,250 times,
equal 750 times (2 saved each) and unequal 1,500 times (3 saved each). `case 2`
is tested 1,500 times, equal 750 and unequal 750:
750×2 + 1,500×3 + 750×2 + 750×3 = **9,750**. The same holds for `sle`, `sge`,
`sne` and `seq`, which are all multi-instruction pseudo-instructions, so
fusing them is a real gain. `slt` and `sgt` are already single instructions,
so fusing them only gains readability.

**Where it doesn't help, also measured.** On Project 4's `hot_loop.cm`, fusion
removes 2 instructions from the listing (58 → 56), but executed instructions
are unchanged (60,990 both ways). Both of its fused pairs are `slt` loop
tests, for the reason in the table. The lesson is the same as in the ARM
comparison: count what the machine executes, not what the assembly file
says.

**All optimizations together** (`make bench`, baseline `-O0 -nopeep`):

| Benchmark | Executed: unoptimized | Executed: optimized | Reduction |
|---|---|---|---|
| `hot_loop.cm` (Project 4) | 102,997 | 60,990 | 40.8% |
| `decisions.cm` (Project 5) | 231,288 | 220,036 | 4.9% |

`decisions.cm` gains less overall because it contains little for the TAC
optimizer to fold. Most of its work is comparisons and branches, which is
exactly the part fusion targets.

---

## 11. How to increase the complexity of language structures a compiler can handle

Project 5 added four language structures (`if-else` nesting, `&&`/`||`/`!`,
`switch` with `case`/`default`, and constant-condition analysis). **Every one
of them went into the same six places, and no interface between phases
changed.** That is the answer to "how do you make a compiler handle more
complex structures": you don't redesign it. You extend each phase along a
seam that is already there.

**The six places, and what Project 5 changed in each:**

| # | Place | Project 5 change | Interface it uses (unchanged) |
|---|---|---|---|
| 1 | `scanner.l`: tokens | `&&`, `\|\|`, `!`, `:` | `yylval`, token codes from `parser.tab.h` |
| 2 | `parser.y`: grammar + precedence | logical rules, `switch_stmt`/`case_clause`, dangling-else `%prec`, two precedence levels | builds AST nodes through `ast.h` constructors |
| 3 | `ast.h` / `ast.c`: tree | `NODE_SWITCH`, `NODE_CASE`, three constructors, printing | `ASTNode` with a `type` tag and a `data` union |
| 4 | `semantic.c`: meaning | switch checks, `break` in a switch, constant-condition warnings, `alwaysReturns` for switch | walks the AST, reports by line number |
| 5 | `tac.c`: lowering + optimizer | `&&`/`\|\|`/`!` to `TAC_AND`/`OR`/`NOT`; switch to `EQ` + `IF_TRUE` + labels; folding `!` | **no new TAC instructions were needed**: `AND`, `OR`, `NOT` and `IF_TRUE` were already in `tac.h` |
| 6 | `codegen.c` + `peephole.c`: MIPS | 0/1 normalization; fusion rule | translates one TAC instruction at a time |

**Why the interfaces held.** Each boundary is defined by *what* is passed,
not *which constructs* exist:

- **Tokens → parser.** A new operator is one more token code.
- **Parser → AST.** A new statement is one more node type, and each phase
  that walks the tree handles it with one more `case` in its
  `switch (node->type)`.
- **AST → TAC.** This is the most important seam. **High-level structures are
  lowered into a small fixed set of low-level instructions** (labels, jumps,
  conditional jumps, arithmetic). `switch`, `if`, `while` and `for` all
  become the same four instructions. So the optimizer and the code generator
  handle `switch` without knowing it exists: `codegen.c` needed no switch
  code at all, and the existing flow passes optimize the dispatch like any
  other branches.
- **TAC → MIPS.** Per-instruction translation means a new TAC instruction is
  one new case, and a new *source* construct usually needs none.

**The recipe**, as I used it for `switch`:

1. Write the tests first, with hand-worked expected output, including the
   cases that must fail (`t5_11`, `t5_12`, `t5_20`).
2. **Grammar:** add the rule and make sure `bison -v` still shows 0 conflicts.
   A new conflict means the new structure is ambiguous, and it should be
   resolved explicitly, as the dangling else is.
3. **AST:** add a node type and a constructor, and update the printer, so the
   tree can be audited before anything else is written.
4. **Semantics:** list the rules the grammar *cannot* express (one default,
   unique values, where `break` is legal) and check them here, with line
   numbers.
5. **Lowering:** express the structure with existing TAC instructions if at
   all possible. If that's impossible, add one instruction and one code
   generator case.
6. **Back end and optimizer:** usually nothing. Then look at the generated
   code for a new optimization opportunity. Here it was compare-and-branch
   fusion.
7. Run every previous test. A new structure must not change the meaning of
   an old one.

**Where complexity really grows.** It grows where structures *interact*, not
in the structures themselves. `break` inside a `switch` inside a loop,
`continue` passing through a switch to the loop, and `return` from inside a
case each needed a decision about which construct "owns" a jump. A single
label stack shared by loops and switches answers all three, and `t5_12` tests
the combinations. Likewise, the dangling else only exists because `if` can
*nest* inside `if`. For each new structure, the most useful question is
"what happens when this appears inside each existing structure, and each
existing structure inside it?"

---

## 12. MIPS vs ARM, and the AST audit

Both are separate documents with full listings:

- **[docs/mips_vs_arm.md](docs/mips_vs_arm.md)** compiles `sign()` from section 4 for both. MIPS turns a comparison into a *value* (`slt`). ARM sets *flags* (`cmp`) and can make almost any instruction conditional (predication).

  | Listing | Instructions | Real instructions | Branches |
  |---|---|---|---|
  | MIPS, this compiler | 28 | 44 (`sgt`/`seq`/`sne` are pseudo-instructions) | 4 |
  | ARM, same translation | 37 | 37 | 4 |
  | MIPS, hand-optimized | 9 | 9 | 4 |
  | ARM, hand-optimized | 9 | 9 | **0** |

  It also has a file-by-file table for retargeting. Six of ten source units don't change at all, because everything up to the TAC is target-independent. Only `codegen.c` and the peephole rules would be rewritten.
- **[docs/ast_audit.md](docs/ast_audit.md)** audits four programs node by node: the dangling else, logical precedence, an else-if chain, and switch fall-through, the last one traced into TAC. No defects were found. It found one inefficiency, listed below.

---

## 13. Known limitations

- **`&&` and `||` don't short-circuit** (section 6). This matters only for
  operands with side effects or that can trap. The fix is designed and is the
  next step.
- **Redundant normalization.** `a > 0 && b > 0` normalizes the comparison
  results with `sne`, although `sgt` already produced 0/1. That's two wasted
  instructions per `&&` of comparisons. The code generator would need to
  remember which temporaries hold a 0/1 value.
- **`switch` always uses a compare chain**, never a jump table.
- **Case labels are literal numbers**, not constant expressions.
- The hidden `__swN = x` copy stays in the TAC when copy propagation has
  already replaced its uses. Dead-store elimination for variables applies
  only to functions without labels (a Project 4 limitation).
- From earlier milestones: no data-flow analysis (the optimizer forgets
  everything at each label), no array bounds checking, at most four
  parameters, no global initializers, global data limited by SPIM's 64 KB
  default, and `main` cannot be called.

---

## 14. Testing

```bash
make check        # = make unittest + make test
```

**Current result: 193 / 193 passing** (48 unit tests and 145 regression
runs). Every program that compiles is run twice, fully optimized and with
every optimization off, and both must print the expected output. The
compiler builds with 0 warnings under `-Wall` and runs clean under
AddressSanitizer and UBSan on all 174 compiles of the test and benchmark
programs.

**Previous topics' tests still pass:** all 111 Project 2, 3 and 4
regression runs (`t2_*`, `ast_demo`, `t3_*`, `t4_*`) run unchanged on every
`make test`. Two Project 4 expected-error files (`t4_20`, `t4_21`) were
updated, because the message now says `'break' is not inside any loop or
switch`. The program and the line number are the same.

**Random differential testing.** A generator produced 600 programs. They
contain nested `if`/`else` (including unbraced dangling elses), `&&`, `||`,
`!`, `switch` with fall-through and `default` in any position, loops with
`break`/`continue`, functions and arrays. Each one ran through this compiler
in five modes (default, `-O0`, `-nopeep`, `-O0 -nopeep`, `-nofuse`) and
through `gcc`. **All 600 matched in every mode.**

| Test | Checks |
|---|---|
| `t5_01`–`t5_05` | Supplied: if, dangling else, logical operators, switch, nested switch |
| `t5_06_nested_if` | Four levels of nesting, every path taken once; a four-level `if` inside a loop with `break` |
| `t5_07_dangling_else_four_cases` | All four `(a, b)` combinations, with the output each reading would give |
| `t5_08_logical_truth_table` | Truth tables, `2 && 1` = 1, `2 && 4` = 1, negatives, `!!7` = 1 |
| `t5_09_logical_precedence` | Eight expressions whose value changes under the wrong grouping |
| `t5_10_decisions_in_programs` | Decisions with loops, arrays and functions: search, max, count, else-if chains |
| `t5_11_switch` | Fall-through, default first, grouped cases, negative cases, no match, evaluated once, return in a case, empty switch |
| `t5_12_switch_and_loops` | `break` leaves the switch, `continue` reaches the loop, a loop in a case, nested switch |
| `t5_13_eager_evaluation` | Documents that both operands run (where C would differ) |
| `t5_14_constant_conditions` | Four warnings, checked word for word by a `.warn` file; no warning for `while (1)` |
| `t5_15_readme_example` | The program from section 4 and the ARM comparison |
| `t5_20_errors_switch` | Duplicate case value, second default |
| `t5_21_errors_jumps` | `continue` in a switch outside any loop, `break` outside both |
| `t5_22_errors_logic_syntax` | A single `&`, a variable as a case label, `case` outside a switch |

The `.out` files for my tests come from the hand-worked values in each file's
header. I checked those values against `gcc`, and they match for every test
except `t5_13`, which documents the one intended difference.

---

## 15. CST-405 Compiler Design Checklist

| Checklist item | Where |
|---|---|
| Lexical analyzer | `scanner.l` (logical operators and `:` added) |
| Syntax analyzer: scans tokens, verifies the grammar | `parser.y` (Bison LALR(1), **0 conflicts**, dangling else resolved) |
| Symbol table | `symtab.c` (storage) and the scope stack in `semantic.c` (visibility) |
| Parse tree creation functions and display | `ast.c`, including `SWITCH`, `CASE`, `DEFAULT` and `&&`/`\|\|`/`!` |
| Syntax errors with location | Error productions with line, column and caret (`t5_22`) |
| Certifies correct code when there are no lexical or syntax errors | `main.c`: "✓ Parse succeeded" |
| Semantic analyzer (separate file) | `semantic.c`, including the switch checks and constant-condition warnings |
| Semantic errors with location | `t5_20`, `t5_21` |
| Generates 3-address code, saved to a file | `tac.c`; `<output>.tac`, `<output>.optimized.tac` |
| Flow optimization | Branch simplification, jump threading, jump-to-next, unreachable code, unused labels |
| Peephole optimization | `peephole.c`, including the new compare-and-branch fusion |
| Other optimizations | Folding (now including `!`, `&&`, `\|\|`), propagation, algebraic, dead code, dead stores |
| Code generator: MIPS for SPIM/QtSPIM, saved to a file | `codegen.c`; `<output>.s` |

---

## 16. Project layout

```
compiler/
  scanner.l            Phase 1   tokens, lexical errors
  parser.y             Phase 2   grammar, precedence, AST-building actions, syntax errors
  ast.c / ast.h        Phase 2   AST node constructors and printer
  semantic.c / .h      Phase 3   scope stack, two-pass checks, loop/switch checks, warnings
  tac.c / tac.h        Phase 4/5 AST -> TAC (if, loop, logic and switch lowering), optimizer
  codegen.c / .h       Phase 6   TAC -> MIPS, register cache, frames, calls
  symtab.c / .h        Phase 6   name -> storage location
  peephole.c / .h      Phase 6   peephole optimizer over the MIPS, including fusion
  main.c                         the six-phase driver
  benchmarks/                    hot_loop.cm, decisions.cm, measure.sh
  tests/*.cm                     test programs
  tests/expected/                expected output (.out), errors (.err) or warnings (.warn)
  tests/run_tests.sh             regression runner
  tests/unit/                    optimizer and peephole unit tests
docs/
  mips_vs_arm.md                 the MIPS vs ARM comparison
  ast_audit.md                   the AST audit
```

## 17. Credits

The course starter code supplied the headers, the reference scanner, the
`parser.y` prologue, the TAC list and temporary-allocation machinery, Parts
1–3 of `codegen.c`, the `main.c` driver, and tests `t2_01`–`t2_06`,
`t3_01`–`t3_05`, `t4_01`–`t4_06` and `t5_01`–`t5_05`. Everything else is my
own work, including every Project 5 phase change, tests `t5_06`–`t5_22`, the
benchmark, the fusion optimization and both documents in `docs/`. Each source
file's header comment lists its credits.
