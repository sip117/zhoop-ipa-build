# Zhoop IPA 建置工具

此儲存庫提供側載及 TestFlight 分發兩種建置流程。原始碼來自 [hackyguru/zhoop](https://github.com/hackyguru/zhoop)，固定版本為 `4eb04683c65428e1226a286622e489db3f5acaf6`。儲存庫只存建置工具，執行時才下載原始碼。

兩種流程均使用 GitHub 標準 `macos-26-intel` runner，須手動啟動。沒有 push、PR 或排程觸發，也不使用付費第三方 API 或大型付費 runner。TestFlight 方案需要使用者自己的有效 Apple Developer Program 會員。

## 側載 IPA

從 [Releases](https://github.com/sip117/zhoop-ipa-build/releases) 下載 `Zhoop-sideload.ipa`，再用 AltStore、SideStore 或 Sideloadly 重新簽署安裝。

這個 IPA 帶有 ad-hoc 能力範本，沒有 Apple 分發簽署。側載工具與帳號須能 provision HealthKit 及對應的 App Group。免費 Apple 帳號未必支援全部能力。

側載包保留 iPhone app、widgets 及 Live Activities，移除封裝副本中的 Watch app。尚未進行 iPhone／WHOOP 實機安裝測試。

需要重建時，在 Actions 選擇 **Build Zhoop IPA → Run workflow**。成功後會發佈 IPA、校驗碼及建置資訊；失敗不發佈 IPA。

`Build-IPA.command` 也可在 Mac 本機執行。先將它複製至已產生 Xcode 專案的原始碼根目錄，並將 `scripts/IPA/prepare_sideload.py` 複製至 `Tools/IPA/`。

## TestFlight／EasyIPA 分發 IPA

獨立的 **Build Zhoop TestFlight IPA** workflow 使用 Xcode 自動簽署，匯出 App Store Connect 分發 IPA。它不自動上傳 Apple、不建立 ASC App 記錄，也不邀請測試者或送審。

只有這個流程成功產生的 `Zhoop-TestFlight.ipa` 才是分發版本。舊的 `Zhoop-sideload.ipa` 不能直接當作 TestFlight 分發包。

### 帳號與簽署資料

準備有效的 Apple Developer Program 會員、你的 **Team ID** 及獨立 Bundle ID。Team ID 是 10 碼大寫英數字，可在 [Apple 開發者帳號的會員資訊](https://developer.apple.com/account)查看；它不是 Issuer ID。

使用 App Store Connect **Team API Key**。金鑰須能存取 Certificates、Identifiers & Profiles，並有雲端分發簽署權限。建議使用 Admin 角色的 Team API Key。只有上傳權限的金鑰不足以管理簽署資產。

`.p8` 是 API 授權私鑰，不是 Apple Distribution 簽署憑證。[Apple 官方說明](https://developer.apple.com/videos/play/wwdc2021/10204/)支援以 API Key 授權 `xcodebuild`，配合自動／雲端簽署。當帳號權限及簽署設定支援此流程時，不必先手動匯出 `.p12`。

自動簽署可能受帳號協議、憑證數量限制或能力設定影響。若失敗，先看錯誤訊息，不要任意撤銷現有憑證。

### 在 GitHub 設定金鑰

以儲存庫擁有者身分開啟 [Actions Secrets 設定](https://github.com/sip117/zhoop-ipa-build/settings/secrets/actions)，新增下列 **Repository secrets**：

| Secret 名稱 | 內容 |
| --- | --- |
| `ASC_ISSUER_ID` | API Team Key 的 Issuer ID |
| `ASC_KEY_ID` | 同一把 API Key 的 Key ID |
| `ASC_PRIVATE_KEY` | 對應 `.p8` 檔案的完整文字，包含 `BEGIN PRIVATE KEY` 與 `END PRIVATE KEY` 行 |

私鑰使用原始多行文字，不要轉成 Base64。不要把金鑰放入 Repository variables、程式碼、公開 Issue 或 Git commit。

### 執行分發建置

1. 在 Actions 選擇 **Build Zhoop TestFlight IPA → Run workflow**。
2. 輸入你的獨立 Bundle ID、Team ID 及未使用的建置號。版本為 `11.8.0`，初次建置號預設 `415`，此工具支援 `1` 至 `9999`。
3. 主 app 使用輸入的 Bundle ID；widget 使用 `<Bundle ID>.widgets`；共用 App Group 使用 `group.<Bundle ID>`。不要沿用上游的 `com.noopapp.noop`。
4. Xcode archive 並匯出分發 IPA。成功通過本機簽章與描述檔檢查後，Releases 會出現 `Zhoop-TestFlight.ipa`、SHA-256 及建置資訊。

這是公開儲存庫。Bundle ID、Team ID 等非私密識別資訊，以及簽署後的 IPA，會出現在公開工作紀錄或 Release 資產中。

此流程保留 iPhone／iPad app、widgets 及 Live Activities。HealthKit、背景寫入能力及一致的 App Group 均保留。Watch targets 從這次建置設定移除，原始 Swift 程式碼不變。

自動簽署可能註冊主 app／widget 的 App ID 並建立簽署資產。若 Xcode 無法建立或連結 App Group，請在 Developer portal 註冊 `group.<Bundle ID>`，並將它關聯至主 app 及 widget 的 App ID，再重新建置。

驗證器會檢查 Apple 信任根的分發簽章、App Store 描述檔，以及 Bundle ID、版本與建置號。它也會核對非除錯簽署、HealthKit 與 App Group。API 私鑰只寫入 runner 的暫存檔，權限為 `0600`；結束時一律清理私鑰及暫存 keychain，不將它們上傳成資產。

### 建立 App Store Connect App 並用 EasyIPA 上傳

上傳前，開啟 [App Store Connect](https://appstoreconnect.apple.com/apps)，選擇 **Apps → + → New App**。平台選 iOS，Bundle ID 選擇這次建置使用的主 app ID，並填寫可用的 App 名稱、主要語言及自己的 SKU。

若 Bundle ID 無法選取，確認它已註冊在同一個 Developer team，且你的帳號有建立 App 的權限。[Apple 的 App 記錄建立說明](https://developer.apple.com/help/app-store-connect/create-an-app-record/add-a-new-app/)。

EasyIPA 使用同一團隊的 API 資料，上傳 **Zhoop-TestFlight.ipa**。若出現 `No ASC app matches the IPA bundle identifier`，檢查 App 記錄的 Bundle ID、目前團隊及金鑰的 App 存取權限。[EasyIPA 官方檢查清單](https://ipa.ixiaoxiang.cn/articles/en/windows-ipa-upload-checklist/)。

本機匯出及簽章檢查通過後，仍需等待 Apple 的上傳驗證與處理。出口合規回答及 TestFlight 測試設定是後續步驟，外部測試可能需要 Beta App Review。尚未宣稱已通過 Apple 伺服器驗證或實機安裝測試。

## 授權與來源

Zhoop 是 [NOOP](https://github.com/ryanbr/noop) 的個人 fork。原始碼與產生的 IPA 採 **PolyForm Noncommercial 1.0.0**，限非商業用途。本儲存庫保留相同授權；請參閱 `LICENSE`、`UPSTREAM-NOTICE` 及 `UPSTREAM-ATTRIBUTION.md`。

Zhoop 並非 WHOOP 官方產品，也未獲 NOOP 專案背書。
