import pytest
from scripts.validate_assessment import validate

@pytest.mark.parametrize('mutation', [
    lambda r: r['dimensions'][0].update(severity='ADVISORY'),
    lambda r: r['dimensions'][0].update(verdict='FAIL'),
    lambda r: r['dimensions'][0].update(boundary_violations=['unexpected violation on PASS']),
    lambda r: r['summary_counts'].update(passed_count=9),
    lambda r: r['dimensions'][1].update(dimension_id='clarity'),
])
def test_binary_verdicts_and_boundaries(report, mutation):
    mutation(report)
    assert validate(report)['failed']

def test_declared_absence_forces_fail_boundary(report):
    report['dimensions'][5]['evidence_gaps'] = ['NO_OBJECTIVE_ACCEPTANCE']
    assert validate(report)['failed']

def test_exact_summary_counts(report):
    passed = sum(1 for d in report['dimensions'] if d['verdict'] == 'PASS')
    fb = sum(1 for d in report['dimensions'] if d['verdict'] == 'FAIL' and d['severity'] == 'BLOCKING')
    fa = sum(1 for d in report['dimensions'] if d['verdict'] == 'FAIL' and d['severity'] == 'ADVISORY')
    assert report['summary_counts'] == dict(passed_count=passed, failed_blocking_count=fb, failed_advisory_count=fa)
