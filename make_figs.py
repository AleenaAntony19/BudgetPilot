import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import os

OUT = "/home/claude/rep/figs"
os.makedirs(OUT, exist_ok=True)

BLUE = "#2563c9"
LBLUE = "#9db8e8"
GREY = "#b9b7b0"
DGREY = "#4a4a48"
RED = "#c0504d"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
    "axes.spines.right": False, "axes.edgecolor": "#888", "axes.titleweight": "bold",
    "axes.titlesize": 10, "figure.dpi": 150, "pdf.fonttype": 42,
})

# ---------- Fig: forest plot of contrasts (main and held-out) ----------
rows = [
    ("Scope note alone", -9.5, -16.5, -1.9, -5.4, -14.3, 3.5),
    ("Gate alone", 5.8, -0.3, 12.3, 6.1, -4.8, 16.9),
    ("Note and gate together", -6.2, -14.3, 2.7, -14.6, -22.8, -4.8),
]
fig, axes = plt.subplots(1, 2, figsize=(7.6, 2.9), sharey=True)
for ax, (title, idx, n) in zip(axes, [("Main tasks (40 blocks)", 1, 40), ("Held-out tasks (20 blocks)", 4, 20)]):
    for i, r in enumerate(rows):
        y = len(rows) - 1 - i
        m, lo, hi = r[idx], r[idx + 1], r[idx + 2]
        sig = hi < 0
        col = BLUE if sig else GREY
        ax.plot([lo, hi], [y, y], color=col, lw=3, solid_capstyle="round")
        ax.plot(m, y, "o", color=DGREY if not sig else "#0b3a8a", ms=7)
        ax.text(hi + 1.2, y, f"{m:+.1f}%", va="center", fontsize=8.5, color=DGREY)
    ax.axvline(0, color="#555", lw=0.8)
    ax.set_title(title, loc="left")
    ax.set_xlim(-28, 24)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows][::-1])
    ax.set_xlabel("Change in billing units vs baseline (%)")
    ax.grid(axis="x", alpha=0.25)
fig.text(0.01, -0.02, "Dot = mean paired change, bar = 95% bootstrap interval. Blue: interval entirely below zero (saving). Grey: interval includes zero.",
         fontsize=7.5, color="#555")
fig.tight_layout()
fig.savefig(f"{OUT}/forest.pdf", bbox_inches="tight")
plt.close(fig)

# ---------- Fig: per-task change ----------
tasks = ["t1_discount", "t2_cart_quantity", "t3_sku_case", "t4_eu_tax", "t5_out_of_stock",
         "t6_rename_format_money", "t9_free_delivery", "t10_loyalty_discount",
         "t7_slugify*", "t8_report_count*", "t11_catalog_search*", "t12_rename_items*"]
note = [-12.6, -10.6, 24.8, -35.4, -27.7, -9.7, 3.0, -7.8, -8.5, -25.4, 10.5, 1.6]
gate = [4.1, 3.8, 1.6, 14.8, 16.1, -5.2, 2.9, 8.0, 5.8, 8.0, 3.7, 6.8]
both = [-12.3, -7.8, 43.7, -31.8, -28.1, -8.5, 3.0, -7.8, -13.0, -27.1, -13.9, -4.3]
y = np.arange(len(tasks))
h = 0.26
fig, ax = plt.subplots(figsize=(7.2, 4.6))
ax.barh(y - h, note, h, color=BLUE, label="Note only")
ax.barh(y, gate, h, color=GREY, label="Gate only")
ax.barh(y + h, both, h, color=LBLUE, label="Note + gate")
ax.axvline(0, color="#444", lw=0.8)
ax.axhline(7.5, color="#999", lw=0.7, ls="--")
ax.set_yticks(y)
ax.set_yticklabels(tasks)
ax.invert_yaxis()
ax.set_xlabel("Change in mean billing units vs baseline (%), 5 repeats per task")
ax.legend(frameon=False, loc="lower right")
ax.text(-48, 7.75, "held-out tasks (*) below this line", fontsize=7.5, color="#666")
ax.set_xlim(-50, 50)
ax.grid(axis="x", alpha=0.25)
fig.tight_layout()
fig.savefig(f"{OUT}/pertask.pdf", bbox_inches="tight")
plt.close(fig)

