# MIPS vs ARM: how decisions are compiled on each

**Author:** Alissa Head. CST-405 Project 5.

This compares how the same decision code becomes machine code on MIPS (what
this compiler targets) and on 32-bit ARM (A32, the classic ARM instruction
set). It covers both listings, the instruction counts, and what would have
to change, file by file, to retarget the compiler to ARM.

**How the listings were made.** The MIPS listing is the compiler's real
output. I wrote the ARM listings by hand, translating the same optimized TAC
instruction by instruction. No ARM toolchain was available on my machine, so
I checked them by tracing all four test inputs through each listing by hand.
I could not run them.

## 1. The program

`compiler/tests/t5_15_readme_example.cm`:

```c
int sign(int a, int b) {
    if (a > 0 && b > 0) return 1;
    else if (!a || !b) return 0;
    return -1;
}
```

The program prints `1 0 -1 0` for `sign(3,4)`, `sign(0,4)`, `sign(-2,4)` and
`sign(3,0)`.

Both back ends start from the same optimized TAC. That TAC is the same for
every target, which is the point of having an intermediate representation:

```
    t0 = a > 0
    t1 = b > 0
    t2 = t0 && t1
    IF_FALSE t2 GOTO L0
    RETURN 1
L0:
    t2 = !a
    t1 = !b
    t0 = t2 || t1
    IF_FALSE t0 GOTO L2
    RETURN 0
L2:
    RETURN -1
```

## 2. The key difference: values vs flags

| | MIPS | ARM (A32) |
|---|---|---|
| Result of a comparison | A **value** in a register. `slt $d, $a, $b` puts 1 or 0 in `$d`. | **Condition flags** (N, Z, C, V). `cmp a, b` sets the flags and writes no register. |
| Conditional branch | Tests a register: `beqz $d, L`, or compares two registers: `beq $a, $b, L` | Tests the flags: `beq L`, `bgt L`, `ble L` and so on |
| Conditional execution of other instructions | None. Only branches are conditional. | Almost **every** instruction can be conditional (predication): `movgt r0, #1` runs only if the last comparison was "greater than" |
| Getting a 0/1 value | One instruction (`slt`, or the `sgt`/`seq`/`sne` pseudo-instructions) | `cmp` plus two conditional moves (`movgt r3, #1` / `movle r3, #0`) |

The TAC treats a comparison as an expression that produces 0 or 1. That fits
MIPS naturally, and is why `t0 = a > 0` becomes one `sgt`. On ARM, the same
value costs three instructions. But ARM pays that cost only when the 0/1 value
is really needed. When a comparison only decides a branch, ARM uses `cmp` and
then a conditional branch. That is exactly the instruction pair this
project's compare-and-branch fusion builds on MIPS.

## 3. The MIPS listing (the compiler's real output)

```asm
fn_sign:
    addi $sp, $sp, -32        # build activation record
    sw   $ra, 28($sp)         # save return address
    sw   $a0, 0($sp)          # parameter a
    sw   $a1, 4($sp)          # parameter b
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
fn_sign__epilogue:
    lw   $ra, 28($sp)         # restore return address
    addi $sp, $sp, 32         # discard activation record
    jr   $ra                  # return to caller
```

## 4. The ARM listing: the same TAC, translated the same way

This is what a straightforward ARM back end would produce, using the same
strategy as `codegen.c`: every TAC instruction becomes a value in a register,
with eager `&&`/`||` and the same frame layout.

