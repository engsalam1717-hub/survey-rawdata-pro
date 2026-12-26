from __future__ import annotations

import re
from dataclasses import dataclass

from .coordinates import latlon_to_utm, resolve_zone_and_hemisphere
from .models import SurveyPoint
from .parser import ParseError, parse_delimited_text


FLOAT_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
YES_WORDS = {"yes", "y", "ok", "okay", "import", "ادخل", "ادخال", "أدخل", "نعم", "ايوه", "أيوه", "تمام", "موافق", "نفذ"}
NO_WORDS = {"no", "n", "cancel", "لا", "الغ", "إلغاء", "الغاء", "مش", "رفض"}


@dataclass(slots=True)
class ChatResult:
    message: str
    pending_points: list[SurveyPoint] | None = None
    pending_mode: str | None = None
    applied_points: list[SurveyPoint] | None = None
    applied_mode: str | None = None
    clear_pending: bool = False
    request_load_preview: bool = False


class ProgramChatAssistant:
    def __init__(self) -> None:
        self.knowledge_base = {
            "rawdata": "ملف Raw Data يخرج نفس الحزمة المعتمدة من القالب الحالي، ويتضمن ملفات X01/X22 وباقي ملفات القالب مع التقرير وملفات CAD/CSV داخل ملف ZIP نهائي.",
            "utm": "وضع UTM مخصص لإدخال Easting وNorthing وElevation مباشرة. يفضل استخدامه عندما تكون الإحداثيات الشبكية جاهزة من جهاز المساحة أو من ملف العمل الرئيسي.",
            "latlon": "وضع Latitude/Longitude مخصص لإدخال Latitude (N) وLongitude (E). البرنامج يحولها إلى UTM تلقائيًا حسب الـ Zone المحدد أو المكتشف من البيانات.",
            "kml": "إخراج KML يعتمد على ترتيب النقاط الحالي. يمكن إخراج Points وPolyline وPolygon. نفس الترتيب يستخدم أيضًا في Preview وDXF Polyline.",
            "polyline": "ملف Polyline المنفصل يخرج Linework فقط داخل DXF مستقل بدون النصوص، وهو مناسب للرسم السريع أو المراجعة داخل AutoCAD/Civil 3D.",
            "assistant": "مساعد البرنامج المحلي يفهم تنسيقات نقاط كثيرة، ينظم البيانات المبعثرة، ويستطيع تنفيذ تعديلات شائعة مثل حذف نقطة، عكس الترتيب، إعادة ترقيم النقاط، وتوحيد المناسيب.",
            "area": "تبويب Analysis يحسب المساحة بطريقة Shoelace على الترتيب الحالي للنقاط، ويستخرج أطوال الشمالي والجنوبي والشرقي والغربي من تصنيف أضلاع المخطط.",
        }

    def respond(
        self,
        message: str,
        *,
        current_points: list[SurveyPoint],
        current_mode: str,
        zone_text: str,
        pending_points: list[SurveyPoint] | None = None,
        pending_mode: str | None = None,
    ) -> ChatResult:
        text = (message or "").strip()
        if not text:
            return ChatResult("اكتب طلبك أو الصق الإحداثيات هنا، وسأرتبها لك ثم أقترح إدخالها إلى واجهة Input.")

        normalized = self._normalize(text)

        if pending_points and self._is_yes(normalized):
            return ChatResult(
                f"تم اعتماد {len(pending_points)} نقطة وإرسالها إلى واجهة Input.",
                applied_points=pending_points,
                applied_mode=pending_mode or current_mode,
                clear_pending=True,
                request_load_preview=True,
            )
        if pending_points and self._is_no(normalized):
            return ChatResult("تم إلغاء الإدخال المؤقت. يمكنك إرسال بيانات أخرى أو طلب تعديل مختلف.", clear_pending=True)

        parsed = self._try_parse_coordinates(text, zone_text=zone_text)
        if parsed is not None:
            points, mode, note = parsed
            mode_label = "Latitude/Longitude" if mode == "latlon" else "UTM"
            return ChatResult(
                f"تم اكتشاف {len(points)} نقطة بصيغة {mode_label}{note}. هل تريد إدخال النقاط إلى واجهة Input؟",
                pending_points=points,
                pending_mode=mode,
            )

        modified = self._try_modify_points(text, current_points=current_points, current_mode=current_mode)
        if modified is not None:
            points, mode, reply = modified
            return ChatResult(reply, applied_points=points, applied_mode=mode, request_load_preview=True)

        kb = self._answer_from_knowledge_base(normalized)
        if kb:
            return ChatResult(kb)

        return ChatResult(
            "تم فهم الرسالة جزئيًا. الأوامر المدعومة حاليًا داخل الشات تشمل: لصق الإحداثيات مباشرة، حذف آخر نقطة، حذف نقطة باسمها، عكس ترتيب النقاط، إعادة تسمية النقاط، وتوحيد المنسوب لكل النقاط."
        )

    def _normalize(self, text: str) -> str:
        return " ".join(text.lower().replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").split())

    def _is_yes(self, normalized: str) -> bool:
        return normalized in YES_WORDS or any(word in normalized.split() for word in YES_WORDS)

    def _is_no(self, normalized: str) -> bool:
        return normalized in NO_WORDS or any(word in normalized.split() for word in NO_WORDS)

    def _try_parse_coordinates(self, text: str, *, zone_text: str) -> tuple[list[SurveyPoint], str, str] | None:
        try:
            parsed = parse_delimited_text(text, input_mode="auto", zone_text=zone_text)
            if parsed:
                mode = "latlon" if any(p.latitude is not None and p.longitude is not None for p in parsed) else "utm"
                return parsed, mode, ""
        except ParseError:
            pass

        numbers = [float(match.group(0)) for match in FLOAT_RE.finditer(text)]
        if len(numbers) < 4:
            return None

        pair_mode = self._infer_numeric_mode(numbers)
        if pair_mode is None:
            return None

        points: list[SurveyPoint] = []
        note = ""
        if pair_mode == "latlon_pairs":
            if len(numbers) % 2 != 0:
                numbers = numbers[:-1]
            for idx in range(0, len(numbers), 2):
                lat = numbers[idx]
                lon = numbers[idx + 1]
                zone_number, hemisphere = resolve_zone_and_hemisphere(latitude=lat, longitude=lon, zone_text=zone_text)
                utm = latlon_to_utm(lat, lon, zone_number=zone_number, hemisphere=hemisphere)
                points.append(
                    SurveyPoint(
                        point_name=f"P{len(points)+1:03d}",
                        easting=utm.easting,
                        northing=utm.northing,
                        elevation=0.0,
                        latitude=lat,
                        longitude=lon,
                    )
                )
            note = " مع تعيين Elevation افتراضي = 0.000"
            return points, "latlon", note

        if pair_mode == "utm_pairs":
            if len(numbers) % 2 != 0:
                numbers = numbers[:-1]
            for idx in range(0, len(numbers), 2):
                points.append(
                    SurveyPoint(
                        point_name=f"P{len(points)+1:03d}",
                        easting=numbers[idx],
                        northing=numbers[idx + 1],
                        elevation=0.0,
                    )
                )
            note = " مع تعيين Elevation افتراضي = 0.000"
            return points, "utm", note

        return None

    def _infer_numeric_mode(self, numbers: list[float]) -> str | None:
        if len(numbers) < 4:
            return None
        if len(numbers) % 2 != 0:
            numbers = numbers[:-1]
        if len(numbers) < 4:
            return None

        firsts = numbers[0::2]
        seconds = numbers[1::2]
        latlon_like = all(-90 <= a <= 90 for a in firsts) and all(-180 <= b <= 180 for b in seconds)
        utm_like = all(abs(a) > 1000 for a in firsts) and all(abs(b) > 1000 for b in seconds)
        if latlon_like:
            return "latlon_pairs"
        if utm_like:
            return "utm_pairs"
        return None

    def _try_modify_points(self, text: str, *, current_points: list[SurveyPoint], current_mode: str) -> tuple[list[SurveyPoint], str, str] | None:
        if not current_points:
            return None
        normalized = self._normalize(text)
        points = [SurveyPoint(p.point_name, p.easting, p.northing, p.elevation, p.code, p.latitude, p.longitude) for p in current_points]

        if "احذف اخر" in normalized or "احذف آخر" in text or "delete last" in normalized:
            removed = points.pop() if points else None
            if removed is None:
                return None
            return points, current_mode, f"تم حذف آخر نقطة: {removed.point_name}."

        match = re.search(r"(?:احذف(?:\s+النقطه|\s+النقطة)?|delete(?:\s+point)?)\s+([A-Za-z0-9_\-]+)", text, re.IGNORECASE)
        if match:
            target = match.group(1).strip()
            filtered = [p for p in points if p.point_name.lower() != target.lower()]
            if len(filtered) == len(points):
                return points, current_mode, f"لم يتم العثور على نقطة باسم {target}."
            return filtered, current_mode, f"تم حذف النقطة {target}."

        if "اعكس الترتيب" in normalized or "اعكس ترتيب" in normalized or "reverse order" in normalized:
            points.reverse()
            return points, current_mode, "تم عكس ترتيب النقاط الحالي."

        match = re.search(r"(?:غير|عدل|عدّل|rename)\s+(?:اسم(?:اء)?\s+)?(?:النقاط|points)(?:\s+الى|\s+إلى|\s+to)?\s+([A-Za-z_\-]+)", text, re.IGNORECASE)
        if match:
            prefix = match.group(1).strip()
            for idx, p in enumerate(points, start=1):
                p.point_name = f"{prefix}{idx:03d}"
            return points, current_mode, f"تمت إعادة تسمية النقاط بالبادئة {prefix}."

        match = re.search(r"(?:اجعل|خلي|ضع|set)\s*(?:المنسوب|elevation|z)(?:\s+لكل\s+النقاط|\s+for\s+all\s+points)?(?:\s*[:=]|\s+الى|\s+إلى|\s+to)?\s*(-?\d+(?:\.\d+)?)", text, re.IGNORECASE)
        if match:
            value = float(match.group(1))
            for p in points:
                p.elevation = value
            return points, current_mode, f"تم توحيد منسوب جميع النقاط إلى {value:.3f}."

        return None

    def _answer_from_knowledge_base(self, normalized: str) -> str | None:
        triggers = {
            "rawdata": ["rawdata", "raw data", "روداتا", "رو داتا", "ملف خام"],
            "utm": ["utm", "east", "north", "شرقيات", "شماليات"],
            "latlon": ["latitude", "longitude", "lat", "lon", "خط العرض", "خط الطول"],
            "kml": ["kml", "google earth"],
            "polyline": ["polyline", "بولي لاين", "بوليلاين"],
            "assistant": ["كيف", "ماذا", "مساعد", "assistant", "يعمل"],
            "area": ["مساحه", "مساحة", "area", "اطوال", "أطوال", "north", "south", "east", "west"],
        }
        for key, words in triggers.items():
            if any(word in normalized for word in words):
                return self.knowledge_base[key]
        return None
