"""Platform-exclusive file firewall inspired by ModCompat practical safety rules."""
from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Any

from common import safe_relative

PROTECTED_GUI_NOTICE_FILES = frozenset({
    "gui/offline/free_notice.tpl",
    "scripts/offline/settings.nut",
    "scripts/offline/versionannouncement.nut",
    "scripts/changelog/changelogstate.nut",
    "reactivegui/changelog/changelog.ui.nut",
    "scripts/login/loginwt.nut",
    "scripts/mainmenu/topmenubuttonsconfigs.nut",
    "scripts/onlineshop/url.nut",
})

HARD_BLOCKED_EXACT = frozenset({
    "backend/service.py",
    "client/win64/aces.exe",
    "client/win64/cefprocess.exe",
}) | PROTECTED_GUI_NOTICE_FILES

HARD_BLOCKED_GLOBS = (
    "data/match-maps/*",
    "data/mode-worlds/*",
    "data/great-war/*",
    "client/win64/*.dll",
)

IGNORABLE_PLATFORM_MANIFESTS = frozenset({
    "data/client-build.json",
})

SOFT_WARN_GLOBS = (
    "backend/*.py",
    "data/ai-*.json",
)


def classify_archive_paths(rel_paths: list[str]) -> dict[str, Any]:
    """Classify relative file paths from an imported community archive or zip.

    Returns:
        hardBlocked: paths that must never be overwritten (breaks match/profile/free-notice)
        ignoredManifests: benign manifests like data/client-build.json stripped safely
        warnings: paths that touch AI/backend files (kept visible to the user)
        safePaths: remaining non-blocked paths
    """
    hard_blocked: list[str] = []
    ignored_manifests: list[str] = []
    warnings: list[str] = []
    safe_paths: list[str] = []

    for raw in rel_paths:
        rel = safe_relative(raw)
        low = rel.lower()

        if low in IGNORABLE_PLATFORM_MANIFESTS or any(low.endswith("/" + x) for x in IGNORABLE_PLATFORM_MANIFESTS):
            ignored_manifests.append(rel)
            continue

        if (
            low in HARD_BLOCKED_EXACT
            or any(low.endswith("/" + x) for x in HARD_BLOCKED_EXACT)
            or any(fnmatch.fnmatch(low, pat) for pat in HARD_BLOCKED_GLOBS)
        ):
            hard_blocked.append(rel)
            continue

        if any(fnmatch.fnmatch(low, pat) for pat in SOFT_WARN_GLOBS):
            warnings.append(rel)

        safe_paths.append(rel)

    return {
        "ok": len(hard_blocked) == 0,
        "hardBlocked": sorted(set(hard_blocked)),
        "ignoredManifests": sorted(set(ignored_manifests)),
        "warnings": sorted(set(warnings)),
        "safePaths": safe_paths,
    }
