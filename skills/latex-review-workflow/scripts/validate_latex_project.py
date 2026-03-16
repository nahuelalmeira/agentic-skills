#!/usr/bin/env python3
"""Validate LaTeX project structure, bibliography integrity, and reference metadata."""

from __future__ import annotations

import difflib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

MAX_REMOTE_CHECKS = int(os.environ.get("LATEX_SKILL_MAX_REMOTE_CHECKS", "30"))
REMOTE_TIMEOUT_SECONDS = float(os.environ.get("LATEX_SKILL_REMOTE_TIMEOUT", "5"))
SKIP_REMOTE = os.environ.get("LATEX_SKILL_SKIP_REMOTE_CHECK", "").strip() == "1"

MARKER_ALLOW_MONOLITHIC = "latex-skill: allow-monolithic-sections"
MARKER_ALLOW_NON_IEEE = "latex-skill: allow-non-ieee-style"


@dataclass
class WarningItem:
    code: str
    message: str


def warn(warnings: List[WarningItem], code: str, message: str) -> None:
    warnings.append(WarningItem(code=code, message=message))


def strip_comments(line: str) -> str:
    out: List[str] = []
    escaped = False
    for ch in line:
        if ch == "%" and not escaped:
            break
        out.append(ch)
        escaped = ch == "\\" and not escaped
        if ch != "\\":
            escaped = False
    return "".join(out)


