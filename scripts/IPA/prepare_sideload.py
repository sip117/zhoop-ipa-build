#!/usr/bin/env python3
"""Prepare capability templates from the original project's entitlements.

Only the temporary app copy and output directory supplied by Build-IPA.command
are touched. This helper performs no network operations and no signing.
"""
import plistlib
import sys
from pathlib import Path


def load(path):
    return plistlib.loads(path.read_bytes())


def expand(value, group):
    if isinstance(value, str):
        value = value.replace('$(APP_GROUP_ID)', group)
        if '$(' in value or '${' in value:
            raise ValueError(f'Unresolved build setting in entitlement: {value}')
        return value
    if isinstance(value, list):
        return [expand(item, group) for item in value]
    if isinstance(value, dict):
        return {key: expand(item, group) for key, item in value.items()}
    return value


def prepare(app, source, output):
    info = load(app / 'Info.plist')
    group = info.get('AppGroupIdentifier')
    if not isinstance(group, str) or not group.startswith('group.') or '$' in group:
        raise ValueError('AppGroupIdentifier is missing or unresolved in built app.')
    widgets = []
    for extension in (app / 'PlugIns').glob('*.appex'):
        extension_info = load(extension / 'Info.plist')
        if extension_info.get('NSExtension', {}).get('NSExtensionPointIdentifier') == 'com.apple.widgetkit-extension':
            widgets.append((extension, extension_info))
    if len(widgets) != 1:
        raise ValueError(f'Expected one WidgetKit extension; found {len(widgets)}.')
    widget, widget_info = widgets[0]
    if widget_info.get('AppGroupIdentifier') != group:
        raise ValueError('App and widget AppGroupIdentifier values differ.')
    output.mkdir(parents=True, exist_ok=True)
    templates = {
        'app': source / 'StrandiOS/Resources/NOOP.entitlements',
        'widget': source / 'StrandiOSWidgets/NOOPWidgets.entitlements',
    }
    for name, template in templates.items():
        values = expand(load(template), group)
        if values.get('com.apple.security.application-groups') != [group]:
            raise ValueError(f'{name}: unexpected App Group entitlement.')
        if name == 'app' and not values.get('com.apple.developer.healthkit'):
            raise ValueError('App HealthKit entitlement is missing.')
        with (output / f'{name}.plist').open('wb') as file:
            plistlib.dump(values, file)
    # Build is unsigned. Remove any stale provisioning profiles only from this staged copy.
    for path in app.rglob('embedded.mobileprovision'):
        path.unlink()
    return widget


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit('usage: prepare_sideload.py staged.app source_root output_directory')
    try:
        print(prepare(*(Path(item) for item in sys.argv[1:])))
    except (ValueError, OSError, plistlib.InvalidFileException) as error:
        raise SystemExit(f'IPA preparation failed: {error}')
