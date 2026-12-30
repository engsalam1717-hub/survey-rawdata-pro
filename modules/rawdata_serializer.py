from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

from .models import ProjectSettings, SurveyPoint


class RawDataError(RuntimeError):
    pass


@dataclass(slots=True)
class X01Layout:
    block1_start: int
    block1_end: int
    list1_start: int
    list1_end: int
    list2_start: int
    list2_end: int
    block2_start: int
    block2_end: int


@dataclass(slots=True)
class X22Layout:
    table_start: int
    table_end: int


X01_TIME_BASE = 61076.37847222222
X01_TIME_STEP_DAYS = 26.0 / 86400.0
X01_COORD_PREFIX = b"\x0a\x00\x0f\x0c\x00\x03\x0d\x00\x8c\x0e\x00\x01\x0f\x00\x03\x11\x00"
X01_RECORD_SUFFIX = b"\x15\x00\x01\x16\x00\x03\x1e\x00\x09\x1f\x00\x8c\x27\x00\xff\xff"
X01_NAME_SUFFIX = b"\n15\n1\x00"
X01_HEAD_CONST = b"\x00\x48\xbd\x6a\x9c\x00\x00\x00"
X01_MID_CONST_A = b"\x01\x00\x00\xc0"
X01_MID_CONST_B = b"\x00\x00\x07\x00"
X22_RECORD_SIZE = 28


