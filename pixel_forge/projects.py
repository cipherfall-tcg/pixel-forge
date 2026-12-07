"""Portable workspace archives with embedded assets and atomic writes."""

import json
import os
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from .model import Comparison, Node, Workspace

SCHEMA = 3
MAX_BYTES = 3 * 1024 * 1024 * 1024


def portable_name(name):
    name = re.sub(r'[<>:"/\\|?*]', "_", name).rstrip(". ")
    if re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", Path(name).stem, re.I):
        name = "image-" + name
    return name


def comparison_state(review):
    if review is None:
        return None
    return dict(
        champion=review.champion,
        queue=review.queue,
        shortlist=list(review.shortlist),
        history=[[c, q, list(s), list(w), list(d)] for c, q, s, w, d in review.history],
        pool=review.pool,
        exhaustive=review.exhaustive,
        wins=list(review.wins),
        deferred=list(review.deferred),
    )


def restore_comparison(data, nodes):
    if data is None:
        return None
    if data["champion"] not in nodes:
        raise ValueError("Invalid comparison champion")
    result = Comparison(
        data["champion"], [n for n in data["queue"] if n in nodes], exhaustive=data["exhaustive"]
    )
    result.pool = [n for n in data["pool"] if n in nodes]
    result.shortlist = set(data["shortlist"]) & nodes.keys()
    result.wins = set(data["wins"]) & nodes.keys()
    result.deferred = set(data["deferred"]) & nodes.keys()
    result.history = [
        (
            c,
            [n for n in q if n in nodes],
            set(s) & nodes.keys(),
            set(w) & nodes.keys(),
            set(d) & nodes.keys(),
        )
        for c, q, s, w, d in data["history"]
        if c in nodes
    ]
    return result


