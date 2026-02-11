"""Template manager: load/save JSON template from template.json."""

import json
import os

TEMPLATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.json")

DEFAULT_TEMPLATE = """{
    "item_name": "物品名称",
    "quantity": "数量",
    "unit": "单位",
    "price": "价格",
    "description": "描述"
}"""


def load_template() -> str:
    """Load the JSON template string from template.json."""
    if os.path.exists(TEMPLATE_FILE):
        try:
            with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("template", DEFAULT_TEMPLATE)
        except (json.JSONDecodeError, IOError):
            pass
    return DEFAULT_TEMPLATE


def save_template(template_str: str) -> None:
    """Save the JSON template string to template.json."""
    with open(TEMPLATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"template": template_str}, f, indent=4, ensure_ascii=False)
