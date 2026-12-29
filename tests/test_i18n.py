"""Every language must cover the same keys and every code the API can return."""

import json
import re
from pathlib import Path

from ritimrota.categories import CATEGORIES
from ritimrota.mood import GENRES
from ritimrota.providers.weather import WMO

PACKAGE = Path(__file__).parent.parent / "ritimrota"
TEXTS = {
    lang: json.loads((PACKAGE / f"static/i18n/{lang}.json").read_text(encoding="utf-8"))
    for lang in ("tr", "en")
}


def test_languages_have_the_same_keys_and_placeholders():
    assert TEXTS["tr"].keys() == TEXTS["en"].keys()
    for key, text in TEXTS["tr"].items():
        assert set(re.findall(r"{\w+}", text)) == set(re.findall(r"{\w+}", TEXTS["en"][key])), key


def test_api_codes_are_translated():
    source = "\n".join(p.read_text(encoding="utf-8") for p in PACKAGE.rglob("*.py"))
    errors = re.findall(r'(?:ProviderError|NotFound|NoRoute)\(\s*"(\w+)"', source)
    warnings = re.findall(r'warnings\.append\("(\w+)"\)', source)
    reasons = re.findall(r'reasons\.append\("(\w+)"\)', source)
    assert len(errors) >= 6 and len(warnings) == 3 and len(reasons) == 4
    needed = {f"error.{c}" for c in errors} | {f"warning.{c}" for c in warnings}
    needed |= {f"reason.{c}" for c in reasons} | {f"category.{c}" for c in CATEGORIES}
    needed |= {f"genre.{g.key}" for g in GENRES} | {f"weather.{name}" for _, name in WMO}
    assert needed <= TEXTS["en"].keys()


def test_interface_uses_existing_keys():
    html = (PACKAGE / "static/index.html").read_text(encoding="utf-8")
    script = (PACKAGE / "static/app.js").read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-label)?="([\w.]+)"', html))
    used |= set(re.findall(r'"((?:form|hint|error|result|stop|leg|player|unit)\.\w+)"', script))
    assert used <= TEXTS["en"].keys()
