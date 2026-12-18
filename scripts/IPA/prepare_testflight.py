#!/usr/bin/env python3
"""Generate an iPhone/widget XcodeGen spec; do not build, sign, or edit sources.

Requires PyYAML. --source accepts a checkout directory (containing project.yml)
or the project.yml file itself. Source paths and xcconfig references remain
relative to that checkout: invoke XcodeGen with the original checkout as its
project directory when the generated spec lives elsewhere.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None


KEPT_TARGETS = ("NOOPiOS", "NOOPiOSWidgets")


class PreparationError(ValueError):
    """An invalid identifier, input specification, or output destination."""


def validate_bundle_id(value: str) -> str:
    """Require at least three ASCII components and a non-upstream identity."""
    component = r"[A-Za-z0-9][A-Za-z0-9-]*"
    if not isinstance(value, str) or re.fullmatch(
        rf"{component}(?:\.{component}){{2,}}", value, flags=re.ASCII
    ) is None:
        raise PreparationError(
            "bundle ID must have at least three ASCII dot-separated components; "
            "each must start with an alphanumeric and contain only alphanumerics or hyphens"
        )
    if value.lower() == "com.noopapp.noop":
        raise PreparationError("bundle ID must not use the upstream com.noopapp.noop identity")
    return value


def validate_team_id(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[A-Z0-9]{10}", value) is None:
        raise PreparationError("team ID must contain exactly 10 uppercase ASCII letters or digits")
    return value


def validate_build_number(value: str | int) -> str:
    """Return a normalized decimal build number, stored as an Xcode string."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise PreparationError("build number must be a positive integer from 1 to 9999")
    text = str(value)
    if re.fullmatch(r"[0-9]{1,4}", text) is None or not 1 <= int(text) <= 9999:
        raise PreparationError("build number must be a positive integer from 1 to 9999")
    return str(int(text))


def _mapping(value: Any, location: str) -> dict:
    if not isinstance(value, dict):
        raise PreparationError(f"{location} must be a YAML mapping")
    return value


def _settings_base(owner: dict, location: str) -> dict:
    settings = _mapping(owner.setdefault("settings", {}), f"{location}.settings")
    return _mapping(settings.setdefault("base", {}), f"{location}.settings.base")


def prepare_project(
    document: dict, bundle_id: str, team_id: str, build_number: str | int
) -> dict:
    """Transform a deep copy, leaving the caller's YAML document untouched.

    Package specs, sources, product names, Info placeholders, entitlements,
    marketing version, and all unrelated settings are preserved verbatim as
    data. PyYAML serialization does not preserve YAML comments or formatting.
    """
    bundle_id = validate_bundle_id(bundle_id)
    team_id = validate_team_id(team_id)
    build_number = validate_build_number(build_number)
    project = deepcopy(_mapping(document, "project"))
    targets = _mapping(project.get("targets"), "targets")
    schemes = _mapping(project.get("schemes"), "schemes")
    for name in KEPT_TARGETS:
        if name not in targets:
            raise PreparationError(f"required target {name} is missing")
        _mapping(targets[name], f"targets.{name}")
    if "NOOPiOS" not in schemes:
        raise PreparationError("required scheme NOOPiOS is missing")
    scheme = _mapping(schemes["NOOPiOS"], "schemes.NOOPiOS")

    project["targets"] = {name: targets[name] for name in KEPT_TARGETS}
    project["schemes"] = {"NOOPiOS": scheme}
    app = project["targets"]["NOOPiOS"]
    if "dependencies" in app:
        dependencies = app["dependencies"]
        if not isinstance(dependencies, list):
            raise PreparationError("targets.NOOPiOS.dependencies must be a YAML list")
        app["dependencies"] = [
            dependency
            for dependency in dependencies
            if not (isinstance(dependency, dict) and dependency.get("target") == "NOOPWatch")
        ]

    base = _settings_base(project, "project")
    base.update(
        DEVELOPMENT_TEAM=team_id,
        CODE_SIGN_STYLE="Automatic",
        APP_GROUP_ID="group." + bundle_id,
        CURRENT_PROJECT_VERSION=build_number,
    )
    for name, identifier in zip(KEPT_TARGETS, (bundle_id, bundle_id + ".widgets")):
        _settings_base(project["targets"][name], f"targets.{name}")[
            "PRODUCT_BUNDLE_IDENTIFIER"
        ] = identifier
    archive = _mapping(scheme.setdefault("archive", {}), "schemes.NOOPiOS.archive")
    archive["config"] = "Release"
    return project


def load_project(source: Path) -> tuple[Path, dict]:
    if yaml is None:
        raise PreparationError("PyYAML is required; install it in the active Python environment")
    project_path = source / "project.yml" if source.is_dir() else source
    try:
        with project_path.open("r", encoding="utf-8") as handle:
            document = yaml.safe_load(handle)
    except UnicodeError as exc:
        raise PreparationError("source project must be UTF-8 text") from exc
    except yaml.YAMLError as exc:
        # Do not echo parser context: a project may include private config values.
        raise PreparationError("source project contains invalid or unsupported YAML") from exc
    return project_path, _mapping(document, "project")


def write_project(output: Path, project: dict, source_path: Path) -> None:
    """Atomically write only the requested output, never the input or a Swift file."""
    if output.resolve() == source_path.resolve() or (
        output.exists() and source_path.exists() and output.samefile(source_path)
    ):
        raise PreparationError("output must not overwrite the source project")
    if output.suffix.lower() == ".swift":
        raise PreparationError("output must be a YAML specification, not a Swift source file")
    if output.is_dir():
        raise PreparationError("output must be a file, not a directory")
    if yaml is None:
        raise PreparationError("PyYAML is required; install it in the active Python environment")
    text = yaml.safe_dump(project, sort_keys=False, allow_unicode=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent,
            prefix="." + output.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            temporary_name = handle.name
            handle.write(text)
        os.replace(temporary_name, output)
        temporary_name = None
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="checkout directory or project.yml")
    parser.add_argument("--bundle-id", required=True, help="your app's reverse-DNS bundle identifier")
    parser.add_argument("--team-id", required=True, help="10-character Apple Developer Team ID")
    parser.add_argument("--build-number", required=True, help="positive integer from 1 to 9999")
    parser.add_argument("--output", type=Path, required=True, help="generated YAML file (parent must exist)")
    args = parser.parse_args(argv)
    try:
        # Reject invalid CLI inputs before reading or writing any project.
        validate_bundle_id(args.bundle_id)
        validate_team_id(args.team_id)
        validate_build_number(args.build_number)
        source_path, document = load_project(args.source)
        project = prepare_project(document, args.bundle_id, args.team_id, args.build_number)
        write_project(args.output, project, source_path)
    except (PreparationError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Generated XcodeGen YAML: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
