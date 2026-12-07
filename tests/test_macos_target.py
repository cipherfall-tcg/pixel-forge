import unittest

from scripts.check_macos_target import minimum_versions


class MacTargetTests(unittest.TestCase):
    def test_reads_deployment_targets_for_fat_and_legacy_binaries_not_sdk_or_source_versions(self):
        output = """Load command 1
      cmd LC_BUILD_VERSION
    minos 13.0
      sdk 26.0
Load command 2
      cmd LC_SOURCE_VERSION
  version 1700.100.3
Load command 1
      cmd LC_VERSION_MIN_MACOSX
  version 10.13
      sdk 15.0
"""
        self.assertEqual(minimum_versions(output), [(13, 0), (10, 13)])
        with self.assertRaisesRegex(RuntimeError, "no macOS deployment target"):
            minimum_versions("Load command 1\ncmd LC_SOURCE_VERSION\nversion 1700.1\n")
