"""Tests for platform-specific regression-test baseline state."""

from flask import g

from mod_regression.models import BaselineStatus, RegressionTest
from mod_test.models import TestPlatform
from tests.base import BaseTestCase


class TestBaselineStatus(BaseTestCase):
    """Verify baseline history is independent for each platform."""

    def test_new_regression_test_has_unknown_baselines(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()

        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.unknown)
        self.assertEqual(regression_test.baseline_status_windows, BaselineStatus.unknown)

    def test_success_establishes_only_the_run_platform(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()

        changed = regression_test.update_baseline_status(TestPlatform.linux.value, passed=True)

        self.assertTrue(changed)
        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.established)
        self.assertEqual(regression_test.baseline_status_windows, BaselineStatus.unknown)

    def test_failed_result_does_not_erase_an_established_baseline(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()
        regression_test.baseline_status_linux = BaselineStatus.established

        changed = regression_test.update_baseline_status(TestPlatform.linux.value, passed=False)

        self.assertFalse(changed)
        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.established)

    def test_existing_pass_reference_establishes_an_unknown_baseline(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()
        regression_test.baseline_status_linux = BaselineStatus.unknown

        changed = regression_test.update_baseline_status(
            TestPlatform.linux.value, passed=False, has_passed_before=True
        )

        self.assertTrue(changed)
        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.established)

    def test_first_complete_failure_without_pass_evidence_is_never_worked(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()

        changed = regression_test.update_baseline_status(TestPlatform.linux.value, passed=False)

        self.assertTrue(changed)
        self.assertEqual(regression_test.baseline_status_linux, BaselineStatus.never_worked)

    def test_platform_histories_persist_independently(self):
        regression_test = RegressionTest.query.filter(RegressionTest.id == 1).first()
        regression_test.baseline_status_linux = BaselineStatus.established
        regression_test.baseline_status_windows = BaselineStatus.unknown
        g.db.add(regression_test)
        g.db.commit()
        g.db.expire(regression_test)

        reloaded = RegressionTest.query.filter(RegressionTest.id == 1).first()

        self.assertEqual(reloaded.baseline_status_linux, BaselineStatus.established)
        self.assertEqual(reloaded.baseline_status_windows, BaselineStatus.unknown)
