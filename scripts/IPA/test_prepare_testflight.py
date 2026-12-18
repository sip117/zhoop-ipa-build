#!/usr/bin/env python3
"""Run with: python3 -m unittest discover -s scripts/IPA -p test_prepare_testflight.py -v"""

from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

from prepare_testflight import (
    PreparationError,
    prepare_project,
    validate_build_number,
    validate_bundle_id,
    validate_team_id,
)


HELPER = Path(__file__).with_name("prepare_testflight.py").resolve()
ACTUAL_SOURCE = HELPER.parents[3] / "source"
BUNDLE_ID = "org.example.zhoop"
TEAM_ID = "A1B2C3D4E5"
BUILD_NUMBER = "416"
FIXTURE = """
name: Strand
options:
  deploymentTarget: {macOS: '13.0'}
configFiles:
  Debug: Config/BundleId.xcconfig
  Release: Config/BundleId.xcconfig
settings:
  base:
    MARKETING_VERSION: '11.8.0'
    CURRENT_PROJECT_VERSION: '415'
    SWIFT_VERSION: '5.0'
    DEVELOPMENT_TEAM: OLDTEAM123
    CODE_SIGN_STYLE: Manual
    APP_GROUP_ID: group.$(BUNDLE_ID_PREFIX).noop.staging
  configs:
    Release: {ONLY_ACTIVE_ARCH: NO}
packages:
  MarkdownUI: {url: 'https://github.com/gonzalezreal/swift-markdown-ui', exactVersion: 2.4.1}
  StrandDesign: {path: Packages/StrandDesign}
  WhoopStore: {path: Packages/WhoopStore}
targets:
  Strand: {type: application, platform: macOS, sources: [Strand]}
  StrandTests: {type: bundle.unit-test, platform: macOS}
  NOOPiOS:
    type: application
    platform: iOS
    deploymentTarget: '17.0'
    sources:
      - path: Strand
        excludes: [Resources/Info.plist, App/StrandApp.swift]
      - path: StrandiOS
        excludes: [Resources/Info.plist, Resources/NOOP.entitlements]
      - path: StrandiOSShared
    configFiles: {Debug: Strand/Oura/OuraConfig.xcconfig, Release: Strand/Oura/OuraConfig.xcconfig}
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: $(BUNDLE_ID_PREFIX).noop
        PRODUCT_NAME: NOOP Staging
        TARGETED_DEVICE_FAMILY: '1,2'
    info:
      path: StrandiOS/Resources/Info.plist
      properties:
        CFBundleDisplayName: Zhoop
        CFBundleShortVersionString: $(MARKETING_VERSION)
        CFBundleVersion: $(CURRENT_PROJECT_VERSION)
        AppGroupIdentifier: $(APP_GROUP_ID)
        NSHealthShareUsageDescription: Read your own data on-device.
        NSHealthUpdateUsageDescription: Write only with your permission.
        OURA_CLIENT_ID: $(OURA_CLIENT_ID)
        OURA_CLIENT_SECRET: $(OURA_CLIENT_SECRET)
        BGTaskSchedulerPermittedIdentifiers: ['$(PRODUCT_BUNDLE_IDENTIFIER).rescore']
    entitlements:
      path: StrandiOS/Resources/NOOP.entitlements
      properties:
        com.apple.developer.healthkit: true
        com.apple.developer.healthkit.background-delivery: true
        com.apple.developer.healthkit.access: []
        com.apple.security.application-groups: ['$(APP_GROUP_ID)']
    dependencies:
      - {package: MarkdownUI, product: MarkdownUI}
      - {package: WhoopStore}
      - {target: NOOPiOSWidgets, embed: true}
      - {target: NOOPWatch, embed: true}
  NOOPiOSWidgets:
    type: app-extension
    platform: iOS
    sources:
      - {path: StrandiOSWidgets, excludes: [Info.plist, NOOPWidgets.entitlements]}
      - {path: StrandiOSShared}
    settings:
      base: {PRODUCT_BUNDLE_IDENTIFIER: '$(BUNDLE_ID_PREFIX).noop.widgets', PRODUCT_NAME: NOOPWidgets}
    info:
      path: StrandiOSWidgets/Info.plist
      properties:
        CFBundleShortVersionString: $(MARKETING_VERSION)
        CFBundleVersion: $(CURRENT_PROJECT_VERSION)
        AppGroupIdentifier: $(APP_GROUP_ID)
        NSExtension: {NSExtensionPointIdentifier: com.apple.widgetkit-extension}
    entitlements:
      path: StrandiOSWidgets/NOOPWidgets.entitlements
      properties: {com.apple.security.application-groups: ['$(APP_GROUP_ID)']}
    dependencies: [{package: StrandDesign}]
  NOOPWatch: {type: application, platform: watchOS, sources: [NOOPWatch]}
  NOOPWatchComplications: {type: app-extension, platform: watchOS}
schemes:
  Strand: {build: {targets: {Strand: all}}}
  NOOPiOS:
    build: {targets: {NOOPiOS: all}}
    run: {config: Debug}
    archive: {config: Debug, revealArchiveInOrganizer: true}
  NOOPWatch: {build: {targets: {NOOPWatch: all}}}
"""


