# AST audit: four Project 5 programs

**Author:** Alissa Head. CST-405 Project 5.

An AST audit checks that the tree the parser builds says what the source
means. If the tree is wrong, every later phase faithfully compiles the wrong
program, and the tests may still pass by luck. The decisions in this project
are exactly where a tree can quietly go wrong:

- an `else` attached to the wrong `if`
- `&&` and `||` grouped the wrong way round
- `!` applied to too much or too little
- `case` bodies given the wrong statements

**Method.** For each program I wrote down, before looking, the tree that C's
rules require. Then I printed the real tree with `./minicompiler FILE out.s`
(Phase 2 prints the AST) and compared them node by node. All the trees below
are the compiler's real output, copied without changes. The audit's verdict
is in the last column of each checklist.

How to read the printout: a node's children are indented two spaces below
it. `IF` has two or three children: the condition, the then-branch, and an
`ELSE` child only if there is an else. `BINOP '!'` and `BINOP 'unary -'`
have a single child.

---

## Program 1: the dangling else (`tests/t5_07_dangling_else_four_cases.cm`)

```c
int f(int a, int b) {
    if (a) if (b) print(1); else print(2);
    return 0;
}
```

**What C requires.** The `else` belongs to the nearest unmatched `if`, the
inner one, so this means `if (a) { if (b) print(1); else print(2); }`.

**The real tree:**

```
FUNC_DEF int f
  PARAM int a
  PARAM int b
  IF
    VAR a
    IF
      VAR b
      PRINT
        NUM 1
    ELSE
      PRINT
        NUM 2
  RETURN
    NUM 0
```

| Check | Expected | In the tree | OK? |
|---|---|---|---|
| The outer `IF` has no else | 2 children | `VAR a`, inner `IF`: 2 children | ✔ |
| The inner `IF` owns the `ELSE` | `ELSE` indented under the inner `IF` | `ELSE` is at the same depth as `VAR b`, inside the inner `IF` | ✔ |
| The then-branch of the inner `IF` | `print(1)` | `PRINT NUM 1` | ✔ |
| The else-branch | `print(2)` | `PRINT NUM 2` | ✔ |
| `return 0` is not part of either `if` | sibling of the outer `IF` | `RETURN` at function-body depth | ✔ |

**Why this tree and no other.** The grammar alone is ambiguous here. Bison
would report a shift/reduce conflict on `ELSE` and pick "shift" by default,
which happens to be right. I resolve it explicitly instead, so the choice is
documented and the build has no conflict warnings: `%prec LOWER_THAN_ELSE`
on the plain-`if` rule tells Bison that reducing a bare `if` ranks below
shifting an `else`. The runtime test confirms the tree. With `(a, b) = (1, 0)`
the program prints 2, and `(0, 1)` and `(0, 0)` print nothing. If the else
belonged to the outer `if`, those last two would print 2.

---

## Program 2: logical precedence (`tests/t5_09_logical_precedence.cm`)

Four of the eight expressions, each one built so a wrong grouping changes the
value:

```c
print(a || b && c);
print(!d + 1);
print(!b == d);
print(!b || a && c);
```

**What C requires.** From loosest to tightest: `||`, then `&&`, then `==`,
then `+`, then unary `!`. So these mean `a || (b && c)`, `(!d) + 1`,
`(!b) == d` and `(!b) || (a && c)`.

**The real trees:**

```
  PRINT
    BINOP '||'
      VAR a
      BINOP '&&'
        VAR b
        VAR c
  PRINT
    BINOP '+'
      BINOP '!'
        VAR d
      NUM 1
  PRINT
    BINOP '=='
      BINOP '!'
        VAR b
      VAR d
  PRINT
    BINOP '||'
      BINOP '!'
        VAR b
      BINOP '&&'
        VAR a
        VAR c
```

| Check | Expected | In the tree | OK? |
|---|---|---|---|
| `&&` binds tighter than `\|\|` | `\|\|` at the root, `&&` below it | `BINOP '\|\|'` root with `BINOP '&&'` as its right child | ✔ |
| `!` binds tighter than `+` | `+` at the root, `!` applies to `d` only | `BINOP '+'` with children `BINOP '!' (VAR d)` and `NUM 1` | ✔ |
| `!` binds tighter than `==` | `==` at the root | `BINOP '=='` with `BINOP '!' (VAR b)` on the left | ✔ |
| Both rules at once | `\|\|` root, `!b` on the left, `a && c` on the right | exactly that | ✔ |
| `!` has one child | single operand | every `BINOP '!'` has one child | ✔ |

**Why it matters.** With `a=1, b=0, c=0, d=5`, the wrong grouping of
`!b == d` (that is, `!(b == d)`) gives 1, while the correct tree gives 0. A
compiler that got the precedence table wrong would compile and run without
complaint and simply print the wrong number. The precedence lines in
`parser.y` put `OR` above `AND` above `EQ NE`, because Bison ranks lines
written later as tighter, and `'!'` is on the last line, tightest of all.

---

## Program 3: an else-if chain with logic (`tests/t5_15_readme_example.cm`)

```c
int sign(int a, int b) {
    if (a > 0 && b > 0) return 1;
    else if (!a || !b) return 0;
    return -1;
}
```

