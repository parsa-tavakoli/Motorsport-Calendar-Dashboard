from pathlib import Path

import pytest
from pydantic import ValidationError

from motorsport_calendar.config import AppConfig, load_config

REPO_CONFIG = Path(__file__).parents[1] / "config.yaml"


def test_repo_config_loads() -> None:
    cfg = load_config(REPO_CONFIG)
    assert cfg.timezone == "Europe/Rome"
    assert {"f1", "motogp"} <= set(cfg.enabled_series())
    assert cfg.series["f1"].connector == "f1_jolpica"


def test_env_var_selects_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom = tmp_path / "c.yaml"
    custom.write_text(
        "timezone: UTC\nhttp: {user_agent: ua}\n"
        "series: {f1: {display_name: F1, color: '#000000', connector: f1_jolpica}}\n"
    )
    monkeypatch.setenv("MSC_CONFIG", str(custom))
    assert load_config().timezone == "UTC"


@pytest.mark.parametrize(
    "patch",
    [
        {"timezone": "Mars/Olympus"},
        {"unknown_key": 1},
        {"series": {"F1": {"display_name": "x", "color": "#000000", "connector": "c"}}},
        {"series": {"f1": {"display_name": "x", "color": "red", "connector": "c"}}},
    ],
)
def test_invalid_config_is_rejected(patch: dict[str, object]) -> None:
    base: dict[str, object] = {"http": {"user_agent": "ua"}, "series": {}}
    with pytest.raises(ValidationError):
        AppConfig.model_validate(base | patch)
