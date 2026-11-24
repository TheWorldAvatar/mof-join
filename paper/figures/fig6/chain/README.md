# How the Figure 6 tables were made

fig_median/ = the release Figure 6, SI Figure 3 and SI Figure 4 on this rule: one median reference record per
made framework, one origin in panel c, and a variant must beat its own made framework and every other measured made framework with
its nodes and net.

- Tables: out_median_p2/ (candidates.csv with the rule's C3, nearest_k.csv from the single origin, the chain's other tables).
- Made by, in order (copies of the section 2.5 scripts, in scripts/):
  1. build_release_stack.py, run_chain.sh, run_rest.sh, run_fw.sh: the chain on release definitions (records, ties by release
     framework, MOFid chemistry only), with per-framework C1 (scripts/recommend.py, patched copy);
  2. make_highest.py, then make_median.py (median record, one origin, red-triangle records), then make_p2.py (relatives test);
  3. draw_v2.py out_median_p2 fig_median --pick DB1-MIL47V-BDC_B_No4 DB5-hypotheticalMOF_1002240_0_0_3_13_9_12, with
     FIG6_BAND=0.71,1.73 (imports paper_figures/fig6/fig6.py unchanged and patches it in memory; the patched copy is
     scripts/fig6_release.py); paper_figures/si_fig4/si_fig4.py --candidates out_median_p2/candidates.csv --out fig_median.
- Checked by fig_median/verify_p2.py: 26 of 26 PASS (verify_p2.out).
- Numbers for the text: fig_median/text_numbers_median.md (text_numbers.py, text_extra.py); fig_median/fig6_numbers.md.
- Earlier versions moved (not deleted) to _superseded/ (see MOVED.md). make_median.py reads _superseded/out and
  _superseded/out_highest, and make_p2.py reads _superseded/out_median: to rerun them, move those back or change S in each script.
