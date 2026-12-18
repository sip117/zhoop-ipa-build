#!/usr/bin/env python3
"""Verify an Xcode-exported App Store Connect IPA, then stage public release files.

Requires macOS Apple command-line tools. Does not upload to Apple and cannot prove
Apple server acceptance or successful hardware installation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import zipfile


class VerificationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def read_plist(path: Path) -> dict:
    with path.open('rb') as stream:
        return plistlib.load(stream)


def check_profile(profile: dict, bundle_id: str, team_id: str, group: str,
                  signed: dict, healthkit: bool) -> None:
    entitlements = profile.get('Entitlements', {})
    app_identifier = entitlements.get('application-identifier', '')
    # Older accounts can have an App ID prefix different from their Team ID.
    require(app_identifier.endswith('.' + bundle_id) and '*' not in app_identifier,
            f'{bundle_id}: profile is not for this explicit App ID')
    require(team_id in profile.get('TeamIdentifier', []), f'{bundle_id}: profile team differs')
    require(not profile.get('ProvisionedDevices'), f'{bundle_id}: device/Ad Hoc profile is not App Store distribution')
    require(not profile.get('ProvisionsAllDevices'), f'{bundle_id}: enterprise profile is not App Store distribution')
    require(entitlements.get('get-task-allow') is False, f'{bundle_id}: profile permits debugging')
    require(entitlements.get('beta-reports-active') is True, f'{bundle_id}: profile is not TestFlight-enabled App Store distribution')
    require(group in entitlements.get('com.apple.security.application-groups', []),
            f'{bundle_id}: App Group absent from profile')
    require(signed.get('application-identifier') == app_identifier, f'{bundle_id}: signed App ID differs from profile')
    require(signed.get('com.apple.developer.team-identifier') == team_id, f'{bundle_id}: signed team differs')
    require(signed.get('get-task-allow', False) is False, f'{bundle_id}: signed app permits debugging')
    require(group in signed.get('com.apple.security.application-groups', []),
            f'{bundle_id}: signed App Group absent')
    if healthkit:
        for key in ('com.apple.developer.healthkit', 'com.apple.developer.healthkit.background-delivery'):
            require(signed.get(key) is True, f'{bundle_id}: signed capability missing: {key}')
            require(entitlements.get(key) is True, f'{bundle_id}: profile capability missing: {key}')


def verify_bundle(path: Path, bundle_id: str, team_id: str, group: str,
                  build_number: str, healthkit: bool) -> dict:
    info = read_plist(path / 'Info.plist')
    require(info.get('CFBundleIdentifier') == bundle_id, f'{path.name}: unexpected Bundle ID')
    require(str(info.get('CFBundleVersion')) == build_number, f'{bundle_id}: build number differs')
    require(info.get('CFBundleShortVersionString') == '11.8.0', f'{bundle_id}: version differs')
    require(info.get('AppGroupIdentifier') == group, f'{bundle_id}: runtime App Group differs')
    require('iPhoneOS' in info.get('CFBundleSupportedPlatforms', []), f'{bundle_id}: not an iPhoneOS device build')
    executable_name = info.get('CFBundleExecutable', '')
    require(executable_name and Path(executable_name).name == executable_name,
            f'{bundle_id}: invalid executable name')
    executable = path / executable_name
    require(executable.is_file(), f'{bundle_id}: executable missing')
    magic = executable.read_bytes()[:4]
    require(magic in (b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca',
                      b'\xca\xfe\xba\xbf', b'\xbf\xba\xfe\xca'), f'{bundle_id}: executable is not Mach-O')
    requirement = f'anchor apple generic and certificate leaf[subject.OU] = "{team_id}"'
    run('codesign', '--verify', '--deep', '--strict', '-R=' + requirement, str(path))
    details = run('codesign', '-dvv', str(path)).stderr.decode('utf-8', errors='replace')
    require('Signature=adhoc' not in details, f'{bundle_id}: ad-hoc signature found')
    require('Authority=Apple Distribution:' in details or 'Authority=iPhone Distribution:' in details,
            f'{bundle_id}: Apple distribution certificate not found')
    signed = plistlib.loads(run('codesign', '-d', '--entitlements', ':-', str(path)).stdout)
    profile_path = path / 'embedded.mobileprovision'
    require(profile_path.is_file(), f'{bundle_id}: embedded distribution profile missing')
    profile = plistlib.loads(run('security', 'cms', '-D', '-i', str(profile_path)).stdout)
    check_profile(profile, bundle_id, team_id, group, signed, healthkit)
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export-dir', required=True, type=Path)
    parser.add_argument('--bundle-id', required=True)
    parser.add_argument('--team-id', required=True)
    parser.add_argument('--build-number', required=True)
    parser.add_argument('--release-dir', required=True, type=Path)
    args = parser.parse_args()
    ipas = list(args.export_dir.glob('*.ipa'))
    require(len(ipas) == 1, f'Expected one Xcode-exported IPA, found {len(ipas)}')
    ipa = ipas[0]
    with zipfile.ZipFile(ipa) as archive:
        require(archive.testzip() is None, 'IPA ZIP integrity check failed')
        names = archive.namelist()
        app_infos = [n for n in names if n.startswith('Payload/') and n.endswith('.app/Info.plist') and n.count('/') == 2]
        require(len(app_infos) == 1, 'IPA lacks a unique main application')
        require(not any('/Watch/' in n for n in names), 'Unexpected embedded Watch app')
    with tempfile.TemporaryDirectory(prefix='zhoop-verify-') as stage:
        run('ditto', '-x', '-k', str(ipa), stage)
        app = Path(stage) / app_infos[0].rsplit('/', 1)[0]
        group = 'group.' + args.bundle_id
        info = verify_bundle(app, args.bundle_id, args.team_id, group, args.build_number, True)
        widgets = list((app / 'PlugIns').glob('*.appex'))
        require(len(widgets) == 1, f'Expected one widget extension, found {len(widgets)}')
        verify_bundle(widgets[0], args.bundle_id + '.widgets', args.team_id, group, args.build_number, False)
    args.release_dir.mkdir(parents=True, exist_ok=True)
    output = args.release_dir / 'Zhoop-TestFlight.ipa'
    shutil.copy2(ipa, output)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    (args.release_dir / 'SHA256SUMS.txt').write_text(f'{digest}  {output.name}\n')
    metadata = {
        'source_repository': 'hackyguru/zhoop',
        'source_commit': os.environ.get('SOURCE_REVISION', '4eb04683c65428e1226a286622e489db3f5acaf6'),
        'version': info['CFBundleShortVersionString'],
        'build': info['CFBundleVersion'],
        'bundle_identifier': args.bundle_id,
        'apple_team_id': args.team_id,
        'app_group': group,
        'minimum_ios': info.get('MinimumOSVersion'),
        'xcode': run('xcodebuild', '-version').stdout.decode().strip(),
        'run_url': 'https://github.com/' + os.environ.get('GITHUB_REPOSITORY', 'sip117/zhoop-ipa-build') +
                   '/actions/runs/' + os.environ.get('GITHUB_RUN_ID', 'local'),
        'distribution_method': 'app-store-connect / export only',
        'signing': 'Apple distribution signature and App Store profiles verified locally',
        'sha256': digest,
        'widget_included': True,
        'watch_app_included': False,
        'original_swift_source_modified': False,
        'uploaded_to_apple': False,
        'apple_server_validation_passed': False,
        'hardware_installation_tested': False,
    }
    (args.release_dir / 'BUILD-INFO.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + '\n')
    print(f'Verified Apple distribution IPA: {args.bundle_id}, version 11.8.0 ({args.build_number})')
    print('Not uploaded to Apple; Apple processing and TestFlight setup remain separate steps.')


if __name__ == '__main__':
    try:
        main()
    except (VerificationError, subprocess.CalledProcessError, OSError, plistlib.InvalidFileException, zipfile.BadZipFile) as error:
        raise SystemExit(f'TestFlight IPA verification failed: {error}') from error
