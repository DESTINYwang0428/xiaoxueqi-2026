from pathlib import Path


def _css_rule(selector: str) -> str:
    css = Path("frontend/src/styles.css").read_text(encoding="utf-8")
    start = css.index(selector)
    body_start = css.index("{", start) + 1
    body_end = css.index("}", body_start)
    return css[body_start:body_end]


def test_common_device_switch_track_is_explicit_flex_box():
    rule = _css_rule(".mini-switch,\n.switch")

    assert "width: 40px;" in rule
    assert "height: 24px;" in rule
    assert "display: inline-flex;" in rule
    assert "align-items: center;" in rule
    assert "box-sizing: border-box;" in rule
