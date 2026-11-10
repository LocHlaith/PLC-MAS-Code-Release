"""Build and query the PLC-MAS bibliography using only Python's standard library.

All commands are offline. Network refresh is separate and explicitly invoked.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {
    "PLC": "LLMs for PLC programming",
    "AGENT": "Agent reasoning, tools, and memory",
    "MAS": "LLM multi-agent collaboration",
    "HARNESS": "Agent harnesses and execution environments",
    "CODE": "Code generation, repair, and evaluation",
    "RAG": "Retrieval and repository context",
    "FOUNDATION": "Agent and manufacturing foundations",
    "FORMAL": "PLC semantics and formal verification",
    "REPORTING": "Scientific reporting and visualization",
    "DOCS": "Standards, official documentation, and community tools",
}
READING_LEVELS = {
    "metadata_verified": "Bibliographic metadata verified; substantive text not read",
    "indexed_summary": "Publisher-indexed abstract excerpt consulted",
    "abstract_screened": "Abstract screened; full paper not read",
    "sections_read": "Selected full-text sections read; see evidence scope",
    "repository_read": "Author repository README read; full paper/code not reviewed",
    "documentation_read": "Documentation page or maintainer README consulted",
    "public_description": "Public standard description only; standard text not read",
}


def read(name):
    return json.loads((ROOT / "sources" / name).read_text(encoding="utf-8"))


def indexed(rows):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate IDs in a source file")
    return result


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def collect():
    curation = read("curation.json")
    aliases = curation["merged_records"]
    overrides = curation["overrides"]
    annotations = indexed(read("annotations.json"))
    seeds = indexed(read("arxiv-seeds.json"))
    arxiv = indexed(read("arxiv-metadata.json"))
    crossref = indexed(read("crossref-metadata.json"))
    datacite = indexed(read("datacite-metadata.json"))
    doi_seeds = indexed(read("doi-seeds.json"))
    if set(seeds) != set(arxiv) or set(doi_seeds) != set(crossref):
        raise ValueError("Metadata cache and seed IDs differ; finish or repair the fetch")
    for key in seeds:
        if seeds[key]["arxiv"] != arxiv[key]["arxiv"]:
            raise ValueError("arXiv seed/cache mismatch: " + key)
    for key in doi_seeds:
        if doi_seeds[key]["doi"].casefold() != crossref[key]["doi"].casefold():
            raise ValueError("DOI seed/cache mismatch: " + key)
    groups = {}
    for filename, records in [("arxiv-metadata.json", arxiv),
                              ("crossref-metadata.json", crossref),
                              ("datacite-metadata.json", datacite)]:
        for key, record in records.items():
            canonical = aliases.get(key, key.removesuffix("_published"))
            groups.setdefault(canonical, []).append((filename, record))
    if set(groups) != set(annotations):
        raise ValueError("Annotations must match distinct scholarly works exactly")
    if not set(overrides).issubset(groups):
        raise ValueError("Curation override refers to an unknown work")
    records = []
    for key, sources in groups.items():
        preprints = [r for f, r in sources if f == "arxiv-metadata.json"]
        publications = [r for f, r in sources if f != "arxiv-metadata.json"]
        if len(preprints) > 1 or len(publications) > 1:
            raise ValueError("Ambiguous version merge: " + key)
        main = (publications or preprints)[0]
        category = seeds[preprints[0]["id"]]["category"] if preprints else main["category"]
        item = {"id": key, "citekey": key, "kind": "scholarly",
                "category": category, "title": " ".join(main["title"].split()),
                "authors": main["authors"], "year": main["year"],
                "url": main["url"], "doi": main.get("doi", ""),
                "venue": main.get("venue", "arXiv"),
                "publication_type": main.get("type", "preprint"),
                "citation_status": "published" if publications else "arxiv_citation",
                "accessed": curation["retrieved_on"],
                "reading_level": "abstract_screened" if preprints else "metadata_verified",
                "source_records": [{"file": "sources/" + f, "id": r["id"]} for f, r in sources],
                "evidence": []}
        for field in ["volume", "issue", "pages", "publisher"]:
            if main.get(field):
                item[field] = main[field]
        if preprints:
            p = preprints[0]
            item["preprint"] = {f: p[f] for f in ["arxiv", "year", "version", "version_url", "version_date"]}
            item["evidence"].append({"url": p["version_url"],
                                     "scope": "arXiv landing-page bibliographic metadata and abstract screened."})
            if not publications:
                item["url"] = p["version_url"]
        for filename, r in sources:
            if filename != "arxiv-metadata.json":
                scope = "Publisher-deposited bibliographic metadata"
                if r.get("abstract_available"):
                    scope += " and abstract"
                item["evidence"].append({"url": r["metadata_url"], "scope": scope + "."})
        item.update(annotations[key])
        override = overrides.get(key, {})
        item["evidence"].extend(override.get("evidence", []))
        item.update({k: v for k, v in override.items() if k != "evidence"})
        records.append(item)
    for source in read("documents.json"):
        item = dict(source, citekey=source["id"], citation_status="technical_resource",
                    source_records=[{"file": "sources/documents.json", "id": source["id"]}])
        records.append(item)
    order = {key: i for i, key in enumerate(CATEGORIES)}
    records.sort(key=lambda r: (order[r["category"]], r["priority"], r["id"]))
    return records


def stats(records):
    papers = [r for r in records if r["kind"] == "scholarly"]
    return {"total": len(records), "distinct_scholarly_works": len(papers),
            "technical_resources": len(records) - len(papers),
            "categories": dict(Counter(r["category"] for r in records)),
            "citation_status": dict(Counter(r["citation_status"] for r in records)),
            "reading_levels": dict(Counter(r["reading_level"] for r in records))}


def validate_records(records):
    errors = []
    for field in ["id", "citekey", "doi"]:
        values = [str(r[field]).casefold() for r in records if r.get(field)]
        if len(values) != len(set(values)):
            errors.append("Duplicate " + field)
    titles = [re.sub(r"\W+", "", r["title"]).casefold() for r in records]
    if len(titles) != len(set(titles)):
        errors.append("Duplicate normalized title")
    arxiv_ids = [r["preprint"]["arxiv"] for r in records if r.get("preprint")]
    if len(arxiv_ids) != len(set(arxiv_ids)):
        errors.append("Duplicate arXiv work")
    if not stats(records)["distinct_scholarly_works"]:
        errors.append("The scholarly collection is empty")
    for r in records:
        key = r["id"]
        for field in ["title", "authors", "summary", "relevance", "limitation", "tags", "evidence", "source_records"]:
            if not r.get(field):
                errors.append(f"{key}: missing {field}")
        if r["category"] not in CATEGORIES or r["reading_level"] not in READING_LEVELS:
            errors.append(key + ": unknown category or reading level")
        if r["priority"] not in {"P0", "P1", "P2"}:
            errors.append(key + ": unknown priority")
        if r.get("year") is not None and not 1900 <= r["year"] <= int(r["accessed"][:4]):
            errors.append(key + ": invalid publication year")
        date.fromisoformat(r["accessed"])
        for url in [r["url"], *[e["url"] for e in r["evidence"]]]:
            parsed = urlparse(url)
            if parsed.scheme != "https" or not parsed.netloc:
                errors.append(key + ": invalid URL " + url)
        for s in r["source_records"]:
            if s["id"] not in indexed(read(Path(s["file"]).name)):
                errors.append(key + ": unresolved provenance")
    if errors:
        raise ValueError("\n".join(errors))


def card(r):
    status = {"published": "Registered publication citation",
              "arxiv_citation": "arXiv citation; publication status not exhaustively checked",
              "technical_resource": "Technical resource; excluded from the scholarly-work count"}[r["citation_status"]]
    authors = "; ".join(r["authors"])
    lines = [f'<a id="{r["id"]}"></a>', "", f'### `{r["citekey"]}` - {r["title"]}', "",
             f'**Authors:** {authors}  ',
             f'**Year:** {r.get("year") or "n.d."} | **Priority:** {r["priority"]} | **Category:** {r["category"]}  ',
             f'**Citation:** {status}. {r.get("venue", "")}  ',
             f'**Source:** [Primary record]({r["url"]}) | Accessed {r["accessed"]}  ',
             f'**Reading depth:** {READING_LEVELS[r["reading_level"]]}.', "",
             f'- **Contribution:** {r["summary"]}', f'- **Project relevance:** {r["relevance"]}',
             f'- **Limit:** {r["limitation"]}', f'- **Tags:** {", ".join(r["tags"])}']
    if r.get("doi"):
        lines.append(f'- **DOI:** [{r["doi"]}](https://doi.org/{r["doi"]})')
    if r.get("preprint"):
        p = r["preprint"]
        lines.append(f'- **Preprint:** [{p["version"]}]({p["version_url"]}); original citation year {p["year"]}; version date {p["version_date"]}.')
    if r.get("version_note"):
        lines.append('- **Version note:** ' + r["version_note"])
    lines += ["", "Evidence consulted:", ""]
    for e in r["evidence"]:
        lines.append(f'- [{e["scope"]}]({e["url"]})')
    lines += ["", "Metadata provenance: " + "; ".join(f'[{s["file"]}]({s["file"]}) (`{s["id"]}`)' for s in r["source_records"]) + ".", ""]
    return "\n".join(lines)


def catalog(records):
    s = stats(records)
    lines = ["# Annotated literature catalog", "",
             f'Snapshot: {read("curation.json")["retrieved_on"]}. {s["distinct_scholarly_works"]} distinct scholarly works and {s["technical_resources"]} separately counted technical resources.', "",
             "Generated by `tools/library.py build`. Edit source annotations and curation records, then rebuild.", "",
             "P0 = core reading; P1 = supporting reading; P2 = broader context. Priority is relevance, not a quality score.", "",
             "Most records were screened at abstract level. Selected sections and repository READMEs are explicitly identified; no experiments were reproduced. An arXiv citation does not assert that a work has never been peer reviewed.", "",
             "## Contents", ""]
    for cat, title in CATEGORIES.items():
        lines.append(f'- [{cat}: {title}](#{cat.lower()}) ({s["categories"].get(cat, 0)})')
    for cat, title in CATEGORIES.items():
        lines += ["", f'<a id="{cat.lower()}"></a>', "", f"## {cat}: {title}", ""]
        for r in records:
            if r["category"] == cat:
                lines.append(card(r))
    return "\n".join(lines).rstrip() + "\n"


def tex(value):
    escape = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "_": r"\_", "#": r"\#", "$": r"\$", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(escape.get(c, c) for c in str(value))


def biblatex(records):
    entries = ["% UTF-8 BibLaTeX bibliography. Use Biber; generated by tools/library.py.",
               "% Scholarly works and separately classified technical resources are included.", ""]
    for r in records:
        published = r["citation_status"] == "published"
        kind = "article" if r["kind"] == "scholarly" else "online"
        if published and r["publication_type"] == "proceedings-article":
            kind = "inproceedings"
        elif published and r["publication_type"] == "book-chapter":
            kind = "incollection"
        author = " and ".join("{" + tex(a) + "}" if r.get("corporate_author") else tex(a) for a in r["authors"])
        fields = {"title": "{" + tex(r["title"]) + "}", "author": author,
                  "url": r["url"], "urldate": r["accessed"],
                  "keywords": tex(", ".join([r["kind"], r["category"], *r["tags"]]))}
        if r.get("year"):
            fields["year"] = str(r["year"])
        if r.get("venue"):
            fields["booktitle" if kind in {"inproceedings", "incollection"} else "journaltitle"] = tex(r["venue"])
        for source, target in [("volume", "volume"), ("issue", "number"), ("pages", "pages"), ("publisher", "publisher")]:
            if r.get(source):
                fields[target] = tex(r[source])
        if r.get("doi"):
            fields["doi"] = r["doi"]
        if r.get("preprint"):
            fields.update(eprint=r["preprint"]["version"], eprinttype="arxiv")
        if r["citation_status"] == "arxiv_citation":
            fields["note"] = "arXiv version cited; formal publication status not exhaustively checked"
        entries.append(f'@{kind}{{{r["citekey"]},\n' + ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items()) + "\n}\n")
    return "\n".join(entries)


def csl_json(records):
    output = []
    for r in records:
        kind = {"journal-article": "article-journal", "proceedings-article": "paper-conference", "book-chapter": "chapter"}.get(r.get("publication_type"), "article")
        if r["kind"] != "scholarly":
            kind = "standard" if r["kind"] == "standard" else "webpage"
        authors = []
        for name in r["authors"]:
            if ", " in name and not r.get("corporate_author"):
                family, given = name.split(", ", 1)
                authors.append({"family": family, "given": given})
            else:
                authors.append({"literal": name})
        c = {"id": r["citekey"], "type": kind, "title": r["title"], "author": authors,
             "URL": r["url"], "accessed": {"date-parts": [[int(v) for v in r["accessed"].split("-")]]},
             "keyword": ", ".join([r["kind"], r["category"], *r["tags"]])}
        if r.get("year"):
            c["issued"] = {"date-parts": [[r["year"]]]}
        for source, target in [("doi", "DOI"), ("venue", "container-title"), ("pages", "page"), ("volume", "volume"), ("issue", "issue"), ("publisher", "publisher")]:
            if r.get(source):
                c[target] = r[source]
        output.append(c)
    return dump(output)


def outputs(records):
    return {"library.json": dump(records), "catalog.md": catalog(records),
            "references.bib": biblatex(records), "references.csl.json": csl_json(records)}


def check_files(expected):
    stale = [name for name, body in expected.items() if not (ROOT / name).exists() or (ROOT / name).read_text(encoding="utf-8") != body]
    if stale:
        raise ValueError("Missing/stale generated outputs: " + ", ".join(stale))
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".json", ".md", ".py", ".bib"}:
            body = path.read_text(encoding="utf-8")
            if re.search(r"[\u3400-\u9fff]", body):
                raise ValueError("Non-English CJK prose in " + str(path.relative_to(ROOT)))
            if path.suffix == ".md":
                for link in re.findall(r"\]\(([^)]+)\)", body):
                    if "://" in link or link.startswith("mailto:"):
                        continue
                    dest, _, anchor = link.partition("#")
                    target = (path.parent / dest).resolve() if dest else path
                    if not target.exists():
                        raise ValueError(f"Broken local link in {path.name}: {link}")
                    if anchor and target.name == "catalog.md":
                        if f'id="{anchor}"' not in target.read_text(encoding="utf-8"):
                            raise ValueError("Missing catalog anchor: " + anchor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="Rebuild JSON, annotated Markdown, BibLaTeX, and CSL JSON")
    build.add_argument("--check", action="store_true", help="Check without writing")
    sub.add_parser("validate", help="Validate records, provenance, outputs, English prose, and local links")
    sub.add_parser("stats", help="Print distinct counts and reading-depth distribution")
    show = sub.add_parser("show", help="Display one annotated entry")
    show.add_argument("id")
    search = sub.add_parser("search", help="Case-insensitive AND search across all record text")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--category", choices=CATEGORIES)
    search.add_argument("--priority", choices=["P0", "P1", "P2"])
    search.add_argument("--tag")
    search.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    try:
        records = collect()
        validate_records(records)
        if args.command in {"build", "validate"}:
            rendered = outputs(records)
            if args.command == "build" and not args.check:
                for name, body in rendered.items():
                    (ROOT / name).write_text(body, encoding="utf-8", newline="\n")
            check_files(rendered)
            print("PASS: " + dump(stats(records)).strip())
        elif args.command == "stats":
            print(dump(stats(records)), end="")
        elif args.command == "show":
            match = next((r for r in records if r["id"] == args.id), None)
            if not match:
                raise ValueError("Unknown reference ID: " + args.id)
            print(card(match))
        else:
            if args.limit < 1:
                raise ValueError("--limit must be positive")
            tokens = args.query.casefold().split()
            hits = [r for r in records if all(t in json.dumps(r, ensure_ascii=False).casefold() for t in tokens)
                    and (not args.category or r["category"] == args.category)
                    and (not args.priority or r["priority"] == args.priority)
                    and (not args.tag or args.tag.casefold() in [t.casefold() for t in r["tags"]])]
            for r in hits[:args.limit]:
                print(f'{r["id"]:24} {r["priority"]} {str(r.get("year") or "n.d."):5} {r["title"]}')
            print(f"{len(hits)} match(es); showing {min(len(hits), args.limit)}.")
    except (ValueError, KeyError, OSError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