```asm
fn_sign:
    sub   sp, sp, #32          @ build activation record
    str   lr, [sp, #28]        @ save return address (lr, not $ra)
    str   r0, [sp, #0]         @ parameter a (arguments arrive in r0-r3)
    str   r1, [sp, #4]         @ parameter b
    ldr   r2, [sp, #0]         @ a
    cmp   r2, #0               @ t0 = a > 0 : compare sets flags...
    movgt r3, #1               @ ...and two predicated moves make the 0/1
    movle r3, #0
    ldr   r2, [sp, #4]         @ b
    cmp   r2, #0               @ t1 = b > 0
    movgt r4, #1
    movle r4, #0
    cmp   r3, #0               @ t2 = t0 && t1 : the second compare runs
    cmpne r4, #0               @ only if the first operand was non-zero
    movne r5, #1
    moveq r5, #0
    cmp   r5, #0               @ IF_FALSE t2 GOTO L0
    beq   L0
    mov   r0, #1               @ return 1 (return value in r0)
    b     fn_sign_epilogue
L0:
    ldr   r2, [sp, #0]         @ a
    cmp   r2, #0               @ t2 = !a
    moveq r3, #1
    movne r3, #0
    ldr   r2, [sp, #4]         @ b
    cmp   r2, #0               @ t1 = !b
    moveq r4, #1
    movne r4, #0
    orrs  r5, r3, r4           @ t0 = t2 || t1 ; the "s" sets the flags too
    movne r5, #1               @ normalize to 0/1
    beq   L2                   @ IF_FALSE t0 GOTO L2 (Z flag from orrs)
    mov   r0, #0               @ return 0
    b     fn_sign_epilogue
L2:
    mvn   r0, #0               @ return -1 (mvn = move NOT; ~0 = -1)
fn_sign_epilogue:
    ldr   lr, [sp, #28]        @ restore return address
    add   sp, sp, #32          @ discard activation record
    bx    lr                   @ return to caller
```

## 5. What each machine does at its best (hand-optimized)

To show what each instruction set is good at, here are both versions written
by hand as well as I could. Neither needs a stack frame, because `sign` is a
leaf function that calls nothing.

**MIPS: branches**

```asm
fn_sign:
    blez $a0, L0          # a <= 0: the && is already false
    blez $a1, L0          # b <= 0: the && is false
    li   $v0, 1
    jr   $ra
L0: li   $v0, 0
    beqz $a0, R           # !a: return 0
    beqz $a1, R           # !b: return 0
    li   $v0, -1
R:  jr   $ra
```

**ARM: predication, with no branches except the returns**

```asm
fn_sign:
    cmp   r0, #0          @ flags: a vs 0
    cmpgt r1, #0          @ only if a > 0: flags become b vs 0
    movgt r0, #1          @ "gt" now means a > 0 && b > 0
    bxgt  lr              @ ...return 1
    cmp   r0, #0          @ flags: a vs 0
    cmpne r1, #0          @ only if a != 0: flags become b vs 0
    moveq r0, #0          @ "eq" now means a == 0 || b == 0
    mvnne r0, #0          @ otherwise -1
    bx    lr
```

Hand trace of the ARM version for `(3,0)`: `cmp 3,0` gives gt, so `cmpgt 0,0`
runs and gives eq, which is not gt, so `movgt` and `bxgt` are skipped. Then
`cmp 3,0` gives ne, so `cmpne 0,0` runs and gives eq, `moveq` makes r0 0, and
`mvnne` is skipped. It returns 0, which is correct. I traced all four inputs
through all four listings the same way.

## 6. Instruction counts

| Listing | Instructions written | Real machine instructions | Branches (excluding returns) |
|---|---|---|---|
| MIPS, compiler output (section 3) | 28 | **44** | 4 (`beqz` ×2, `j` ×2) |
| ARM, same translation (section 4) | 37 | 37 | 4 (`beq` ×2, `b` ×2) |
| MIPS, hand-optimized (section 5) | 9 | 9 | 4 |
| ARM, hand-optimized (section 5) | 9 | 9 | **0** |

**Why 28 becomes 44 on MIPS.** `sgt`, `seq` and `sne` are SPIM
*pseudo-instructions*: real MIPS hardware only has "set if less than"
(`slt`), so the assembler builds the others out of several real instructions.
I measured 44 by loading the file into SPIM and
reading the addresses of `fn_sign` and the next function: `0x004000d4 −
0x00400024 = 176 bytes = 44 instructions`. ARM has no pseudo-instructions in
this listing, so what is written is what runs.

**What the counts mean:**

1. **Translated the same way, the two are close** (44 vs 37). ARM's
   "comparison as a value" costs three instructions and MIPS's costs one to
   three, so neither wins clearly when the IR insists on 0/1 values.
