#!/usr/bin/env python3
import json
import os
import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path

source, metadata_path, notes_path = map(Path, sys.argv[1:])
ipa = next((source / 'ipa-output').glob('*.ipa'))
with zipfile.ZipFile(ipa) as archive:
    assert archive.testzip() is None
    info_path = next(n for n in archive.namelist() if n.startswith('Payload/') and n.endswith('.app/Info.plist') and n.count('/') == 2)
    info = plistlib.loads(archive.read(info_path))
metadata = {
    'source_repository': os.environ['SOURCE_REPOSITORY'],
    'source_commit': os.environ['SOURCE_REVISION'],
    'app_name': info.get('CFBundleDisplayName'),
    'version': info.get('CFBundleShortVersionString'),
    'build': info.get('CFBundleVersion'),
    'minimum_ios': info.get('MinimumOSVersion'),
    'bundle_identifier': info.get('CFBundleIdentifier'),
    'app_group': info.get('AppGroupIdentifier'),
    'xcode': subprocess.check_output(['xcodebuild', '-version'], text=True).strip(),
    'run_url': f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
    'configuration': 'Release / iPhoneOS device',
    'signing': 'Ad-hoc capability template only; requires user sideload re-signing',
    'widget_included': True,
    'watch_app_included': False,
    'original_swift_source_modified': False,
    'hardware_installation_tested': False,
}
metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')
notes_path.write_text(f'''# Zhoop {metadata['version']} ({metadata['build']}) — sideload IPA

Built from [{os.environ['SOURCE_REPOSITORY']}](https://github.com/{os.environ['SOURCE_REPOSITORY']}/tree/{os.environ['SOURCE_REVISION']}) at `{os.environ['SOURCE_REVISION']}`.

Download **Zhoop-sideload.ipa** and install using AltStore, SideStore, or Sideloadly with your own Apple account.

This is a Release iPhoneOS device build with an **ad-hoc capability template**, not an Apple distribution signature. A sideload tool must re-sign it and provision the required HealthKit and App Group capabilities. Account and tool capability support can affect installation and functionality.

The iPhone app, widgets and Live Activities are included. The embedded Apple Watch app is removed for this sideload package. No private signing certificates, passwords or user health data are included. No physical iPhone/WHOOP strap installation test was performed.

Source is unchanged. If compilation fixes become necessary, they will be documented separately. See BUILD-INFO.json and the linked Actions run for build details. Verify the downloaded IPA with SHA256SUMS.txt.

License: **PolyForm Noncommercial 1.0.0**, noncommercial use only. Upstream LICENSE, NOTICE and ATTRIBUTION are attached.
''')
