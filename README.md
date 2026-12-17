# Zhoop IPA build

Build a sideload IPA from the [hackyguru/zhoop](https://github.com/hackyguru/zhoop) source snapshot `4eb04683c65428e1226a286622e489db3f5acaf6`.

This repository contains only build tools. The workflow checks out the original source, generates the Xcode project and builds the `NOOPiOS` scheme as a Release iPhoneOS device app. It runs manually on GitHub's standard `macos-26-intel` runner; no paid APIs, larger runners or private signing credentials are used. There are no automatic push, pull-request or scheduled builds.

## Download

Completed builds appear under [Releases](https://github.com/sip117/zhoop-ipa-build/releases). Download `Zhoop-sideload.ipa` and use AltStore, SideStore or Sideloadly to re-sign and install it with your own Apple account.

The IPA has an ad-hoc capability template, **not an Apple distribution signature**. The re-signer must provision the requested HealthKit and matching App Group capabilities. A free Apple account does not guarantee support for every capability. The iPhone app and widgets/Live Activities are preserved; the embedded Watch app is removed from the sideload package. No real iPhone/WHOOP hardware installation is claimed.

## Rebuild

In Actions, choose **Build Zhoop IPA → Run workflow**. Builds use the fixed source revision above. A successful run publishes the IPA, SHA-256 checksum, source revision and build information as a release. Failed builds publish no IPA.

Build output and Xcode errors are visible in the Actions logs. The `Build-IPA.command` script can also run locally after copying it to a generated Zhoop source checkout and copying `scripts/IPA/prepare_sideload.py` to `Tools/IPA/`.

## License and credit

Zhoop is a personal fork of [NOOP](https://github.com/ryanbr/noop). The original source and generated IPA are covered by **PolyForm Noncommercial 1.0.0**. This repository retains that license for its build tools. See `LICENSE`, `UPSTREAM-NOTICE` and `UPSTREAM-ATTRIBUTION.md`. Noncommercial use only.

Zhoop is not affiliated with WHOOP or endorsed by the NOOP project.
