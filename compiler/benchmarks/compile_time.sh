#!/bin/bash
# ============================================================================
# Compilation time:  ./benchmarks/compile_time.sh [sizes...]   (make compile-time)
# ----------------------------------------------------------------------------
# Measures how long THE COMPILER takes, phase by phase, as its input grows.
# (How fast the COMPILED PROGRAM runs is a different question, answered by
# measure.sh.)
#
# Input:   straight-line programs of N statements from make_straight.py, so
#          the input size is the only thing that changes between rows.
# Metric:  CPU milliseconds per phase, from the driver's own timing table
#          (main.c calls clock() around each phase).  CPU time leaves out time
#          the process spent waiting, so it measures the compiler's work
#          rather than how busy the machine was.
# Repeats: each size is compiled three times; the table shows the MEDIAN
#          and the spread (max - min) of the total.
#
# CPU time still varies a little from run to run (caches, frequency
# scaling), unlike SPIM's instruction counts, which is why the spread is
# reported.
# ============================================================================
cd "$(dirname "$0")/.." || exit 1
SIZES=${*:-1000 2000 4000 8000 16000 32000}   # each row doubles the input
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
[ -x ./minicompiler ] || make -s >/dev/null || exit 1

median() { tr ' ' '\n' | grep -v '^$' | sort -g | sed -n '2p'; }   # middle of 3
spread() { tr ' ' '\n' | grep -v '^$' | sort -g | awk 'NR==1{a=$1} {b=$1} END{printf "%.1f", b-a}'; }

printf "%-8s %9s %9s %9s %9s %10s %9s %10s %8s\n" \
       "N" "lex+parse" "AST" "semantic" "TAC" "optimize" "codegen" "TOTAL" "spread"
for n in $SIZES; do
    python3 benchmarks/make_straight.py "$n" > "$TMP/s.cm"
    declare -a col=("" "" "" "" "" "" "")
    for run in 1 2 3; do
        # the six phase lines and TOTAL each end in "<number> ms"
        mapfile -t ms < <(./minicompiler "$TMP/s.cm" "$TMP/s.s" 2>/dev/null |
                          grep -E '^ +[1-6]\. .* ms$|^ +TOTAL .* ms$' | awk '{print $(NF-1)}')
        for i in 0 1 2 3 4 5 6; do col[$i]="${col[$i]} ${ms[$i]}"; done
    done
    printf "%-8s %9s %9s %9s %9s %10s %9s %10s %8s\n" "$n" \
        "$(echo ${col[0]} | median)" "$(echo ${col[1]} | median)" "$(echo ${col[2]} | median)" \
        "$(echo ${col[3]} | median)" "$(echo ${col[4]} | median)" "$(echo ${col[5]} | median)" \
        "$(echo ${col[6]} | median)" "$(echo ${col[6]} | spread)"
done
echo "(milliseconds; median of 3 runs; spread = max - min of the 3 totals)"
