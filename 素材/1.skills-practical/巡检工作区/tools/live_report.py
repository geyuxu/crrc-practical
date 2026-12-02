"""Fill the classroom Word template from a JSON mapping of its fields."""

import argparse
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from zipfile import ZipFile


DOCUMENT = "word/document.xml"
PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def render_report(template: Path, fields_file: Path, output: Path) -> None:
    if output.resolve() in {template.resolve(), fields_file.resolve()}:
        raise ValueError("输出必须使用独立路径")

    fields = json.loads(fields_file.read_text(encoding="utf-8-sig"))
    if not isinstance(fields, dict):
        raise ValueError("模板字段必须是 JSON 对象")

    with ZipFile(template) as source:
        xml = source.read(DOCUMENT).decode("utf-8")
        required = set(PLACEHOLDER.findall(xml))
        if not required:
            raise ValueError("模板正文缺少占位符")
        missing = sorted(required - fields.keys())
        extra = sorted(fields.keys() - required)
        if missing or extra:
            raise ValueError(f"模板字段不匹配，缺少 {missing}，多出 {extra}")
        if any(not isinstance(value, str) or not value.strip() for value in fields.values()):
            raise ValueError("每个模板字段都需要非空文本")

        filled = PLACEHOLDER.sub(lambda match: escape(fields[match[1]]), xml)
        ElementTree.fromstring(filled)

        output.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output.parent, suffix=".docx", delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with ZipFile(temporary_path, "w") as report:
                for entry in source.infolist():
                    content = filled.encode("utf-8") if entry.filename == DOCUMENT else source.read(entry)
                    report.writestr(entry, content)
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path, help="已有 Word 模板")
    parser.add_argument("fields", type=Path, help="模板字段 JSON")
    parser.add_argument("output", type=Path, help="本轮产生的 Word 路径")
    arguments = parser.parse_args()
    render_report(arguments.template, arguments.fields, arguments.output)
