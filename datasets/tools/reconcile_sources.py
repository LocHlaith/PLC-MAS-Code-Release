"""Compare the supplied Markdown-in-JSON records with PDF text, without editing either."""
from __future__ import annotations

import difflib
import hashlib
import html
import json
import re
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


def normalized(text: str) -> str:
    text = html.unescape(text.replace('<br>', ' '))
    text = re.sub(r'\|\s*:?-+:?\s*', '', text)
    text = text.replace('**', '').replace('`', '').replace('# ', '')
    text = text.replace('\u00ad', '').replace('\u2022', '').replace('\u00b7', '')
    text = re.sub(r'Direction\s*Variable/Field\s*Data\s*Type\s*Description', '', text)
    text = re.sub(r'[\s|#*\-]+', '', text).casefold()
    return re.sub(r'directionvariable/fielddata(?:typedescription|descriptiontype)', '', text)


def main() -> None:
    raw_json = next(ROOT.glob('*.json'))
    raw_pdf = next(ROOT.glob('*.pdf'))
    supplied = json.loads(raw_json.read_text(encoding='utf-8'))
    records = [(level, row['en']) for level, rows in supplied.items() for row in rows]
    pages = [p.extract_text(extraction_mode='layout') for p in PdfReader(raw_pdf).pages]
    combined = '\n'.join(pages)
    starts = []
    for index, (_, prompt) in enumerate(records, 1):
        title = prompt.splitlines()[0][2:]
        pattern = rf'(?m)^\s*{index:02d}\s*\u00b7\s*' + r'\s+'.join(map(re.escape, title.split()))
        matches = list(re.finditer(pattern, combined))
        if len(matches) != 1:
            raise ValueError(f'Expected one PDF heading for {index}: {len(matches)}')
        starts.append(matches[0].start())
    report = {'method': 'Layout-aware extraction and heading-delimited comparison. Remove Markdown layout, whitespace, repeated table headers, bullets and case. Character inventories tolerate table-cell reading-order differences; they do not establish word order or semantic equivalence.',
              'pdf_pages': len(pages), 'sources': [], 'records': []}
    for path in (raw_json, raw_pdf):
        report['sources'].append({'path': path.relative_to(ROOT).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    for index, (level, prompt) in enumerate(records):
        end = starts[index + 1] if index + 1 < len(starts) else len(combined)
        section = combined[starts[index]:end]
        section = re.sub(r'^\s*\d{2}\s*\u00b7\s*', '', section)
        a, b = normalized(prompt), normalized(section)
        matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
        differences = [{'json': a[i:j], 'pdf': b[k:l]} for op, i, j, k, l in matcher.get_opcodes() if op != 'equal']
        offset = 0
        relevant = []
        for pnum, page in enumerate(pages, 1):
            if offset < end and offset + len(page) > starts[index]:
                relevant.append(pnum)
            offset += len(page) + 1
        report['records'].append({'id': f'CP-{index + 1:03}', 'title': prompt.splitlines()[0][2:],
                                  'difficulty': level, 'pdf_pages': relevant,
                                  'normalized_text_equal': a == b,
                                  'character_inventory_equal': Counter(a) == Counter(b),
                                  'json_only_characters': dict(Counter(a) - Counter(b)),
                                  'pdf_only_characters': dict(Counter(b) - Counter(a)),
                                  'reading_order_difference_count': len(differences)})
    dest = ROOT / 'reports/source_reconciliation.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'records': len(records), 'matching_character_inventories': sum(x['character_inventory_equal'] for x in report['records']), 'report': str(dest)}, indent=2))


if __name__ == '__main__':
    main()
