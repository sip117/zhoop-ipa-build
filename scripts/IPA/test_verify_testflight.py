import copy
import unittest

from verify_testflight import VerificationError, check_profile


class DistributionProfileTests(unittest.TestCase):
    def setUp(self):
        self.bundle = 'com.example.zhoop'
        self.team = 'ABCDE12345'
        self.group = 'group.' + self.bundle
        self.entitlements = {
            'application-identifier': 'LEGACY1234.' + self.bundle,
            'com.apple.developer.team-identifier': self.team,
            'get-task-allow': False,
            'beta-reports-active': True,
            'com.apple.security.application-groups': [self.group],
            'com.apple.developer.healthkit': True,
            'com.apple.developer.healthkit.background-delivery': True,
        }
        self.profile = {'TeamIdentifier': [self.team], 'Entitlements': copy.deepcopy(self.entitlements)}
        self.signed = copy.deepcopy(self.entitlements)

    def check(self, healthkit=True):
        check_profile(self.profile, self.bundle, self.team, self.group, self.signed, healthkit)

    def test_accepts_app_store_profile_with_legacy_app_id_prefix(self):
        self.check()

    def test_rejects_ad_hoc_and_enterprise_profiles(self):
        for key, value in [('ProvisionedDevices', ['device-udid']), ('ProvisionsAllDevices', True)]:
            with self.subTest(key=key):
                self.profile[key] = value
                with self.assertRaises(VerificationError):
                    self.check()
                del self.profile[key]

    def test_rejects_debug_profile_or_debug_signature(self):
        for target in [self.profile['Entitlements'], self.signed]:
            with self.subTest(target=target):
                target['get-task-allow'] = True
                with self.assertRaises(VerificationError):
                    self.check()
                target['get-task-allow'] = False

    def test_rejects_non_testflight_distribution_profile(self):
        del self.profile['Entitlements']['beta-reports-active']
        with self.assertRaises(VerificationError):
            self.check()

    def test_rejects_wrong_or_wildcard_app_id(self):
        for identifier in ['LEGACY1234.com.example.other', 'LEGACY1234.*', 'LEGACY1234.*.' + self.bundle]:
            with self.subTest(identifier=identifier):
                self.profile['Entitlements']['application-identifier'] = identifier
                with self.assertRaises(VerificationError):
                    self.check()

    def test_rejects_wrong_profile_and_signed_teams(self):
        self.profile['TeamIdentifier'] = ['OTHER12345']
        with self.assertRaises(VerificationError):
            self.check()
        self.profile['TeamIdentifier'] = [self.team]
        self.signed['com.apple.developer.team-identifier'] = 'OTHER12345'
        with self.assertRaises(VerificationError):
            self.check()

    def test_rejects_signed_app_id_different_from_profile(self):
        self.signed['application-identifier'] = 'OTHER12345.' + self.bundle
        with self.assertRaises(VerificationError):
            self.check()

    def test_rejects_missing_profile_or_signed_app_group(self):
        for target in [self.profile['Entitlements'], self.signed]:
            with self.subTest(target=target):
                target['com.apple.security.application-groups'] = ['group.com.example.other']
                with self.assertRaises(VerificationError):
                    self.check()
                target['com.apple.security.application-groups'] = [self.group]

    def test_rejects_missing_healthkit_or_background_delivery(self):
        for target in [self.profile['Entitlements'], self.signed]:
            for key in ['com.apple.developer.healthkit', 'com.apple.developer.healthkit.background-delivery']:
                with self.subTest(key=key, target=target):
                    target[key] = False
                    with self.assertRaises(VerificationError):
                        self.check()
                    target[key] = True

    def test_widget_does_not_need_healthkit(self):
        for target in [self.profile['Entitlements'], self.signed]:
            target.pop('com.apple.developer.healthkit')
            target.pop('com.apple.developer.healthkit.background-delivery')
        self.check(healthkit=False)


if __name__ == '__main__':
    unittest.main()
