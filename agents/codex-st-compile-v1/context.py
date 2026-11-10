"""Select CODESYS language notes from the public question alone."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

AGENT = Path(__file__).resolve().parent
ROOT = AGENT.parents[1]
AGENT_ID = 'codex-st-compile-v1'


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def select_context(question: str):
    """No task IDs, specifications, test cases, or candidate history are accepted."""
    if not isinstance(question, str):
        raise TypeError('Context selection requires the public question text')
    catalog = json.loads((AGENT / 'knowledge/cards.json').read_text(encoding='utf-8'))
    selected = []
    for card in catalog:
        matches = [pattern for pattern in card['patterns'] if re.search(pattern, question, re.I)]
        if matches:
            selected.append(dict(id=card['id'], matches=matches, text=card['text'],
                                 sources=card['sources'], probes=card['probes']))
    platform = (ROOT / 'evaluation/codesys/platform.md').read_text(encoding='utf-8')
    common = (AGENT / 'knowledge/common.md').read_text(encoding='utf-8')
    content = platform + '\n' + common
    for card in selected:
        content += '\n## ' + card['id'].replace('_', ' ').capitalize() + '\n\n' + card['text'] + '\n'
    content += ('\n## Submission check\n\n'
                'Before submitting, check the public interface, declaration/body separation, '
                'case-insensitive names, operator syntax, API signatures, array bounds, and JSON escaping. '
                'Correct issues within this response. Return only the complete JSON artifact.\n')
    if len(content) > 14000:
        raise ValueError('The fixed context budget was exceeded')
    record = dict(agent=AGENT_ID, selector='public-question-regex-v1',
                  question_sha256=digest(question), context_sha256=digest(content),
                  context_characters=len(content),
                  cards=[{k: v for k, v in card.items() if k != 'text'} for card in selected],
                  files={str(path.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in [Path(__file__), AGENT / 'knowledge/common.md',
                                      AGENT / 'knowledge/cards.json', ROOT / 'evaluation/codesys/platform.md']})
    return content, record
