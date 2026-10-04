"""Generate and push a Kaggle kernel for a named batch of jobs.

Usage:
  .venv/bin/python kaggle/push.py smoke      # short end-to-end test on both GPUs
  .venv/bin/python kaggle/push.py batch1     # first real batch
Fetch results afterwards:
  .venv/bin/kaggle kernels output vikraman0404/graphiti-<batch> -p kaggle/out/<batch>
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = 'vikraman0404/graphiti-invalidation-bundle'


def job(run, model, venv='stock', patch='none', args='', answer_n=None, kind='graph'):
    return {'run': run, 'model': model, 'venv': venv, 'patch': patch, 'args': args, 'answer_n': answer_n,
            'kind': kind}


BATCHES = {
    'smoke': {
        '0': [job('kg_smoke_8b', 'qwen3-8b-12k', args='--limit 15', answer_n=5)],
        '1': [job('kg_smoke_14b', 'qwen3-14b-12k', args='--limit 15', answer_n=5)],
    },
    'batch1': {
        # GPU 0: model-size question (14B baseline), then an 8B baseline on Kaggle hardware for
        # apples-to-apples comparison with the 8B fix runs on GPU 1.
        '0': [job('kg_base_14b_6k', 'qwen3-14b-12k'), job('kg_base_8b_6k', 'qwen3-8b-12k'),
              job('kg_answer_baselines_14b', 'qwen3-14b-12k', kind='baseline')],
        # GPU 1: proposed fixes with the 8B model.
        '1': [job('kg_fix1729_8b_6k', 'qwen3-8b-12k', venv='pr1729', patch='pr1729'),
              job('kg_fix1940_8b_6k', 'qwen3-8b-12k', venv='pr1940', patch='pr1940'),
              job('kg_fixboth_8b_6k', 'qwen3-8b-12k', venv='both', patch='both'),
              job('kg_answer_baselines_8b', 'qwen3-8b-12k', kind='baseline')],
    },
    'batch2': {
        # GPU 0 (14B): our fix vs PR #1729 on the stronger model.
        '0': [job('kg_ours_14b_6k', 'qwen3-14b-12k', venv='ours', patch='ours'),
              job('kg_fix1729_14b_6k', 'qwen3-14b-12k', venv='pr1729', patch='pr1729')],
        # GPU 1 (8B): our fix on Kaggle hardware, the tie-break test (shared chunk times), repeats.
        '1': [job('kg_ours_8b_6k', 'qwen3-8b-12k', venv='ours', patch='ours'),
              job('kg_ours_kepttime_8b_6k', 'qwen3-8b-12k', venv='ours', patch='ours',
                  args='--subset mab_kept --time-mode chunk'),
              job('kg_fix1729_8b_6k_r2', 'qwen3-8b-12k', venv='pr1729', patch='pr1729')],
    },
    'batch3': {
        # GPU 0: LongMemEval knowledge-update with PR #1729 (8B); judged later on the laptop.
        '0': [job('lme_fix1729_8b', 'qwen3-8b-12k', venv='pr1729', patch='pr1729', kind='lme')],
        # GPU 1: must-have repeat of our fix on 14B (main test).
        '1': [job('kg_ours_14b_6k_r2', 'qwen3-14b-12k', venv='ours', patch='ours')],
    },
}


def main(batch: str) -> None:
    jobs = BATCHES[batch]
    kdir = ROOT / 'kaggle' / 'kernels' / batch
    kdir.mkdir(parents=True, exist_ok=True)
    code = (ROOT / 'kaggle' / 'kernel_template.py').read_text().replace('__JOBS__', repr(jobs))  # Python literal (None, not null)
    (kdir / 'run.py').write_text(code)
    (kdir / 'kernel-metadata.json').write_text(json.dumps({
        'id': f'vikraman0404/graphiti-{batch}',
        'title': f'graphiti-{batch}',
        'code_file': 'run.py',
        'language': 'python',
        'kernel_type': 'script',
        'is_private': True,
        'enable_gpu': True,
        'enable_internet': True,
        'dataset_sources': [DATASET],
        'competition_sources': [],
        'kernel_sources': [],
    }, indent=1))
    subprocess.run([str(ROOT / '.venv/bin/kaggle'), 'kernels', 'push', '-p', str(kdir),
                    '--accelerator', 'NvidiaTeslaT4'], check=True)


if __name__ == '__main__':
    main(sys.argv[1])
