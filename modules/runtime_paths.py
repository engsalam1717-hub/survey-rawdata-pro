from __future__ import annotations

import sys
from pathlib import Path


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def default_template_dir() -> Path:
    bundled = app_base_dir() / "template_unzipped"
    if bundled.exists():
        return bundled
    cwd_candidate = Path.cwd() / "template_unzipped"
    if cwd_candidate.exists():
        return cwd_candidate
    return bundled


def asset_path(name: str) -> Path:
    bundled = app_base_dir() / "assets" / name
    if bundled.exists():
        return bundled
    cwd_candidate = Path.cwd() / "assets" / name
    if cwd_candidate.exists():
        return cwd_candidate
    return bundled
