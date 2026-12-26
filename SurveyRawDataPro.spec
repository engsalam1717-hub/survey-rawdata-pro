# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

project_dir = Path(SPECPATH).resolve()

datas = []
for folder_name in ["template_unzipped", "examples", "assets"]:
    folder = project_dir / folder_name
    if folder.exists():
        datas.append((str(folder), folder_name))

hiddenimports = [
    "PIL._tkinter_finder",
    "openpyxl",
    "openpyxl.cell._writer",
    "openpyxl.workbook",
    "openpyxl.worksheet",
    "openpyxl.styles",
]

block_cipher = None
icon_file = project_dir / 'assets' / 'logo.ico'
if not icon_file.exists():
    icon_file = None

a = Analysis(
    [str(project_dir / 'app_gui.py')],
    pathex=[str(project_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SurveyRawDataPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SurveyRawDataPro',
)
