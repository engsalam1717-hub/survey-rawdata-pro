from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageDraw, ImageTk

from modules.app_state import (
    get_default_template,
    load_project,
    load_settings,
    load_session,
    register_template,
    save_project,
    save_session,
    save_settings,
    set_default_template,
)
from modules.boundary_report import render_boundary_report
from modules.coordinates import (
    CoordinateConversionError,
    format_zone_label,
    latlon_to_utm,
    parse_zone_string,
    resolve_zone_and_hemisphere,
    utm_to_latlon,
)
from modules.excel_integration import (
    detect_header_row,
    get_sheet_headers,
    list_excel_sheets,
    load_points_from_excel_sheet,
    suggested_mapping,
)
from modules.dxf_importer import DxfPolyline, polyline_to_points, read_polylines
from modules.geometry_analysis import analyze_boundary
from modules.models import ProjectSettings, SurveyPoint
from modules.number_format import computed, full_precision
from modules.package_builder import PackageBuildError, export_selected_outputs
from modules.parser import ParseError, load_points_file, parse_grid_rows
from modules.preview_canvas import PreviewCanvas
from modules.qa_qc import QAQCItem, analyze_raw_rows
from modules.report_generator import render_html_report
from modules.runtime_paths import app_base_dir, asset_path, default_template_dir
from modules.smart_input import SmartResult, smart_load_file, smart_parse_text
from modules.template_manager import test_template_compatibility
from modules.theme import HEADER, PLAN_COLORS, SURFACE, AutoScrollbar, Theme, stripe_rows
from modules.validator import ValidationError, normalize_points, validate_points

APP_TITLE = "Survey Raw Data Pro"
APP_SUBTITLE = "Coordinates to RAW DATA, CAD and KML  |  V1.00"
WINDOW_SIZE = "1460x920"
INPUT_COLUMNS = {
    "utm": [
        ("point_name", "Point"),
        ("easting", "Easting"),
        ("northing", "Northing"),
        ("elevation", "Elevation"),
        ("code", "Code"),
    ],
    "latlon": [
        ("point_name", "Point"),
        ("latitude", "Latitude (N)"),
        ("longitude", "Longitude (E)"),
        ("elevation", "Elevation"),
        ("code", "Code"),
    ],
}
PREVIEW_COLORS = {
    "point": "#d9534f",
    "polyline": "#1f4e79",
    "polygon_fill": "#eaf2fb",
    "label": "#1f2937",
    "grid": "#d7dde5",
}


class ExcelImportDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, excel_path: Path, zone_text: str):
        super().__init__(master)
        self.title("Excel Import")
        self.geometry("700x460")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result: SmartResult | None = None
        self.excel_path = excel_path
        self.zone_text = zone_text
        self.sheet_infos = list_excel_sheets(excel_path)
        self.sheet_var = tk.StringVar(value=self.sheet_infos[0].name if self.sheet_infos else "")
        self.header_row_var = tk.IntVar(value=self.sheet_infos[0].detected_header_row or 1 if self.sheet_infos else 1)
        self.mapping_vars = {key: tk.StringVar() for key in ["point_name", "easting", "northing", "elevation", "code", "latitude", "longitude"]}
        self._build_ui()
        self._load_headers()
        self.wait_window(self)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        wrap = ttk.Frame(self, padding=16)
        wrap.grid(sticky="nsew")
        wrap.columnconfigure(0, weight=1)

        top = ttk.LabelFrame(wrap, text="Excel Source", padding=12)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="File").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Label(top, text=str(self.excel_path)).grid(row=0, column=1, sticky="w", pady=4)
        ttk.Label(top, text="Sheet").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        sheet_combo = ttk.Combobox(top, textvariable=self.sheet_var, values=[s.name for s in self.sheet_infos], state="readonly", width=36)
        sheet_combo.grid(row=1, column=1, sticky="w", pady=4)
        sheet_combo.bind("<<ComboboxSelected>>", lambda *_: self._load_headers())
        ttk.Label(top, text="Header Row").grid(row=1, column=2, sticky="w", padx=(24, 8), pady=4)
        spin = ttk.Spinbox(top, from_=1, to=100, textvariable=self.header_row_var, width=8, command=self._load_headers)
        spin.grid(row=1, column=3, sticky="w", pady=4)

        map_frame = ttk.LabelFrame(wrap, text="Column Mapping", padding=12)
        map_frame.grid(row=1, column=0, sticky="nsew", pady=(14, 0))
        map_frame.columnconfigure(1, weight=1)

        labels = [
            ("point_name", "Point Name"),
            ("easting", "Easting"),
            ("northing", "Northing"),
            ("elevation", "Elevation"),
            ("code", "Code"),
            ("latitude", "Latitude"),
            ("longitude", "Longitude"),
        ]
        self.header_options: list[str] = []
        self.mapping_boxes: dict[str, ttk.Combobox] = {}
        for idx, (key, label) in enumerate(labels):
            ttk.Label(map_frame, text=label).grid(row=idx, column=0, sticky="w", padx=(0, 12), pady=6)
            box = ttk.Combobox(map_frame, textvariable=self.mapping_vars[key], values=self.header_options, state="readonly")
            box.grid(row=idx, column=1, sticky="ew", pady=6)
            self.mapping_boxes[key] = box

        btns = ttk.Frame(wrap)
        btns.grid(row=2, column=0, sticky="e", pady=(16, 0))
        ttk.Button(btns, text="Suggest Mapping", command=self._apply_suggested_mapping).pack(side="left", padx=6)
        ttk.Button(btns, text="Import", command=self._import).pack(side="left", padx=6)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)

    def _load_headers(self) -> None:
        try:
            header_row = max(int(self.header_row_var.get()), 1)
        except Exception:
            header_row = 1
            self.header_row_var.set(1)
        _, headers = get_sheet_headers(self.excel_path, self.sheet_var.get(), header_row)
        self.header_options = [h for h in headers if h]
        for box in self.mapping_boxes.values():
            box.configure(values=[""] + self.header_options)
        self._apply_suggested_mapping()

    def _apply_suggested_mapping(self) -> None:
        suggestion = suggested_mapping(self.header_options)
        for key, var in self.mapping_vars.items():
            value = suggestion.get(key, "")
            if key in {"latitude", "longitude"} and suggestion.get("easting") and suggestion.get("northing"):
                value = ""
            var.set(value)

    def _import(self) -> None:
        try:
            mapping = {key: var.get().strip() for key, var in self.mapping_vars.items()}
            self.result = load_points_from_excel_sheet(
                self.excel_path,
                sheet_name=self.sheet_var.get(),
                mapping=mapping,
                header_row=max(int(self.header_row_var.get()), 1),
                zone_text=self.zone_text,
            )
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Excel Import", str(exc), parent=self)


class TextImportDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc):
        super().__init__(master)
        self.title("Paste Coordinate Text")
        self.geometry("760x420")
        self.transient(master)
        self.grab_set()
        self.result: str | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        frame = ttk.Frame(self, padding=12)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.text = tk.Text(frame, wrap="none")
        self.text.grid(row=0, column=0, sticky="nsew")
        sx = ttk.Scrollbar(frame, orient="horizontal", command=self.text.xview)
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.text.yview)
        self.text.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        btns = ttk.Frame(frame)
        btns.grid(row=2, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Use Clipboard", command=self._clipboard).pack(side="left", padx=6)
        ttk.Button(btns, text="Import", command=self._ok).pack(side="left", padx=6)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        self.wait_window(self)

    def _clipboard(self) -> None:
        try:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", self.clipboard_get())
        except tk.TclError as exc:
            logger.debug("Clipboard unavailable in paste dialog: %s", exc)

    def _ok(self) -> None:
        value = self.text.get("1.0", "end").strip()
        if not value:
            messagebox.showwarning("Paste Coordinate Text", "No text was provided.", parent=self)
            return
        self.result = value
        self.destroy()




class DxfPolylineDialog(tk.Toplevel):
    """Lets the user pick one polyline when a DXF file holds several."""

    def __init__(self, master: tk.Misc, polylines: list[DxfPolyline]):
        super().__init__(master)
        self.title("Import DXF Polyline")
        self.geometry("640x380")
        self.transient(master)
        self.grab_set()
        self.result: DxfPolyline | None = None
        self.polylines = polylines

        wrap = ttk.Frame(self, padding=12)
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text=f"الملف فيه {len(polylines)} بولي لاين. اختار واحد:", font=("Segoe UI", 10, "bold")).pack(anchor="e", pady=(0, 8))
        btns = ttk.Frame(wrap)
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="Import", style="Primary.TButton", command=self._ok).pack(side="right", padx=4)

        table = ttk.Frame(wrap)
        table.pack(fill="both", expand=True)
        columns = [("layer", "Layer", 200), ("points", "Points", 70), ("area", "Area m²", 130), ("length", "Length m", 110), ("closed", "Closed", 70)]
        self.tree = ttk.Treeview(table, show="headings", selectmode="browse", columns=[c[0] for c in columns])
        for key, title, width in columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for index, line in enumerate(polylines):
            self.tree.insert("", "end", iid=str(index), values=(line.layer, len(line.vertices), f"{line.area:.3f}", f"{line.length:.3f}", "Yes" if line.closed else "No"))
        self.tree.selection_set("0")
        self.tree.bind("<Double-1>", lambda *_: self._ok())
        self.bind("<Return>", lambda *_: self._ok())
        self.bind("<Escape>", lambda *_: self.destroy())
        self.wait_window(self)

    def _ok(self) -> None:
        selection = self.tree.selection()
        if selection:
            self.result = self.polylines[int(selection[0])]
            self.destroy()


class ModeChoiceDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, *, title_text: str, prompt: str, initial_mode: str = "utm"):
        super().__init__(master)
        self.title(title_text)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result: str | None = None
        self.mode_var = tk.StringVar(value=initial_mode if initial_mode in {"utm", "latlon"} else "utm")

        wrap = ttk.Frame(self, padding=16)
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text=prompt, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(wrap, text="اختر نوع الإحداثيات قبل الاستيراد.", foreground="#475569").pack(anchor="w", pady=(4, 12))

        radio_box = ttk.LabelFrame(wrap, text="Input Type", padding=12)
        radio_box.pack(fill="x")
        ttk.Radiobutton(radio_box, text="UTM (Easting / Northing / Elevation)", variable=self.mode_var, value="utm").pack(anchor="w", pady=4)
        ttk.Radiobutton(radio_box, text="Latitude / Longitude / Elevation", variable=self.mode_var, value="latlon").pack(anchor="w", pady=4)

        btns = ttk.Frame(wrap)
        btns.pack(fill="x", pady=(14, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="Continue", style="Primary.TButton", command=self._ok).pack(side="right", padx=4)

        self.bind("<Return>", lambda *_: self._ok())
        self.bind("<Escape>", lambda *_: self.destroy())
        self.wait_window(self)

    def _ok(self) -> None:
        self.result = self.mode_var.get()
        self.destroy()

class ConversionConsole(tk.Toplevel):
    def __init__(self, master: tk.Misc, zone_text: str):
        super().__init__(master)
        self.title("Coordinate Conversion Console")
        self.geometry("980x520")
        self.transient(master)
        self.zone_var = tk.StringVar(value=zone_text)
        self._build_ui()

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        top = ttk.Frame(self, padding=12)
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="Zone").pack(side="left")
        ttk.Entry(top, textvariable=self.zone_var, width=14).pack(side="left", padx=(8, 18))
        ttk.Button(top, text="UTM → Lat/Long", command=lambda: self._convert("utm")).pack(side="left", padx=4)
        ttk.Button(top, text="Lat/Long → UTM", command=lambda: self._convert("latlon")).pack(side="left", padx=4)
        ttk.Button(top, text="Paste Clipboard", command=self._paste).pack(side="left", padx=4)
        ttk.Button(top, text="Clear", command=lambda: self.text.delete("1.0", "end")).pack(side="left", padx=4)

        frame = ttk.Frame(self, padding=(12, 0, 12, 12))
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.text = tk.Text(frame, wrap="none")
        self.text.grid(row=0, column=0, sticky="nsew")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.text.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=self.text.xview)
        self.text.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.text.insert(
            "1.0",
            "Example UTM:\nP1,500100.000,2400000.000,10.000\n\nExample LatLon:\nP1,21.700000000,39.000000000,10.000\n",
        )

    def _paste(self) -> None:
        try:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", self.clipboard_get())
        except tk.TclError as exc:
            logger.debug("Clipboard unavailable in converter dialog: %s", exc)

    def _convert(self, mode: str) -> None:
        text = self.text.get("1.0", "end").strip()
        if not text:
            return
        lines = []
        skipped = 0
        zone_num, hem = parse_zone_string(self.zone_var.get())
        if mode == "utm" and zone_num is None:
            messagebox.showwarning("Conversion", "UTM to Lat/Long requires a valid zone, e.g. 37 North.", parent=self)
            return
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.lower().startswith("example"):
                continue
            parts = [p.strip() for p in line.replace("\t", ",").split(",") if p.strip()]
            try:
                if mode == "utm":
                    if len(parts) < 3:
                        skipped += 1
                        continue
                    name = parts[0]
                    east = float(parts[1])
                    north = float(parts[2])
                    z = float(parts[3]) if len(parts) >= 4 else 0.0
                    geo = utm_to_latlon(east, north, zone_num, hem or "N")
                    lines.append(f"{name},{computed(geo.latitude, 11)},{computed(geo.longitude, 11)},{full_precision(z)}")
                else:
                    if len(parts) < 3:
                        skipped += 1
                        continue
                    name = parts[0]
                    lat = float(parts[1])
                    lon = float(parts[2])
                    z = float(parts[3]) if len(parts) >= 4 else 0.0
                    zone_number, hemisphere = resolve_zone_and_hemisphere(latitude=lat, longitude=lon, zone_text=self.zone_var.get())
                    utm = latlon_to_utm(lat, lon, zone_number, hemisphere)
                    self.zone_var.set(format_zone_label(utm.zone_number, utm.hemisphere))
                    lines.append(f"{name},{computed(utm.easting, 6)},{computed(utm.northing, 6)},{full_precision(z)}")
            except Exception:
                skipped += 1
        if skipped:
            messagebox.showwarning("Conversion", f"{skipped} سطر مش بالصيغة المطلوبة: الاسم، ثم الإحداثيين، ثم المنسوب، وبينهم فاصلة. ما اتغيرش أي حاجة.", parent=self)
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join(lines))


class SurveyRawDataProApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_TITLE} | RAW DATA + CAD + KML")
        width, height = (int(value) for value in WINDOW_SIZE.split("x"))
        width = min(width, self.winfo_screenwidth())
        height = min(height, self.winfo_screenheight() - 80)
        self.geometry(f"{width}x{height}")
        self.minsize(min(1260, width), min(680, height))
        self._apply_window_icon()

        self.current_project_path: Path | None = None
        self.last_export_files: list[str] = []
        self._cell_editor: tk.Entry | None = None
        self._commit_cell_editor: Callable[[], None] | None = None
        self._session_dirty = False
        self._review_points: list[SurveyPoint] = []
        self._qa_items: list[QAQCItem] = []

        self.job_name_var = tk.StringVar(value="New Job")
        self.creation_date_var = tk.StringVar(value=date.today().isoformat())
        self.input_mode_var = tk.StringVar(value="utm")
        self.zone_var = tk.StringVar(value="37 North")
        self.template_dir_var = tk.StringVar(value=self._initial_template_dir())
        self.output_root_var = tk.StringVar(value=str(Path.home() / "Desktop"))
        self.status_var = tk.StringVar(value="Ready")
        self.point_count_var = tk.StringVar(value="0 points")
        self.qa_summary_var = tk.StringVar(value="QA/QC not run yet")
        self.area_var = tk.StringVar(value="0.000 m²")
        self.perimeter_var = tk.StringVar(value="0.000 m")
        self.orientation_var = tk.StringVar(value="-")
        self.export_summary_var = tk.StringVar(value="No export yet")

        self.export_submission_var = tk.BooleanVar(value=True)
        self.export_rawdata_var = tk.BooleanVar(value=True)
        self.export_cad_var = tk.BooleanVar(value=True)
        self.export_polyline_var = tk.BooleanVar(value=True)
        self.export_kml_var = tk.BooleanVar(value=True)
        self.export_excel_var = tk.BooleanVar(value=False)
        self.export_boundary_var = tk.BooleanVar(value=True)
        self.export_preview_var = tk.BooleanVar(value=False)

        self.theme = Theme(self)
        self._build_menu()
        self._build_ui()
        self._load_saved_state()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(30000, self._autosave_tick)

    def _apply_window_icon(self) -> None:
        ico_path = asset_path("logo.ico")
        png_path = asset_path("logo.png")
        try:
            if ico_path.exists():
                self.iconbitmap(default=str(ico_path))
        except Exception as exc:
            logger.debug("Could not apply ICO window icon: %s", exc)
        try:
            if png_path.exists():
                img = Image.open(png_path)
                img.thumbnail((64, 64))
                self._app_icon_photo = ImageTk.PhotoImage(img)
                self.iconphoto(True, self._app_icon_photo)
        except Exception as exc:
            logger.debug("Could not apply PNG window icon: %s", exc)

    def _initial_template_dir(self) -> str:
        saved = get_default_template()
        if saved and Path(saved).exists():
            return saved
        return str(default_template_dir())

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="New Project", command=self._new_project)
        file_menu.add_command(label="Open Project", command=self._open_project)
        file_menu.add_command(label="Save Project", command=self._save_project)
        file_menu.add_command(label="Save Project As", command=lambda: self._save_project(save_as=True))
        file_menu.add_separator()
        file_menu.add_command(label="Import File", command=self._import_file)
        file_menu.add_command(label="Import DXF Polyline", command=self._import_dxf)
        file_menu.add_command(label="Paste Text", command=self._import_text)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        tools = tk.Menu(menubar, tearoff=False)
        tools.add_command(label="Coordinate Conversion Console", command=self._open_conversion_console)
        tools.add_command(label="Select Template Folder", command=self._browse_template_dir)
        tools.add_separator()
        tools.add_command(label="Boundary Report Preview", command=self._show_boundary_report_preview)
        tools.add_command(label="Last Export Files", command=self._show_export_files)
        tools.add_command(label="Open Last Exported File", command=self._open_last_exported_file)
        tools.add_command(label="Open Output Folder", command=lambda: self._open_path(Path(self.output_root_var.get())))
        tools.add_separator()
        tools.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Tools", menu=tools)
        self.config(menu=menubar)

    def _build_ui(self) -> None:
        """Everything on one screen: input on the left, plan in the middle, export on the right."""
        self._build_header()
        self._build_statusbar()
        body = ttk.Frame(self, padding=(12, 12, 12, 0))
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=2, minsize=430)
        body.columnconfigure(1, weight=5)
        body.columnconfigure(2, minsize=250)
        for column, build in enumerate((self._build_input_panel, self._build_plan_panel, self._build_export_panel)):
            panel = ttk.Frame(body)
            panel.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 12, 0))
            panel.columnconfigure(0, weight=1)
            build(panel)

    def _build_header(self) -> None:
        header = ttk.Frame(self, style="Header.TFrame", padding=(16, 7))
        header.pack(fill="x")
        logo_lbl = tk.Label(header, bg=HEADER, bd=0)
        logo_lbl.pack(side="left", padx=(0, 12))
        try:
            logo = Image.open(asset_path("logo.png")).convert("RGBA")
            logo.thumbnail((50, 50), Image.LANCZOS)
            badge = Image.new("RGBA", (62 * 4, 54 * 4), (0, 0, 0, 0))
            ImageDraw.Draw(badge).rounded_rectangle((0, 0, 62 * 4 - 1, 54 * 4 - 1), 28, fill="#ffffff")
            badge = badge.resize((62, 54), Image.LANCZOS)
            badge.alpha_composite(logo, ((62 - logo.width) // 2, (54 - logo.height) // 2))
            self.logo_img = ImageTk.PhotoImage(badge)
            logo_lbl.configure(image=self.logo_img)
        except Exception:
            logo_lbl.configure(text="SRD", fg="#ffffff", font=("Segoe UI", 16, "bold"))
        titles = ttk.Frame(header, style="Header.TFrame")
        titles.pack(side="left")
        ttk.Label(titles, text=APP_TITLE, style="Header.TLabel").pack(anchor="w")
        ttk.Label(titles, text=APP_SUBTITLE, style="HeaderNote.TLabel").pack(anchor="w")
        for text, command in (
            ("Run QA/QC", self._refresh_review),
            ("Import", self._import_file),
            ("Save", self._save_project),
            ("Open", self._open_project),
        ):
            ttk.Button(header, text=text, command=command, style="Header.TButton").pack(side="right", padx=(8, 0))

    def _card(self, parent: ttk.Frame, row: int, *, title: str = "", weight: int = 0) -> ttk.Frame:
        """A white rounded panel. Returns the frame to put widgets in."""
        card = tk.Frame(parent, bg=SURFACE)
        self.theme.round_corners(card)
        card.grid(row=row, column=0, sticky="nsew", pady=(0 if row == 0 else 12, 0))
        parent.rowconfigure(row, weight=weight)
        if title:
            ttk.Label(card, text=title, style="Title.TLabel").pack(anchor="w", padx=12, pady=(10, 0))
        inner = ttk.Frame(card, style="Surface.TFrame")
        inner.pack(fill="both", expand=True, padx=12, pady=(6 if title else 10, 10))
        return inner

    def _table(self, parent: ttk.Frame, *, height: int, horizontal: bool = False) -> ttk.Treeview:
        frame = ttk.Frame(parent, style="Surface.TFrame")
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        tree = ttk.Treeview(frame, show="headings", selectmode="extended", height=height)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical = AutoScrollbar(frame, orient="vertical", command=tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=vertical.set)
        if horizontal:
            bar = AutoScrollbar(frame, orient="horizontal", command=tree.xview)
            bar.grid(row=1, column=0, sticky="ew")
            tree.configure(xscrollcommand=bar.set)
        return tree

    def _build_input_panel(self, panel: ttk.Frame) -> None:
        setup = self._card(panel, 0)
        for index in range(2):
            setup.columnconfigure(index, weight=1, uniform="setup")
        fields = [("Job Name", self.job_name_var), ("Creation Date", self.creation_date_var), ("Grid Type", self.input_mode_var), ("Zone", self.zone_var)]
        for index, (label, variable) in enumerate(fields):
            cell = ttk.Frame(setup, style="Surface.TFrame")
            cell.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0 if index % 2 == 0 else 10, 0), pady=(0 if index < 2 else 8, 0))
            ttk.Label(cell, text=label, style="Caption.TLabel").pack(anchor="w", pady=(0, 2))
            if label == "Grid Type":
                box = ttk.Combobox(cell, textvariable=variable, values=["utm", "latlon"], state="readonly", style="Surface.TCombobox")
                box.bind("<<ComboboxSelected>>", self._on_mode_changed)
            else:
                box = ttk.Entry(cell, textvariable=variable, style="Surface.TEntry")
            box.pack(fill="x")

        grid = self._card(panel, 1, title="Input Grid", weight=1)
        buttons = ttk.Frame(grid, style="Surface.TFrame")
        buttons.pack(fill="x", pady=(0, 10))
        actions = [
            ("Paste Clipboard", self._paste_clipboard_to_grid), ("Load File", self._import_file), ("Import DXF", self._import_dxf),
            ("Add Row", self._add_grid_row), ("Delete Selected", self._delete_selected_rows), ("Clear Grid", self._clear_grid),
            ("Paste Text", self._import_text), ("Load Sample", self._load_sample), ("Convert \u25be", None),
        ]
        for index, (text, command) in enumerate(actions):
            buttons.columnconfigure(index % 3, weight=1, uniform="actions")
            if command is None:
                widget = ttk.Menubutton(buttons, text=text, style="Surface.TMenubutton")
                menu = tk.Menu(widget, tearoff=False)
                menu.add_command(label="Convert to UTM", command=lambda: self._convert_grid_to("utm"))
                menu.add_command(label="Convert to Lat/Long", command=lambda: self._convert_grid_to("latlon"))
                widget.configure(menu=menu)
            else:
                widget = ttk.Button(buttons, text=text, command=command, style="Surface.Primary.TButton" if index == 0 else "Surface.TButton")
            widget.grid(row=index // 3, column=index % 3, sticky="ew", padx=(0 if index % 3 == 0 else 6, 0), pady=(0 if index < 3 else 6, 0))

        self.input_tree = self._table(grid, height=4, horizontal=True)
        self.input_tree.bind("<Double-1>", self._edit_tree_cell)
        self.input_tree.bind("<Delete>", lambda *_: self._delete_selected_rows())
        self._configure_input_tree_columns()

    def _build_plan_panel(self, panel: ttk.Frame) -> None:
        summary = self._card(panel, 0)
        for index, (title, variable) in enumerate((
            ("Point Count", self.point_count_var), ("Area", self.area_var), ("Perimeter", self.perimeter_var), ("Orientation", self.orientation_var),
        )):
            summary.columnconfigure(index, weight=1)
            cell = ttk.Frame(summary, style="Surface.TFrame")
            cell.grid(row=0, column=index, sticky="w")
            ttk.Label(cell, text=title, style="Caption.TLabel").pack(anchor="w")
            ttk.Label(cell, textvariable=variable, style="Value.TLabel").pack(anchor="w")

        plan = self._card(panel, 1, weight=5)
        self.preview_canvas = PreviewCanvas(plan, PLAN_COLORS)
        self.preview_canvas.configure(width=300, height=160)
        self.preview_canvas.pack(fill="both", expand=True)

        segments = self._card(panel, 2, title="Boundary Segments", weight=1)
        self.seg_tree = self._table(segments, height=5)
        columns = [("idx", "#", 36), ("from", "From", 70), ("to", "To", 70), ("length", "Length", 80), ("azimuth", "Azimuth", 80), ("bearing", "Bearing", 110), ("side", "Side", 60)]
        self.seg_tree["columns"] = [key for key, _, _ in columns]
        for key, title, width in columns:
            self.seg_tree.heading(key, text=title)
            self.seg_tree.column(key, width=width, minwidth=width, anchor="center")

    def _build_export_panel(self, panel: ttk.Frame) -> None:
        export = self._card(panel, 0, title="What to Export", weight=1)
        for text, variable in (
            ("Full Submission Package", self.export_submission_var), ("RAW DATA ZIP", self.export_rawdata_var),
            ("CAD + Points", self.export_cad_var), ("Polyline DXF", self.export_polyline_var), ("KML", self.export_kml_var),
            ("Excel Points", self.export_excel_var), ("Boundary Report", self.export_boundary_var), ("Preview PNG", self.export_preview_var),
        ):
            ttk.Checkbutton(export, text=text, variable=variable, style="Surface.TCheckbutton").pack(anchor="w")
        ttk.Label(export, text="Output Folder", style="Caption.TLabel").pack(anchor="w", pady=(8, 2))
        ttk.Entry(export, textvariable=self.output_root_var, style="Surface.TEntry").pack(fill="x")
        folder = ttk.Frame(export, style="Surface.TFrame")
        folder.pack(fill="x", pady=(6, 0))
        for index, (text, command) in enumerate((("Browse", self._browse_output_dir), ("Open Folder", lambda: self._open_path(Path(self.output_root_var.get()))))):
            folder.columnconfigure(index, weight=1, uniform="folder")
            ttk.Button(folder, text=text, command=command, style="Surface.TButton").grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 6, 0))
        ttk.Button(export, text="Export", command=self._export_selected_outputs, style="Export.Primary.TButton").pack(side="bottom", fill="x")
        ttk.Label(export, textvariable=self.export_summary_var, style="Caption.TLabel", wraplength=220, justify="left").pack(side="bottom", anchor="w", pady=6)

        checks = self._card(panel, 1, title="QA / QC")
        ttk.Label(checks, textvariable=self.qa_summary_var, style="Surface.TLabel", wraplength=220, justify="left").pack(anchor="w")
        ttk.Button(checks, text="Details", command=self._show_qa_details, style="Surface.TButton").pack(fill="x", pady=(8, 0))

    def _build_statusbar(self) -> None:
        status = ttk.Frame(self, padding=(16, 5))
        status.pack(side="bottom", fill="x")
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").pack(side="left")

    def _list_window(self, title: str, columns: list[tuple[str, int]], rows: list[tuple[str, ...]]) -> tuple[tk.Toplevel, ttk.Treeview]:
        window = tk.Toplevel(self, bg=SURFACE)
        window.title(title)
        window.geometry("860x360")
        window.transient(self)
        frame = ttk.Frame(window, style="Surface.TFrame", padding=12)
        frame.pack(fill="both", expand=True)
        tree = self._table(frame, height=8)
        tree["columns"] = [name for name, _ in columns]
        for name, width in columns:
            tree.heading(name, text=name)
            tree.column(name, width=width, anchor="w", stretch=name == columns[-1][0])
        for row in rows:
            tree.insert("", "end", values=row)
        stripe_rows(tree)
        return window, tree

    def _show_qa_details(self) -> None:
        self._refresh_review()
        if not self._qa_items:
            messagebox.showinfo("QA / QC", self.qa_summary_var.get())
            return
        self._list_window("QA / QC", [("Severity", 90), ("Code", 170), ("Message", 560)], [(item.severity, item.code, item.message) for item in self._qa_items])

    def _show_export_files(self) -> None:
        if not self.last_export_files:
            messagebox.showinfo("Last Export Files", self.export_summary_var.get())
            return
        _, tree = self._list_window("Last Export Files", [("File", 820)], [(path,) for path in self.last_export_files])
        tree.bind("<Double-1>", lambda *_: self._open_path(Path(tree.item(tree.focus(), "values")[0])) if tree.focus() else None)

    def _configure_input_tree_columns(self) -> None:
        cols = INPUT_COLUMNS[self.input_mode_var.get()]
        self.input_tree.delete(*self.input_tree.get_children())
        self.input_tree["columns"] = [key for key, _ in cols]
        widths = {"point_name": 58, "elevation": 66, "code": 48}
        for key, title in cols:
            self.input_tree.heading(key, text=title)
            width = widths.get(key, 134)
            self.input_tree.column(key, width=width, minwidth=width, anchor="center")

    def _grid_rows(self) -> list[dict[str, str]]:
        if self._commit_cell_editor is not None:
            self._commit_cell_editor()
        rows: list[dict[str, str]] = []
        for item in self.input_tree.get_children():
            values = self.input_tree.item(item, "values")
            data = {key: str(values[idx]).strip() if idx < len(values) else "" for idx, key in enumerate(self.input_tree["columns"])}
            rows.append(data)
        return rows

    def _set_grid_from_rows(self, rows: list[dict[str, Any]], *, mode: str | None = None) -> None:
        if mode is not None:
            self.input_mode_var.set(mode)
            self._configure_input_tree_columns()
        self.input_tree.delete(*self.input_tree.get_children())
        keys = [key for key, _ in INPUT_COLUMNS[self.input_mode_var.get()]]
        for row in rows:
            values = [row.get(k, "") for k in keys]
            self.input_tree.insert("", "end", values=values)
        self._update_point_count_label()
        self._mark_dirty()

    def _set_grid_from_points(self, points: list[SurveyPoint], *, mode: str | None = None) -> None:
        target_mode = mode or self.input_mode_var.get()
        rows: list[dict[str, Any]] = []
        if target_mode == "utm":
            for pt in points:
                converted = pt.latitude is not None
                rows.append({
                    "point_name": pt.point_name,
                    "easting": computed(pt.easting, 6) if converted else full_precision(pt.easting),
                    "northing": computed(pt.northing, 6) if converted else full_precision(pt.northing),
                    "elevation": full_precision(pt.elevation),
                    "code": pt.code,
                })
        else:
            for pt in points:
                lat = pt.latitude
                lon = pt.longitude
                if lat is None or lon is None:
                    zone_num, hem = parse_zone_string(self.zone_var.get())
                    if zone_num is None:
                        raise CoordinateConversionError("UTM to Lat/Long conversion requires a valid zone, e.g. 37 North.")
                    geo = utm_to_latlon(pt.easting, pt.northing, zone_num, hem or "N")
                    lat, lon = round(geo.latitude, 11), round(geo.longitude, 11)
                rows.append({
                    "point_name": pt.point_name,
                    "latitude": full_precision(lat),
                    "longitude": full_precision(lon),
                    "elevation": full_precision(pt.elevation),
                    "code": pt.code,
                })
        self._set_grid_from_rows(rows, mode=target_mode)

    def _add_grid_row(self) -> None:
        defaults = ["", "", "", "", ""]
        self.input_tree.insert("", "end", values=defaults)
        self._update_point_count_label()
        self._mark_dirty()

    def _delete_selected_rows(self) -> None:
        for item in self.input_tree.selection():
            self.input_tree.delete(item)
        self._update_point_count_label()
        self._mark_dirty()

    def _clear_grid(self) -> None:
        if not self.input_tree.get_children():
            return
        if messagebox.askyesno("Clear Grid", "Delete all rows from the input grid?"):
            self.input_tree.delete(*self.input_tree.get_children())
            self._update_point_count_label()
            self._mark_dirty()

    def _edit_tree_cell(self, event: tk.Event) -> None:
        region = self.input_tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        item = self.input_tree.identify_row(event.y)
        column = self.input_tree.identify_column(event.x)
        if not item or not column:
            return
        col_index = int(column.replace("#", "")) - 1
        bbox = self.input_tree.bbox(item, column)
        if not bbox:
            return
        x, y, width, height = bbox
        values = list(self.input_tree.item(item, "values"))
        if self._commit_cell_editor is not None:
            self._commit_cell_editor()
            values = list(self.input_tree.item(item, "values"))
        entry = tk.Entry(self.input_tree)
        entry.insert(0, values[col_index] if col_index < len(values) else "")
        entry.place(x=x, y=y, width=width, height=height)
        entry.focus_set()

        def close_editor(_: tk.Event | None = None) -> None:
            if self._cell_editor is entry:
                self._cell_editor = None
                self._commit_cell_editor = None
                entry.destroy()

        def save_edit(_: tk.Event | None = None) -> None:
            if self._cell_editor is not entry:
                return
            text = entry.get().strip()
            close_editor()
            if not self.input_tree.exists(item):
                return
            new_values = list(self.input_tree.item(item, "values"))
            while len(new_values) <= col_index:
                new_values.append("")
            new_values[col_index] = text
            self.input_tree.item(item, values=new_values)
            self._update_point_count_label()
            self._mark_dirty()

        entry.bind("<Return>", save_edit)
        entry.bind("<FocusOut>", save_edit)
        entry.bind("<Escape>", close_editor)
        self._cell_editor = entry
        self._commit_cell_editor = save_edit

    def _paste_clipboard_to_grid(self) -> None:
        try:
            text = self.clipboard_get()
        except Exception:
            messagebox.showwarning("Paste Clipboard", "Clipboard is empty or unavailable.")
            return
        self._load_text_into_grid(text)

    def _import_text(self) -> None:
        dialog = TextImportDialog(self)
        if dialog.result:
            self._load_text_into_grid(dialog.result)

    def _load_text_into_grid(self, text: str) -> None:
        try:
            self._show_import(smart_parse_text(text, zone_text=self.zone_var.get()), "pasted text")
        except Exception as exc:
            messagebox.showerror("Import Text", str(exc))

    def _show_import(self, result: SmartResult, source: str) -> None:
        self._set_grid_from_points(result.points, mode=result.mode)
        self._refresh_review()
        self.status_var.set(f"Imported {len(result.points)} points from {source} as {result.mode.upper()}.")
        if result.notes:
            messagebox.showinfo("Import", "\n\n".join([f"تم استيراد {len(result.points)} نقطة.", *result.notes]))

    def _import_dxf(self) -> None:
        path_str = filedialog.askopenfilename(title="Import DXF Polyline", filetypes=[("AutoCAD DXF", "*.dxf"), ("All files", "*.*")])
        if path_str:
            self._load_dxf(Path(path_str))

    def _load_dxf(self, path: Path) -> None:
        try:
            polylines = read_polylines(path)
            chosen = polylines[0] if len(polylines) == 1 else DxfPolylineDialog(self, polylines).result
            if chosen is None:
                return
            points, notes = polyline_to_points(chosen)
            self._show_import(SmartResult(points, "utm", notes), path.name)
        except Exception as exc:
            messagebox.showerror("Import DXF", str(exc))

    def _import_file(self) -> None:
        path_str = filedialog.askopenfilename(
            title="Import Coordinates",
            filetypes=[
                ("Supported files", "*.csv *.txt *.tsv *.xlsx *.xlsm *.dxf"),
                ("Text files", "*.csv *.txt *.tsv"),
                ("Excel files", "*.xlsx *.xlsm"),
                ("All files", "*.*"),
            ],
        )
        if not path_str:
            return
        path = Path(path_str)
        if path.suffix.lower() in {".dxf", ".dwg"}:
            self._load_dxf(path)
            return
        try:
            if path.suffix.lower() in {".xlsx", ".xlsm"}:
                result = ExcelImportDialog(self, path, self.zone_var.get()).result
                if result is None:
                    return
            else:
                result = smart_load_file(path, zone_text=self.zone_var.get())
            self._show_import(result, path.name)
        except Exception as exc:
            messagebox.showerror("Import File", str(exc))

    def _load_sample(self) -> None:
        folder = app_base_dir() / "examples"
        source_mode = self._ask_import_mode(title_text="Load Sample", prompt="Choose the coordinate type for the sample you want to load.", initial_mode=self.input_mode_var.get())
        if not source_mode:
            return
        target = folder / ("sample_points_latlon.csv" if source_mode == "latlon" else "sample_points.csv")
        try:
            points = validate_points(normalize_points(load_points_file(target, input_mode=source_mode, zone_text=self.zone_var.get())))
            self._set_grid_from_points(points, mode=source_mode)
            self._refresh_review()
            self.status_var.set(f"Loaded sample file: {target.name} as {source_mode.upper()}")
        except Exception as exc:
            messagebox.showerror("Load Sample", str(exc))

    def _refresh_review(self) -> None:
        try:
            rows = self._grid_rows()
            points = validate_points(normalize_points(parse_grid_rows(rows, input_mode=self.input_mode_var.get(), zone_text=self.zone_var.get())))
            report = analyze_raw_rows(rows, input_mode=self.input_mode_var.get(), points=points)
            analysis = analyze_boundary(points)
        except (ParseError, ValidationError, CoordinateConversionError) as exc:
            self._review_points = []
            self._qa_items = []
            self.seg_tree.delete(*self.seg_tree.get_children())
            self.point_count_var.set(f"{len(self.input_tree.get_children())} rows")
            self.qa_summary_var.set(str(exc))
            self.area_var.set("-")
            self.perimeter_var.set("-")
            self.orientation_var.set("-")
            self.preview_canvas.show([])
            self.status_var.set(str(exc))
            return

        self._review_points = points
        self._qa_items = report.items
        self.seg_tree.delete(*self.seg_tree.get_children())
        for edge in analysis.edges:
            self.seg_tree.insert("", "end", values=(edge.index, edge.start_point, edge.end_point, f"{edge.length:.3f}", f"{edge.azimuth_deg:.3f}", edge.bearing_text, edge.classification.title()))

        stripe_rows(self.seg_tree)
        self.point_count_var.set(f"{len(points)} points")
        self.area_var.set(f"{analysis.area:.3f} m²")
        self.perimeter_var.set(f"{analysis.perimeter:.3f} m")
        self.orientation_var.set(analysis.orientation)
        self.qa_summary_var.set(f"Errors: {report.error_count} | Warnings: {report.warning_count} | Info: {report.info_count}")
        self.preview_canvas.show(points)
        self.status_var.set("Review updated successfully.")
        self._mark_dirty()

    def _on_mode_changed(self, _: tk.Event | None = None) -> None:
        self._convert_grid_to(self.input_mode_var.get(), from_mode_change=True)

    def _ask_import_mode(self, *, title_text: str, prompt: str, initial_mode: str | None = None) -> str | None:
        dialog = ModeChoiceDialog(self, title_text=title_text, prompt=prompt, initial_mode=initial_mode or self.input_mode_var.get())
        return dialog.result

    def _convert_grid_to(self, target_mode: str, from_mode_change: bool = False) -> None:
        old_rows = self._grid_rows()
        if old_rows and {"latitude", "longitude"}.issubset(set(old_rows[0].keys())):
            old_mode = "latlon"
        else:
            old_mode = "utm" if old_rows and {"easting", "northing"}.issubset(set(old_rows[0].keys())) else self.input_mode_var.get()
        if not old_rows:
            self.input_mode_var.set(target_mode)
            self._configure_input_tree_columns()
            self._mark_dirty()
            self.status_var.set(f"Grid type set to {target_mode.upper()}.")
            return
        if old_mode == target_mode:
            self.input_mode_var.set(target_mode)
            self.status_var.set(f"Current grid is already {target_mode.upper()}.")
            return
        try:
            points = validate_points(normalize_points(parse_grid_rows(old_rows, input_mode=old_mode, zone_text=self.zone_var.get())))
            self._set_grid_from_points(points, mode=target_mode)
            self._refresh_review()
            self.status_var.set(f"Converted current grid from {old_mode.upper()} to {target_mode.upper()}.")
        except Exception as exc:
            self.input_mode_var.set(old_mode)
            if from_mode_change:
                messagebox.showerror("Grid Conversion", f"Could not convert current rows to {target_mode.upper()}:\n{exc}")
            else:
                messagebox.showerror("Grid Conversion", str(exc))
        self._mark_dirty()

    def _show_boundary_report_preview(self) -> None:
        self._refresh_review()
        if not self._review_points:
            messagebox.showerror("Boundary Report", self.status_var.get())
            return
        settings = self._build_project_settings()
        analysis = analyze_boundary(self._review_points)
        html = render_boundary_report(settings, self._review_points, analysis)
        top = tk.Toplevel(self)
        top.title("Boundary Report Preview")
        top.geometry("980x720")
        frame = ttk.Frame(top, padding=12)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, wrap="none")
        text.pack(fill="both", expand=True)
        text.insert("1.0", html)
        text.configure(state="disabled")

    def _browse_template_dir(self) -> None:
        path = filedialog.askdirectory(title="Select Template Folder", initialdir=self.template_dir_var.get() or str(Path.home()))
        if not path:
            return
        ok, issues = test_template_compatibility(Path(path))
        if not ok:
            messagebox.showerror("Template Folder", "\n".join(issues))
            return
        self.template_dir_var.set(path)
        register_template(Path(path), make_default=True)
        set_default_template(Path(path))
        self.status_var.set(f"Template folder updated: {path}")
        self._mark_dirty()

    def _browse_output_dir(self) -> None:
        path = filedialog.askdirectory(title="Select Output Folder", initialdir=self.output_root_var.get() or str(Path.home()))
        if path:
            self.output_root_var.set(path)
            self._mark_dirty()

    def _open_conversion_console(self) -> None:
        ConversionConsole(self, self.zone_var.get())

    def _show_about(self) -> None:
        about = tk.Toplevel(self)
        about.title("About")
        about.transient(self)
        about.resizable(False, False)
        about.configure(bg="#ffffff")
        about.grab_set()

        wrap = ttk.Frame(about, style="Surface.TFrame", padding=18)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(1, weight=1)

        logo_lbl = tk.Label(wrap, bg="#ffffff")
        logo_lbl.grid(row=0, column=0, rowspan=3, sticky="nw", padx=(0, 16))
        try:
            img = Image.open(asset_path("logo.png"))
        except Exception:
            img = None
        if img is not None:
            img.thumbnail((120, 120))
            self.about_logo_img = ImageTk.PhotoImage(img)
            logo_lbl.configure(image=self.about_logo_img)
        else:
            logo_lbl.configure(text="SRD", font=("Segoe UI", 24, "bold"), fg="#1f2937")

        tk.Label(wrap, text=APP_TITLE, bg="#ffffff", fg="#0f172a", font=("Segoe UI", 16, "bold")).grid(row=0, column=1, sticky="w")
        tk.Label(wrap, text=APP_SUBTITLE, bg="#ffffff", fg="#475569", font=("Segoe UI", 11, "bold")).grid(row=1, column=1, sticky="w", pady=(4, 0))
        tk.Label(
            wrap,
            text="RAW DATA + CAD + KML\nSimple workflow: Input data -> Review -> Export",
            justify="left",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 10),
        ).grid(row=2, column=1, sticky="w", pady=(10, 0))

        btns = ttk.Frame(wrap, style="Surface.TFrame")
        btns.grid(row=3, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(btns, text="Close", command=about.destroy, style="Surface.TButton").pack(side="right")

        about.update_idletasks()
        w = about.winfo_width()
        h = about.winfo_height()
        x = self.winfo_rootx() + max((self.winfo_width() - w) // 2, 0)
        y = self.winfo_rooty() + max((self.winfo_height() - h) // 2, 0)
        about.geometry(f"{w}x{h}+{x}+{y}")

    def _build_project_settings(self) -> ProjectSettings:
        try:
            creation_date = datetime.strptime(self.creation_date_var.get().strip(), "%Y-%m-%d").date()
        except Exception as exc:
            raise ValueError("Creation date must be in YYYY-MM-DD format.") from exc
        if re.search(r'[\\/:*?"<>|]', self.job_name_var.get()):
            raise ValueError('اسم المشروع بيتستخدم في أسماء الملفات، فمينفعش يكون فيه أي رمز من دول:  \\ / : * ? " < > |')
        return ProjectSettings(
            job_name=self.job_name_var.get().strip() or "New Job",
            creation_date=creation_date,
            zone=self.zone_var.get().strip() or "37 North",
        )

    def _export_selected_outputs(self) -> None:
        try:
            self._refresh_review()
            if not self._review_points:
                messagebox.showerror("Export", self.status_var.get())
                return
            settings = self._build_project_settings()
            template_dir = Path(self.template_dir_var.get())
            output_root = Path(self.output_root_var.get())
            output_root.mkdir(parents=True, exist_ok=True)

            result = export_selected_outputs(
                template_dir=template_dir,
                settings=settings,
                points=self._review_points,
                export_cad_points=self.export_cad_var.get(),
                cad_points_dir=output_root / "01_CAD_POINTS" if self.export_cad_var.get() else None,
                export_polyline_only=self.export_polyline_var.get(),
                polyline_dir=output_root / "02_POLYLINE_DXF" if self.export_polyline_var.get() else None,
                export_kml=self.export_kml_var.get(),
                kml_dir=output_root / "03_KML" if self.export_kml_var.get() else None,
                export_rawdata=self.export_rawdata_var.get(),
                rawdata_dir=output_root / "04_RAW_DATA" if self.export_rawdata_var.get() else None,
                export_submission_package=self.export_submission_var.get(),
                submission_dir=output_root / "05_SUBMISSION_PACKAGE" if self.export_submission_var.get() else None,
                export_boundary_report=self.export_boundary_var.get(),
                boundary_report_dir=output_root / "06_BOUNDARY_REPORT" if self.export_boundary_var.get() else None,
                export_excel_points=self.export_excel_var.get(),
                excel_dir=output_root / "07_EXCEL" if self.export_excel_var.get() else None,
                export_preview_image=self.export_preview_var.get(),
                preview_dir=output_root / "08_PREVIEW" if self.export_preview_var.get() else None,
                preview_colors=PREVIEW_COLORS,
            )
            paths = [str(p) for p in result.all_files()]
            self.last_export_files = paths
            self.export_summary_var.set(f"Export completed. {len(paths)} file(s) generated.")
            self.status_var.set(f"Export completed to {output_root}")
            self._mark_dirty()
            if result.errors:
                messagebox.showwarning("Export", "\n\n".join(["الملفات دي ما طلعتش، والباقي طلع سليم:", *result.errors]))
        except (PackageBuildError, ValueError, FileNotFoundError) as exc:
            messagebox.showerror("Export", str(exc))
        except Exception as exc:
            messagebox.showerror("Export", f"Unexpected export error:\n{exc}")

    def _open_last_exported_file(self) -> None:
        if self.last_export_files:
            self._open_path(Path(self.last_export_files[-1]))
        else:
            messagebox.showinfo("Open Last Exported File", self.export_summary_var.get())

    def _open_path(self, path: Path) -> None:
        if not path.exists():
            messagebox.showwarning("Open Path", f"Path not found:\n{path}")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            messagebox.showerror("Open Path", str(exc))

    def _new_project(self) -> None:
        if messagebox.askyesno("New Project", "Clear current project and start a new one?"):
            self.current_project_path = None
            self.job_name_var.set("New Job")
            self.creation_date_var.set(date.today().isoformat())
            self.input_mode_var.set("utm")
            self.zone_var.set("37 North")
            self._configure_input_tree_columns()
            self.input_tree.delete(*self.input_tree.get_children())
            self.seg_tree.delete(*self.seg_tree.get_children())
            self.preview_canvas.show([])
            self._review_points = []
            self._qa_items = []
            self.point_count_var.set("0 points")
            self.qa_summary_var.set("QA/QC not run yet")
            self.area_var.set("0.000 m²")
            self.perimeter_var.set("0.000 m")
            self.orientation_var.set("-")
            self.export_summary_var.set("No export yet")
            self.status_var.set("New project created.")
            self._mark_dirty()

    def _project_payload(self) -> dict[str, Any]:
        return {
            "settings": {
                "job_name": self.job_name_var.get(),
                "creation_date": self.creation_date_var.get(),
                "input_mode": self.input_mode_var.get(),
                "zone": self.zone_var.get(),
                "template_dir": self.template_dir_var.get(),
                "output_root": self.output_root_var.get(),
            },
            "rows": self._grid_rows(),
            "exports": {
                "submission": self.export_submission_var.get(),
                "rawdata": self.export_rawdata_var.get(),
                "cad": self.export_cad_var.get(),
                "polyline": self.export_polyline_var.get(),
                "kml": self.export_kml_var.get(),
                "excel": self.export_excel_var.get(),
                "boundary": self.export_boundary_var.get(),
                "preview": self.export_preview_var.get(),
            },
        }

    def _apply_project_payload(self, payload: dict[str, Any]) -> None:
        settings = payload.get("settings", {})
        self.job_name_var.set(settings.get("job_name", "New Job"))
        self.creation_date_var.set(settings.get("creation_date", date.today().isoformat()))
        self.input_mode_var.set(settings.get("input_mode", "utm"))
        self.zone_var.set(settings.get("zone", "37 North"))
        self.template_dir_var.set(settings.get("template_dir", self._initial_template_dir()))
        self.output_root_var.set(settings.get("output_root", str(Path.home() / "Desktop")))
        self._set_grid_from_rows(payload.get("rows", []), mode=self.input_mode_var.get())
        exports = payload.get("exports", {})
        self.export_submission_var.set(bool(exports.get("submission", True)))
        self.export_rawdata_var.set(bool(exports.get("rawdata", True)))
        self.export_cad_var.set(bool(exports.get("cad", True)))
        self.export_polyline_var.set(bool(exports.get("polyline", True)))
        self.export_kml_var.set(bool(exports.get("kml", True)))
        self.export_excel_var.set(bool(exports.get("excel", False)))
        self.export_boundary_var.set(bool(exports.get("boundary", True)))
        self.export_preview_var.set(bool(exports.get("preview", False)))
        self._refresh_review()

    def _save_project(self, save_as: bool = False) -> None:
        path = self.current_project_path
        if save_as or path is None:
            selected = filedialog.asksaveasfilename(title="Save Project", defaultextension=".srdjob", filetypes=[("Survey Project", "*.srdjob")])
            if not selected:
                return
            path = Path(selected)
        save_project(path, self._project_payload())
        self.current_project_path = path
        self.status_var.set(f"Project saved: {path.name}")
        self._session_dirty = False

    def _open_project(self) -> None:
        selected = filedialog.askopenfilename(title="Open Project", filetypes=[("Survey Project", "*.srdjob"), ("All files", "*.*")])
        if not selected:
            return
        path = Path(selected)
        try:
            payload = load_project(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Open Project", str(exc))
            return
        self.current_project_path = path
        self._apply_project_payload(payload)
        self.status_var.set(f"Project loaded: {path.name}")
        self._session_dirty = False

    def _load_saved_state(self) -> None:
        settings = load_settings()
        if settings:
            self.output_root_var.set(settings.get("output_root", self.output_root_var.get()))
            self.template_dir_var.set(settings.get("template_dir", self.template_dir_var.get()))
            self.zone_var.set(settings.get("zone", self.zone_var.get()))
        session = load_session()
        if session:
            try:
                self._apply_project_payload(session)
                self.status_var.set("Recovered last session automatically.")
            except Exception:
                logger.exception("Failed to recover last session")
                self.status_var.set("Could not recover last session.")

    def _save_runtime_state(self) -> None:
        save_settings({
            "output_root": self.output_root_var.get(),
            "template_dir": self.template_dir_var.get(),
            "zone": self.zone_var.get(),
        })
        save_session(self._project_payload())
        self._session_dirty = False

    def _autosave_tick(self) -> None:
        if self._session_dirty:
            try:
                self._save_runtime_state()
                self.status_var.set("Session autosaved.")
            except Exception:
                logger.exception("Session autosave failed")
                self.status_var.set("Session autosave failed.")
        self.after(30000, self._autosave_tick)

    def _mark_dirty(self) -> None:
        self._session_dirty = True

    def _update_point_count_label(self) -> None:
        self.point_count_var.set(f"{len(self.input_tree.get_children())} rows")
        stripe_rows(self.input_tree)
        if self._review_points:
            self.qa_summary_var.set("Grid changed. Press Run QA/QC to update the plan.")

    def _on_close(self) -> None:
        try:
            self._save_runtime_state()
        except Exception:
            logger.exception("Failed to save session state on close")
        self.destroy()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = SurveyRawDataProApp()
    app.mainloop()
