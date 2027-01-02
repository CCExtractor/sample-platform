"""Tests for trusted CI baseline refresh and PR reporting."""

from unittest import mock

from flask import g

from mod_ci.controllers import (Status, comment_pr, get_info_for_pr_comment,
                                update_build_badge)
from mod_customized.models import CustomizedTest
from mod_regression.models import (BaselineStatus, Category, InputType,
                                   OutputType, RegressionTest,
                                   RegressionTestOutput)
from mod_test.models import (Fork, Test, TestPlatform, TestProgress,
                             TestResult, TestResultFile, TestStatus, TestType)
from tests.base import BaseTestCase


class TestTrustedBaseline(BaseTestCase):
    """Verify that only complete trusted runs update platform baseline history."""

    def _create_run(self, platform=TestPlatform.linux, test_type=TestType.commit,
                    repository_url=None, status=TestStatus.completed, regression_ids=(1,)):
        if repository_url is None:
            fork = Fork.query.filter(Fork.id == 1).first()
        else:
            fork = Fork(repository_url)
            g.db.add(fork)
            g.db.commit()

        test = Test(platform, test_type, fork.id, "master", "baseline-run")
        g.db.add(test)
        g.db.commit()

        for regression_id in regression_ids:
            g.db.add(CustomizedTest(test.id, regression_id))

        g.db.add(TestProgress(test.id, status, "baseline run"))
        g.db.commit()
        return test

    def _add_result(self, test, regression_id=1, passed=True):
        result = TestResult(test.id, regression_id, 100, 0 if passed else 1, 0)
        g.db.add(result)
        if regression_id == 1:
            output_id = 1
        else:
            output_id = regression_id
        g.db.add(TestResultFile(
            test.id, regression_id, output_id, "expected",
            None if passed else "different"
        ))
        g.db.commit()

    def _set_baseline(self, regression_id, platform, state):
        regression_test = RegressionTest.query.filter(RegressionTest.id == regression_id).first()
        setattr(regression_test, f"baseline_status_{platform.value}", state)
        g.db.add(regression_test)
        g.db.commit()
        return regression_test

    def _refresh_baseline(self, test, status="success"):
        with mock.patch("mod_ci.controllers.shutil.copyfile"):
            update_build_badge(status, test)

    def test_successful_trusted_linux_run_establishes_linux_only(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        regression_test.baseline_status_windows = BaselineStatus.unknown
        g.db.commit()
        test = self._create_run(platform=TestPlatform.linux)
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.established)
        self.assertEqual(regression_test.baseline_status_windows, BaselineStatus.unknown)
        self.assertEqual(regression_test.last_passed_on_linux, test.id)

    def test_successful_trusted_windows_run_establishes_windows_only(self):
        regression_test = self._set_baseline(1, TestPlatform.windows, BaselineStatus.unknown)
        regression_test.baseline_status_linux = BaselineStatus.unknown
        g.db.commit()
        test = self._create_run(platform=TestPlatform.windows)
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertEqual(regression_test.baseline_status_windows, BaselineStatus.established)
        self.assertEqual(regression_test.last_passed_on_windows, test.id)

    def test_failed_trusted_run_preserves_established_baseline_and_last_pass(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.established)
        regression_test.last_passed_on_linux = 2
        g.db.commit()
        test = self._create_run()
        self._add_result(test, passed=False)

        self._refresh_baseline(test, status="failure")

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.established)
        self.assertEqual(regression_test.last_passed_on_linux, 2)

    def test_first_failed_trusted_result_marks_only_that_platform_never_worked(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        regression_test.baseline_status_windows = BaselineStatus.unknown
        test = self._create_run()
        self._add_result(test, passed=False)

        self._refresh_baseline(test, status="failure")

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.never_worked)
        self.assertEqual(regression_test.baseline_status_windows, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_pull_request_run_does_not_update_baseline(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run(test_type=TestType.pull_request)
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_fork_run_does_not_update_baseline(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run(repository_url="https://github.com/untrusted/test_repo.git")
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_incomplete_run_does_not_update_baseline(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run(status=TestStatus.testing)
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_canceled_run_does_not_update_baseline(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run(status=TestStatus.canceled)
        self._add_result(test)

        self._refresh_baseline(test, status="error")

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_missing_result_does_not_change_baseline(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run()

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_tests_not_included_in_run_do_not_change_baseline(self):
        regression_test = self._set_baseline(2, TestPlatform.linux, BaselineStatus.unknown)
        test = self._create_run(regression_ids=(1,))
        self._add_result(test)

        self._refresh_baseline(test)

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertIsNone(regression_test.last_passed_on_linux)

    def test_established_test_failing_only_on_pr_is_reported_as_new(self):
        regression_test = self._set_baseline(1, TestPlatform.linux, BaselineStatus.established)
        test = Test.query.filter(Test.id == 1).first()
        failed_file = TestResultFile.query.filter(
            TestResultFile.test_id == test.id,
            TestResultFile.regression_test_id == regression_test.id
        ).first()
        failed_file.got = "different"
        g.db.commit()

        master_test = self._create_run(regression_ids=(1, 2))
        self._add_result(master_test, regression_id=1, passed=True)
        self._add_result(master_test, regression_id=2, passed=True)
        g.db.expire(test, ["results"])
        g.db.expire(master_test, ["results"])
        comment_info = get_info_for_pr_comment(test)

        self.assertEqual([item.id for item in comment_info.failed_tests], [regression_test.id])
        self.assertEqual([item.id for item in comment_info.established_tests], [regression_test.id])
        self.assertEqual(
            [item.id for item in comment_info.comparisons[0].tests["broken_here"]],
            [regression_test.id],
        )
        self.assertEqual(
            [item.id for item in comment_info.newly_failing_tests],
            [regression_test.id],
        )

        with mock.patch("mod_ci.controllers.Github") as mock_github:
            comment_pr(test)
        create_comment = (
            mock_github.return_value.get_repo.return_value.get_pull.return_value.create_issue_comment
        )
        message = create_comment.call_args[1]["body"]
        self.assertIn("newly failing against its established baseline", message)
        self.assertIn(regression_test.command, message)

    def test_pr_comment_reports_platform_baselines_without_changing_verdict(self):
        established = RegressionTest.query.filter(RegressionTest.id == 1).first()
        never_worked = RegressionTest.query.filter(RegressionTest.id == 2).first()
        established.baseline_status_linux = BaselineStatus.established
        established.baseline_status_windows = BaselineStatus.unknown
        never_worked.baseline_status_linux = BaselineStatus.never_worked
        never_worked.baseline_status_windows = BaselineStatus.established

        unknown = RegressionTest(
            1, "baseline unknown", InputType.file, OutputType.file, 5, 0
        )
        unknown.baseline_status_linux = BaselineStatus.unknown
        unknown.baseline_status_windows = BaselineStatus.unknown
        g.db.add(unknown)
        g.db.commit()
        category = Category.query.filter(Category.id == 5).first()
        category.regression_tests.append(unknown)
        output = RegressionTestOutput(unknown.id, "expected", ".srt", "")
        g.db.add(output)
        g.db.flush()
        g.db.add(TestResult(1, unknown.id, 100, 0, 0))
        g.db.add(TestResultFile(1, unknown.id, output.id, "expected"))

        failed_file = TestResultFile.query.filter(
            TestResultFile.test_id == 1,
            TestResultFile.regression_test_id == 1
        ).first()
        failed_file.got = "different"
        never_worked_file = TestResultFile.query.filter(
            TestResultFile.test_id == 1,
            TestResultFile.regression_test_id == 2
        ).first()
        never_worked_file.got = "different"
        g.db.commit()

        test = Test.query.filter(Test.id == 1).first()
        g.db.expire(test, ["results"])
        master_test = self._create_run(regression_ids=(1,))
        self._add_result(master_test, passed=False)
        comment_info = get_info_for_pr_comment(test)

        self.assertEqual([item.id for item in comment_info.established_tests], [1])
        self.assertEqual([item.id for item in comment_info.never_worked_tests], [2])
        self.assertEqual([item.id for item in comment_info.unknown_baseline_tests], [unknown.id])
        self.assertEqual(comment_info.newly_failing_tests, [])
        self.assertEqual([item.id for item in comment_info.failed_tests], [1, 2])
        self.assertEqual(comment_info.comparisons[0].label, "the tip of master")
        self.assertEqual(
            [item.id for item in comment_info.comparisons[0].tests["failing_identically"]],
            [1],
        )

        with mock.patch("mod_ci.controllers.Github") as mock_github:
            status = comment_pr(test)
        create_comment = (
            mock_github.return_value.get_repo.return_value.get_pull.return_value.create_issue_comment
        )
        message = create_comment.call_args[1]["body"]
        self.assertIn("Historical baseline on Linux", message)
        self.assertIn("1 established", message)
        self.assertIn("1 never worked", message)
        self.assertIn("1 unknown", message)
        self.assertNotIn("currently failing against its established baseline", message)
        self.assertNotIn("ccextractor", message)
        self.assertLess(len(message), 5000)
        self.assertEqual(status, Status.FAILURE)

        test.platform = TestPlatform.windows
        windows_info = get_info_for_pr_comment(test)
        self.assertEqual([item.id for item in windows_info.established_tests], [2])
        self.assertEqual([item.id for item in windows_info.never_worked_tests], [])
        self.assertEqual([item.id for item in windows_info.unknown_baseline_tests], [1, unknown.id])
        self.assertEqual([item.id for item in windows_info.failed_tests], [1, 2])

    def test_pr_comment_size_does_not_scale_with_baseline_test_lists(self):
        test = Test.query.filter(Test.id == 1).first()
        comment_info = get_info_for_pr_comment(test)
        comment_info.established_tests *= 80
        comment_info.never_worked_tests *= 80
        comment_info.unknown_baseline_tests *= 80
        comment_info.newly_failing_tests = [RegressionTest.query.first()] * 80

        with mock.patch(
            "mod_ci.controllers.get_info_for_pr_comment", return_value=comment_info
        ), mock.patch("mod_ci.controllers.Github") as mock_github:
            comment_pr(test)

        create_comment = (
            mock_github.return_value.get_repo.return_value.get_pull.return_value.create_issue_comment
        )
        message = create_comment.call_args[1]["body"]
        self.assertLess(len(message), 5000)
        self.assertEqual(message.count("ccextractor"), 20)
        self.assertIn("60 additional newly failing tests are not listed", message)
