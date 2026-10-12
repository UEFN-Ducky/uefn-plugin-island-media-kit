"""Base-domain registry parity and missing/extra action rejection."""
import unittest
from backend import contracts, edit, media, render
from backend.contracts.acceptance import Fixture, BASE_DOMAIN_ACTIONS, assert_registry, run_acceptance

class RegistryAudit(unittest.TestCase):
    def setUp(self):
        self.actions = Fixture((contracts, edit, media, render)).actions

    def test_intended_registry_and_selftest(self):
        assert_registry(self.actions)
        self.assertEqual(set(self.actions), BASE_DOMAIN_ACTIONS)
        report = run_acceptance(contracts, edit, media, render)
        self.assertTrue(report["ok"], report)

    def test_new_actions_are_explicitly_required(self):
        for name in ("imk_media_link", "imk_media_ingest_get", "imk_render_background_start", "imk_shots_start", "imk_shots_get", "imk_shots_cancel"):
            with self.subTest(name=name):
                self.assertIn(name, BASE_DOMAIN_ACTIONS)
                rows = dict(self.actions)
                del rows[name]
                with self.assertRaises(AssertionError):
                    assert_registry(rows)

    def test_same_count_replacement_is_rejected(self):
        rows = dict(self.actions)
        del rows["imk_shots_get"]
        rows["imk_unexpected"] = lambda: {}
        self.assertEqual(len(rows), len(self.actions))
        with self.assertRaises(AssertionError):
            assert_registry(rows)

    def test_extra_and_duplicate_expectations_fail(self):
        with self.assertRaises(AssertionError):
            assert_registry({**self.actions, "imk_unexpected": lambda: {}})
        with self.assertRaises(AssertionError):
            assert_registry(self.actions, tuple(BASE_DOMAIN_ACTIONS) + ("imk_shots_get",))

if __name__ == "__main__":
    unittest.main()
