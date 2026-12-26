from __future__ import annotations

from pathlib import Path

REQUIRED_TEMPLATE_FILES = [
    'Template.X01', 'Template.X02', 'Template.X06', 'Template.X08', 'Template.X12', 'Template.X18', 'Template.X22', 'Template.X23', 'Template.XCF', 'Template Report.html'
]


def test_template_compatibility(template_dir: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not template_dir.exists():
        return False, [f'Template directory not found: {template_dir}']
    for name in REQUIRED_TEMPLATE_FILES:
        if not (template_dir / name).exists():
            issues.append(f'Missing required template file: {name}')
    return (len(issues) == 0), issues
