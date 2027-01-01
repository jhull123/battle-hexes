# Notebook standards

## Rule 1 — Plot and table titles

All plots and tables must have a clear, descriptive title. Give each figure a
figure-level title; when it contains multiple panels with different metrics,
title each panel as well. Put a visible title immediately before every displayed
table, including tables rendered from pandas DataFrames. If any output precedes
the title in the same cell (for example, printed text, another table, or a
plot), put exactly one `<br>` before the title. If the title is the first output
in its cell, do not add a break.

## Rule 2 — Notebook organization

Use Markdown headings to organize notebooks into logical sections and
subsections. Distinct analytical activities should have their own subsection.
Start each analytical subsection with a brief Markdown introduction that states
its purpose. Do not use headings solely to title individual tables or plots.
