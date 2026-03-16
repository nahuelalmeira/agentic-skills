#!/usr/bin/env bash
set -euo pipefail

# Compile a LaTeX project with latexmk.
# Usage:
#   compile_latex.sh [root.tex]
# If root.tex is omitted, auto-detect a single file containing \documentclass.
# This script also runs non-fatal workflow validations before compile.

usage() {
  cat <<'EOF'
Usage: compile_latex.sh [root.tex]

Examples:
  compile_latex.sh
  compile_latex.sh main.tex
  compile_latex.sh "Informe Cadena de Procesamiento de Radar Pasivo.tex"
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if ! command -v latexmk >/dev/null 2>&1; then
  echo "Error: latexmk is not installed or not in PATH." >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
validator_script="$script_dir/validate_latex_project.py"

root_tex="${1:-}"

if [[ -n "$root_tex" ]]; then
  if [[ ! -f "$root_tex" ]]; then
    echo "Error: file not found: $root_tex" >&2
    exit 1
  fi
else
  if command -v rg >/dev/null 2>&1; then
    mapfile -d '' tex_candidates < <(
      rg -l -0 '^\\documentclass' --glob '**/*.tex' \
        --glob '!**/.git/**' --glob '!**/build/**' --glob '!**/_build/**' .
    )
  else
    mapfile -d '' tex_candidates < <(
      grep -rIlZ --include='*.tex' '^\\documentclass' .
    )
  fi

  if [[ ${#tex_candidates[@]} -eq 0 ]]; then
    echo "Error: no root .tex file found (no file with \\documentclass)." >&2
    echo "Pass the root .tex file explicitly." >&2
    exit 1
  fi

  if [[ ${#tex_candidates[@]} -eq 1 ]]; then
    root_tex="${tex_candidates[0]#./}"
  else
    for preferred in main.tex report.tex paper.tex thesis.tex; do
      if [[ -f "$preferred" ]]; then
        root_tex="$preferred"
        break
      fi
    done

    if [[ -z "$root_tex" ]]; then
      echo "Error: multiple candidate root .tex files found:" >&2
      for f in "${tex_candidates[@]}"; do
        echo "  - ${f#./}" >&2
      done
      echo "Pass the desired root .tex file explicitly." >&2
      exit 1
    fi
  fi
fi

root_abs="$(cd "$(dirname "$root_tex")" && pwd)/$(basename "$root_tex")"
root_dir="$(dirname "$root_abs")"
root_name="$(basename "$root_abs")"

if command -v rg >/dev/null 2>&1; then
  if rg -q '^\s*\\usepackage(\[[^]]*\])?\{biblatex\}' --glob '*.tex' "$root_dir"; then
    if ! command -v biber >/dev/null 2>&1; then
      echo "Warning: biblatex detected but biber is not installed/in PATH." >&2
    fi
  fi
fi

if [[ -f "$validator_script" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    echo "Running workflow validation: $validator_script $root_abs"
    if ! python3 "$validator_script" "$root_abs"; then
      echo "Warning: validation script exited non-zero. Continuing compilation." >&2
    fi
  else
    echo "Warning: python3 not available; skipping workflow validation checks." >&2
  fi
fi

echo "Compiling: $root_abs"
pushd "$root_dir" >/dev/null
latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error "$root_name"

log_path="${root_name%.tex}.log"
if [[ -f "$log_path" ]]; then
  if command -v rg >/dev/null 2>&1; then
    if rg -q 'Float too large for page' "$log_path"; then
      echo "Warning: LaTeX reported a float too large for the page. Check tables/figures layout." >&2
    fi
    if rg -q 'Overfull \\hbox' "$log_path"; then
      echo "Warning: Overfull \\hbox found. Review potential table/text overflow." >&2
    fi
    if rg -q 'Citation .* undefined' "$log_path"; then
      echo "Warning: Undefined citations found. Check .bib keys and bibliography build." >&2
    fi
    if rg -q 'Reference .* undefined' "$log_path"; then
      echo "Warning: Undefined cross-references found in the document." >&2
    fi
  else
    if grep -q 'Float too large for page' "$log_path"; then
      echo "Warning: LaTeX reported a float too large for the page. Check tables/figures layout." >&2
    fi
    if grep -q 'Overfull \\hbox' "$log_path"; then
      echo "Warning: Overfull \\hbox found. Review potential table/text overflow." >&2
    fi
    if grep -q 'Citation .* undefined' "$log_path"; then
      echo "Warning: Undefined citations found. Check .bib keys and bibliography build." >&2
    fi
    if grep -q 'Reference .* undefined' "$log_path"; then
      echo "Warning: Undefined cross-references found in the document." >&2
    fi
  fi
fi

pdf_path="${root_name%.tex}.pdf"
if [[ -f "$pdf_path" ]]; then
  echo "OK: $root_dir/$pdf_path"
else
  echo "Build finished, but expected PDF not found at: $root_dir/$pdf_path" >&2
fi
popd >/dev/null
