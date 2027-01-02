"""A stand-in for ComfyUI with image models, and one for comfy-cli, which turns their templates into graphs.

Each template has its graph beside its nodes, and the stand-in for comfy-cli only hands that out. It notes
what it was given, so that a test can see that no prompt and no key was among it.
"""

import json
import re
import venv
from pathlib import Path
from typing import Any
from urllib.parse import quote

from stand_in_engine import Engine

from octoductai.providers.comfyui.comfy_cli import COMFY_CLI

PNG = b"\x89PNG\r\n\x1a\n"
PICTURE = PNG + b"\0\0\0\x04IDATdata\0\0\0\0" + b"\0\0\0\0IEND\0\0\0\0"
JOB = ["ahead"]

COMFY_CLI_MODULE = """
import json, os, pathlib, sys, time
given = pathlib.Path("template.json")
template = json.loads(given.read_text(encoding="utf-8")) if given.exists() else {}
noted = pathlib.Path(__file__).parent / "noted"
noted.mkdir(exist_ok=True)
here = {"arguments": sys.argv[1:], "env": dict(os.environ), "template": template}
# Two calls note at once, so each has a file of its own.
(noted / f"{time.time_ns()}-{os.getpid()}.json").write_text(json.dumps(here), encoding="utf-8")
if "validate" in sys.argv:
    data = {"spends_credits": template.get("paid", False), "partner_nodes": []}
    print(json.dumps({"ok": not template.get("lacks"), "data": data}))
elif "run" in sys.argv:
    # As the real one: a template that it cannot convert is told of, and ends with 1.
    print(json.dumps({"ok": "graph" in template, "data": {"prompt": template.get("graph")}}))
    sys.exit("graph" not in template)
"""


def node(kind: str, **inputs: object) -> dict[str, Any]:
    return {"class_type": kind, "inputs": inputs}


def info(
    *output: str, category: str = "image", optional: dict[str, Any] | None = None, **required: object
) -> dict[str, Any]:
    """What ComfyUI says of a type of node."""
    given = {name: spec if isinstance(spec, list) else [spec] for name, spec in required.items()}
    return {
        "input": {"required": given, "optional": optional or {}},
        "output": list(output),
        "category": category,
    }


SIDE = ["INT", {"min": 16, "max": 4096, "step": 16}]
INFOS: dict[str, Any] = {
    "ModelLoader": info("MODEL", name="COMBO"),
    "TextEncode": info("CONDITIONING", text="STRING", clip="CLIP"),
    "EditEncode": info("CONDITIONING", prompt="STRING", image1="IMAGE", optional={"image2": ["IMAGE"]}),
    "EmptyLatent": info("LATENT", width=SIDE, height=SIDE),
    "EncodePicture": info("LATENT", pixels="IMAGE"),
    "Sampler": info(
        "LATENT", seed=["INT", {"min": 0, "max": 2**32}], positive="CONDITIONING", latent_image="LATENT"
    ),
    "Decode": info("IMAGE", samples="LATENT"),
    "LoadImage": info("IMAGE", image="COMBO"),
    "SaveImage": info(images="IMAGE", filename_prefix="STRING"),
    "PreviewImage": info(images="IMAGE"),
    "Partner": {**info("IMAGE", prompt="STRING"), "api_node": True},
}
PAINT = {
    "1": node("ModelLoader", name="painter.safetensors"),
    "2": node("TextEncode", text="the example's prompt", clip=["1", 0]),
    "3": node("TextEncode", text="ugly", clip=["1", 0]),
    "4": node("EmptyLatent", width=1024, height=1024),
    "5": node("Sampler", seed=1, positive=["2", 0], negative=["3", 0], latent_image=["4", 0]),
    "6": node("Decode", samples=["5", 0]),
    "7": node("SaveImage", images=["6", 0], filename_prefix="example"),
}
EDIT = {
    "1": node("LoadImage", image="example.png"),
    "2": node("LoadImage", image="other.png"),
    "3": node("EditEncode", prompt="the example's prompt", image1=["1", 0], image2=["2", 0]),
    "4": node("EncodePicture", pixels=["1", 0]),
    "5": node("Sampler", seed=1, positive=["3", 0], latent_image=["4", 0]),
    "6": node("Decode", samples=["5", 0]),
    "7": node("SaveImage", images=["6", 0], filename_prefix="example"),
}


def page(graph: dict[str, Any], **states: int) -> dict[str, Any]:
    """The graph as the page of ComfyUI writes it; a state is that of a node, by its number after `n`."""
    nodes: list[dict[str, Any]] = []
    links: list[list[object]] = []
    for number, one in graph.items():
        inputs: list[dict[str, Any]] = []
        values = []
        for place, (name, value) in enumerate(one["inputs"].items()):
            given: dict[str, Any] = {"name": name, "type": "*", "link": None}
            if isinstance(value, list):
                given["link"] = len(links)
                links.append([len(links), int(value[0]), value[1], int(number), place, "*"])
            else:
                given["widget"] = {"name": name}
                values.append(value)
            inputs.append(given)
        outputs = [{"name": "", "type": "*", "links": []} for _ in range(3)]
        placed = {"id": int(number), "type": one["class_type"], "mode": states.get(f"n{number}", 0)}
        nodes.append({**placed, "inputs": inputs, "outputs": outputs, "widgets_values": values})
    return {"nodes": nodes, "links": links}