**What C requires.** `else if` is not a separate construct. It is an `else`
whose statement happens to be another `if`. Each condition groups
comparisons below `&&`/`||`, so the first is `(a > 0) && (b > 0)`.

**The real tree:**

```
FUNC_DEF int sign
  PARAM int a
  PARAM int b
  IF
    BINOP '&&'
      BINOP '>'
        VAR a
        NUM 0
      BINOP '>'
        VAR b
        NUM 0
    RETURN
      NUM 1
  ELSE
    IF
      BINOP '||'
        BINOP '!'
          VAR a
        BINOP '!'
          VAR b
      RETURN
        NUM 0
  RETURN
    BINOP 'unary -'
      NUM 1
```

| Check | Expected | In the tree | OK? |
|---|---|---|---|
| `else if` is an `IF` nested inside `ELSE` | `ELSE` → `IF` | `ELSE` has one child, an `IF` | ✔ |
| The inner `IF` has no else of its own | 2 children | condition and `RETURN 0` | ✔ |
| Comparisons bind tighter than `&&` | `&&` at the root of the condition | `BINOP '&&'` over two `BINOP '>'` | ✔ |
| `!` applies to one variable each | `(!a) \|\| (!b)` | `BINOP '\|\|'` over two one-child `BINOP '!'` | ✔ |
| `return -1` follows the whole chain | sibling of the outer `IF` | `RETURN` at function-body depth | ✔ |
| `-1` is negation applied to a constant | `unary -` over `NUM 1` | as shown. The optimizer folds it to `RETURN -1`. | ✔ |

**One more check: the tree is complete enough for the semantic analyzer.**
An `int` function should return on every path, and `alwaysReturns` in
`semantic.c` checks that on this tree. The `if` chain alone doesn't cover
every path, because the inner `IF` has no `ELSE`. The final `RETURN` does, so
the analyzer prints no "can reach its end without a return" warning. If the
tree had lost that last statement, the warning would appear.

---

## Program 4: switch with fall-through (`tests/t5_11_switch.cm`)

```c
int f(int x) {
    switch (x) {
        case 1: print(10); break;
        case 2: print(20);
        case 3: print(30); break;
        default: print(0);
    }
    return 0;
}
```

**What C requires.** Four clauses, in source order. `case 2` has no `break`,
so at run time it continues into `case 3`. The tree must keep the clauses in
order and keep each `BREAK` where it was written, because fall-through is a
property of the order, not of any single clause.

**The real tree:**

```
FUNC_DEF int f
  PARAM int x
  SWITCH
    VAR x
    CASE 1
      PRINT
        NUM 10
      BREAK
    CASE 2
      PRINT
        NUM 20
    CASE 3
      PRINT
        NUM 30
      BREAK
    DEFAULT
      PRINT
        NUM 0
  RETURN
    NUM 0
```

| Check | Expected | In the tree | OK? |
|---|---|---|---|
| The controlling expression is the first child | `VAR x` | `VAR x` | ✔ |
| The clauses are in source order | 1, 2, 3, default | `CASE 1`, `CASE 2`, `CASE 3`, `DEFAULT` | ✔ |
| `case 2` has no `BREAK` (fall-through) | `PRINT` only | `PRINT NUM 20`, then the next clause | ✔ |
| `BREAK` stays inside its clause | under `CASE 1` and `CASE 3` | as shown | ✔ |
| The case values are constants stored in the node | `CASE 1` etc. | values are part of the node, not child expressions | ✔ |

**From tree to TAC.** The audit continues one phase further, because a
correct tree can still be lowered wrongly. The optimized TAC for `f`:

```
    __sw0 = x
    t0 = x == 1
    IF_TRUE t0 GOTO L0      <- dispatch: test every case first...
    t0 = x == 2
    IF_TRUE t0 GOTO L1
    t0 = x == 3
    IF_TRUE t0 GOTO L2
    GOTO L3                 <- ...no match: go to default
L0:
    PRINT 10
    GOTO L4                 <- break
L1:
    PRINT 20                <- no GOTO: falls into L2, exactly like the tree
L2:
    PRINT 30
    GOTO L4                 <- break
L3:
    PRINT 0
L4:                         <- end of switch
    RETURN 0
```

The bodies are laid out in the same order as the clauses in the tree, so
fall-through needs no code at all: `case 2` simply doesn't jump. The
controlling expression is copied into `__sw0` once. Here copy propagation
then replaced `__sw0` with `x`, which is safe because nothing assigns to `x`
inside the dispatch. When the expression has side effects, such as
`switch (next())` in the same test file, the call happens exactly once, and
the output `1 30` proves it.

---

## Result

| Program | Construct audited | Nodes checked | Verdict |
|---|---|---|---|
| `t5_07` | dangling else | 5 | correct |
| `t5_09` | `\|\|` `&&` `!` `==` `+` precedence | 5 | correct |
| `t5_15` | else-if chain, logic inside conditions | 6 | correct |
| `t5_11` | switch: clause order, fall-through, break | 5, plus the TAC | correct |

No defects were found in the trees. The audit did find one inefficiency one
phase later, in the MIPS for program 3. The code generator normalizes the
operands of `&&` to 0/1 with `sne` even when they come from a comparison and
are already 0/1 (`sgt` then `sne` on the same value). The program is still
correct, just two instructions longer than it needs to be. It is listed in the
README's limitations as the next optimization to make.
