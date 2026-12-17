#!/usr/bin/env python3
"""Offline unit tests; these do not compile, sign or install an iOS app."""
import plistlib
import tempfile
import unittest
from pathlib import Path
from prepare_sideload import expand, prepare


class PrepareSideloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.app = self.base / 'Payload/Zhoop.app'
        self.widget = self.app / 'PlugIns/UnfixedProductName.appex'
        self.source = self.base / 'source'
        self.output = self.base / 'entitlements'
        self.group = 'group.com.example.zhoop.noop.staging'
        self.write(self.app / 'Info.plist', {'AppGroupIdentifier': self.group})
        self.write(self.widget / 'Info.plist', {
            'AppGroupIdentifier': self.group,
            'NSExtension': {'NSExtensionPointIdentifier': 'com.apple.widgetkit-extension'},
        })
        self.app_template = {
            'com.apple.developer.healthkit': True,
            'com.apple.developer.healthkit.background-delivery': True,
            'com.apple.developer.healthkit.access': [],
            'com.apple.security.application-groups': ['$(APP_GROUP_ID)'],
        }
        self.write(self.source / 'StrandiOS/Resources/NOOP.entitlements', self.app_template)
        self.write(self.source / 'StrandiOSWidgets/NOOPWidgets.entitlements', {
            'com.apple.security.application-groups': ['$(APP_GROUP_ID)'],
        })

    @staticmethod
    def write(path, values):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(values))

    def test_preserves_all_source_capabilities_and_discovers_widget(self):
        self.assertEqual(prepare(self.app, self.source, self.output), self.widget)
        data = plistlib.loads((self.output / 'app.plist').read_bytes())
        self.assertTrue(data['com.apple.developer.healthkit.background-delivery'])
        self.assertTrue(data['com.apple.developer.healthkit'])
        self.assertEqual(data['com.apple.security.application-groups'], [self.group])
        self.assertEqual(data['com.apple.developer.healthkit.access'], [])

    def test_removes_only_staged_provisioning_profiles(self):
        staged = self.widget / 'embedded.mobileprovision'
        staged.write_bytes(b'test fixture, not a provisioning profile')
        source_profile = self.source / 'embedded.mobileprovision'
        source_profile.write_bytes(b'untouched source fixture')
        prepare(self.app, self.source, self.output)
        self.assertFalse(staged.exists())
        self.assertTrue(source_profile.exists())

    def test_rejects_mismatched_app_group(self):
        self.write(self.widget / 'Info.plist', {
            'AppGroupIdentifier': 'group.other',
            'NSExtension': {'NSExtensionPointIdentifier': 'com.apple.widgetkit-extension'},
        })
        with self.assertRaisesRegex(ValueError, 'differ'):
            prepare(self.app, self.source, self.output)

    def test_rejects_unresolved_app_group(self):
        self.write(self.app / 'Info.plist', {'AppGroupIdentifier': '$(APP_GROUP_ID)'})
        with self.assertRaisesRegex(ValueError, 'missing or unresolved'):
            prepare(self.app, self.source, self.output)

    def test_rejects_missing_widget(self):
        (self.widget / 'Info.plist').unlink()
        self.widget.rmdir()
        with self.assertRaisesRegex(ValueError, 'found 0'):
            prepare(self.app, self.source, self.output)

    def test_rejects_multiple_widgets(self):
        self.write(self.app / 'PlugIns/Another.appex/Info.plist', {
            'AppGroupIdentifier': self.group,
            'NSExtension': {'NSExtensionPointIdentifier': 'com.apple.widgetkit-extension'},
        })
        with self.assertRaisesRegex(ValueError, 'found 2'):
            prepare(self.app, self.source, self.output)

    def test_rejects_other_unexpanded_entitlement_settings(self):
        with self.assertRaisesRegex(ValueError, 'Unresolved'):
            expand({'extra': ['$(UNKNOWN)']}, self.group)

    def test_rejects_missing_healthkit(self):
        self.app_template.pop('com.apple.developer.healthkit')
        self.write(self.source / 'StrandiOS/Resources/NOOP.entitlements', self.app_template)
        with self.assertRaisesRegex(ValueError, 'HealthKit'):
            prepare(self.app, self.source, self.output)


if __name__ == '__main__':
    unittest.main()