def normalize_text(value: str) -> str:
    value = value or ""
    value = re.sub(r"\\[a-zA-Z]+\*?", " ", value)
    value = value.replace("{", " ").replace("}", " ")
    value = value.replace("~", " ")
    value = re.sub(r"[^a-zA-Z0-9 ]+", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip().lower()


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def resolve_tex_include(base_file: Path, include_target: str) -> Path:
    candidate = Path(include_target)
    if not candidate.suffix:
        candidate = candidate.with_suffix(".tex")
    if not candidate.is_absolute():
        candidate = (base_file.parent / candidate).resolve()
    return candidate


def find_root_tex(root_arg: Optional[str]) -> Path:
    if root_arg:
        root = Path(root_arg).resolve()
        if not root.is_file():
            raise FileNotFoundError(f"Root TeX file not found: {root}")
        return root

    tex_candidates = []
    for tex in Path.cwd().rglob("*.tex"):
        try:
            text = tex.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = tex.read_text(encoding="latin-1")
        if re.search(r"^\s*\\documentclass", text, flags=re.MULTILINE):
            tex_candidates.append(tex.resolve())

    if not tex_candidates:
        raise FileNotFoundError("No .tex root file with \\documentclass was found")
    if len(tex_candidates) == 1:
        return tex_candidates[0]

    preferred = ["main.tex", "report.tex", "paper.tex", "thesis.tex"]
    for name in preferred:
        for candidate in tex_candidates:
            if candidate.name == name:
                return candidate
    names = ", ".join(str(p) for p in tex_candidates)
    raise RuntimeError(f"Multiple root TeX files found; pass one explicitly: {names}")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1")


def extract_includes(text: str) -> List[str]:
    return re.findall(r"\\(?:input|include)\s*\{([^}]+)\}", text)


def collect_tex_graph(root_tex: Path, warnings: List[WarningItem]) -> Tuple[Set[Path], Dict[Path, List[Path]]]:
    visited: Set[Path] = set()
    edges: Dict[Path, List[Path]] = {}
    stack = [root_tex.resolve()]

    while stack:
        current = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        if not current.exists():
            warn(warnings, "MISSING_TEX", f"Included TeX file does not exist: {current}")
            continue

        text = read_text(current)
        includes = []
        for raw_target in extract_includes(text):
            target = resolve_tex_include(current, raw_target)
            includes.append(target)
            if target not in visited:
                stack.append(target)
        edges[current] = includes

    return visited, edges


def to_noncomment_lines(text: str) -> List[str]:
    return [strip_comments(line) for line in text.splitlines()]


def detect_markdown(path: Path, text: str, warnings: List[WarningItem]) -> None:
    lines = text.splitlines()
    in_verbatim = False
    md_heading = re.compile(r"^\s{0,3}#{1,6}\s+\S")
    md_fence = re.compile(r"^\s*```")
    md_link = re.compile(r"\[[^\]]+\]\([^)]+\)")
    md_table_sep = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
    md_ul = re.compile(r"^\s*[-*+]\s+\S")
    md_ol = re.compile(r"^\s*\d+\.\s+\S")

    for idx, raw_line in enumerate(lines, start=1):
        line = strip_comments(raw_line)
        if re.search(r"\\begin\{(?:verbatim|lstlisting|minted)\}", line):
            in_verbatim = True
        if in_verbatim:
            if re.search(r"\\end\{(?:verbatim|lstlisting|minted)\}", line):
                in_verbatim = False
            continue

        if md_heading.search(line):
            warn(warnings, "MARKDOWN_HEADING", f"{path}:{idx}: Markdown heading syntax found")
        if md_fence.search(line):
            warn(warnings, "MARKDOWN_FENCE", f"{path}:{idx}: Markdown fenced code marker found")
        if md_link.search(line):
            warn(warnings, "MARKDOWN_LINK", f"{path}:{idx}: Markdown link syntax found")
        if md_table_sep.search(line):
            warn(warnings, "MARKDOWN_TABLE", f"{path}:{idx}: Markdown table separator found")
        if md_ul.search(line):
            warn(warnings, "MARKDOWN_BULLET", f"{path}:{idx}: Markdown bullet list marker found")
        if md_ol.search(line):
            warn(warnings, "MARKDOWN_ORDERED", f"{path}:{idx}: Markdown ordered-list marker found")


def parse_options(option_str: str) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for item in option_str.split(","):
        piece = item.strip()
        if not piece:
            continue
        if "=" in piece:
            key, value = piece.split("=", 1)
            parsed[key.strip().lower()] = value.strip().strip("{}")
        else:
            parsed[piece.lower()] = "true"
    return parsed


def extract_bibliography_config(tex_files: Sequence[Path]) -> Tuple[bool, List[Tuple[Path, Dict[str, str]]], Set[Path], bool, bool]:
    biblatex_configs: List[Tuple[Path, Dict[str, str]]] = []
    bib_files: Set[Path] = set()
    has_bibtex_cmd = False
    has_bibliographystyle = False

    for tex in tex_files:
        text = read_text(tex)
        clean = "\n".join(to_noncomment_lines(text))

        for match in re.finditer(r"\\usepackage(?:\[([^\]]*)\])?\{biblatex\}", clean):
            options = parse_options(match.group(1) or "")
            biblatex_configs.append((tex, options))

        for target in re.findall(r"\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}", clean):
            path = Path(target.strip())
            if not path.suffix:
                path = path.with_suffix(".bib")
            if not path.is_absolute():
                path = (tex.parent / path).resolve()
            bib_files.add(path)

        for target_group in re.findall(r"\\bibliography\{([^}]+)\}", clean):
            has_bibtex_cmd = True
            for target in [t.strip() for t in target_group.split(",") if t.strip()]:
                path = Path(target)
                if not path.suffix:
                    path = path.with_suffix(".bib")
                if not path.is_absolute():
                    path = (tex.parent / path).resolve()
                bib_files.add(path)

        if re.search(r"\\bibliographystyle\{[^}]+\}", clean):
            has_bibliographystyle = True

    uses_biblatex = bool(biblatex_configs)
    return uses_biblatex, biblatex_configs, bib_files, has_bibtex_cmd, has_bibliographystyle


def extract_citation_keys(tex_files: Sequence[Path]) -> Set[str]:
    keys: Set[str] = set()
    cite_re = re.compile(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\]\s*)*\{([^}]+)\}")

    for tex in tex_files:
        text = "\n".join(to_noncomment_lines(read_text(tex)))
        for match in cite_re.finditer(text):
            for key in match.group(1).split(","):
                normalized = key.strip()
                if normalized:
                    keys.add(normalized)
    return keys


