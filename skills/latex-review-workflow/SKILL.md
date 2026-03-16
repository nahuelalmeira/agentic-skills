---
name: latex-review-workflow
description: Reusable LaTeX editing and review workflow with compile-after-change checks, bibliography rigor (biblatex+biber by default), citation/source validation, markdown-leak detection, section-per-file structure checks, and table-fit warnings.
---

# LaTeX Review Workflow

## Build workflow

1. Prefer this skill's standardized compiler entrypoint.
- Run `<skill_dir>/scripts/compile_latex.sh [root.tex]` with the working directory set to the target repository root (or document root).
- If `root.tex` is omitted, the script auto-detects a single `\documentclass` root and errors on ambiguity.
- The script runs pre-compile validation plus `latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error`.

2. If a repository mandates a different build command, follow repo-native build automation.
- Check `Makefile`, project scripts, CI config, or documented docs.
- Use repo-native commands when they materially differ from the standardized script.

3. Recompile after any of these changes.
- `.tex` content
- figure files included by the report
- bibliography/citation inputs (`.bib`, citation keys, bibliography style/backend)

4. Verify each build result.
- command exits successfully
- output PDF updates
- unresolved references/citations are addressed or explicitly reported
- validation warnings are reviewed and either fixed or explicitly acknowledged

## Project structure defaults

1. Unless the project states otherwise, use one independent `.tex` file per top-level section.
- Keep `main.tex` (or root file) as an orchestrator with `\input{...}` / `\include{...}`.
- Prefer a `sections/` directory with one file per section.

2. Project-specific overrides are allowed, but must be explicit.
- Use an explicit marker comment when intentionally violating this default:
- `% latex-skill: allow-monolithic-sections`

## Bibliography and reference rigor

1. Default bibliography stack is `biblatex + biber`.
- Store references in a `.bib` file (default `references.bib` unless project uses another name).
- Default style is IEEE unless project explicitly overrides.

Baseline preamble pattern:

```tex
\usepackage[backend=biber,style=ieee,sorting=none]{biblatex}
\addbibresource{references.bib}
```

Baseline bibliography output pattern:

```tex
\printbibliography
```

2. Legacy BibTeX commands are fallback-only.
- `\bibliography{...}` and `\bibliographystyle{...}` should be treated as non-default.
- Warn when used unless project documentation explicitly requires it.

3. Citation keys must exist.
- Every cited key (`\cite{...}`, `\citep{...}`, etc.) must resolve to an entry in the active `.bib` file(s).
- Missing keys must be reported as warnings with the key list.

4. Source existence and metadata must be validated whenever identifiers exist.
- For DOI entries: query Crossref and compare title/author/year.
- For ISBN entries: query ISBN metadata (OpenLibrary) and compare title/year (author when available).
- For arXiv IDs: query arXiv metadata and compare title/author/year.
- If lookup fails, identifier is invalid/unresolvable, or fields mismatch, raise warnings.
- If an entry has no DOI/ISBN/arXiv identifier, warn that it is not auto-verifiable.

5. Non-IEEE style is allowed only with explicit project override.
- Use marker comment:
- `% latex-skill: allow-non-ieee-style`

## Markdown leakage detection

1. `.tex` files must not contain raw Markdown syntax.
- Detect and warn on common Markdown artifacts: headings (`#`), fenced code blocks (```), pipe tables, Markdown links (`[text](url)`), and Markdown list markers when outside verbatim-like environments.
- This applies generally, not only to tables.

2. Convert Markdown artifacts to LaTeX equivalents.
- Headings -> `\section{}`/`\subsection{}`
- Links -> `\href{...}{...}` or `\url{...}`
- Tables -> `table`/`tabular`/`longtable` as appropriate

## Reference-order policy

1. Do not reference equations, figures, or tables before they are presented.
- Present the equation/figure/table first, then cite it with `\eqref{...}` or `\ref{...}`.
- If explanatory text appears before the object, use neutral wording such as "the equation below" or "the following table" and place numbered references after the object appears.

2. Treat forward references as warnings that should be fixed unless explicitly requested by the project.

## Table and layout fit policy

1. Prevent oversized tables/floats by default.
- Prefer `tabularx`, `p{}` columns, controlled wrapping, and concise cell text.
- Consider `\small`/`\footnotesize` only after structural fixes.
- Use `longtable` for multi-page tables.
- Use `\resizebox` only as a last resort.

2. Treat layout diagnostics as actionable warnings.
- Warn on `Float too large for page`.
- Warn on overflow indicators like `Overfull \hbox` when they suggest table/text overflow risk.

## Review edit rules

- Keep edits in place. Do not create separate previous/current sections unless explicitly requested.
- Mark deletions with `\reviewdel{...}`.
- Mark insertions with `\reviewadd{...}`.
- Apply markup only to exact changed fragments (word, phrase, or sentence).
- Keep unchanged text uncolored and unmodified.
- Prefer minimal local edits instead of rewriting whole sections.

## Review comment rules

- Use uppercase bracketed author comments for review notes.
- Prefer `\reviewcomment{...}` when the macro exists.
- Fallback to `[COMENTARIO EN MAYUSCULAS]` when the macro is unavailable.

## Line number rules

- Interpret requested line numbers as PDF margin line numbers by default, not `.tex` source lines.
- When easier review is requested, add temporary PDF line numbers and keep a one-toggle disable path.

Optional single-toggle pattern:

```tex
\newif\ifreviewlines
\reviewlinesfalse % set true to enable

\ifreviewlines
  \usepackage[switch]{lineno}
\fi

... % preamble continues

\begin{document}
\ifreviewlines
  \linenumbers
\fi
```

## Validation entrypoint

Run validation only (without compile) with:

```bash
python3 <skill_dir>/scripts/validate_latex_project.py [root.tex]
```

Validation warnings are non-fatal by design; they must still be reviewed and resolved or explicitly justified.

## Output discipline

- Report exactly what text was changed.
- Report compile status after edits.
- Report validation status and warning summary, including:
- bibliography backend/style detected
- missing citation keys
- unresolved/non-verifiable references
- metadata mismatches from DOI/ISBN/arXiv checks
- markdown artifacts detected in `.tex`
- section-per-file policy violations
- table/float fit warnings
- If compilation cannot be run, report why and provide the exact command to run manually.
