# Survey Raw Data Pro

برنامج مكتبي احترافي لتحويل الإحداثيات إلى:
- حزمة RAW DATA بنفس عائلة القالب (`X01`, `X22`, وباقي ملفات `X##`)
- تقرير `Survey Report.html`
- ملفات AutoCAD: `POINTS.scr` و `POINTS.dxf`
- ملف `POINTS.kml` جاهز لـ Google Earth
- ملفات مراجعة: `POINTS.csv`, `PROJECT_INFO.txt`, `VERIFY.txt`

## ما الذي ينفذه هذا الإصدار
1. قراءة النقاط من `CSV` أو `TXT` أو `TSV` أو `XLSX/XLSM`.
2. دعم إدخال يدوي أو ملفي بصيغتين:
   - `Easting / Northing / Elevation`
   - `Latitude / Longitude / Elevation` مع التحويل التلقائي إلى UTM.
3. دعم عناوين إنجليزية وعربية شائعة مثل: `NAME / POINT / اسم النقطة` و `EASTING / شرقيات` و `NORTHING / شماليات` و `LATITUDE / LONGITUDE` و `ELEVATION / منسوب`.
4. تنظيف أسماء النقاط والتحقق من التكرارات وصحة القيم.
5. توليد ملفي `X01` و `X22` من القالب الثنائي بطريقة serialized.
6. نسخ بقية ملفات القالب (`X02`, `X06`, `X08`, `X12`, `X18`, `X23`, `XCF`) مع تغيير اسم الملف إلى اسم المشروع.
7. إخراج KML مشابه لمنطق ملف Excel المرجعي: placemarks + polyline + polygon حسب ترتيب النقاط.
8. إخراج CAD أكثر احترافية يشمل:
   - Layers مستقلة للنقطة والاسم والمنسوب والإحداثيات.
   - Text Style قابل للتعديل.
   - Font file قابل للتعديل.
   - حساب ارتفاع النص في الموديل من `Paper Text Height (mm)` و `Annotation Scale`.
   - رموز نقاط دوائر + نقاط AutoCAD.
   - خيار إظهار/إخفاء الإحداثيات.
   - خيار إلحاق الـ code باسم النقطة.

## الواجهة والاستيراد
- الشغل كله في شاشة واحدة: الإدخال شمال، والمخطط والأضلاع في النص، والتصدير يمين.
- الجدول وملفات CSV/Excel تحتفظ بكل الخانات العشرية كما في المصدر، و DXF/SCR يكتبان 4 خانات.
- استيراد بولي لاين من ملف DXF (زر Import DXF)، مع الاختيار لو الملف فيه أكثر من واحد.
- اللصق يقبل قيمة في كل سطر أو أزواجًا أو جدولًا كاملًا، ويتعرف على Lat/Long من القيم، ويصحح المعكوس،
  ويحذف نقطة الإغلاق المكررة، ويسمي النقاط، ويضع المنسوب 0 مع تنبيه لو غير موجود.

## تنسيق الإدخال المقبول
### CSV / TXT / TSV
```csv
NAME,EASTING,NORTHING,ELEVATION,CODE
GPS0001,500100.000,2400000.000,10.000,EDGE
GPS0002,500120.000,2400000.000,10.100,EDGE
```

### Excel
يمكن أن يكون أول صف عناوين مثل:
- `NAME, EASTING, NORTHING, ELEVATION`
- أو `اسم النقطة, شرقيات, شماليات, منسوب`

## تشغيل البرنامج من بيئة Python
```bash
pip install -r requirements.txt
python app_gui.py
```

## تشغيل سطر الأوامر
```bash
python main.py ^
  --job-name PLOT1 ^
  --input-file examples/sample_points.csv ^
  --template-dir template_unzipped ^
  --output-dir output ^
  --date 2026-01-01 ^
  --font arial.ttf ^
  --text-style SURVEY_ANNOT ^
  --paper-text-mm 2.5 ^
  --annotation-scale 100
```

## بناء نسخة EXE مستقلة على Windows
1. ثبت Python على Windows.
2. افتح مجلد البرنامج.
3. شغّل الملف:
```text
build_exe_windows.bat
```
4. الملف التنفيذي النهائي سيكون هنا:
```text
dist\SurveyRawDataPro\SurveyRawDataPro.exe
```

## قالب RAW DATA
القالب غير مرفق في المستودع لأنه مأخوذ من ملف عمل حقيقي. خيارا `RAW DATA ZIP` و `Full Submission Package` يحتاجانه، وباقي أنواع التصدير تعمل بدونه.

لتشغيلهما ضع ملفات القالب (`Template.X01` و `Template.X22` وباقي ملفات `Template.X##`) في مجلد `template_unzipped` بجوار `app_gui.py`، أو اخترها من `Tools > Select Template Folder`.
ملفات RAW DATA الناتجة مُولَّدة من الإحداثيات، وليست رصدًا من جهاز، ولا تُقدَّم على أنها كذلك.

المجلد يدخل تلقائيًا في نسخة الـ EXE لو كان موجودًا وقت البناء، والنسخة التنفيذية لا تحتاج Python بعد البناء.

## منطق الـ CAD Annotative
هذا الإصدار يطبق منطقًا عمليًا واضحًا للـ annotation داخل الموديل:
- المستخدم يُدخل `Paper Text Height` بالمليمتر.
- المستخدم يُدخل `Annotation Scale` مثل `100` للمقياس `1:100`.
- البرنامج يحسب ارتفاع النص في الموديل تلقائيًا.
- ملف `SCR` يضبط `CANNOSCALE` ويستخدم Text Style وLayers المحددة.

ملاحظة فنية: ملف `DXF` الناتج من هذا الإصدار منظم بطبقات وText Style وارتفاعات محسوبة، لكنه لا يكتب metadata متقدمة خاصة بـ AutoCAD annotative objects على مستوى كائنات DXF الداخلية. لذلك تم اعتماد الحل التنفيذي العملي: model-space text sizing + scale-aware script output.

## المجلدات والملفات المهمة
- `app_gui.py` : الواجهة الرسومية
- `main.py` : سطر الأوامر
- `modules/parser.py` : قراءة CSV/TXT/Excel
- `modules/rawdata_serializer.py` : توليد X01 و X22
- `modules/cad_exporter.py` : توليد SCR و DXF
- `modules/report_generator.py` : تقرير HTML
- `SurveyRawDataPro.spec` : ملف PyInstaller
- `build_exe_windows.bat` : build تلقائي للـ EXE

## ملاحظات تشغيلية
- أسماء النقاط ما زالت مقيدة بالأحرف الإنجليزية والأرقام والرموز الآمنة لضمان سلامة RAW DATA وCAD.
- صيغة اسم ملف الإخراج:
```text
<JobName>_<YYYYMMDD>_120000_V1_rawdata.zip
```

## مثال Latitude / Longitude
```csv
NAME,LATITUDE,LONGITUDE,ELEVATION,CODE
P1,21.700000000,39.000000000,10.000,EDGE
P2,21.700000000,39.000200000,10.100,EDGE
```
