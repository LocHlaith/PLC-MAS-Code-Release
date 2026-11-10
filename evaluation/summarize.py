"""Rebuild summary.json from saved task results, including later manual tests."""
import argparse
from pathlib import Path
from run import read_json, summarize, write_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run_directory', type=Path)
args = parser.parse_args()
manifest = read_json(args.run_directory / 'manifest.json')
records = [read_json(args.run_directory / task_id / 'result.json')
           for task_id in manifest['task_ids']
           if (args.run_directory / task_id / 'result.json').exists()]
write_json(args.run_directory / 'summary.json', summarize(records, len(manifest['task_ids'])))
print('Summarized %d of %d tasks' % (len(records), len(manifest['task_ids'])))
