"""
Compare a run with the run of the same commit on the other platform.

A test that never reported a result is kept apart from one that failed.
Otherwise a run that stopped halfway would look like a platform difference.
"""

from collections import defaultdict
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from sqlalchemy.orm import joinedload

from mod_api.services.status import derive_sample_status
from mod_regression.models import RegressionTest, RegressionTestOutput
from mod_test.models import Test, TestResult, TestResultFile

ONLY_THIS_RUN_FAILS = 'only_this_run_fails'
ONLY_OTHER_RUN_FAILS = 'only_other_run_fails'
BOTH_FAIL_DIFFERENTLY = 'both_fail_differently'
#: An output can have several accepted variants, so two passes can still differ.
BOTH_PASS_DIFFERENTLY = 'both_pass_differently'
IDENTICAL = 'identical'
NOT_COMPARED = 'not_compared'

VERDICTS = (ONLY_THIS_RUN_FAILS, ONLY_OTHER_RUN_FAILS, BOTH_FAIL_DIFFERENTLY,
            BOTH_PASS_DIFFERENTLY, NOT_COMPARED, IDENTICAL)

NO_OTHER_RUN = 'no_other_run'
THIS_RUN_NOT_COMPLETED = 'this_run_not_completed'
OTHER_RUN_NOT_COMPLETED = 'other_run_not_completed'


class Outcome(NamedTuple):
    """What one regression test did in one run."""

    status: str
    exit_code: Optional[int]
    #: (output id, hash of the produced file), sorted by output id.
    files: Tuple[Tuple[int, str], ...]


def find_other_platform_run(test: Test) -> Optional[Test]:
    """
    Find the newest run of the same commit on the other platform.

    A canceled run is only returned when there is nothing else.

    :param test: The run to find a counterpart for.
    :type test: Test
    :return: The counterpart, or None if the commit never ran there.
    :rtype: Optional[Test]
    """
    runs = Test.query.filter(
        Test.commit == test.commit,
        Test.fork_id == test.fork_id,
        Test.test_type == test.test_type,
        Test.pr_nr == test.pr_nr,
        Test.platform != test.platform,
    ).order_by(Test.id.desc()).all()
    return next((run for run in runs if not run.failed), runs[0] if runs else None)


def _load_outcomes(run_ids: List[Any]) -> Dict[int, Dict[int, Outcome]]:
    """Return the outcome of every reported regression test, per run."""
    results = TestResult.query.filter(TestResult.test_id.in_(run_ids)).all()

    files = defaultdict(list)
    for result_file in TestResultFile.query.options(
        joinedload(TestResultFile.regression_test_output)
        .selectinload(RegressionTestOutput.multiple_files)
    ).filter(TestResultFile.test_id.in_(run_ids)):
        files[(result_file.test_id, result_file.regression_test_id)].append(result_file)

    expected_outputs = defaultdict(list)
    for output in RegressionTestOutput.query.filter(
            RegressionTestOutput.regression_id.in_({result.regression_test_id for result in results})):
        expected_outputs[output.regression_id].append(output)

    outcomes: Dict[int, Dict[int, Outcome]] = {run_id: {} for run_id in run_ids}
    for result in results:
        result_files = files[(result.test_id, result.regression_test_id)]
        outcomes[result.test_id][result.regression_test_id] = Outcome(
            derive_sample_status(result, result_files, expected_outputs[result.regression_test_id]),
            result.exit_code,
            # got is null when the file matched, in which case its hash is the expected one.
            tuple(sorted((result_file.regression_test_output_id,
                          result_file.expected if result_file.got is None else result_file.got)
                         for result_file in result_files)))
    return outcomes


def classify(this: Optional[Outcome], other: Optional[Outcome]) -> str:
    """
    Describe how one regression test differs between the two runs.

    :param this: The outcome in the requested run, or None if it reported none.
    :type this: Optional[Outcome]
    :param other: The outcome in the other platform's run, or None if it reported none.
    :type other: Optional[Outcome]
    :return: One of VERDICTS.
    :rtype: str
    """
    if this is None or other is None:
        return NOT_COMPARED
    this_passed = this.status == 'pass'
    other_passed = other.status == 'pass'
    if this_passed != other_passed:
        return ONLY_OTHER_RUN_FAILS if this_passed else ONLY_THIS_RUN_FAILS
    if (this.exit_code, this.files) == (other.exit_code, other.files):
        return IDENTICAL
    return BOTH_PASS_DIFFERENTLY if this_passed else BOTH_FAIL_DIFFERENTLY


def _unavailable_reason(test: Test, other: Optional[Test]) -> Optional[str]:
    if other is None:
        return NO_OTHER_RUN
    if not test.finished or test.failed:
        return THIS_RUN_NOT_COMPLETED
    if not other.finished or other.failed:
        return OTHER_RUN_NOT_COMPLETED
    return None


def compare_platforms(test: Test) -> Dict[str, Any]:
    """
    Compare a run with its counterpart on the other platform.

    :param test: The run to compare.
    :type test: Test
    :return: The counterpart, a count per verdict and every test that is not identical.
        ``counts`` is None and ``unavailable_reason`` is set when there is nothing to compare.
    :rtype: Dict[str, Any]
    """
    other = find_other_platform_run(test)
    reason = _unavailable_reason(test, other)
    comparison: Dict[str, Any] = {
        'run_id': test.id,
        'platform': test.platform.value,
        'other_run_id': other.id if other else None,
        'other_platform': other.platform.value if other else None,
        'unavailable_reason': reason,
        'counts': None,
        'tests': [],
    }
    if other is None or reason is not None:
        return comparison

    outcomes = _load_outcomes([test.id, other.id])
    this_outcomes, other_outcomes = outcomes[test.id], outcomes[other.id]
    verdicts = {rt_id: classify(this_outcomes.get(rt_id), other_outcomes.get(rt_id))
                for rt_id in this_outcomes.keys() | other_outcomes.keys()}
    different = [rt_id for rt_id, verdict in verdicts.items() if verdict != IDENTICAL]

    comparison['counts'] = {verdict: list(verdicts.values()).count(verdict) for verdict in VERDICTS}
    for regression_test in RegressionTest.query.filter(
            RegressionTest.id.in_(different)).order_by(RegressionTest.id):
        this = this_outcomes.get(regression_test.id)
        counterpart = other_outcomes.get(regression_test.id)
        comparison['tests'].append({
            'regression_test_id': regression_test.id,
            'sample_id': regression_test.sample_id,
            'command': regression_test.command,
            'verdict': verdicts[regression_test.id],
            'status': this.status if this else 'not_started',
            'other_status': counterpart.status if counterpart else 'not_started',
        })
    return comparison
