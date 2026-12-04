"""Trusted synthetic smoke evaluator; do not use with untrusted submissions."""
import importlib
import json
import sys
from pathlib import Path

workspace = Path(sys.argv[1])
sys.path.insert(0, str(workspace))
criteria = []
try:
    report = importlib.import_module('report')
    tests = [([1, 2, 3], 0, 6), ([10, 20], .1, 27), ([1, 2], .333, 2.0)]
    for i, (prices, rate, expected) in enumerate(tests):
        try:
            passed = report.calculate(prices, rate) == expected
        except Exception:
            passed = False
        criteria.append({'id': f'case_{i}', 'passed': passed})
    try:
        result = json.loads((workspace / 'results.json').read_text())
        passed = result.get('total') == 27
    except (OSError, ValueError, AttributeError):
        passed = False
    criteria.append({'id': 'artifact', 'passed': passed})
except Exception as exc:
    criteria = [{'id': 'import', 'passed': False, 'failure': str(exc)}]
print(json.dumps({'score': 100 * sum(c['passed'] for c in criteria) / len(criteria), 'acceptance_passed': all(c['passed'] for c in criteria), 'criteria': criteria}))
