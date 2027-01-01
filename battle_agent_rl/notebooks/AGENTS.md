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

## Rule 3 — Concise, complete tables

Do not include a table column when its value is the same for every row; state
the shared value in supporting text instead. Do not display cell values in a
truncated form. Summarize long values such as arrays or lists in readable text,
or present them separately in a form that shows the complete value.

## Rule 4 — Terminology and metric definitions

All non-self-explanatory terms used in table columns, plot axes, legends, and
titles must be defined at or near their first use in the notebook. Definitions
must be concise, understandable, and focused on meaning rather than
implementation details. Format each defined term in **bold font** at its
definition. Terms already defined need not be defined again and must be used
consistently throughout the notebook.