def save_project(path, workspaces, active, settings):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".pixel-forge-project-", dir=path.parent)
    os.close(handle)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            serial = 0
            total = 0

            def asset(data, suffix=".bin"):
                nonlocal serial, total
                serial += 1
                total += len(data)
                if total > MAX_BYTES:
                    raise ValueError("Project exceeds the 3 GiB limit")
                name = f"assets/{serial}{suffix}"
                archive.writestr(name, data)
                return name

            def stash(value):
                if isinstance(value, bytes):
                    return {"$asset": asset(value)}
                if isinstance(value, dict):
                    return {k: stash(v) for k, v in value.items()}
                if isinstance(value, (tuple, list)):
                    return [stash(v) for v in value]
                return value

            documents = []
            for workspace in workspaces:
                session = workspace.session
                if not session.nodes:
                    continue
                nodes = []
                for node in session.nodes.values():
                    nodes.append(
                        dict(
                            id=node.id,
                            label=node.label,
                            size=node.size,
                            parent=node.parent,
                            method=node.method,
                            params=node.params,
                            name=portable_name(node.path.name),
                            asset=asset(node.path.read_bytes(), node.path.suffix),
                            preview=asset(node.preview.read_bytes(), ".png")
                            if node.preview and node.preview.is_file()
                            else None,
                        )
                    )
                reviews = [
                    dict(key=[key[0], list(key[1])], review=comparison_state(review))
                    for key, review in session.comparisons.items()
                ]
                documents.append(
                    dict(
                        id=workspace.id,
                        source=workspace.source.name if workspace.source else "image.png",
                        nodes=nodes,
                        input=session.input,
                        selected=session.selected,
                        rounds=session.rounds,
                        cache=session.cache,
                        shortlist=list(session.shortlist),
                        chosen=workspace.chosen,
                        exported=list(workspace.exported),
                        comparison=comparison_state(workspace.comparison),
                        comparison_is_review=workspace.comparison is workspace.review,
                        review=comparison_state(workspace.review),
                        reviews=reviews,
                        review_key=workspace.review_key,
                        baseline=list(workspace.comparison_baseline),
                        swapped=workspace.swapped,
                        round_results=workspace.round_results,
                        round_input=workspace.round_input,
                        shortlist_only=workspace.shortlist_only,
                        checked=getattr(workspace, "checked", True),
                        drafts=stash(workspace.editor_drafts),
                        layer_documents=stash(workspace.layer_documents),
                    )
                )
            manifest = dict(
                format="pixel-forge",
                schema=SCHEMA,
                active=active,
                settings=settings,
                documents=documents,
            )
            data = json.dumps(manifest).encode()
            if total + len(data) > MAX_BYTES:
                raise ValueError("Project exceeds the 3 GiB limit")
            if len(data) > 16 * 1024 * 1024:
                raise ValueError("Project manifest exceeds 16 MiB")
            archive.writestr("project.json", data)
        with open(temporary, "rb+") as source:
            os.fsync(source.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def load_project(path):
    created = []
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            names = [e.filename for e in entries]
            name_set = set(names)
            if (
                len(entries) > 50000
                or len(names) != len(set(names))
                or sum(e.file_size for e in entries) > MAX_BYTES
            ):
                raise ValueError("Project archive is too large or has duplicate entries")
            for entry in entries:
                name = PurePosixPath(entry.filename)
                if (
                    name.is_absolute()
                    or ".." in name.parts
                    or "\\" in entry.filename
                    or ":" in entry.filename
                ):
                    raise ValueError("Unsafe project path")
                if entry.file_size < 0 or (entry.external_attr >> 16) & 0o170000 not in (
                    0,
                    0o100000,
                    0o040000,
                ):
                    raise ValueError("Unsupported project archive entry")
            if archive.getinfo("project.json").file_size > 16 * 1024 * 1024:
                raise ValueError("Project manifest too large")
            data = json.loads(archive.read("project.json"))
            if data.get("format") != "pixel-forge" or data.get("schema") not in (1, 2, SCHEMA):
                raise ValueError("Unsupported project format/version")

            def read(name):
                if (
                    not isinstance(name, str)
                    or not name.startswith("assets/")
                    or name not in name_set
                ):
                    raise ValueError("Missing project asset")
                return archive.read(name)

            def restore(value):
                if isinstance(value, dict):
                    if set(value) == {"$asset"}:
                        return read(value["$asset"])
                    return {k: restore(v) for k, v in value.items()}
                if isinstance(value, list):
                    return [restore(v) for v in value]
                return value

            from .edit_document import EditDocument
            from .editing import check_size

            for item in data["documents"]:
                workspace = Workspace()
                created.append(workspace)
                if (
                    not isinstance(item["id"], str)
                    or not item["id"]
                    or any(w.id == item["id"] for w in created[:-1])
                ):
                    raise ValueError("Duplicate/invalid document identifier")
                workspace.id = item["id"]
                nodes = workspace.session.nodes
                for index, n in enumerate(item["nodes"]):
                    check_size(n["size"], 128)
                    if not all(
                        isinstance(n[k], str) for k in ("id", "label", "method", "name")
                    ) or not isinstance(n["params"], dict):
                        raise ValueError("Invalid node metadata")
                    if n["id"] in nodes:
                        raise ValueError("Duplicate node identifier")
                    name = Path(n["name"]).name
                    if "\\" in name or ":" in name:
                        raise ValueError("Invalid cross-platform filename")
                    if name != n["name"] or Path(name).suffix.lower() not in (
                        ".png",
                        ".jpg",
                        ".jpeg",
                        ".svg",
                    ):
                        raise ValueError("Invalid image asset name")
                    folder = Path(workspace.temp.name) / str(index)
                    folder.mkdir()
                    target = folder / name
                    target.write_bytes(read(n["asset"]))
                    if target.suffix.lower() == ".svg":
                        import xml.etree.ElementTree as ET

                        root = ET.fromstring(target.read_bytes())
                        actual = tuple(round(float(root.attrib[k])) for k in ("width", "height"))
                        check_size(actual, 128)
                    else:
                        from PIL import Image

                        with Image.open(target) as asset_image:
                            check_size(asset_image.size, 128)
                            actual = asset_image.size
                            if target.suffix.lower() in (
                                ".jpg",
                                ".jpeg",
                            ) and asset_image.getexif().get(274) in (5, 6, 7, 8):
                                actual = actual[::-1]
                    if tuple(n["size"]) != actual:
                        raise ValueError("Project image dimensions do not match its asset")
                    preview = None
                    if n["preview"]:
                        preview_folder = folder / ".preview"
                        preview_folder.mkdir()
                        preview = preview_folder / "preview.png"
                        preview.write_bytes(read(n["preview"]))
                        from PIL import Image

                        with Image.open(preview) as thumbnail:
                            if max(thumbnail.size) > 1024:
                                raise ValueError("Project thumbnail is too large")
                    nodes[n["id"]] = Node(
                        target,
                        n["label"],
                        tuple(n["size"]),
                        parent=n["parent"],
                        method=n["method"],
                        params=n["params"],
                        id=n["id"],
                        preview=preview,
                    )
                if not nodes or item["input"] not in nodes or item["selected"] not in nodes:
                    raise ValueError("Project has invalid image references")
                # Reject cycles and missing ancestors before displaying recipes/tree nodes.
                for node in nodes.values():
                    seen = set()
                    cursor = node
                    while cursor:
                        if cursor.id in seen:
                            raise ValueError("Cyclic history")
                        seen.add(cursor.id)
                        if cursor.parent and cursor.parent not in nodes:
                            raise ValueError("Missing ancestor")
                        cursor = nodes.get(cursor.parent)
                session = workspace.session
                session.input = item["input"]
                session.selected = item["selected"]
                session.rounds = {
                    k: [n for n in values if n in nodes]
                    for k, values in item["rounds"].items()
                    if k in nodes
                }
                session.cache = {k: v for k, v in item["cache"].items() if v in nodes}
                session.shortlist = set(item["shortlist"]) & nodes.keys()
                session.comparisons = {
                    (r["key"][0], tuple(r["key"][1])): restore_comparison(r["review"], nodes)
                    for r in item.get("reviews", [])
                }
                workspace.source = next(iter(nodes.values())).path
                workspace.chosen = item["chosen"] if item["chosen"] in nodes else None
                workspace.exported = set(item["exported"]) & nodes.keys()
                workspace.comparison = restore_comparison(item["comparison"], nodes)
                workspace.review = restore_comparison(item["review"], nodes)
                key = item.get("review_key")
                workspace.review_key = (key[0], tuple(key[1])) if key else None
                if workspace.review_key in session.comparisons:
                    workspace.review = session.comparisons[workspace.review_key]
                if item.get("comparison_is_review"):
                    workspace.comparison = workspace.review
                workspace.comparison_baseline = set(item["baseline"]) & nodes.keys()
                workspace.swapped = bool(item["swapped"])
                workspace.round_results = [n for n in item["round_results"] if n in nodes]
                workspace.round_input = (
                    item["round_input"] if item["round_input"] in nodes else session.input
                )
                workspace.shortlist_only = bool(item["shortlist_only"])
                workspace.checked = bool(item.get("checked", True))
                workspace.editor_drafts = restore(item.get("drafts", {}))
                for key, draft in workspace.editor_drafts.items():
                    if key not in nodes:
                        raise ValueError("Invalid editor draft source")
                    EditDocument.restore(draft)
                workspace.layer_documents = restore(item.get("layer_documents", {}))
                if not isinstance(workspace.layer_documents, dict):
                    raise ValueError("Invalid text layer documents")
                for key, document in workspace.layer_documents.items():
                    if key not in nodes:
                        raise ValueError("Invalid text layer source")
                    EditDocument.restore(document)
                workspace.status = "Project restored"
                workspace.review_paused = True
            settings = data.get("settings", {})
            if not isinstance(settings, dict):
                raise ValueError("Invalid project settings")
            if "print_settings" in settings:
                from .printing import PrintSpec

                PrintSpec.from_dict(settings["print_settings"])
            import math

            factor = float(settings.get("factor", 4))
            if not math.isfinite(factor) or not 0.1 <= factor <= 16:
                raise ValueError("Invalid project scale")
            if not 1 <= int(settings.get("limit", 16)) <= 128:
                raise ValueError("Invalid project megapixel limit")
            if settings.get("preset", "detail") not in ("detail", "soft"):
                raise ValueError("Invalid trace preset")
            methods = settings.get("methods", [])
            if not isinstance(methods, list) or not all(isinstance(m, str) for m in methods):
                raise ValueError("Invalid effect selection")
            if settings.get("background", "Black") not in (
                "Black",
                "White",
                "Gray",
                "Checkerboard",
            ):
                raise ValueError("Invalid preview background")
            active = data.get("active")
            if active not in [w.id for w in created]:
                active = created[0].id if created else None
            return created, active, data.get("settings", {})
    except Exception:
        for workspace in created:
            workspace.temp.cleanup()
        raise
