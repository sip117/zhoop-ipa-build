#!/bin/bash
# Local-only Release device build. No upload, cloud build or paid service.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

fail() { printf '錯誤：%s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == "Darwin" ]] || fail '請在安裝完整 Xcode 的 Mac 上執行。'
for tool in xcodebuild xcrun codesign python3 ditto; do
  command -v "$tool" >/dev/null 2>&1 || fail "找不到 $tool。請先完成 Xcode 與 Command Line Tools 的安裝。"
done
VERSION="$(xcodebuild -version | awk '/^Xcode / {print $2; exit}')"
[[ -n "$VERSION" ]] || fail '請在 Xcode Settings → Locations 選擇完整 Xcode 的 Command Line Tools。'
MAJOR="${VERSION%%.*}"
[[ "$MAJOR" -ge 26 ]] || fail "需要 Xcode 26 或更新版本；目前是 $VERSION。"
xcrun --sdk iphoneos --show-sdk-path >/dev/null || fail '請在 Xcode Settings → Components 安裝 iOS 平台。'
xcrun --sdk watchos --show-sdk-path >/dev/null || fail '原始專案連帶建置 Watch app，請安裝 watchOS 平台。'
[[ -f Strand.xcodeproj/project.pbxproj ]] || fail '缺少完整 Xcode 專案。請完整解壓縮建置包。'

mkdir -p "$ROOT/build" "$ROOT/ipa-output"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$ROOT/ipa-output/build-$STAMP.log"
STAGE="$(mktemp -d "$ROOT/build/ipa-stage.XXXXXX")"
cleanup() { [[ ! -d "$STAGE" ]] || rm -rf "$STAGE"; }
trap cleanup EXIT
DERIVED="$ROOT/build/ipa-derived-data"

printf '[1/5] 使用 Xcode %s 建置 iPhone Release 版本。首次執行會下載免費 Swift 相依套件。\n' "$VERSION"
printf '完整建置紀錄：%s\n' "$LOG"
xcodebuild -project "$ROOT/Strand.xcodeproj" -scheme NOOPiOS \
  -configuration Release -destination 'generic/platform=iOS' \
  -derivedDataPath "$DERIVED" \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
  build 2>&1 | tee "$LOG"

printf '[2/5] 檢查裝置版 app 並建立獨立封裝副本。\n'
APP="$(python3 - "$DERIVED/Build/Products/Release-iphoneos" <<'PY'
import plistlib, sys
from pathlib import Path
folder = Path(sys.argv[1])
candidates = []
for app in folder.glob('*.app'):
    info_path = app / 'Info.plist'
    if not info_path.is_file():
        continue
    info = plistlib.loads(info_path.read_bytes())
    if info.get('WKApplication') or not str(info.get('CFBundleIdentifier', '')).endswith('.noop'):
        continue
    if 'iPhoneOS' not in info.get('CFBundleSupportedPlatforms', []):
        raise SystemExit('找到的 app 不是 iPhoneOS 裝置版。')
    executable = app / info.get('CFBundleExecutable', '')
    if not executable.is_file():
        raise SystemExit('App 缺少已編譯的執行檔。')
    candidates.append(app)
if len(candidates) != 1:
    raise SystemExit(f'預期找到一個 Zhoop iPhone app，實際為 {len(candidates)}。請查看建置紀錄。')
print(candidates[0])
PY
)"
mkdir -p "$STAGE/Payload"
ditto "$APP" "$STAGE/Payload/$(basename "$APP")"
PACKAGED_APP="$STAGE/Payload/$(basename "$APP")"
# Only mutate the temporary packaging copy. Keep all original source/DerivedData intact.
rm -rf "$PACKAGED_APP/Watch"
WIDGET="$(python3 "$ROOT/Tools/IPA/prepare_sideload.py" "$PACKAGED_APP" "$ROOT" "$STAGE/entitlements")"

printf '[3/5] 加入 HealthKit／App Group 側載能力範本；不是 Apple 分發簽署。\n'
codesign --force --deep --sign - "$PACKAGED_APP"
codesign --force --sign - --generate-entitlement-der \
  --entitlements "$STAGE/entitlements/widget.plist" "$WIDGET"
codesign --force --sign - --generate-entitlement-der \
  --entitlements "$STAGE/entitlements/app.plist" "$PACKAGED_APP"
codesign --verify --deep --strict "$PACKAGED_APP"
codesign -d --entitlements :- "$PACKAGED_APP" > "$STAGE/entitlements/signed-app.plist" 2>/dev/null
codesign -d --entitlements :- "$WIDGET" > "$STAGE/entitlements/signed-widget.plist" 2>/dev/null
python3 - "$STAGE/entitlements" <<'PY'
import plistlib, sys
from pathlib import Path
folder = Path(sys.argv[1])
for name in ['app', 'widget']:
    expected = plistlib.loads((folder / f'{name}.plist').read_bytes())
    signed = plistlib.loads((folder / f'signed-{name}.plist').read_bytes())
    for key, value in expected.items():
        if signed.get(key) != value:
            raise SystemExit(f'{name} 簽署後遺失 capability：{key}')
print('App 與 widget 的側載能力範本檢查通過。')
PY

printf '[4/5] 封裝並檢查 IPA。\n'
OUTPUT="$ROOT/ipa-output/Zhoop-sideload-$STAMP.ipa"
ditto -c -k --keepParent "$STAGE/Payload" "$STAGE/result.ipa"
python3 - "$STAGE/result.ipa" <<'PY'
import plistlib, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    corrupt = archive.testzip()
    if corrupt:
        raise SystemExit(f'IPA ZIP 損毀：{corrupt}')
    names = archive.namelist()
    apps = [n for n in names if n.startswith('Payload/') and n.endswith('.app/Info.plist') and n.count('/') == 2]
    if len(apps) != 1:
        raise SystemExit('IPA 缺少唯一的 Payload/<app>.app/Info.plist。')
    app_info_path = apps[0]
    app_root = app_info_path.rsplit('/', 1)[0]
    info = plistlib.loads(archive.read(app_info_path))
    if f"{app_root}/{info['CFBundleExecutable']}" not in names:
        raise SystemExit('IPA 缺少已編譯執行檔。')
    if not any(n.startswith(app_root + '/PlugIns/') and n.endswith('.appex/Info.plist') for n in names):
        raise SystemExit('IPA 缺少 widget extension。')
    if any(n.startswith(app_root + '/Watch/') for n in names):
        raise SystemExit('側載 IPA 意外包含 Watch app。')
    print(f"IPA 檢查通過：{info.get('CFBundleDisplayName', 'Zhoop')} {info.get('CFBundleShortVersionString', '')} ({info.get('CFBundleVersion', '')})")
PY
mv "$STAGE/result.ipa" "$OUTPUT"
shasum -a 256 "$OUTPUT" > "$OUTPUT.sha256"
printf '[5/5] 完成：%s\n' "$OUTPUT"
printf '請使用 AltStore、SideStore 或 Sideloadly，以自己的帳號重新簽署安裝。\n'
if [[ "${CI:-}" != "true" ]]; then
  open -R "$OUTPUT"
fi
