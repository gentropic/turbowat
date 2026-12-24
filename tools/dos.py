"""Compatibility adapter for Python benchmarks and the real-mode harness."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
STACK = 1024


def build(folder):
    result = json.loads(subprocess.check_output(
        ['node', ROOT/'tw.js', 'dos', folder.resolve()]))
    return result['bounds'], result['slot']


if __name__ == '__main__':
    print(build(ROOT/'build/dos'))
