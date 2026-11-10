"""Read publisher-deposited metadata from Crossref; cache facts, not full texts."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--refresh', action='store_true')
    args = p.parse_args()
    seeds = json.loads((ROOT/'sources/doi-seeds.json').read_text(encoding='utf-8'))
    dest = ROOT/'sources/crossref-metadata.json'
    existing = json.loads(dest.read_text(encoding='utf-8')) if dest.exists() else []
    records = {r['id']: r for r in existing}
    failed = []
    for seed in seeds:
        if seed['id'] in records and not args.refresh:
            continue
        url = 'https://api.crossref.org/works/' + quote(seed['doi'], safe='')
        try:
            with urlopen(Request(url, headers={'User-Agent': 'PLC-MAS-bibliography/1.0'}), timeout=30) as response:
                raw = response.read()
            data = json.loads(raw)['message']
            date_key = next(k for k in ['published', 'published-print', 'published-online', 'issued'] if k in data)
            dates = data[date_key]['date-parts'][0]
            record = dict(seed, title=data['title'][0],
                          authors=[', '.join(filter(None, [a.get('family'), a.get('given')])) or a.get('name', '') for a in data.get('author', [])],
                          year=dates[0], date_parts=dates, date_field=date_key,
                          type=data['type'], venue='; '.join(data.get('container-title', [])),
                          volume=data.get('volume', ''), issue=data.get('issue', ''), pages=data.get('page', ''),
                          publisher=data.get('publisher', ''), url='https://doi.org/'+seed['doi'],
                          metadata_url=url, retrieved_date=datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
                          metadata_sha256=hashlib.sha256(raw).hexdigest())
            abstract = re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', data.get('abstract', '')))).strip()
            record['abstract_available'] = bool(abstract)
            record['abstract_sha256'] = hashlib.sha256(abstract.encode()).hexdigest() if abstract else ''
            records[seed['id']] = record
            dest.write_text(json.dumps(list(records.values()), ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            print(json.dumps(dict(record, abstract=abstract), ensure_ascii=False), flush=True)
        except Exception as exc:
            failed.append(seed['id'])
            print(json.dumps({'id':seed['id'], 'error':str(exc)}), flush=True)
        time.sleep(1)
    print(json.dumps({'stored': len(records), 'failed':failed}), flush=True)
    raise SystemExit(bool(failed))


if __name__ == '__main__':
    main()