2. **Optimized, the instruction count is a tie (9 vs 9), but the shape is
   not.** MIPS needs four branches. ARM needs none, because predication turns
   "skip this instruction" into "do it conditionally." On a pipelined
   processor a mispredicted branch costs several cycles, while a predicated
   instruction that does nothing costs one. For short decisions like this
   one, that is ARM's real advantage.
3. **The gap between generated and hand-optimized code (28 vs 9) is the same
   on both machines.** It comes from the compiler's general strategy (stack
   slots, 0/1 values, eager logic), not from the instruction set. Fusion is a
   first step at closing it: on MIPS it turns a comparison plus `beqz` into
   one branch, which is the MIPS equivalent of ARM's `cmp` plus `bgt`. The
   pseudo-instructions matter here too. Fusing `seq` into `beq` saves 2–3
   real instructions, but fusing `slt` into `bge` saves none, because `bge`
   is itself expanded to `slt` + `bne`. The README's section 10 measures this.

## 7. What would change to retarget the compiler to ARM, file by file

The six-phase structure is what makes this a bounded job: everything up to
and including the TAC is target-independent.

| File | Phase | Changes for ARM? | What and why |
|---|---|---|---|
| `scanner.l` | 1 Lexical | **No** | Tokens describe the source language, not the machine. |
| `parser.y` | 2 Syntax | **No** | The grammar, including the dangling-else resolution, is the same. |
| `ast.c` / `ast.h` | 2 AST | **No** | The tree represents the program, not the machine. |
| `semantic.c` / `.h` | 3 Semantic | **No** | Scope, types and the switch checks are language rules. Both machines have 32-bit `int`, so the constant folding in the warnings is unchanged. |
| `tac.c` / `tac.h` | 4–5 IR + optimizer | **No** | TAC is the contract between front and back end. Every optimization (folding, propagation, flow passes) works on TAC and is reused as is. |
| `symtab.c` / `.h` | 6 Storage | **Small** | Offsets from the stack pointer work the same. The ARM procedure call standard (AAPCS) requires the stack to be 8-byte aligned at calls, so frame sizes must be rounded to 8. |
| `codegen.c` | 6 Code gen | **Rewritten** | Instruction selection: `cmp` plus conditional moves instead of `slt`/`seq`; `ldr`/`str` instead of `lw`/`sw`; register names `r0`–`r12`, `sp`, `lr`. Calls: arguments in `r0`–`r3` (four, the same limit this compiler already has), result in `r0`, `bl`/`bx lr` instead of `jal`/`jr $ra`. Constants: ARM immediates are 8 bits rotated, so large values need `movw`/`movt` or a literal pool. Division: classic A32 has no divide instruction, so `/` becomes a call to a runtime routine (`__aeabi_idiv`). Output: SPIM's `syscall` becomes a call to `printf` or a Linux `svc`. The register cache itself (Parts 1–3: which value is in which register, write-back at labels) carries over unchanged. |
| `codegen.h` | 6 Interface | **No** | Still `generateMIPSFromTAC(tac, file)`; only the name would change. |
| `peephole.c` / `.h` | 6b Peephole | **Rewritten rules, same engine** | The fixed-point sweep and the dead-write scan carry over, but every pattern is MIPS syntax. Fusion would be *unnecessary*, since ARM already compares and branches through flags. It would be replaced by a predication rule: a branch over one or two instructions becomes those instructions with a condition. |
| `main.c` | Driver | **Trivial** | A target flag and the output-file name. |
| `Makefile`, `tests/run_tests.sh` | Testing | **Small** | Run the output under `qemu-arm` instead of `spim`. Every `.out` file stays the same, because the program's output does not depend on the machine. That is the test suite proving the retarget is correct. |

**Summary:** of the ten source units in the table, six would not change at
all: the scanner, parser, AST, semantic analysis, TAC and optimizer, and the
code generator's interface. `symtab` would get a small change and `main.c` a
trivial one. Only the back end (`codegen.c` and the peephole rules) would be
rewritten. That is the front-end/back-end split working as intended.
