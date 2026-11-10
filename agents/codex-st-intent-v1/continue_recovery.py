"""Let an active generation child finish before continuing the recovery queue."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import time

from common import ROOT, baseline as base
import experiment
import parallel
import recovery


def continue_batch(args):
    folder = recovery.checked_path(ROOT / args.batch, ROOT / 'evaluation/batches')
    with experiment.worker_lock(folder):
        batch = base.read_json(folder / 'manifest.json')
        if parallel.process_alive(batch.get('pid')):
            raise RuntimeError('The previous queue owner is still active')
        experiment.verify_inputs(batch)
        job = next(j for j in batch['jobs'] if j['id'] == args.wait_for_job)
        path = ROOT / job['source'] / 'manifest.json'
        previous = base.read_json(path)
        if previous.get('pid') != args.wait_for_pid:
            raise ValueError('The generation owner changed before continuation')
        while parallel.process_alive(args.wait_for_pid):
            base.write_json(folder / 'status.json', dict(status='running', phase='waiting_for_active_generation',
                job=job['id'], pid=os.getpid(), updated_at=base.now()))
            time.sleep(5)
        experiment.close_stopped_run(job, dict(status='failed'))
        previous = base.read_json(path)
        job['stages']['generation'] = dict(
            status='completed' if previous['status'] == 'completed' else 'failed',
            started_at=previous['started_at'], finished_at=previous.get('finished_at', base.now()),
            completion_source='generation_manifest')
        base.write_json(folder / 'manifest.json', batch)
        experiment.summarize(folder, batch)
    recovery.run(args)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--wait-for-job', required=True)
    parser.add_argument('--wait-for-pid', type=int, required=True)
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 11))
    parser.add_argument('--compiler-workers', type=int, default=2, choices=range(1, 3))
    parser.add_argument('--retry-delay', type=int, default=300)
    args = parser.parse_args()
    if args.retry_delay < 60:
        parser.error('Use a retry delay of at least 60 seconds')
    continue_batch(args)