class IdentifierTests(unittest.TestCase):
    def test_valid_bundle_ids(self):
        for value in (BUNDLE_ID, "com.Example.my-app", "1org.2example.3app", "org.example.app.beta"):
            with self.subTest(value=value):
                self.assertEqual(validate_bundle_id(value), value)

    def test_invalid_bundle_ids(self):
        invalid = (
            "", "app", "org.app", "org..app", ".org.example.app", "org.example.app.",
            "org.example.*", "org.example.a*b", "org.example.my_app", "org.example.-app",
            " org.example.app", "org.example.app ", "org.example.app\n", "org.example.app/other",
            "org.example.$(ID)", "org.exämple.app", "org.example.应用", "org.example.１２３",
            "com.noopapp.noop", "COM.NOOPAPP.NOOP", None, 123,
        )
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(PreparationError):
                validate_bundle_id(value)

    def test_valid_team_ids(self):
        for value in (TEAM_ID, "ABCDEFGHIJ", "1234567890"):
            self.assertEqual(validate_team_id(value), value)

    def test_invalid_team_ids(self):
        for value in ("", "ABCDE1234", "ABCDE123456", "abcde12345", "ABCDE-1234", "A1B2C3D4E5\n", "ＡBCDE12345", None, 123):
            with self.subTest(value=value), self.assertRaises(PreparationError):
                validate_team_id(value)

    def test_valid_build_numbers(self):
        for value, expected in ((1, "1"), ("415", "415"), ("416", "416"), ("0001", "1"), (9999, "9999"), ("9999", "9999")):
            self.assertEqual(validate_build_number(value), expected)

    def test_invalid_build_numbers(self):
        for value in ("", 0, "0", "000", 10000, "10000", -1, "-1", "+1", "1.0", "1.2.3", "1e3", " 1", "1 ", "1\n", "１", "999999999999999999", "1000000000000000000", 10**18, True, False, 1.0, None):
            with self.subTest(value=value), self.assertRaises(PreparationError):
                validate_build_number(value)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.original = yaml.safe_load(FIXTURE)
        self.result = prepare_project(self.original, BUNDLE_ID, TEAM_ID, BUILD_NUMBER)

    def test_exactly_two_targets_and_one_release_archive_scheme(self):
        self.assertEqual(list(self.result["targets"]), ["NOOPiOS", "NOOPiOSWidgets"])
        self.assertEqual(list(self.result["schemes"]), ["NOOPiOS"])
        scheme = self.result["schemes"]["NOOPiOS"]
        self.assertEqual(scheme["archive"]["config"], "Release")
        self.assertTrue(scheme["archive"]["revealArchiveInOrganizer"])
        self.assertEqual(scheme["build"], self.original["schemes"]["NOOPiOS"]["build"])
        self.assertEqual(scheme["run"], {"config": "Debug"})

    def test_packages_and_nonwatch_dependencies_preserved(self):
        self.assertEqual(self.result["packages"], self.original["packages"])
        expected = [d for d in self.original["targets"]["NOOPiOS"]["dependencies"] if d.get("target") != "NOOPWatch"]
        self.assertEqual(self.result["targets"]["NOOPiOS"]["dependencies"], expected)
        self.assertIn({"target": "NOOPiOSWidgets", "embed": True}, expected)
        self.assertEqual(self.result["targets"]["NOOPiOSWidgets"]["dependencies"], [{"package": "StrandDesign"}])

    def test_sources_product_names_info_and_entitlements_unchanged(self):
        for name in ("NOOPiOS", "NOOPiOSWidgets"):
            with self.subTest(target=name):
                original = self.original["targets"][name]
                result = self.result["targets"][name]
                for key in ("sources", "info", "entitlements"):
                    self.assertEqual(result[key], original[key])
                self.assertEqual(result["settings"]["base"]["PRODUCT_NAME"], original["settings"]["base"]["PRODUCT_NAME"])
        self.assertEqual(self.result["configFiles"], self.original["configFiles"])
        self.assertEqual(self.result["targets"]["NOOPiOS"]["configFiles"], self.original["targets"]["NOOPiOS"]["configFiles"])

    def test_global_signing_and_explicit_bundle_ids(self):
        base = self.result["settings"]["base"]
        self.assertEqual(base["DEVELOPMENT_TEAM"], TEAM_ID)
        self.assertEqual(base["CODE_SIGN_STYLE"], "Automatic")
        self.assertEqual(base["CURRENT_PROJECT_VERSION"], BUILD_NUMBER)
        self.assertEqual(base["MARKETING_VERSION"], "11.8.0")
        self.assertEqual(base["APP_GROUP_ID"], "group." + BUNDLE_ID)
        self.assertEqual(self.result["settings"]["configs"], self.original["settings"]["configs"])
        for name, identifier in (("NOOPiOS", BUNDLE_ID), ("NOOPiOSWidgets", BUNDLE_ID + ".widgets")):
            target = self.result["targets"][name]
            self.assertEqual(target["settings"]["base"]["PRODUCT_BUNDLE_IDENTIFIER"], identifier)
            self.assertEqual(target["info"]["properties"]["AppGroupIdentifier"], "$(APP_GROUP_ID)")
            self.assertEqual(target["entitlements"]["properties"]["com.apple.security.application-groups"], ["$(APP_GROUP_ID)"])
            self.assertEqual(target["info"]["properties"]["CFBundleVersion"], "$(CURRENT_PROJECT_VERSION)")
            self.assertEqual(target["info"]["properties"]["CFBundleShortVersionString"], "$(MARKETING_VERSION)")

    def test_healthkit_untouched(self):
        properties = self.result["targets"]["NOOPiOS"]["entitlements"]["properties"]
        self.assertIs(properties["com.apple.developer.healthkit"], True)
        self.assertIs(properties["com.apple.developer.healthkit.background-delivery"], True)
        self.assertEqual(properties["com.apple.developer.healthkit.access"], [])
        self.assertEqual(self.result["targets"]["NOOPiOSWidgets"]["entitlements"], self.original["targets"]["NOOPiOSWidgets"]["entitlements"])

    def test_no_mutation_and_no_nested_aliases_to_input(self):
        before = yaml.safe_load(FIXTURE)
        self.assertEqual(self.original, before)
        self.result["packages"]["MarkdownUI"]["exactVersion"] = "changed"
        self.result["targets"]["NOOPiOS"]["sources"][0]["excludes"].append("changed.swift")
        self.result["targets"]["NOOPiOS"]["entitlements"]["properties"]["com.apple.developer.healthkit.access"].append("changed")
        self.result["schemes"]["NOOPiOS"]["build"]["targets"]["NOOPiOS"] = "changed"
        self.assertEqual(self.original, before)

    def test_invalid_input_does_not_mutate_document(self):
        before = deepcopy(self.original)
        for args in (("com.noopapp.noop", TEAM_ID, "1"), (BUNDLE_ID, "bad", "1"), (BUNDLE_ID, TEAM_ID, "0")):
            with self.assertRaises(PreparationError):
                prepare_project(self.original, *args)
            self.assertEqual(self.original, before)

    def test_missing_settings_or_archive_are_created(self):
        document = deepcopy(self.original)
        document.pop("settings")
        document["targets"]["NOOPiOSWidgets"].pop("settings")
        document["schemes"]["NOOPiOS"].pop("archive")
        result = prepare_project(document, BUNDLE_ID, TEAM_ID, 1)
        self.assertEqual(result["settings"]["base"]["CURRENT_PROJECT_VERSION"], "1")
        self.assertEqual(result["schemes"]["NOOPiOS"]["archive"], {"config": "Release"})
        self.assertEqual(result["targets"]["NOOPiOSWidgets"]["settings"]["base"]["PRODUCT_BUNDLE_IDENTIFIER"], BUNDLE_ID + ".widgets")

    def test_watch_filter_only_removes_target_dependencies(self):
        self.original["targets"]["NOOPiOS"]["dependencies"].extend([{"package": "NOOPWatch"}, {"framework": "HealthKit.framework"}])
        result = prepare_project(self.original, BUNDLE_ID, TEAM_ID, 1)
        dependencies = result["targets"]["NOOPiOS"]["dependencies"]
        self.assertIn({"package": "NOOPWatch"}, dependencies)
        self.assertIn({"framework": "HealthKit.framework"}, dependencies)
        self.assertNotIn({"target": "NOOPWatch", "embed": True}, dependencies)

    def test_malformed_project_structures(self):
        documents = [None, [], {}, {"targets": [], "schemes": {}}]
        for path in (
            ("targets", "NOOPiOS"), ("targets", "NOOPiOSWidgets"), ("schemes", "NOOPiOS"),
            ("settings",), ("settings", "base"), ("targets", "NOOPiOS", "dependencies"),
            ("targets", "NOOPiOSWidgets", "settings"), ("targets", "NOOPiOSWidgets", "settings", "base"),
            ("schemes", "NOOPiOS", "archive"),
        ):
            document = deepcopy(self.original)
            owner = document
            for key in path[:-1]:
                owner = owner[key]
            owner[path[-1]] = None
            documents.append(document)
        for document in documents:
            before = deepcopy(document)
            with self.subTest(document_type=type(document).__name__), self.assertRaises(PreparationError):
                prepare_project(document, BUNDLE_ID, TEAM_ID, 1)
            self.assertEqual(document, before)

    def test_missing_required_target_or_scheme(self):
        for section, name in (("targets", "NOOPiOS"), ("targets", "NOOPiOSWidgets"), ("schemes", "NOOPiOS")):
            document = deepcopy(self.original)
            del document[section][name]
            with self.subTest(section=section, name=name), self.assertRaises(PreparationError):
                prepare_project(document, BUNDLE_ID, TEAM_ID, 1)


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "checkout"
        self.source.mkdir()
        (self.source / "project.yml").write_text(FIXTURE, encoding="utf-8")
        (self.source / "Existing.swift").write_text("// must not change\n", encoding="utf-8")
        self.output = self.root / "testflight.yml"

    def invoke(self, source=None, output=None, bundle_id=BUNDLE_ID, team_id=TEAM_ID, build_number=BUILD_NUMBER):
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, str(HELPER), "--source", str(self.source if source is None else source),
             "--bundle-id", bundle_id, "--team-id", team_id, "--build-number", build_number,
             "--output", str(self.output if output is None else output)],
            capture_output=True, text=True, env=environment, timeout=30,
        )

    def test_cli_directory_source_writes_only_requested_yaml(self):
        before = {p.name: p.read_bytes() for p in self.source.iterdir()}
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        generated = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(generated, prepare_project(yaml.safe_load(FIXTURE), BUNDLE_ID, TEAM_ID, BUILD_NUMBER))
        self.assertEqual({p.name: p.read_bytes() for p in self.source.iterdir()}, before)
        self.assertEqual({p.name for p in self.root.iterdir()}, {"checkout", "testflight.yml"})
        self.assertNotIn("signed", result.stdout.lower())

    def test_cli_project_file_source(self):
        result = self.invoke(source=self.source / "project.yml")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())

    def test_cli_invalid_identifiers_leave_existing_output_untouched(self):
        self.output.write_text("unchanged\n", encoding="utf-8")
        for kwargs in ({"bundle_id": "com.noopapp.noop"}, {"team_id": "bad"}, {"build_number": "0"}, {"build_number": "10000"}):
            with self.subTest(kwargs=kwargs):
                result = self.invoke(**kwargs)
                self.assertEqual(result.returncode, 2)
                self.assertIn("error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(self.output.read_text(encoding="utf-8"), "unchanged\n")

    def test_cli_missing_source_or_output_parent(self):
        for kwargs in ({"source": self.root / "missing"}, {"output": self.root / "missing" / "output.yml"}):
            result = self.invoke(**kwargs)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(self.output.exists())

    def test_cli_rejects_input_overwrite_symlink_and_hardlink(self):
        source_file = self.source / "project.yml"
        symlink = self.root / "linked.yml"
        symlink.symlink_to(source_file)
        hardlink = self.root / "hardlinked.yml"
        os.link(source_file, hardlink)
        before = source_file.read_bytes()
        for output in (source_file, symlink, hardlink):
            with self.subTest(output=output):
                result = self.invoke(output=output)
                self.assertEqual(result.returncode, 2)
                self.assertIn("must not overwrite", result.stderr)
                self.assertEqual(source_file.read_bytes(), before)

    def test_cli_rejects_swift_output_and_directory_output(self):
        swift = self.source / "Existing.swift"
        before = swift.read_bytes()
        for output in (swift, self.root):
            result = self.invoke(output=output)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(swift.read_bytes(), before)

    def test_cli_invalid_yaml_does_not_echo_private_context(self):
        (self.source / "project.yml").write_text("private-value: [DO_NOT_ECHO_THIS_PRIVATE_VALUE\n", encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid or unsupported YAML", result.stderr)
        self.assertNotIn("DO_NOT_ECHO_THIS_PRIVATE_VALUE", result.stderr)
        self.assertFalse(self.output.exists())

    def test_cli_unsafe_yaml_tag_rejected(self):
        (self.source / "project.yml").write_text("!!python/object/apply:os.system ['echo should-not-run']\n", encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("should-not-run", result.stdout + result.stderr)
        self.assertFalse(self.output.exists())

    def test_cli_empty_nonmapping_or_nonutf8_source(self):
        for content in (b"", b"- not-a-project\n", b"name: \xff\n"):
            (self.source / "project.yml").write_bytes(content)
            result = self.invoke()
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(self.output.exists())

    @unittest.skipUnless((ACTUAL_SOURCE / "project.yml").is_file(), "sibling upstream checkout unavailable")
    def test_cli_actual_upstream_source(self):
        project_file = ACTUAL_SOURCE / "project.yml"
        bundle_config = ACTUAL_SOURCE / "Config" / "BundleId.xcconfig"
        before = project_file.read_bytes()
        config_before = bundle_config.read_bytes()
        result = self.invoke(source=ACTUAL_SOURCE)
        self.assertEqual(result.returncode, 0, result.stderr)
        generated = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        original = yaml.safe_load(before)
        self.assertEqual(generated, prepare_project(original, BUNDLE_ID, TEAM_ID, BUILD_NUMBER))
        self.assertEqual(set(generated["targets"]), {"NOOPiOS", "NOOPiOSWidgets"})
        self.assertEqual(set(generated["schemes"]), {"NOOPiOS"})
        self.assertEqual(generated["schemes"]["NOOPiOS"]["archive"]["config"], "Release")
        self.assertEqual(generated["settings"]["base"]["MARKETING_VERSION"], "11.8.0")
        for target in generated["targets"]:
            self.assertEqual(generated["targets"][target]["sources"], original["targets"][target]["sources"])
            self.assertEqual(generated["targets"][target]["entitlements"], original["targets"][target]["entitlements"])
            self.assertEqual(generated["targets"][target]["info"], original["targets"][target]["info"])
        self.assertEqual(generated["packages"], original["packages"])
        self.assertEqual(project_file.read_bytes(), before)
        self.assertEqual(bundle_config.read_bytes(), config_before)


if __name__ == "__main__":
    unittest.main()
