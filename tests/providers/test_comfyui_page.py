"""comfyui: a page laid open, with its groups, its joined lines and what is turned off."""

from typing import Any

from stand_in_comfyui import node, page

from octoductai.providers.comfyui.page import lay_open

GROUP = "a-group"


def opened(made: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    return {number: (one["type"], inputs) for number, one, inputs in lay_open(made).open()}


def grouped(values: list[object], link: int | None = None) -> dict[str, Any]:
    """A page with a loader, and a group that takes a picture, a text and a number, and gives a picture."""
    inner = page({"1": node("Work", picture=None, text="inside", steps=4), "2": node("Seed", seed=9)})
    ends = [{"origin_id": -10, "origin_slot": n, "target_id": 1, "target_slot": n, "id": n} for n in range(3)]
    out = {"origin_id": 1, "origin_slot": 0, "target_id": -20, "target_slot": 0, "id": 3}
    for place, one in enumerate(inner["nodes"][0]["inputs"]):
        one["link"] = place
    del inner["nodes"][0]["inputs"][0]["widget"]
    names = ("picture", "text", "steps")
    made = page({"5": node("LoadImage", image="a.png"), "7": node("SaveImage", images=["6", 0])})
    host = {"id": 6, "type": GROUP, "mode": 0, "widgets_values": values, "outputs": [{"type": "IMAGE"}]}
    host["inputs"] = [{"name": "picture", "link": 7}, {"name": "text", "link": link}, {"name": "steps"}]
    made["nodes"].append(host)
    made["links"].append([7, 5, 0, 6, 0, "IMAGE"])
    made["definitions"] = {
        "subgraphs": [
            {
                "id": GROUP,
                "nodes": inner["nodes"],
                "links": [*ends, out],
                "inputs": [{"name": name, "linkIds": [n]} for n, name in enumerate(names)],
                "outputs": [{"linkIds": [3]}],
            }
        ]
    }
    return made


def test_a_group_is_laid_open_with_what_it_is_given() -> None:
    given = opened(grouped(["a boat", 8]))
    assert given["6:1"] == ("Work", {"picture": ["5", 0], "text": "a boat", "steps": 8})
    assert given["7"] == ("SaveImage", {"images": ["6:1", 0]})
    # Without values of its own, the group leaves the nodes in it theirs.
    assert opened(grouped([]))["6:1"][1] == {"picture": ["5", 0], "text": None, "steps": None}


def test_a_group_that_is_off_has_nothing_that_runs() -> None:
    made = grouped(["a boat", 8])
    made["nodes"][-1]["mode"] = 2
    assert opened(made) == {"5": ("LoadImage", {"image": None}), "7": ("SaveImage", {"images": None})}


def test_lines_are_followed_through_what_hands_them_on() -> None:
    graph = {
        "1": node("LoadImage", image="a.png"),
        "2": node("Reroute", value=["1", 0]),
        "3": node("Blur", image=["2", 0]),
        "4": node("PrimitiveNode", value=5),
        "5": node("Sharpen", image=["3", 0], much=["4", 0]),
        "6": node("SaveImage", images=["5", 0]),
    }
    assert opened(page(graph, n3=4)) == {
        "1": ("LoadImage", {"image": None}),
        "5": ("Sharpen", {"image": ["1", 0], "much": 5}),
        "6": ("SaveImage", {"images": ["5", 0]}),
    }
    # What is turned off, and not passed over, gives nothing.
    assert opened(page(graph, n3=2))["5"][1] == {"image": None, "much": 5}


def test_the_state_of_a_switch_is_read() -> None:
    graph = {"1": node("ComfySwitchNode", switch=True), "2": node("PrimitiveBoolean", value=False)}
    assert opened(page(graph)) == {
        "1": ("ComfySwitchNode", {"switch": True}),
        "2": ("PrimitiveBoolean", {"value": False}),
    }
