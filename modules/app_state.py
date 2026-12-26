from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

APP_NAME = "SurveyRawDataPro"
SETTINGS_FILE = "settings.json"
SESSION_FILE = "autosave_session.json"
TEMPLATES_FILE = "templates.json"
EXPORT_PROFILES_FILE = "export_profiles.json"
CAD_PROFILES_FILE = "cad_profiles.json"
EXCEL_MAPPINGS_FILE = "excel_mappings.json"


def appdata_dir() -> Path:
    if os.name == "nt":
        root = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if root:
            path = Path(root) / APP_NAME
            path.mkdir(parents=True, exist_ok=True)
            return path
    path = Path.home() / f'.{APP_NAME.lower()}'
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return appdata_dir() / SETTINGS_FILE


def session_path() -> Path:
    return appdata_dir() / SESSION_FILE


def recent_projects_path() -> Path:
    return appdata_dir() / 'recent_projects.json'


def templates_registry_path() -> Path:
    return appdata_dir() / TEMPLATES_FILE


def export_profiles_path() -> Path:
    return appdata_dir() / EXPORT_PROFILES_FILE


def cad_profiles_path() -> Path:
    return appdata_dir() / CAD_PROFILES_FILE


def excel_mappings_path() -> Path:
    return appdata_dir() / EXCEL_MAPPINGS_FILE


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def _save_timestamped(path: Path, payload: dict[str, Any]) -> None:
    body = dict(payload)
    body['updated_at'] = datetime.now().isoformat(timespec='seconds')
    write_json(path, body)


def load_settings() -> dict[str, Any]:
    return read_json(settings_path(), {})


def save_settings(payload: dict[str, Any]) -> None:
    _save_timestamped(settings_path(), payload)


def load_session() -> dict[str, Any] | None:
    value = read_json(session_path(), None)
    return value if isinstance(value, dict) else None


def save_session(payload: dict[str, Any]) -> None:
    _save_timestamped(session_path(), payload)


def clear_session() -> None:
    path = session_path()
    if path.exists():
        path.unlink(missing_ok=True)


def save_project(path: Path, payload: dict[str, Any]) -> None:
    body = dict(payload)
    body['file_type'] = 'srdjob'
    body['saved_at'] = datetime.now().isoformat(timespec='seconds')
    write_json(path, body)
    register_recent_project(path)


def load_project(path: Path) -> dict[str, Any]:
    body = read_json(path, {})
    if not isinstance(body, dict) or not isinstance(body.get('rows'), list):
        raise ValueError('ملف المشروع تالف أو مش ملف مشروع بتاع البرنامج.')
    register_recent_project(path)
    return body


def register_recent_project(path: Path, max_items: int = 10) -> None:
    items = read_json(recent_projects_path(), [])
    items = [p for p in items if p != str(path)]
    items.insert(0, str(path))
    write_json(recent_projects_path(), items[:max_items])


def load_recent_projects() -> list[str]:
    value = read_json(recent_projects_path(), [])
    return [str(v) for v in value if isinstance(v, str)]


def load_template_registry() -> dict[str, Any]:
    value = read_json(templates_registry_path(), {"default": "", "items": []})
    if not isinstance(value, dict):
        return {"default": "", "items": []}
    value.setdefault('default', '')
    value.setdefault('items', [])
    return value


def save_template_registry(payload: dict[str, Any]) -> None:
    _save_timestamped(templates_registry_path(), payload)


def register_template(template_dir: Path, *, name: str | None = None, make_default: bool = False) -> dict[str, Any]:
    reg = load_template_registry()
    items = [it for it in reg.get('items', []) if str(Path(it.get('path', ''))) != str(template_dir)]
    entry = {'name': name or template_dir.name, 'path': str(template_dir), 'added_at': datetime.now().isoformat(timespec='seconds')}
    items.insert(0, entry)
    reg['items'] = items
    if make_default or not reg.get('default'):
        reg['default'] = str(template_dir)
    save_template_registry(reg)
    return entry


def set_default_template(template_dir: Path) -> None:
    reg = load_template_registry()
    reg['default'] = str(template_dir)
    save_template_registry(reg)


def get_default_template() -> str:
    return str(load_template_registry().get('default', '') or '')


def _load_named_store(path: Path) -> dict[str, Any]:
    value = read_json(path, {"default": "", "items": {}})
    if not isinstance(value, dict):
        return {"default": "", "items": {}}
    if not isinstance(value.get('items'), dict):
        value['items'] = {}
    value.setdefault('default', '')
    return value


def _save_named_store(path: Path, payload: dict[str, Any]) -> None:
    _save_timestamped(path, payload)


def load_export_profiles() -> dict[str, Any]:
    return _load_named_store(export_profiles_path())


def save_export_profile(name: str, payload: dict[str, Any], *, make_default: bool = False) -> None:
    store = load_export_profiles()
    store['items'][name] = payload
    if make_default or not store.get('default'):
        store['default'] = name
    _save_named_store(export_profiles_path(), store)


def load_cad_profiles() -> dict[str, Any]:
    return _load_named_store(cad_profiles_path())


def save_cad_profile(name: str, payload: dict[str, Any], *, make_default: bool = False) -> None:
    store = load_cad_profiles()
    store['items'][name] = payload
    if make_default or not store.get('default'):
        store['default'] = name
    _save_named_store(cad_profiles_path(), store)


def load_excel_mappings() -> dict[str, Any]:
    return _load_named_store(excel_mappings_path())


def save_excel_mapping(name: str, payload: dict[str, Any], *, make_default: bool = False) -> None:
    store = load_excel_mappings()
    store['items'][name] = payload
    if make_default or not store.get('default'):
        store['default'] = name
    _save_named_store(excel_mappings_path(), store)