# ---------- Fig: behaviour per arm (turns, tool calls, total tokens relative to baseline) ----------
arms = ["Baseline", "Note", "Gate", "Note + gate"]
turns = [6.5, 5.0, 6.8, 5.2]
calls = [10.1, 8.1, 10.5, 7.7]
tokens = [160896, 127764, 168161, 130614]
bu = [59644, 55167, 62058, 53988]
fig, axs = plt.subplots(1, 3, figsize=(7.6, 2.6))
cols = [GREY, BLUE, "#8d8b85", LBLUE]
for ax, vals, ttl, fmt in zip(axs, [turns, calls, [t / 1000 for t in tokens]],
                              ["Model turns per run", "Tool calls per run", "Total tokens per run (thousands)"],
                              ["{:.1f}", "{:.1f}", "{:.0f}"]):
    bars = ax.bar(arms, vals, color=cols)
    ax.set_title(ttl, loc="left", fontsize=9)
    ax.set_ylim(0, max(vals) * 1.2)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals) * 0.02, fmt.format(v), ha="center", fontsize=8)
    ax.tick_params(axis="x", labelrotation=30, labelsize=8)
fig.tight_layout()
fig.savefig(f"{OUT}/behaviour.pdf", bbox_inches="tight")
plt.close(fig)

# ---------- Fig: what the gate would do (baseline vs note) and what it did (gate arm) ----------
rules = ["grep_head_limit\n(rewrite)", "bash_grep_recursive", "bash_full_suite", "bash_cat_large",
         "bash_ls_recursive", "budget_reached", "glob_repo_wide"]
baseline_would = [61, 17, 12, 6, 3, 5, 0]
note_would = [34, 0, 0, 0, 1, 4, 0]
gate_acted = [68, 13, 3, 3, 5, 4, 1]
x = np.arange(len(rules))
w = 0.27
fig, ax = plt.subplots(figsize=(7.4, 3.2))
ax.bar(x - w, baseline_would, w, color=GREY, label="Baseline: calls the gate would have acted on (logged)")
ax.bar(x, note_would, w, color=LBLUE, label="Note only: calls the gate would have acted on (logged)")
ax.bar(x + w, gate_acted, w, color=BLUE, label="Gate only: calls the gate acted on")
ax.set_xticks(x)
ax.set_xticklabels(rules, fontsize=7.5)
ax.set_ylabel("Events over 60 runs per arm")
ax.legend(frameon=False, fontsize=7.5, loc="upper right")
ax.grid(axis="y", alpha=0.25)
fig.tight_layout()
fig.savefig(f"{OUT}/gate.pdf", bbox_inches="tight")
plt.close(fig)

# ---------- Fig: test suite growth ----------
labels = ["baseline", "t1", "t2", "t3", "t4", "t5", "t6", "t9pdf", "t7iso", "t7hook", "api-fix", "final", "t9pdf2"]
total = [645, 669, 682, 700, 711, 720, 729, 738, 745, 747, 751, 751, 752]
passed = [640, 664, 677, 695, 706, 715, 724, 733, 740, 742, 746, 746, 747]
fig, ax = plt.subplots(figsize=(7.2, 2.8))
xs = np.arange(1, 14)
ax.plot(xs, total, "-o", color=GREY, ms=4, label="Tests collected")
ax.plot(xs, passed, "-o", color=BLUE, ms=4, label="Tests passed")
ax.set_xticks(xs)
ax.set_xlabel("Checkpoint (13 recorded runs of the whole suite)")
ax.set_ylabel("Tests")
ax.set_ylim(620, 770)
ax.text(1, 765, "645 → 752 tests; 1 known failure and 4 skips at every checkpoint", fontsize=8, color="#555", va="top")
ax.legend(frameon=False, loc="lower right")
ax.grid(alpha=0.25)
fig.tight_layout()
fig.savefig(f"{OUT}/tests.pdf", bbox_inches="tight")
plt.close(fig)
print("ok")
