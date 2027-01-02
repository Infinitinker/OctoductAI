"""openrouter: images, and the most that one may cost."""

from base64 import b64decode, b64encode
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from stand_in_comfyui import PICTURE
from stand_in_engine import Engine
from stand_in_openrouter import entry, sent_to

from octoductai.__main__ import main
from octoductai.providers.openrouter.images import most as image_cost
from octoductai.providers.openrouter.listed import settings_in

ONCE = {"billable": "output_image", "unit": "image", "cost_usd": 0.03}


def paints(engine: Engine, name: str, pricing: list[dict[str, Any]], **takes: object) -> None:
    about = {**entry(name, "image", None, "text", "image"), "supported_parameters": takes}
    engine.answers["/api/v1/images/models"] = {"data": [about]}
    host = {"provider_tag": "one", "pricing": pricing}
    engine.answers[f"/api/v1/images/models/{name}/endpoints"] = {"id": name, "endpoints": [host]}


def test_an_image_is_edited_at_the_price_of_what_was_chosen(
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    prices = [
        {**ONCE, "variant": "1k"},
        {**ONCE, "cost_usd": 0.5, "variant": "4k"},
        {"billable": "input_image", "unit": "image", "cost_usd": 0.01},
    ]
    paints(
        cloud,
        "maker/painter",
        prices,
        resolution={"type": "enum", "values": ["1K", "4K"]},
        output_format={"type": "enum", "values": ["jpeg", "png"]},
        input_references={"min": 0, "max": 2},
        seed={"type": "boolean"},
    )
    made = {"data": [{"b64_json": b64encode(PICTURE).decode()}], "usage": {"cost": 0.04}}
    cloud.answers["/api/v1/images"] = made
    (tmp_path / "in.png").write_bytes(PICTURE)
    command = ["image", "Make it blue", "--model", "openrouter:maker/painter", "--input", "in.png"]
    assert main(command) == 1
    assert "could cost $0.51, over the limit" in capsys.readouterr().err
    assert main([*command, "--set", "resolution=1K", "--seed", "7", "--output", "out.png"]) == 0
    told = capsys.readouterr().err
    assert "can cost $0.04 at most" in told
    assert "the seed was 7" in told
    assert Path("out.png").read_bytes() == PICTURE
    body = sent_to(cloud, "/api/v1/images")
    [given] = body.pop("input_references")
    assert b64decode(given["image_url"]["url"].partition(",")[2]) == PICTURE
    assert body == {
        "model": "maker/painter",
        "prompt": "Make it blue",
        "resolution": "1K",
        "seed": 7,
        "output_format": "png",
        "provider": {"only": ["one"]},
    }


def test_more_pictures_than_the_model_takes_are_refused(
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    paints(cloud, "maker/painter", [ONCE], input_references={"min": 0, "max": 1})
    (tmp_path / "in.png").write_bytes(PICTURE)
    inputs = ["--input", "in.png", "--input", "in.png"]
    assert main(["image", "a", "--model", "openrouter:maker/painter", *inputs]) == 1
    assert "The most it takes: 1" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("pricing", "chosen", "pictures", "cost"),
    [
        ([ONCE], {}, 0, "0.03"),
        ([ONCE, {**ONCE, "cost_usd": 0.05, "variant": "moodboards"}], {}, 0, "0.05"),
        # What leaves the choice to the model, and a name that is no value of a setting, rule nothing out.
        (
            [{**ONCE, "variant": "low_1k"}, {**ONCE, "cost_usd": 1, "variant": "high_2k"}],
            {"quality": "auto"},
            0,
            "1",
        ),
        (
            [{**ONCE, "variant": "low_1k"}, {**ONCE, "cost_usd": 1, "variant": "high_2k"}],
            {"quality": "low"},
            0,
            "0.03",
        ),
        ([ONCE, {**ONCE, "unit": "request", "cost_usd": 0.02}], {}, 0, "0.05"),
        ([ONCE, {"billable": "input_reference", "unit": "image", "cost_usd": 0.2}], {}, 3, "0.63"),
        ([ONCE, {"billable": "input_reference", "unit": "request", "cost_usd": 0.01}], {}, 3, "0.04"),
        ([ONCE, {"billable": "input_image", "unit": "megapixel", "cost_usd": 0.2}], {}, 0, "0.03"),
        ([ONCE, {"billable": "input_image", "unit": "megapixel", "cost_usd": 0.2}], {}, 1, None),
        ([ONCE, {**ONCE, "unit": "megapixel"}], {}, 0, None),
        ([{**ONCE, "unit": "token", "cost_usd": 0.00001}], {}, 0, None),
        ([ONCE, {"billable": "something_new", "unit": "image", "cost_usd": 0.2}], {}, 0, None),
        ([], {}, 0, None),
    ],
)
def test_what_an_image_may_cost(
    pricing: list[dict[str, Any]], chosen: dict[str, object], pictures: int, cost: str | None
) -> None:
    takes = {
        "quality": {"type": "enum", "values": ["auto", "low", "high"]},
        "resolution": {"type": "enum", "values": ["1K", "2K"]},
    }
    told = image_cost(pricing, settings_in(takes, [*takes]), chosen, pictures)
    assert told == (None if cost is None else Decimal(cost))