class RawDataSerializer:
    def __init__(self, template_dir: Path) -> None:
        self.template_dir = template_dir
        if not (template_dir / "Template.X01").is_file() or not (template_dir / "Template.X22").is_file():
            raise RawDataError("ملفات القالب مش موجودة. اختار مجلدها من Tools > Select Template Folder.")
        self.template_x01 = (template_dir / "Template.X01").read_bytes()
        self.template_x22 = (template_dir / "Template.X22").read_bytes()
        self.x01_layout = self._detect_x01_layout(self.template_x01)
        self.x22_layout = self._detect_x22_layout(self.template_x22)

    @staticmethod
    def _detect_x01_layout(data: bytes) -> X01Layout:
        list2_start = data.find(b"\x13\x05\x80\x02\x00\x00\x00GPS")
        if list2_start == -1:
            raise RawDataError("Could not locate X01 secondary point list in template.")

        list1_start = data.find(b"\x13\x01\x80\x02\x00\x00\x00GPS")
        if list1_start == -1:
            raise RawDataError("Could not locate X01 primary point list in template.")

        block1_start = data.find(b"\x62\x13\x80\x02\x00\x00\x00")
        if block1_start == -1:
            raise RawDataError("Could not locate X01 primary record block in template.")

        block2_start = data.find(b"\x62\x13\x80", list2_start)
        if block2_start == -1:
            raise RawDataError("Could not locate X01 secondary record block in template.")

        # Block 1 ends where list 1 begins. Block 2 runs to EOF in the current template family.
        block1_end = list1_start
        list1_end = list2_start
        list2_end = block2_start
        block2_end = len(data)

        return X01Layout(
            block1_start=block1_start,
            block1_end=block1_end,
            list1_start=list1_start,
            list1_end=list1_end,
            list2_start=list2_start,
            list2_end=list2_end,
            block2_start=block2_start,
            block2_end=block2_end,
        )

    @staticmethod
    def _detect_x22_layout(data: bytes) -> X22Layout:
        for offset in range(0, len(data) - (3 * X22_RECORD_SIZE)):
            pid1, one1 = struct.unpack_from("<ii", data, offset + 16)
            pid2, one2 = struct.unpack_from("<ii", data, offset + 16 + X22_RECORD_SIZE)
            pid3, one3 = struct.unpack_from("<ii", data, offset + 16 + (2 * X22_RECORD_SIZE))
            if (pid1, one1, pid2, one2, pid3, one3) == (2, 1, 4, 1, 6, 1):
                return X22Layout(table_start=offset, table_end=len(data))
        raise RawDataError("Could not locate X22 point table in template.")

    @staticmethod
    def _point_id(index_zero_based: int) -> int:
        return (index_zero_based + 1) * 2

    @staticmethod
    def _serialize_x01_record(point: SurveyPoint, point_id: int, sequence_index: int) -> bytes:
        name_bytes = point.point_name.encode("ascii")
        body = bytearray()
        body += b"\x13\x80"
        body += struct.pack("<I", point_id)
        body += X01_HEAD_CONST
        body += name_bytes
        body += X01_NAME_SUFFIX
        body += X01_MID_CONST_A
        body += struct.pack("<I", (point_id << 8) + 2)
        body += X01_MID_CONST_B
        body += struct.pack("<d", X01_TIME_BASE + (sequence_index * X01_TIME_STEP_DAYS))
        body += X01_COORD_PREFIX
        body += struct.pack("<d", point.northing)
        body += b"\x12\x00"
        body += struct.pack("<d", point.easting)
        body += X01_RECORD_SUFFIX
        if len(body) > 255:
            raise RawDataError(f"X01 record for point '{point.point_name}' exceeds 255-byte length limit ({len(body)} bytes).")
        return bytes([len(body)]) + bytes(body)

    @staticmethod
    def _serialize_x01_name_entry(point: SurveyPoint, point_id: int, first_secondary: bool = False) -> bytes:
        name_bytes = point.point_name.encode("ascii")
        token = b"\x05\x80" if first_secondary else b"\x01\x80"
        body = bytearray()
        body += token
        body += struct.pack("<I", point_id)
        body += name_bytes
        body += X01_NAME_SUFFIX
        if len(body) > 255:
            raise RawDataError(f"X01 name entry for point '{point.point_name}' exceeds 255-byte length limit ({len(body)} bytes).")
        return bytes([len(body)]) + bytes(body)

    @staticmethod
    def _serialize_x22_record(point: SurveyPoint, point_id: int) -> bytes:
        elev_mm = int(round(point.elevation * 1000.0))
        return struct.pack("<ddiii", point.northing, point.easting, point_id, 1, elev_mm)

    def _build_x01(self, points: list[SurveyPoint]) -> bytes:
        data = bytearray(self.template_x01)
        layout = self.x01_layout

        # region capacities depend on point name lengths because the format is variable-length.
        block1_capacity_bytes = layout.block1_end - layout.block1_start
        block2_capacity_bytes = layout.block2_end - layout.block2_start
        list1_capacity_bytes = layout.list1_end - layout.list1_start
        list2_capacity_bytes = layout.list2_end - layout.list2_start

        block1_records = bytearray()
        block2_records = bytearray()
        list1_entries = bytearray()
        list2_entries = bytearray()

        for index, point in enumerate(points):
            point_id = self._point_id(index)
            record = self._serialize_x01_record(point, point_id, index)
            if index < 10:
                block1_records += record
            else:
                block2_records += record
            list1_entries += self._serialize_x01_name_entry(point, point_id, first_secondary=False)
            list2_entries += self._serialize_x01_name_entry(point, point_id, first_secondary=(index == 0))

        if len(block1_records) > block1_capacity_bytes:
            raise RawDataError("X01 primary record block capacity exceeded for this template.")
        if len(block2_records) > block2_capacity_bytes:
            raise RawDataError("X01 secondary record block capacity exceeded for this template.")
        if len(list1_entries) > list1_capacity_bytes:
            raise RawDataError("X01 primary point-list capacity exceeded for this template.")
        if len(list2_entries) > list2_capacity_bytes:
            raise RawDataError("X01 secondary point-list capacity exceeded for this template. Reduce point count or point-name length.")

        data[layout.block1_start:layout.block1_end] = b"\x00" * block1_capacity_bytes
        data[layout.block1_start:layout.block1_start + len(block1_records)] = block1_records

        data[layout.block2_start:layout.block2_end] = b"\x00" * block2_capacity_bytes
        data[layout.block2_start:layout.block2_start + len(block2_records)] = block2_records

        data[layout.list1_start:layout.list1_end] = b"\x00" * list1_capacity_bytes
        data[layout.list1_start:layout.list1_start + len(list1_entries)] = list1_entries

        data[layout.list2_start:layout.list2_end] = b"\x00" * list2_capacity_bytes
        data[layout.list2_start:layout.list2_start + len(list2_entries)] = list2_entries

        return bytes(data)

    def _build_x22(self, points: list[SurveyPoint]) -> bytes:
        data = bytearray(self.template_x22)
        layout = self.x22_layout
        table_capacity_bytes = layout.table_end - layout.table_start
        table_bytes = bytearray()
        for index, point in enumerate(points):
            point_id = self._point_id(index)
            table_bytes += self._serialize_x22_record(point, point_id)
        if len(table_bytes) > table_capacity_bytes:
            raise RawDataError("X22 point-table capacity exceeded for this template.")
        data[layout.table_start:layout.table_end] = b"\x00" * table_capacity_bytes
        data[layout.table_start:layout.table_start + len(table_bytes)] = table_bytes
        return bytes(data)

    def write_binary_package_files(self, output_dir: Path, job_name: str, points: list[SurveyPoint], settings: ProjectSettings) -> None:
        for item in self.template_dir.iterdir():
            if item.name in {"Template.X01", "Template.X22", "Template Report.html"}:
                continue
            if item.name.startswith("Template.") or item.name == "Template.XCF":
                target_name = item.name.replace("Template", job_name)
                shutil.copy2(item, output_dir / target_name)

        x01_bytes = self._build_x01(points)
        x22_bytes = self._build_x22(points)
        (output_dir / f"{job_name}.X01").write_bytes(x01_bytes)
        (output_dir / f"{job_name}.X22").write_bytes(x22_bytes)
