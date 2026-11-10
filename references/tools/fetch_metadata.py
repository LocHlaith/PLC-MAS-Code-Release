"""Fetch primary bibliographic metadata; no paid service or third-party packages.

Run explicitly with: py -3 references/tools/fetch_metadata.py
Existing metadata is reused. Add --refresh to re-fetch it.
Abstracts are printed for review, not stored in the repository.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


class MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and 'content' in attrs:
            key = attrs.get('name', attrs.get('property', ''))
            self.values.setdefault(key, []).append(attrs['content'])


def plain(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', value))).strip()


def fetch(seed):
    url = 'https://arxiv.org/abs/' + seed['arxiv']
    with urlopen(Request(url, headers={'User-Agent': 'PLC-MAS-bibliography/1.0 (research metadata)'}), timeout=35) as response:
        raw = response.read()
        final_url = response.url
    page = raw.decode('utf-8')
    parser = MetaParser()
    parser.feed(page)
    meta = parser.values
    title = meta.get('citation_title', [''])[0]
    authors = meta.get('citation_author', [])
    date = meta.get('citation_date', [''])[0]
    if not title or not authors or not date:
        raise ValueError('Missing citation title/authors/date: ' + url)
    abstract = re.search(r'<blockquote[^>]*class="abstract[^>]*>(.*?)</blockquote>', page, re.S)
    abstract = plain(abstract.group(1)) if abstract else ''
    abstract = re.sub(r'^Abstract:\s*', '', abstract)
    version_url = meta.get('og:url', [''])[0]
    version_match = re.search(r'(\d{4}\.\d{4,5}v\d+)', version_url)
    record = {
        'id': seed['id'], 'arxiv': seed['arxiv'], 'title': title,
        'authors': authors, 'date': date, 'year': int(date[:4]),
        'url': url, 'resolved_url': final_url,
        'doi': meta.get('citation_doi', [''])[0],
        'pdf_url': meta.get('citation_pdf_url', [''])[0],
        'version': version_match.group(1) if version_match else '',
        'version_url': version_url,
        'version_date': meta.get('citation_online_date', [''])[0],
        'source_kind': 'arxiv_landing_page',
        'retrieved_date': datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
        'page_sha256': hashlib.sha256(raw).hexdigest(),
        'abstract_sha256': hashlib.sha256(abstract.encode()).hexdigest(),
        'abstract_available': bool(abstract),
    }
    return record, abstract


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--ids', nargs='*')
    args = parser.parse_args()
    seeds = json.loads((ROOT / 'sources/arxiv-seeds.json').read_text(encoding='utf-8'))
    path = ROOT / 'sources/arxiv-metadata.json'
    records = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    by_id = {r['id']: r for r in records}
    failed = []
    for seed in seeds:
        if args.ids and seed['id'] not in args.ids:
            continue
        if seed['id'] in by_id and not args.refresh:
            continue
        try:
            record, abstract = fetch(seed)
            by_id[seed['id']] = record
            path.write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(json.dumps({'id': seed['id'], 'title': record['title'], 'version': record['version'], 'abstract_screening_excerpt': abstract[:1100]}, ensure_ascii=False), flush=True)
        except Exception as exc:
            failed.append(seed['id'])
            print(json.dumps({'id': seed['id'], 'error': str(exc)}, ensure_ascii=False), flush=True)
        time.sleep(1.5)
    print(json.dumps({'stored': len(by_id), 'failed': failed}), flush=True)
    raise SystemExit(bool(failed))


if __name__ == '__main__':
    main()