def parse_bib_entries(content: str) -> Dict[str, Dict[str, str]]:
    entries: Dict[str, Dict[str, str]] = {}
    i = 0
    n = len(content)

    while i < n:
        at = content.find("@", i)
        if at == -1:
            break

        m = re.match(r"@\s*([a-zA-Z]+)\s*([\{\(])", content[at:])
        if not m:
            i = at + 1
            continue

        entry_type = m.group(1).lower()
        open_char = m.group(2)
        close_char = "}" if open_char == "{" else ")"
        start = at + m.end() - 1

        depth = 0
        in_quote = False
        escaped = False
        end = None

        for pos in range(start, n):
            ch = content[pos]
            if ch == "\\" and not escaped:
                escaped = True
                continue
            if ch == '"' and not escaped:
                in_quote = not in_quote
            if not in_quote:
                if ch == open_char:
                    depth += 1
                elif ch == close_char:
                    depth -= 1
                    if depth == 0:
                        end = pos
                        break
            escaped = False

        if end is None:
            break

        inner = content[start + 1 : end]
        key, sep, fields_blob = inner.partition(",")
        key = key.strip()
        if sep and key:
            fields = parse_bib_fields(fields_blob)
            fields["ENTRYTYPE"] = entry_type
            entries[key] = fields
        i = end + 1

    return entries


