"""Local access to the same PLC tools when a conversation's MCP connection fails."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from runtime import ensure_runtime


if __name__ == '__main__':
    ensure_runtime()
    import server
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tool', choices=[tool['name'] for tool in server.tools()])
    parser.add_argument('--arguments-file', type=Path, help='UTF-8 JSON object containing the same tool arguments')
    args = parser.parse_args()
    arguments = json.loads(args.arguments_file.read_text(encoding='utf-8-sig')) if args.arguments_file else {}
    result = server.dispatch(dict(method='tools/call', params=dict(name=args.tool, arguments=arguments)))
    print(json.dumps(result, ensure_ascii=True, indent=2))
    raise SystemExit(1 if result.get('isError') else 0)
