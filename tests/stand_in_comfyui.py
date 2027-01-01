"""A stand-in for ComfyUI with image models, and one for comfy-cli, which turns their templates into graphs.

Each template has its graph beside its nodes, and the stand-in for comfy-cli only hands that out. It notes
what it was given, so that a test can see that no prompt and no key was among it.
"""

import json
import venv
from pathlib import Path
from typing import Any

from stand_in_engine import Engine

from octoductai.providers.comfyui.comfy_cli import COMFY_CLI

PNG = b"\x89PNG\r\n\x1a\n"
PICTURE = PNG + b"\0\0\0\x04IDATdata\0\0\0\0" + b"\0\0\0\0IEND\0\0\0\0"
JOB = ["ahead"]

COMFY_CLI_MODULE = """
import json, os, pathlib, sys
given = pathlib.Path("template.json")
template = json.loads(given.read_text(encoding="utf-8")) if given.exists() else {}
noted = pathlib.Path(__file__).with_name("noted.jsonl")
here = {"arguments": sys.argv[1:], "env": dict(os.environ), "template": template}
with noted.open("a", encoding="utf-8") as file:
    file.write(json.dumps(here) + "\\n")
if "validate" in sys.argv:
    data = {"spends_credits": template.get("paid", False), "partner_nodes": []}
    print(json.dumps({"ok": True, "data": data}))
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


def template(graph: dict[str, Any], file: str = "painter.safetensors", **others: object) -> dict[str, Any]:
    """A template as the gallery has it, with its graph for the stand-in of comfy-cli."""
    nodes = [{"type": one["class_type"], "widgets_values": []} for one in graph.values()]
    nodes.append({"type": "MarkdownNote", "widgets_values": ["Words about the model"]})
    nodes[0]["properties"] = {"models": [{"name": file}]}
    return {"nodes": nodes, "graph": graph, **others}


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
        self.image = PICTURE
        engine.answers |= {
            "/templates/index.json": [
                {"type": "image", "templates": [{"name": name} for name in self.templates]},
                {"type": "video", "templates": [{"name": "film"}]},
            ],
            **{f"/templates/{name}.json": content for name, content in self.templates.items()},
            "/object_info": INFOS,
            "/models": ["checkpoints"],
            "/models/checkpoints": ["folder\\painter.safetensors"],
            "/system_stats": {"system": {}, "devices": []},
            "/queue": self.queue,
            "/prompt": self.order,
            "/interrupt": self.interrupt,
            "/history": self.forget,
            "/upload/image": self.keep,
            "/view": lambda _: self.image,
            "/free": {},
        }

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
        ends = [number for number, one in graph.items() if one["class_type"] == "PreviewImage"]
        outputs = {number: {"images": [file]} for number in ends}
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
        return {"name": form["filename"], "subfolder": "", "type": form["type"]}


def install_comfy_cli() -> Path:
    """Put the stand-in where the app looks for comfy-cli; gives the file in which it notes each call."""
    venv.create(COMFY_CLI.folder, with_pip=False)
    [packages] = COMFY_CLI.folder.glob("[Ll]ib/**/site-packages")
    (packages / "comfy_cli.py").write_text(COMFY_CLI_MODULE, encoding="utf-8")
    COMFY_CLI.mark.write_text(COMFY_CLI.made_from, encoding="utf-8")
    return packages / "noted.jsonl"


def noted(file: Path) -> list[dict[str, Any]]:
    """Each call of comfy-cli: its arguments, its surroundings and the template."""
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