def parse_bib_fields(blob: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    token: List[str] = []
    chunks: List[str] = []
    depth = 0
    in_quote = False
    escaped = False

    for ch in blob:
        if ch == "\\" and not escaped:
            escaped = True
            token.append(ch)
            continue
        if ch == '"' and not escaped:
            in_quote = not in_quote
        if not in_quote:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(depth - 1, 0)
            elif ch == "," and depth == 0:
                piece = "".join(token).strip()
                if piece:
                    chunks.append(piece)
                token = []
                escaped = False
                continue
        token.append(ch)
        escaped = False

    tail = "".join(token).strip()
    if tail:
        chunks.append(tail)

    for chunk in chunks:
        if "=" not in chunk:
            continue
        name, value = chunk.split("=", 1)
        field = name.strip().lower()
        cleaned = clean_bib_value(value)
        fields[field] = cleaned

    return fields


def clean_bib_value(raw: str) -> str:
    value = raw.strip().rstrip(",").strip()
    if (value.startswith("{") and value.endswith("}")) or (
        value.startswith('"') and value.endswith('"')
    ):
        value = value[1:-1].strip()
    return re.sub(r"\s+", " ", value)


def parse_bib_files(bib_files: Iterable[Path], warnings: List[WarningItem]) -> Dict[str, Dict[str, str]]:
    parsed: Dict[str, Dict[str, str]] = {}
    for bib in bib_files:
        if not bib.exists():
            warn(warnings, "MISSING_BIB", f"Bibliography file not found: {bib}")
            continue
        entries = parse_bib_entries(read_text(bib))
        if not entries:
            warn(warnings, "EMPTY_BIB", f"No parsable BibTeX entries found in {bib}")
            continue
        duplicates = set(parsed).intersection(entries)
        for key in duplicates:
            warn(warnings, "DUPLICATE_BIB_KEY", f"Duplicate bibliography key '{key}' found in {bib}")
        parsed.update(entries)
    return parsed


def has_marker(tex_files: Sequence[Path], marker: str) -> bool:
    lower_marker = marker.lower()
    for tex in tex_files:
        text = read_text(tex).lower()
        if lower_marker in text:
            return True
    return False


def count_sections(text: str) -> int:
    clean = "\n".join(to_noncomment_lines(text))
    return len(re.findall(r"\\section\*?(?:\[[^\]]*\])?\{", clean))


def check_section_layout(root_tex: Path, tex_files: Sequence[Path], edges: Dict[Path, List[Path]], warnings: List[WarningItem]) -> None:
    if has_marker(tex_files, MARKER_ALLOW_MONOLITHIC):
        return

    root_text = read_text(root_tex)
    root_sections = count_sections(root_text)
    top_level_includes = edges.get(root_tex.resolve(), [])

    if root_sections > 1 and not top_level_includes:
        warn(
            warnings,
            "SECTION_LAYOUT",
            (
                f"{root_tex}: multiple top-level sections found in root file. "
                "Default policy requires one section per independent .tex file and a thin root orchestrator."
            ),
        )

    if root_sections > 1 and top_level_includes:
        warn(
            warnings,
            "SECTION_LAYOUT",
            (
                f"{root_tex}: root file defines multiple sections while also using includes. "
                "Move section bodies to separate files unless project policy explicitly overrides this."
            ),
        )

    for included in top_level_includes:
        if not included.exists():
            continue
        sec_count = count_sections(read_text(included))
        if sec_count == 0:
            warn(
                warnings,
                "SECTION_LAYOUT",
                f"{included}: top-level included file has no \\section{{...}} heading.",
            )
        elif sec_count > 1:
            warn(
                warnings,
                "SECTION_LAYOUT",
                f"{included}: contains {sec_count} top-level sections; split into one section per file.",
            )

    sections_dir = root_tex.parent / "sections"
    if sections_dir.exists() and sections_dir.is_dir():
        reachable = {p.resolve() for p in tex_files}
        for section_file in sections_dir.rglob("*.tex"):
            if section_file.resolve() not in reachable:
                warn(
                    warnings,
                    "SECTION_ORPHAN",
                    f"{section_file}: section file exists but is not included from root TeX graph.",
                )


def split_authors(author_field: str) -> Set[str]:
    names: Set[str] = set()
    for raw in re.split(r"\s+and\s+", author_field, flags=re.IGNORECASE):
        name = raw.strip()
        if not name:
            continue
        if "," in name:
            last = name.split(",", 1)[0]
        else:
            parts = name.split()
            last = parts[-1] if parts else name
        normalized = normalize_text(last)
        if normalized:
            names.add(normalized)
    return names


def extract_year(value: str) -> Optional[str]:
    match = re.search(r"(19|20)\d{2}", value or "")
    return match.group(0) if match else None


def http_get_json(url: str) -> Optional[dict]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "latex-review-workflow/1.0 (reference-validation)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=REMOTE_TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        return None


def http_get_text(url: str) -> Optional[str]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "latex-review-workflow/1.0 (reference-validation)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=REMOTE_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
        return None


def lookup_doi(doi: str) -> Optional[Dict[str, object]]:
    normalized = doi.strip().lower()
    encoded = urllib.parse.quote(normalized, safe="")
    payload = http_get_json(f"https://api.crossref.org/works/{encoded}")
    if not payload or "message" not in payload:
        return None
    message = payload["message"]

    title_items = message.get("title") or []
    title = title_items[0] if title_items else ""
    authors = {normalize_text(a.get("family", "")) for a in message.get("author", []) if a.get("family")}
    authors.discard("")
    year = None
    issued = message.get("issued", {})
    date_parts = issued.get("date-parts", [])
    if date_parts and isinstance(date_parts, list) and date_parts[0]:
        year = str(date_parts[0][0])

    return {
        "title": title,
        "authors": authors,
        "year": year,
        "source": "Crossref",
    }


def lookup_isbn(isbn: str) -> Optional[Dict[str, object]]:
    normalized = re.sub(r"[^0-9Xx]", "", isbn)
    payload = http_get_json(f"https://openlibrary.org/isbn/{normalized}.json")
    if not payload:
        return None

    title = payload.get("title", "")
    year = extract_year(str(payload.get("publish_date", "")))
    authors: Set[str] = set()

    return {
        "title": title,
        "authors": authors,
        "year": year,
        "source": "OpenLibrary",
    }


def lookup_arxiv(arxiv_id: str) -> Optional[Dict[str, object]]:
    query_id = arxiv_id.strip()
    xml_payload = http_get_text(
        "https://export.arxiv.org/api/query?id_list=" + urllib.parse.quote(query_id, safe="")
    )
    if not xml_payload:
        return None

    try:
        root = ET.fromstring(xml_payload)
    except ET.ParseError:
        return None

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entry = root.find("atom:entry", ns)
    if entry is None:
        return None

    title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
    published = (entry.findtext("atom:published", default="", namespaces=ns) or "").strip()
    year = extract_year(published)
    authors = {
        normalize_text(a.findtext("atom:name", default="", namespaces=ns) or "")
        for a in entry.findall("atom:author", ns)
    }
    authors.discard("")

    return {
        "title": title,
        "authors": authors,
        "year": year,
        "source": "arXiv",
    }


def check_reference_metadata(
    entries: Dict[str, Dict[str, str]],
    warnings: List[WarningItem],
) -> None:
    if not entries:
        return

    if SKIP_REMOTE:
        warn(
            warnings,
            "REMOTE_VALIDATION_SKIPPED",
            "Remote DOI/ISBN/arXiv validation skipped because LATEX_SKILL_SKIP_REMOTE_CHECK=1.",
        )
        return

    checked = 0
    for key, fields in entries.items():
        if checked >= MAX_REMOTE_CHECKS:
            warn(
                warnings,
                "REMOTE_VALIDATION_LIMIT",
                (
                    f"Remote validation capped at {MAX_REMOTE_CHECKS} entries. "
                    "Increase LATEX_SKILL_MAX_REMOTE_CHECKS to check more references."
                ),
            )
            break

        doi = fields.get("doi", "").strip()
        isbn = fields.get("isbn", "").strip()
        arxiv_id = ""

        eprint = fields.get("eprint", "").strip()
        archive_prefix = fields.get("archiveprefix", "").strip().lower()
        if fields.get("arxiv"):
            arxiv_id = fields.get("arxiv", "").strip()
        elif eprint and archive_prefix == "arxiv":
            arxiv_id = eprint

        local_title = fields.get("title", "")
        local_authors = split_authors(fields.get("author", ""))
        local_year = extract_year(fields.get("year", ""))

        remote = None
        id_label = None
        id_value = None

        if doi:
            id_label = "DOI"
            id_value = doi
            remote = lookup_doi(doi)
        elif isbn:
            id_label = "ISBN"
            id_value = isbn
            remote = lookup_isbn(isbn)
        elif arxiv_id:
            id_label = "arXiv"
            id_value = arxiv_id
            remote = lookup_arxiv(arxiv_id)

        if not id_label:
            warn(
                warnings,
                "REF_UNVERIFIED",
                f"Bib entry '{key}' has no DOI/ISBN/arXiv identifier; cannot auto-verify source existence.",
            )
            continue

        checked += 1

        if not remote:
            warn(
                warnings,
                "REF_NOT_FOUND",
                f"Bib entry '{key}' could not be validated via {id_label}={id_value}.",
            )
            continue

        remote_title = str(remote.get("title", "") or "")
        remote_authors = set(remote.get("authors", set()) or set())
        remote_year = str(remote.get("year", "") or "").strip()

        if local_title and remote_title and similarity(local_title, remote_title) < 0.75:
            warn(
                warnings,
                "REF_TITLE_MISMATCH",
                (
                    f"Bib entry '{key}' title differs from {remote.get('source')} metadata "
                    f"for {id_label}={id_value}."
                ),
            )

        if local_authors and remote_authors and local_authors.isdisjoint(remote_authors):
            warn(
                warnings,
                "REF_AUTHOR_MISMATCH",
                (
                    f"Bib entry '{key}' author list does not match {remote.get('source')} metadata "
                    f"for {id_label}={id_value}."
                ),
            )

        if local_year and remote_year and local_year != remote_year:
            warn(
                warnings,
                "REF_YEAR_MISMATCH",
                (
                    f"Bib entry '{key}' year ({local_year}) differs from {remote.get('source')} "
                    f"year ({remote_year}) for {id_label}={id_value}."
                ),
            )


def check_bibliography_policy(
    tex_files: Sequence[Path],
    citation_keys: Set[str],
    uses_biblatex: bool,
    biblatex_configs: Sequence[Tuple[Path, Dict[str, str]]],
    bib_files: Set[Path],
    has_bibtex_cmd: bool,
    has_bibliographystyle: bool,
    bib_entries: Dict[str, Dict[str, str]],
    warnings: List[WarningItem],
) -> None:
    allow_non_ieee = has_marker(tex_files, MARKER_ALLOW_NON_IEEE)

    if citation_keys and not bib_files:
        warn(
            warnings,
            "BIB_MISSING",
            "Citations are present but no .bib file is declared via \\addbibresource or \\bibliography.",
        )

    if citation_keys and not uses_biblatex:
        warn(
            warnings,
            "BIB_BACKEND",
            "Default policy requires biblatex+biber. No \\usepackage{biblatex} declaration found.",
        )

    for tex_path, options in biblatex_configs:
        backend = options.get("backend", "").lower()
        style = options.get("style", "").lower()
        if backend and backend != "biber":
            warn(
                warnings,
                "BIB_BACKEND",
                f"{tex_path}: biblatex backend='{backend}'. Default policy requires backend=biber.",
            )
        if not backend:
            warn(
                warnings,
                "BIB_BACKEND",
                f"{tex_path}: biblatex backend is not explicit. Set backend=biber for clarity.",
            )
        if style and style != "ieee" and not allow_non_ieee:
            warn(
                warnings,
                "BIB_STYLE",
                (
                    f"{tex_path}: biblatex style='{style}'. Default policy is style=ieee "
                    "unless project policy explicitly overrides it."
                ),
            )
        if not style and not allow_non_ieee:
            warn(
                warnings,
                "BIB_STYLE",
                f"{tex_path}: biblatex style is not explicit. Set style=ieee unless project override applies.",
            )

    if has_bibtex_cmd or has_bibliographystyle:
        warn(
            warnings,
            "BIB_BACKEND",
            "Legacy BibTeX commands detected. Default policy is biblatex with biber.",
        )

    if citation_keys and bib_entries:
        missing = sorted(citation_keys - set(bib_entries.keys()))
        if missing:
            preview = ", ".join(missing[:20])
            suffix = "" if len(missing) <= 20 else f" ... (+{len(missing) - 20} more)"
            warn(
                warnings,
                "MISSING_CITATION_KEYS",
                f"Citation keys missing from .bib: {preview}{suffix}",
            )


def format_warning_summary(warnings: Sequence[WarningItem]) -> str:
    by_code: Dict[str, int] = {}
    for item in warnings:
        by_code[item.code] = by_code.get(item.code, 0) + 1
    parts = [f"{code}={count}" for code, count in sorted(by_code.items())]
    return ", ".join(parts)


def main(argv: Sequence[str]) -> int:
    root_arg = argv[1] if len(argv) > 1 else None
    warnings: List[WarningItem] = []

    try:
        root_tex = find_root_tex(root_arg)
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    tex_files, edges = collect_tex_graph(root_tex, warnings)
    ordered_tex = sorted(tex_files)

    for tex in ordered_tex:
        if tex.exists():
            detect_markdown(tex, read_text(tex), warnings)

    citation_keys = extract_citation_keys(ordered_tex)
    uses_biblatex, biblatex_configs, bib_files, has_bibtex_cmd, has_bibliographystyle = extract_bibliography_config(
        ordered_tex
    )
    bib_entries = parse_bib_files(sorted(bib_files), warnings)

    check_bibliography_policy(
        ordered_tex,
        citation_keys,
        uses_biblatex,
        biblatex_configs,
        bib_files,
        has_bibtex_cmd,
        has_bibliographystyle,
        bib_entries,
        warnings,
    )

    check_section_layout(root_tex, ordered_tex, edges, warnings)
    check_reference_metadata(bib_entries, warnings)

    if warnings:
        print("LaTeX validation warnings:")
        for item in warnings:
            print(f"  - [{item.code}] {item.message}")
        print(f"Warning summary: {format_warning_summary(warnings)}")
    else:
        print("LaTeX validation: no warnings found.")

    # Validation warnings are non-fatal by design.
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
