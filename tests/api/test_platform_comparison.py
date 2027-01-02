"""Tests for GET /runs/{id}/platform-comparison."""

from flask import g

from mod_api.middleware.rate_limit import _rate_limit_store
from mod_api.services.platform_comparison import VERDICTS
from mod_test.models import (Test, TestPlatform, TestProgress, TestResult,
                             TestResultFile, TestStatus, TestType)
from tests.api.base import ApiTestCase

# Regression tests 1 and 2 come from BaseTestCase. Output 2 also accepts "bluedabadee".
APPROVED = {1: 'sample_out1', 2: 'sample_out2'}


class TestPlatformComparison(ApiTestCase):
    """Compare Linux and Windows runs of one commit."""

    def setUp(self):
        """Create a user, a token and a Linux run."""
        super().setUp()
        _rate_limit_store.clear()
        self.setup_run_data()
        self.token = self.get_token(self.user.email, 'userpass123', scopes=['results:read'])
        self.linux = self._run(TestPlatform.linux)

    def _run(self, platform, status=TestStatus.completed, commit='c' * 40, pr_nr=7, fork_id=1):
        run = Test(platform, TestType.pull_request, fork_id, 'pull_request', commit, pr_nr)
        g.db.add(run)
        g.db.commit()
        if status is not None:
            g.db.add(TestProgress(run.id, status, 'message'))
            g.db.commit()
        return run.id

    def _result(self, run_id, rt_id, got=None, exit_code=0, has_file=True, expected=None):
        g.db.add(TestResult(run_id, rt_id, 100, exit_code, 0))
        if has_file:
            g.db.add(TestResultFile(run_id, rt_id, rt_id, expected or APPROVED[rt_id], got))
        g.db.commit()

    def _get(self, run_id):
        return self.client.get(f'/api/v1/runs/{run_id}/platform-comparison',
                               headers={'Authorization': f'Bearer {self.token}'})

    def _compare(self, run_id):
        response = self._get(run_id)
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def _assert_verdict(self, verdict, status, other_status):
        """Check regression test 2 from the Linux side."""
        body = self._compare(self.linux)
        self.assertIsNone(body['unavailable_reason'])
        self.assertEqual(body['counts'], {name: int(name == verdict) for name in VERDICTS})
        self.assertEqual([(t['regression_test_id'], t['verdict'], t['status'], t['other_status'])
                          for t in body['tests']], [(2, verdict, status, other_status)])

    def test_failure_on_one_platform_is_seen_from_both_sides(self):
        """Each side reports the failure from its own point of view."""
        windows = self._run(TestPlatform.windows)
        for run_id in (self.linux, windows):
            self._result(run_id, 1)
        self._result(self.linux, 2)
        self._result(windows, 2, got='wrong')

        body = self._compare(self.linux)
        self.assertEqual((body['platform'], body['other_platform'], body['other_run_id']),
                         ('linux', 'windows', windows))
        self.assertEqual(body['counts']['only_other_run_fails'], 1)
        self.assertEqual(body['counts']['identical'], 1)
        self.assertEqual(len(body['tests']), 1)
        self.assertEqual(body['tests'][0]['sample_id'], 2)
        self.assertEqual(body['tests'][0]['command'], '-autoprogram -out=ttxt -latin1 -ucla')

        body = self._compare(windows)
        self.assertEqual(body['other_run_id'], self.linux)
        self.assertEqual(body['counts']['only_this_run_fails'], 1)
        self.assertEqual((body['tests'][0]['status'], body['tests'][0]['other_status']), ('fail', 'pass'))

    def test_same_wrong_output_is_identical(self):
        """A failure that is the same on both platforms is not a platform difference."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2, got='wrong')
        self._result(windows, 2, got='wrong')
        body = self._compare(self.linux)
        self.assertEqual(body['counts']['identical'], 1)
        self.assertEqual(body['tests'], [])

    def test_different_wrong_output(self):
        """Both fail, but not in the same way."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2, got='wrong')
        self._result(windows, 2, got='also wrong')
        self._assert_verdict('both_fail_differently', 'fail', 'fail')

    def test_different_exit_code_with_the_same_output(self):
        """The same file with another exit code is still a difference."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2, exit_code=1)
        self._result(windows, 2, exit_code=139)
        self._assert_verdict('both_fail_differently', 'fail', 'fail')

    def test_missing_output_on_one_platform(self):
        """A test that wrote no file fails on that platform only."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2)
        self._result(windows, 2, has_file=False)
        self._assert_verdict('only_other_run_fails', 'pass', 'missing_output')

    def test_accepted_variant_is_reported_as_a_difference(self):
        """Both pass, but one produced another accepted file."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2)
        self._result(windows, 2, got='bluedabadee')
        self._assert_verdict('both_pass_differently', 'pass', 'pass')

    def test_approved_output_changed_between_the_runs(self):
        """Both match the approved file of their time, but those files differ."""
        windows = self._run(TestPlatform.windows)
        self._result(self.linux, 2)
        self._result(windows, 2, expected='newly_approved')
        self._assert_verdict('both_pass_differently', 'pass', 'pass')

    def test_unreported_test_is_not_a_failure(self):
        """A test without a result on one side is not compared."""
        self._run(TestPlatform.windows)
        self._result(self.linux, 2)
        self._assert_verdict('not_compared', 'pass', 'not_started')

    def test_unavailable_without_two_completed_runs(self):
        """Say why there is no comparison instead of guessing."""
        def check(run_id, reason, other_id):
            body = self._compare(run_id)
            self.assertEqual((body['unavailable_reason'], body['other_run_id'], body['counts'], body['tests']),
                             (reason, other_id, None, []))

        self._result(self.linux, 2)
        check(self.linux, 'no_other_run', None)

        canceled = self._run(TestPlatform.windows, TestStatus.canceled)
        check(self.linux, 'other_run_not_completed', canceled)
        check(canceled, 'this_run_not_completed', self.linux)

        for status in (None, TestStatus.testing):
            windows = self._run(TestPlatform.windows, status)
            check(self.linux, 'other_run_not_completed', windows)
            check(windows, 'this_run_not_completed', self.linux)

    def test_newest_run_that_was_not_canceled_is_used(self):
        """Skip older runs and a newer canceled one."""
        self._run(TestPlatform.windows)
        newest = self._run(TestPlatform.windows)
        self._run(TestPlatform.windows, TestStatus.canceled)
        self.assertEqual(self._compare(self.linux)['other_run_id'], newest)

    def test_unrelated_runs_are_ignored(self):
        """Another commit, pull request, fork or the same platform does not count."""
        self._run(TestPlatform.windows, commit='d' * 40)
        self._run(TestPlatform.windows, pr_nr=8)
        self._run(TestPlatform.windows, fork_id=self.fork.id)
        self._run(TestPlatform.linux)
        self.assertEqual(self._compare(self.linux)['unavailable_reason'], 'no_other_run')

    def test_unknown_run(self):
        """An unknown run is a 404."""
        self.assertEqual(self._get(999999).status_code, 404)

    def test_requires_results_scope(self):
        """A token without results:read is refused."""
        self.token = self.get_token(self.user.email, 'userpass123', 'other', scopes=['runs:read'])
        self.assertEqual(self._get(self.linux).status_code, 403)
