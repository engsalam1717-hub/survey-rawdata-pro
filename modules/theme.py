"""Colours and rounded ttk styles of the main window. Uses Pillow only, no extra packages."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

PAGE = "#e9edeb"
SURFACE = "#ffffff"
INK = "#1d2b27"
MUTED = "#5a6b65"
HEADER = "#0f4a40"
HEADER_BUTTON = "#1d5f53"
HEADER_MUTED = "#bcd6cf"
GREEN = "#0f6b5b"
GOLD = "#f0b93a"
BUTTON = "#e4ebe8"
FIELD = "#f2f5f4"
FIELD_BORDER = "#cbd6d1"
STRIPE = "#f6f9f8"
SELECTED = "#d3e9e2"
PLAN_COLORS = {"point": "#c4551f", "polyline": GREEN, "polygon_fill": "#ddeee8", "label": INK, "grid": "#e4ebe8"}
FONT = "Segoe UI"
SMOOTH = 4
FACE_SIZE = (240, 80)
CARD_RADIUS = 9


class Theme:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.style = ttk.Style(root)
        self._images: list[ImageTk.PhotoImage] = []  # Tk does not keep them alive itself
        self.style.theme_use("clam")
        root.configure(bg=PAGE)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name, root).configure(family=FONT, size=10)
        root.option_add("*TCombobox*Listbox.font", f"{{{FONT}}} 10")
        root.option_add("*TCombobox*Listbox.selectBackground", GREEN)
        self._surfaces()
        self._buttons()
        self._fields()
        self._check()
        self._table()

    def _rounded(self, fill: str, radius: int, border: str | None = None, *, behind: str = SURFACE) -> ImageTk.PhotoImage:
        """Rounded box for a stretchable element.

        ttk repeats the middle of the image to fill the widget, so the middle must be big, and the image
        must be opaque: a small or transparent one takes seconds to paint a window.
        """
        image = Image.new("RGB", FACE_SIZE, fill)
        big = Image.new("RGB", (radius * 4 * SMOOTH, radius * 4 * SMOOTH), behind)
        draw = ImageDraw.Draw(big)
        edge = radius * 4 * SMOOTH - 1
        draw.rounded_rectangle((0, 0, edge, edge), radius * SMOOTH, fill=border or fill)
        if border:
            draw.rounded_rectangle((SMOOTH, SMOOTH, edge - SMOOTH, edge - SMOOTH), (radius - 1) * SMOOTH, fill=fill)
        small = big.resize((radius * 4, radius * 4), Image.LANCZOS)
        width, height = FACE_SIZE
        if border:
            ImageDraw.Draw(image).rectangle((0, 0, width - 1, height - 1), outline=border)
        for left in (True, False):
            for top in (True, False):
                x, y = 0 if left else radius * 3, 0 if top else radius * 3
                corner = small.crop((x, y, x + radius, y + radius))
                image.paste(corner, (0 if left else width - radius, 0 if top else height - radius))
        return self._keep(image)

    def round_corners(self, card: tk.Frame) -> None:
        """Rounds a plain frame with four small pictures, so its area is painted as one flat colour."""
        size = CARD_RADIUS
        for (relx, rely), picture in self._corners.items():
            tk.Label(card, image=picture, bd=0, highlightthickness=0, padx=0, pady=0).place(
                relx=relx, rely=rely, width=size, height=size, anchor=("n" if rely == 0 else "s") + ("w" if relx == 0 else "e"),
            )

    def _keep(self, image: Image.Image) -> ImageTk.PhotoImage:
        photo = ImageTk.PhotoImage(image, master=self.root)
        self._images.append(photo)
        return photo

    def _surfaces(self) -> None:
        style = self.style
        style.configure(".", background=PAGE, foreground=INK, font=(FONT, 10))
        disc = Image.new("RGB", (CARD_RADIUS * 2 * SMOOTH, CARD_RADIUS * 2 * SMOOTH), PAGE)
        ImageDraw.Draw(disc).ellipse((0, 0, disc.width - 1, disc.height - 1), fill=SURFACE)
        disc = disc.resize((CARD_RADIUS * 2, CARD_RADIUS * 2), Image.LANCZOS)
        self._corners = {
            (relx, rely): self._keep(disc.crop((relx * CARD_RADIUS, rely * CARD_RADIUS, (relx + 1) * CARD_RADIUS, (rely + 1) * CARD_RADIUS)))
            for relx in (0, 1) for rely in (0, 1)
        }
        style.configure("Surface.TFrame", background=SURFACE)
        style.configure("Header.TFrame", background=HEADER)
        style.configure("Surface.TLabel", background=SURFACE)
        style.configure("Title.TLabel", background=SURFACE, font=(FONT, 11, "bold"))
        style.configure("Caption.TLabel", background=SURFACE, foreground=MUTED, font=(FONT, 9))
        style.configure("Value.TLabel", background=SURFACE, font=(FONT, 14, "bold"))
        style.configure("Header.TLabel", background=HEADER, foreground="#ffffff", font=(FONT, 14, "bold"))
        style.configure("HeaderNote.TLabel", background=HEADER, foreground=HEADER_MUTED, font=(FONT, 9))
        style.configure("Status.TLabel", foreground=MUTED, font=(FONT, 9))
        style.configure("TLabelframe", background=PAGE, bordercolor=FIELD_BORDER)
        style.configure("TLabelframe.Label", background=PAGE, font=(FONT, 10, "bold"))

    def _button(self, prefix: str, behind: str, fill: str, active: str, pressed: str) -> None:
        normal, hover, down = (self._rounded(colour, 6, behind=behind) for colour in (fill, active, pressed))
        face = f"{prefix or 'Plain.'}face"
        self.style.element_create(
            face, "image", normal, ("pressed", down), ("active", hover), ("focus", hover),
            border=6, width=16, height=16, sticky="nswe",
        )
        for widget in ("TButton", "TMenubutton"):
            self.style.layout(
                prefix + widget,
                [(face, {"sticky": "nswe", "children": [("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": ""})]})]})],
            )

    def _buttons(self) -> None:
        plain = (BUTTON, "#d6e0dc", "#c7d4cf")
        gold = (GOLD, "#f5c85c", "#dca527")
        self._button("", PAGE, *plain)
        self._button("Primary.", PAGE, *gold)
        self._button("Surface.", SURFACE, *plain)
        self._button("Surface.Primary.", SURFACE, *gold)
        self._button("Export.Primary.", SURFACE, *gold)
        self._button("Header.", HEADER, HEADER_BUTTON, "#2a7466", "#174f45")
        style = self.style
        for widget in ("TButton", "TMenubutton"):
            style.configure(widget, padding=(12, 7), foreground=INK, background=PAGE, anchor="center")
            style.map(widget, background=[], foreground=[("disabled", "#9aa8a3")])
        style.configure("Primary.TButton", font=(FONT, 10, "bold"))
        style.configure("Header.TButton", foreground="#ffffff", background=HEADER)
        for name in ("Surface.TButton", "Surface.TMenubutton", "Surface.Primary.TButton", "Export.Primary.TButton"):
            style.configure(name, background=SURFACE)
        style.configure("Surface.TButton", padding=(4, 6))
        style.configure("Surface.TMenubutton", padding=(4, 6))
        style.configure("Surface.Primary.TButton", padding=(4, 6))
        style.configure("Export.Primary.TButton", padding=(4, 10), font=(FONT, 12, "bold"))

    def _fields(self) -> None:
        style = self.style
        arrows = []
        for colour in (FIELD, "#ffffff"):
            arrow = Image.new("RGB", (26 * SMOOTH, 16 * SMOOTH), colour)
            points = [(6 * SMOOTH, 6 * SMOOTH), (11 * SMOOTH, 11 * SMOOTH), (16 * SMOOTH, 6 * SMOOTH)]
            ImageDraw.Draw(arrow).line(points, fill=MUTED, width=2 * SMOOTH, joint="curve")
            arrows.append(self._keep(arrow.resize((26, 16), Image.LANCZOS)))
        style.element_create("Round.arrow", "image", arrows[0], ("focus", arrows[1]), sticky="")
        for prefix, behind in (("", PAGE), ("Surface.", SURFACE)):
            field = f"{prefix or 'Plain.'}field"
            normal = self._rounded(FIELD, 6, FIELD_BORDER, behind=behind)
            focus = self._rounded("#ffffff", 6, GREEN, behind=behind)
            style.element_create(field, "image", normal, ("focus", focus), border=6, width=16, height=16, sticky="nswe")
            style.layout(f"{prefix}TEntry", [(field, {"sticky": "nswe", "children": [("Entry.padding", {"sticky": "nswe", "children": [("Entry.textarea", {"sticky": "nswe"})]})]})])
            style.layout(f"{prefix}TCombobox", [(field, {"sticky": "nswe", "children": [
                ("Round.arrow", {"side": "right", "sticky": ""}),
                ("Combobox.padding", {"expand": "1", "sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]}),
            ]})])
        style.configure("TEntry", padding=(8, 5), background=SURFACE, fieldbackground=FIELD, foreground=INK)
        style.configure("TCombobox", padding=(8, 5), background=SURFACE, fieldbackground=FIELD, foreground=INK)
        style.map("TEntry", fieldbackground=[("focus", "#ffffff")])
        style.map("TCombobox", fieldbackground=[("focus", "#ffffff"), ("readonly", FIELD)], selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", INK)], background=[])

    def _check(self) -> None:
        size = 18
        images = {}
        for state, fill, border in (("off", "#ffffff", "#a3b3ad"), ("on", GREEN, GREEN)):
            big = Image.new("RGB", ((size + 8) * SMOOTH, size * SMOOTH), SURFACE)
            draw = ImageDraw.Draw(big)
            edge = size * SMOOTH - 1
            draw.rounded_rectangle((0, 0, edge, edge), 4 * SMOOTH, fill=border)
            draw.rounded_rectangle((SMOOTH, SMOOTH, edge - SMOOTH, edge - SMOOTH), 3 * SMOOTH, fill=fill)
            if state == "on":
                tick = [(4.5, 9.5), (7.8, 12.8), (13.5, 5.8)]
                draw.line([(x * SMOOTH, y * SMOOTH) for x, y in tick], fill="#ffffff", width=2 * SMOOTH, joint="curve")
            images[state] = self._keep(big.resize((size + 8, size), Image.LANCZOS))
        style = self.style
        style.element_create("Round.check", "image", images["off"], ("selected", images["on"]), sticky="")
        style.layout("Surface.TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Round.check", {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
        style.configure("Surface.TCheckbutton", background=SURFACE, foreground=INK, padding=(0, 2))
        style.map("Surface.TCheckbutton", background=[], foreground=[("active", GREEN)])

    def _table(self) -> None:
        style = self.style
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Treeview", rowheight=28, background=SURFACE, fieldbackground=SURFACE, foreground=INK, borderwidth=0)
        style.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", INK)])
        style.configure("Treeview.Heading", background=FIELD, foreground=MUTED, font=(FONT, 9, "bold"), relief="flat", borderwidth=0, padding=(4, 6))
        style.map("Treeview.Heading", background=[("active", BUTTON)])
        for side in ("Vertical", "Horizontal"):
            style.layout(f"{side}.TScrollbar", [(f"{side}.Scrollbar.trough", {"sticky": "nswe", "children": [(f"{side}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
            style.configure(f"{side}.TScrollbar", troughcolor=FIELD, background="#b7c6c0", bordercolor=FIELD, lightcolor="#b7c6c0", darkcolor="#b7c6c0", borderwidth=0, relief="flat", gripcount=0, arrowsize=11)
            style.map(f"{side}.TScrollbar", background=[("active", "#98aca4"), ("disabled", FIELD)], lightcolor=[("disabled", FIELD)], darkcolor=[("disabled", FIELD)])


class AutoScrollbar(ttk.Scrollbar):
    """Takes up space only while there is something to scroll. Place it with grid."""

    def set(self, first: str, last: str) -> None:
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.grid_remove()
        else:
            self.grid()
        super().set(first, last)


def stripe_rows(tree: ttk.Treeview) -> None:
    tree.tag_configure("stripe", background=STRIPE)
    for index, item in enumerate(tree.get_children()):
        tree.item(item, tags=("stripe",) if index % 2 else ())
