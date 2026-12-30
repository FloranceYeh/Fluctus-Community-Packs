#!/usr/bin/env python3
"""Unit tests for scripts/sync_release_stats.py."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from sync_release_stats import (  # noqa: E402
    aggregate_app_downloads,
    compute_next_pack_stats,
    is_app_installer_asset,
    plan_pack_sync,
    release_asset_filename,
    sanitize_asset_token,
    stats_changed,
)


class ReleaseAssetNamingTests(unittest.TestCase):
    def test_sanitize_asset_token_matches_cross_language_contract(self) -> None:
        self.assertEqual(sanitize_asset_token("linnin233-pingu-noot-noot"), "linnin233-pingu-noot-noot")
        self.assertEqual(sanitize_asset_token("  foo..bar / baz@1  "), "foo.bar-baz-1")
        self.assertEqual(sanitize_asset_token("...--a__b--..."), "a__b")
        self.assertEqual(sanitize_asset_token("1.2.3-beta.1"), "1.2.3-beta.1")
        self.assertIsNone(sanitize_asset_token("   "))
        self.assertIsNone(sanitize_asset_token("...---..."))

    def test_release_asset_filename_cursor_motion_and_external(self) -> None:
        cursor = {
            "type": "cursor",
            "directory": "cursor-packs/linnin233-submission",
            "version": "1.0.1",
        }
        self.assertEqual(release_asset_filename(cursor), "linnin233-submission-1.0.1.ffcpack")

        motion = {
            "type": "motion",
            "directory": "motion-packs/floranceyeh-neon-overdrive",
            "version": "v2.0.0",
        }
        self.assertEqual(release_asset_filename(motion), "floranceyeh-neon-overdrive-2.0.0.ffmpack")

        prefixed_word = {
            "type": "motion",
            "directory": "motion-packs/test-pack",
            "version": "version 1.2",
        }
        self.assertEqual(release_asset_filename(prefixed_word), "test-pack-version-1.2.ffmpack")

        external = {
            "type": "cursor",
            "directory": "cursor-packs/external",
            "version": "1.0.0",
            "download_url": "https://example.test/pack.ffcpack",
        }
        self.assertIsNone(release_asset_filename(external))

    def test_plan_pack_sync_rejects_asset_filename_collision(self) -> None:
        records = [
            {
                "type": "cursor",
                "directory": "cursor-packs/foo bar",
                "version": "1.0.0",
                "size_bytes": 10,
                "sha256": "a" * 64,
            },
            {
                "type": "cursor",
                "directory": "cursor-packs/foo-bar",
                "version": "1.0.0",
                "size_bytes": 10,
                "sha256": "b" * 64,
            },
        ]
        with self.assertRaises(RuntimeError):
            plan_pack_sync(records, {}, {})


class MonotonicPackStatsTests(unittest.TestCase):
    def test_version_bump_preserves_history_even_after_old_asset_removed(self) -> None:
        directory = "cursor-packs/linnin233-sample"
        rec_v1 = {
            "type": "cursor",
            "directory": directory,
            "version": "1.0.0",
            "size_bytes": 100,
            "sha256": "1" * 64,
        }
        live_v1 = {
            "linnin233-sample-1.0.0.ffcpack": {
                "id": 1,
                "size": 100,
                "download_count": 42,
                "digest": f"sha256:{'1' * 64}",
            }
        }
        stats_v1 = compute_next_pack_stats([rec_v1], live_v1, {})
        self.assertEqual(stats_v1[directory]["downloads"], 42)
        self.assertEqual(stats_v1[directory]["by_asset"], {"linnin233-sample-1.0.0.ffcpack": 42})

        # Upgrade to 1.0.1 while old asset is still live with additional downloads.
        rec_v2 = {
            "type": "cursor",
            "directory": directory,
            "version": "1.0.1",
            "size_bytes": 120,
            "sha256": "2" * 64,
        }
        live_v2 = {
            "linnin233-sample-1.0.0.ffcpack": {"id": 1, "size": 100, "download_count": 50},
            "linnin233-sample-1.0.1.ffcpack": {"id": 2, "size": 120, "download_count": 15},
        }
        stats_v2 = compute_next_pack_stats([rec_v2], live_v2, stats_v1)
        self.assertEqual(stats_v2[directory]["downloads"], 65)
        self.assertEqual(stats_v2[directory]["current_asset"], "linnin233-sample-1.0.1.ffcpack")

        # Later remove the old 1.0.0 asset from live Release; historical 50 must remain.
        live_v2_pruned = {
            "linnin233-sample-1.0.1.ffcpack": {"id": 2, "size": 120, "download_count": 20},
        }
        stats_v3 = compute_next_pack_stats([rec_v2], live_v2_pruned, stats_v2)
        self.assertEqual(stats_v3[directory]["downloads"], 70)
        self.assertEqual(stats_v3[directory]["by_asset"]["linnin233-sample-1.0.0.ffcpack"], 50)

    def test_in_place_replacement_banks_previous_live_count(self) -> None:
        directory = "motion-packs/test-motion"
        rec_old = {
            "type": "motion",
            "directory": directory,
            "version": "1.0.0",
            "size_bytes": 100,
            "sha256": "a" * 64,
        }
        asset_name = "test-motion-1.0.0.ffmpack"
        prev_stats = compute_next_pack_stats(
            [rec_old],
            {asset_name: {"id": 10, "size": 100, "download_count": 30}},
            {},
        )

        # Same version, new SHA-256 and size -> plan must replace.
        rec_new = {
            "type": "motion",
            "directory": directory,
            "version": "1.0.0",
            "size_bytes": 105,
            "sha256": "b" * 64,
        }
        live_before_replace = {
            asset_name: {
                "id": 10,
                "size": 100,
                "download_count": 35,
                "digest": f"sha256:{'a' * 64}",
            }
        }
        actions, _ = plan_pack_sync([rec_new], live_before_replace, prev_stats)
        self.assertEqual(actions[0]["action"], "replace")

        # After replacing, live asset resets to 0; banked count keeps total at 35.
        after_replace = compute_next_pack_stats(
            [rec_new],
            {asset_name: {"id": 11, "size": 105, "download_count": 0}},
            prev_stats,
            replaced_live_counts={asset_name: 35},
        )
        self.assertEqual(after_replace[directory]["archived_downloads"], 35)
        self.assertEqual(after_replace[directory]["by_asset"][asset_name], 0)
        self.assertEqual(after_replace[directory]["downloads"], 35)

        # Subsequent downloads add on top of archived count.
        later = compute_next_pack_stats(
            [rec_new],
            {asset_name: {"id": 11, "size": 105, "download_count": 12}},
            after_replace,
        )
        self.assertEqual(later[directory]["downloads"], 47)


class AppReleaseStatsTests(unittest.TestCase):
    def test_is_app_installer_asset_filters_checksums_and_packs(self) -> None:
        self.assertTrue(is_app_installer_asset("Filide-Fluctus-Cursor-v2.3.0-windows-x64.zip"))
        self.assertTrue(is_app_installer_asset("Filide-Fluctus-Cursor-v2.3.0-archlinux-x86_64.pkg.tar.zst"))
        self.assertTrue(is_app_installer_asset("setup.exe"))
        self.assertTrue(is_app_installer_asset("app.dmg"))
        self.assertFalse(is_app_installer_asset("Filide-Fluctus-Cursor-v2.3.0-windows-x64.zip.sha256"))
        self.assertFalse(is_app_installer_asset("filide-cursor.ffcpack"))
        self.assertFalse(is_app_installer_asset("fluctus-motion.ffmpack"))
        self.assertFalse(is_app_installer_asset("stats.json"))
        self.assertFalse(is_app_installer_asset("notes.txt"))

    def test_aggregate_app_downloads_monotonic_and_skips_drafts(self) -> None:
        releases = [
            {
                "tag_name": "v2.4.0-rc1",
                "draft": False,
                "prerelease": True,
                "assets": [{"name": "app-v2.4.0-rc1-windows-x64.zip", "download_count": 5}],
            },
            {
                "tag_name": "v2.3.0",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {"name": "app-v2.3.0-windows-x64.zip", "download_count": 100},
                    {"name": "app-v2.3.0-windows-x64.zip.sha256", "download_count": 999},
                    {"name": "filide-cursor.ffcpack", "download_count": 888},
                    {"name": "app-v2.3.0-archlinux-x86_64.pkg.tar.zst", "download_count": 20},
                ],
            },
            {
                "tag_name": "v2.2.0-draft",
                "draft": True,
                "prerelease": False,
                "assets": [{"name": "app.zip", "download_count": 500}],
            },
        ]
        prev = {
            "repo": "FloranceYeh/Filide-Fluctus-Cursor",
            "total_downloads": 50,
            "latest_tag": "v2.2.0",
            "latest_downloads": 50,
            "by_release": {"v2.2.0": 50},
        }
        agg = aggregate_app_downloads("FloranceYeh/Filide-Fluctus-Cursor", releases, prev)
        self.assertEqual(agg["latest_tag"], "v2.3.0")
        self.assertEqual(agg["latest_downloads"], 120)
        self.assertEqual(agg["by_release"], {"v2.2.0": 50, "v2.3.0": 120, "v2.4.0-rc1": 5})
        self.assertEqual(agg["total_downloads"], 175)

    def test_stats_changed_ignores_generated_at(self) -> None:
        base = {
            "schema_version": 1,
            "generated_at": "2026-12-30T00:00:00+00:00",
            "release_tag": "packs-dist",
            "app": {"total_downloads": 10},
            "packs": {"a": {"downloads": 3}},
        }
        same_counts = {**base, "generated_at": "2026-12-30T06:00:00+00:00"}
        different_counts = {**base, "packs": {"a": {"downloads": 4}}}
        self.assertFalse(stats_changed(base, same_counts))
        self.assertTrue(stats_changed(base, different_counts))
        self.assertTrue(stats_changed(None, base))


if __name__ == "__main__":
    unittest.main()