def template(graph: dict[str, Any], **others: Any) -> dict[str, Any]:  # noqa: ANN401 - whatever the page has
    """A template as the gallery has it, with its graph for the stand-in of comfy-cli."""
    states = {name: others.pop(name) for name in [*others] if re.fullmatch(r"n\d+", name)}
    made = page(graph, **states)
    made["nodes"].append({"id": 99, "type": "MarkdownNote", "widgets_values": ["Words about the model"]})
    return {**made, "graph": {n: one for n, one in graph.items() if f"n{n}" not in states}, **others}


class ComfyUI:
    """The jobs of a stand-in ComfyUI, and what becomes of them."""

    def __init__(self, engine: Engine, **templates: dict[str, Any]) -> None:
        self.engine = engine
        self.templates = {"paint": template(PAINT), "edit": template(EDIT)} | templates
        self.running: list[str] = []
        self.waiting: list[str] = []
        self.held = False
        """Whether a job runs until it is stopped."""
        self.status = "success"
        self.orders: list[dict[str, Any]] = []
        self.uploads: list[dict[str, Any]] = []
        self.said: list[str] = []
        """What the nodes that show a text say."""
        self.file = PICTURE
        engine.answers |= {
            "/templates/index.json": [
                {"type": "image", "templates": [{"name": name} for name in self.templates]},
                {"type": "llm", "templates": [{"name": "chat"}]},
            ],
            **{f"/templates/{name}.json": content for name, content in self.templates.items()},
            "/object_info": INFOS,
            "/models": ["checkpoints"],
            "/models/checkpoints": ["painter.safetensors"],
            "/system_stats": {"system": {}, "devices": []},
            "/queue": self.queue,
            "/prompt": self.order,
            "/interrupt": self.interrupt,
            "/history": self.forget,
            "/upload/image": self.keep,
            "/view": lambda _: self.file,
            "/free": {},
        }

    def save(self, **workflows: object) -> None:
        """Let the user have saved these workflows."""
        self.engine.answers["/userdata"] = [f"{name}.json" for name in workflows]
        for name, content in workflows.items():
            self.engine.answers[f"/userdata/{quote(f'workflows/{name}.json', safe='')}"] = content

    def queue(self, body: dict[str, Any] | None) -> object:
        if body:
            self.waiting = [job for job in self.waiting if job not in body["delete"]]
        parts = {"queue_running": self.running, "queue_pending": self.waiting}
        return {part: [[number, job] for number, job in enumerate(jobs)] for part, jobs in parts.items()}

    def order(self, body: dict[str, Any]) -> object:
        self.orders.append(body)
        job = body["prompt_id"]
        self.engine.answers[f"/history/{job}"] = {}
        if self.running:
            self.waiting.append(job)
        elif self.held:
            self.running.append(job)
        else:
            self.end(job, body["prompt"])
        return {"prompt_id": job}

    def end(self, job: str, graph: dict[str, Any]) -> None:
        file = {"filename": "made.png", "subfolder": "", "type": "temp"}
        told = {
            "PreviewImage": {"images": [file]},
            "PreviewAudio": {"audio": [file | {"filename": "made.flac"}]},
            "VideoTrim": {"images": [file | {"filename": "made.mp4"}], "animated": [True]},
            "Preview3DAdvanced": {"3d": [file | {"filename": "made.glb"}], "camera_info": [None]},
            "PreviewAny": {"text": self.said},
        }
        types = {number: one["class_type"] for number, one in graph.items()}
        outputs = {number: told[name] for number, name in types.items() if name in told}
        past = {"status": {"status_str": self.status}, "outputs": outputs}
        self.engine.answers[f"/history/{job}"] = {job: past}

    def interrupt(self, body: dict[str, Any]) -> object:
        self.running = [job for job in self.running if job != body["prompt_id"]]
        return {}

    def forget(self, body: dict[str, Any]) -> object:
        for job in body["delete"]:
            self.engine.answers[f"/history/{job}"] = {}
        return {}

    def keep(self, form: dict[str, Any]) -> object:
        self.uploads.append(form)
        return {"name": form["filename"], "subfolder": form["subfolder"], "type": form["type"]}


def install_comfy_cli() -> Path:
    """Put the stand-in where the app looks for comfy-cli; gives the folder in which it notes each call."""
    venv.create(COMFY_CLI.folder, with_pip=False)
    [packages] = COMFY_CLI.folder.glob("[Ll]ib/**/site-packages")
    (packages / "comfy_cli.py").write_text(COMFY_CLI_MODULE, encoding="utf-8")
    COMFY_CLI.mark.write_text(COMFY_CLI.made_from, encoding="utf-8")
    return packages / "noted"


def noted(folder: Path) -> list[dict[str, Any]]:
    """Each call of comfy-cli: its arguments, its surroundings and the template."""
    return [json.loads(note.read_text(encoding="utf-8")) for note in sorted(folder.glob("*.json"))]
