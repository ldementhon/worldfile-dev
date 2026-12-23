#!/usr/bin/env python3
"""Check the static release or a local Worldfile manifest."""
import argparse
import datetime
import json
import math
import re
import struct
import sys
from fnmatch import fnmatchcase
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

SITE = Path(__file__).resolve().parents[1] / "site"
ORIGIN = "https://worldfile.dev"
# Pages serves clean URLs. Local http.server previews need the real filenames.
PAGES = {"/": "/index.html", "/specification": "/specification.html", "/examples": "/examples.html", "/why": "/why.html"}
SCHEMA = "/schema/v0.1.json"
PRANCE = "/schema/party.prance.json"
AGENT = "Worldfile-Release-Check/0.1.0 (+https://github.com/ldementhon/worldfile-dev)"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key")
    return result


def reject_constant(value):
    raise ValueError(f"Invalid JSON number {value}")


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys, parse_constant=reject_constant)


# This offline check implements only the keywords used by this release.
# When installed, jsonschema independently checks the schema and the manifests.
def validate(value, rule, root, path):
    if type(rule) is bool:
        require(rule, f"{path} not allowed")
        return
    if "$ref" in rule:
        validate(value, root["$defs"][rule["$ref"].split("/")[-1]], root, path)
    number = type(value) in (int, float) and math.isfinite(value)
    types = {
        "boolean": type(value) is bool,
        "string": isinstance(value, str),
        "number": number,
        "integer": number and int(value) == value,
        "array": isinstance(value, list),
        "object": isinstance(value, dict),
    }
    if "type" in rule:
        require(types[rule["type"]], f"{path} must be a {rule['type']}")
    if "const" in rule:
        require(value == rule["const"] and type(value) is type(rule["const"]), f"{path} must equal {rule['const']!r}")
    if "enum" in rule:
        require(value in rule["enum"], f"{path} must be one of {rule['enum']}")
    if types["object"]:
        require(len(value) >= rule.get("minProperties", 0), f"{path} too few entries")
        if "propertyNames" in rule:
            for key in value:
                validate(key, rule["propertyNames"], root, path + "." + key)
        fields = rule.get("properties", {})
        required = set(rule.get("required", []))
        for key, names in rule.get("dependentRequired", {}).items():
            if key in value:
                required.update(names)
        require(not required - value.keys(), f"{path} missing {sorted(required - value.keys())}")
        if rule.get("additionalProperties") is False:
            require(not value.keys() - fields.keys(), f"{path} unknown keys {sorted(value.keys() - fields.keys())}")
        elif isinstance(rule.get("additionalProperties"), dict):
            for key in value.keys() - fields.keys():
                validate(value[key], rule["additionalProperties"], root, path + "." + key)
        for key in value.keys() & fields.keys():
            validate(value[key], fields[key], root, path + "." + key)
        if "if" in rule:
            try:
                validate(value, rule["if"], root, path)
            except ValueError:
                branch = "else"
            else:
                branch = "then"
            validate(value, rule[branch], root, path)
    elif types["array"]:
        require(rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", math.inf), f"{path} wrong item count")
        if rule.get("uniqueItems"):
            require(len({json.dumps(x, sort_keys=True) for x in value}) == len(value), f"{path} duplicate item")
        if "items" in rule:
            for index, item in enumerate(value):
                validate(item, rule["items"], root, f"{path}[{index}]")
    elif types["string"]:
        require(rule.get("minLength", 0) <= len(value) <= rule.get("maxLength", math.inf), f"{path} wrong length")
        if "pattern" in rule:
            require(re.fullmatch(rule["pattern"], value), f"{path} invalid format")
        if rule.get("format") == "date":
            datetime.date.fromisoformat(value)
        if rule.get("format") == "uri":
            url = urlsplit(value)
            require(url.hostname and {"claim", "asset"}.isdisjoint(parse_qs(url.query, keep_blank_values=True)), f"{path} invalid public URL")
    elif number:
        require(rule.get("minimum", -math.inf) <= value <= rule.get("maximum", math.inf), f"{path} out of range")
        require(value > rule.get("exclusiveMinimum", -math.inf), f"{path} below minimum")


def manifest(doc, schema, name):
    validate(doc, schema, schema, name)
    for key, spec in doc["assets"].items():
        path = f"{name}.assets.{key}"
        bounds = spec.get("bounds_m", {})
        for axis in ("width_x", "height_y", "depth_z"):
            require(bounds.get("min_" + axis, 0) <= bounds.get("max_" + axis, math.inf),
                    f"{path} reversed {axis} bounds")
        animations = spec.get("animations", {})
        clips = animations.get("supported_clips", [])
        require(len({clip["name"] for clip in clips}) == len(clips), f"{path} duplicate clip name")
        require(sum(clip["required"] for clip in clips) <= animations.get("max_clips", 0),
                f"{path} required clips exceed maximum")
        for clip in clips:
            require(clip["min_duration_s"] <= clip["max_duration_s"], f"{path} reversed clip durations")


def contract_cases(village, schema, validator):
    # Exercise shapes that the four published examples do not cover. Keep
    # the offline keyword checker and Draft 2020-12 in agreement.
    def check(doc, valid, label):
        try:
            manifest(doc, schema, label)
        except ValueError:
            if valid:
                raise
        else:
            require(valid, f"Schema accepted {label}")
        if validator is not None:
            require(validator.is_valid(doc) == valid, f"jsonschema disagrees on {label}")

    def single(asset):
        return dict(village, assets={"trail-lamp": asset})

    lamp = village["assets"]["garden_furniture"]
    doc = single(lamp)
    url = "https://example.org/validate?slot=tomorrow"
    check(doc, True, "prop-only discovery")
    check(dict(doc, endpoints={"validate": url}), True, "validation only")
    check(dict(doc, extensions={"example.org": {"guide": "Village"}}), True, "unknown namespace")
    check(single({"kind": "other", "budgets": lamp["budgets"]}), True, "minimal other asset")
    for label, field in [
        ("empty asset map", {"assets": {}}),
        ("bad asset ID", {"assets": {"Trail Lamp": lamp}}),
        ("unscoped extension", {"extensions": {"show": {}}}),
        ("upload without validation", {"endpoints": {"upload": url}}),
        ("preset selector", {"endpoints": {"validate": url + "&asset=handheld"}}),
        ("public claim", {"endpoints": {"validate": url + "&claim=example"}}),
        ("root show", {"show": {}}),
        ("renderer in art guidance", {"world": dict(doc["world"], style={"texture_filtering": "nearest"})}),
    ]:
        check(dict(doc, **field), False, label)
    for label, change in [
        ("missing pixel cap", {"budgets": {k: v for k, v in lamp["budgets"].items() if k != "max_total_texture_pixels"}}),
        ("unknown kind", {"kind": "furniture"}),
        ("technical override", {"technical": doc["technical"]}),
        ("incomplete floor", {"placement": {"type": "floor", "ground_min_y": 0}}),
        ("grounded free placement", {"placement": {"type": "free", "ground_tolerance_m": 0}}),
        ("unsupported placement", {"placement": {"type": "wall"}}),
    ]:
        check(single(dict(lamp, **change)), False, label)


def check_manifest(doc, schemas, extra, name):
    manifest(doc, schemas[SCHEMA], name)
    extension = doc.get("extensions", {}).get("party.prance")
    if extension is not None:
        validate(extension, schemas[PRANCE], schemas[PRANCE], name + ".extensions.party.prance")
        if "show" in extension:
            require(extension["show"]["prompt"] == extension["runway_prompt"], f"{name} inconsistent runway prompt")
    for key, value in ((SCHEMA, doc), (PRANCE, extension)):
        if key in extra and value is not None:
            error = next(extra[key].iter_errors(value), None)
            if error:
                raise ValueError(f"{name} {key} {error.json_path} {error.message}")


def prance_profile(doc, name):
    # Our reference server publishes a full avatar profile even though the
    # generic schema also accepts static-only and non-avatar destinations.
    require(list(doc["assets"]) == ["avatar"] and doc["assets"]["avatar"]["kind"] == "avatar",
            f"{name} expected Prance Party avatar")
    spec = doc["assets"]["avatar"]
    require(set(doc["endpoints"]) == {"validate", "upload", "prompt_template"}, f"{name} missing service")
    require(all(urlsplit(url).netloc == "prance.party" for url in doc["endpoints"].values()),
            f"{name} wrong origin")
    require(spec["placement"]["type"] == "floor" and "horizontal_center_tolerance_m" in spec["placement"]
            and len(spec["bounds_m"]) == 6 and len(spec["budgets"]) == 12 and "rig" in spec
            and spec["animations"]["uploaded_clips"] == "allow", f"{name} incomplete avatar policy")
    extra = doc.get("extensions", {}).get("party.prance")
    if "daily-runway" in name:
        require(extra and "show" in extra, f"{name} missing show")
    if "ps1-surreal" in name:
        require(extra and extra.get("quirk_ritual") and extra.get("enforcement") == "enforced"
                and doc["technical"].get("texture_filtering") == "nearest", f"{name} incomplete Hex Bump profile")
    if "open-plaza" in name:
        require(all(parse_qs(urlsplit(url).query).get("world") == ["default"] for url in doc["endpoints"].values()),
                f"{name} endpoints must pin the selected profile")


def report(doc, name):
    require(doc["asset"] == "avatar", f"{name} missing avatar selection")
    stats = doc["stats"]
    counts = "bytes triangles vertices meshes primitives nodes materials bones textures maxTextureDim texturePixels"
    for key in counts.split():
        require(type(stats[key]) is int and stats[key] >= 0, f"{name} invalid {key}")
    require(isinstance(stats["clips"], list), f"{name} missing clips")
    for key in ("errors", "warnings"):
        require(isinstance(doc[key], list), f"{name} missing {key}")
        for issue in doc[key]:
            require(issue["code"] and issue["message"], f"{name} incomplete issue")
    if name == "validate-ok-200.json":
        require(doc["valid"] is True and not doc["errors"] and doc["warnings"], f"{name} expected success with warning")
        require(stats["bounds"]["minY"] == 0 and stats["clips"] == ["idle", "walk", "emote"], f"{name} wrong pose or clips")
        require(stats["emoteDurationMs"] == 1680, f"{name} wrong emote")
    else:
        require(doc["valid"] is False and doc["ok"] is False and doc["status"] == "rejected_validation", name)
        require(doc["submissionId"].startswith("sub_"), f"{name} missing submission ID")
        expected = {
            "validate-error-422.json": ("GROUNDING_OUT_OF_RANGE", -0.42, 0.05),
            "validate-triangles-422.json": ("MAX_TRIANGLES_EXCEEDED", 18420, 10000),
            "validate-texture-422.json": ("MAX_TEXTURE_DIMENSION_EXCEEDED", 2048, 1024),
        }
        error = doc["errors"][0]
        require((error["code"], error["actual"], error["limit"]) == expected[name], f"{name} wrong error")
        if error["code"] == "GROUNDING_OUT_OF_RANGE":
            require("+0.42m" in error["message"], f"{name} missing signed correction")


# These examples use indexed triangles, embedded PNGs and translation-only rest
# transforms. Check that subset directly, including the action fox's packed positions.
FOXES = {
    "fox": (1534, 64),
    "fox-cel": (4478, 512),
    "fox-toy": (2320, 256),
    "fox-heroic": (5104, 512),
    "fox-voxel": (588, 64),
}


def model(name, profile, asset_id, expected):
    spec = profile["assets"][asset_id]
    raw = (SITE / "examples" / (name + ".glb")).read_bytes()
    budgets = spec["budgets"]
    require(len(raw) < 150_000 and len(raw) <= budgets["max_file_bytes"], f"{name} too large")
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", raw)
    require((magic, version, size, kind) == (b"glTF", 2, len(raw), b"JSON"), f"{name} GLB header")
    doc = json.loads(raw[20:20+length], object_pairs_hook=unique_keys, parse_constant=reject_constant)
    require(doc["asset"]["version"] == "2.0", f"{name} glTF version")
    require(set(doc.get("extensionsRequired", [])) <= set(doc.get("extensionsUsed", []))
            <= set(profile["technical"]["allowed_extensions"]), f"{name} extension")
    data = raw[28+length:]
    require(struct.unpack_from("<I4s", raw, 20+length) == (len(data), b"BIN\0"), f"{name} BIN header")
    buffer, = doc["buffers"]
    require("uri" not in buffer and 0 <= len(data) - buffer["byteLength"] <= 3, f"{name} external or bad buffer")

    def view(index):
        item = doc["bufferViews"][index]
        start = item.get("byteOffset", 0)
        end = start + item["byteLength"]
        require(item["buffer"] == 0 and 0 <= start < end <= buffer["byteLength"], f"{name} buffer view")
        return memoryview(data)[start:end]

    arrays = []
    for acc in doc["accessors"]:
        count = acc["count"]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
        fmt = struct.Struct("<" + {5120: "b", 5122: "h", 5123: "H", 5126: "f"}[acc["componentType"]] * width)
        index = acc["bufferView"]
        stride = doc["bufferViews"][index].get("byteStride", fmt.size)
        start = acc.get("byteOffset", 0)
        buf = view(index)
        require(count > 0 and stride >= fmt.size and start >= 0, f"{name} bad accessor")
        values = [fmt.unpack_from(buf, start + i * stride) for i in range(count)]
        require(all(math.isfinite(v) for row in values for v in row), f"{name} nonfinite data")
        if acc.get("normalized"):
            divisor = {5120: 127, 5122: 32767, 5123: 65535}[acc["componentType"]]
            values = [tuple(max(-1, v / divisor) for v in row) for row in values]
        arrays.append(values)

    edges = []
    for image in doc["images"]:
        png = view(image["bufferView"])
        require("uri" not in image and image["mimeType"] == "image/png", f"{name} external image")
        require(png[:8] == b"\x89PNG\r\n\x1a\n" and png[-8:-4] == b"IEND", f"{name} bad PNG")
        width, height = struct.unpack_from(">II", png, 16)
        require(0 < width == height <= budgets["max_texture_dimension"], f"{name} texture size")
        edges.append(width)
    require(sum(n*n for n in edges) <= budgets["max_total_texture_pixels"], f"{name} texture budget")
    require(len(edges) == len(doc["textures"]) <= budgets.get("max_textures", math.inf), f"{name} texture count")

    def translate(point, offset):
        require(len(point) == len(offset) == 3, f"{name} expected 3D positions and offsets")
        return tuple(map(sum, zip(point, offset)))

    vertices, seen = [], set()
    triangles = primitives = 0
    for key in ("nodes", "meshes", "materials"):
        require(len(doc[key]) <= budgets.get("max_" + key, math.inf), f"{name} too many {key}")
    for material in doc["materials"]:
        factor = material.get("emissiveFactor", [0, 0, 0])
        require(all(0 <= v <= budgets.get("max_emissive_factor", math.inf) for v in factor),
                f"{name} emission out of bounds")
    root, = doc["scenes"][doc.get("scene", 0)]["nodes"]
    pending = [(root, (0, 0, 0))]
    while pending:
        index, parent = pending.pop()
        node = doc["nodes"][index]
        require(index not in seen and not {"matrix", "rotation", "scale", "skin"} & node.keys(),
                f"{name} unexpected rest transform or hierarchy")
        seen.add(index)
        offset = translate(parent, node.get("translation", (0, 0, 0)))
        require(all(math.isfinite(v) for v in offset), f"{name} nonfinite translation")
        pending.extend((child, offset) for child in node.get("children", []))
        if "mesh" not in node:
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            positions = arrays[prim["attributes"]["POSITION"]]
            indices = arrays[prim["indices"]]
            require(prim.get("mode", 4) == 4 and len(indices) % 3 == 0, f"{name} bad triangles")
            require(all(0 <= i < len(positions) for i, in indices), f"{name} bad index")
            vertices.extend(translate(v, offset) for v in positions)
            triangles += len(indices) // 3
            primitives += 1
    require(len(seen) == len(doc["nodes"]), f"{name} disconnected hierarchy")
    require(len(vertices) <= budgets.get("max_vertices", math.inf) and primitives <= budgets.get("max_primitives", math.inf),
            f"{name} mesh budget")
    require(triangles <= budgets["max_triangles"] and (triangles, max(edges)) == expected,
            f"{name} published stats differ from the GLB")
    bounds = spec["bounds_m"]
    axes = spec["placement"]
    for key, coords in zip(("width_x", "height_y", "depth_z"), zip(*vertices)):
        low, high = min(coords), max(coords)
        require(bounds.get("min_" + key, 0) <= high - low <= bounds.get("max_" + key, math.inf), f"{name} {key} out of bounds")
        if key == "height_y":
            if asset_id == "garden_furniture":
                require(round(high - low, 2) == 1.14 and len(edges) == 1, f"{name} published example changed")
            require(abs(low - axes["ground_min_y"]) <= axes["ground_tolerance_m"], f"{name} grounding")
        else:
            require(abs(low + high) / 2 <= axes["horizontal_center_tolerance_m"], f"{name} centering")

    if spec.get("animations", {}).get("uploaded_clips", "strip") == "strip":
        require(not doc.get("animations"), f"{name} static export has animations")
        return
    walk, = [clip for clip in doc["animations"] if clip["name"] == "walk"]
    require(walk["channels"], f"{name} missing motion")
    for channel in walk["channels"]:
        target = channel["target"]
        sampler = walk["samplers"][channel["sampler"]]
        times = [t for t, in arrays[sampler["input"]]]
        keys = arrays[sampler["output"]]
        require(target["node"] in seen and len(times) == len(keys) and times[0] == 0 and
                all(a < b for a, b in zip(times, times[1:])) and .5 <= times[-1] <= 1.5, f"{name} walk keys")
        require(math.dist(keys[0], keys[-1]) < 1e-6, f"{name} walk does not loop")
        if target["node"] == root and target["path"] == "translation":
            require(all(x == z == 0 for x, y, z in keys), f"{name} walk travels horizontally")
        if target["path"] == "rotation":
            require(all(abs(math.hypot(*q) - 1) < .001 for q in keys), f"{name} invalid rotation")


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.name = file.name
        self.ids, self.links, self.downloads = set(), [], []
        self.navigation, self.chapters, self.copies = [], [], set()
        self.in_navigation = self.in_chapters = False
        self.in_fixtures = self.fixture_table = False
        self.in_example, self.example = False, ""
        self.models, self.model = [], None
        self.canonical = None
        self.feed(file.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        ident = attrs.get("id")
        if ident is not None:
            require(ident and ident not in self.ids, f"{self.name} duplicate or empty id {ident!r}")
            self.ids.add(ident)
        if tag == "nav":
            self.in_navigation = ident == "navigation"
        if tag == "ol":
            self.in_chapters = ident == "chapter-links"
        if tag == "section":
            self.in_fixtures = ident == "fixtures"
        if tag == "table":
            self.fixture_table = self.in_fixtures
        if tag == "code":
            self.in_example = ident == "example-code"
        if tag == "button" and "data-models" in attrs:
            self.models.extend(attrs["data-models"].split())
        if tag == "button" and "data-copy" in attrs:
            self.copies.add(attrs["data-copy"])

        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
            return
        for key in ("href", "src", "data-model"):
            if key in attrs:
                ref = attrs[key]
                require(ref, f"{self.name} empty {key}")
                url = urlsplit(ref)
                if url.netloc:
                    require(tag == "a" and url.hostname != urlsplit(ORIGIN).hostname,
                            f"{self.name} needs a relative local path: {ref}")
                else:
                    require(".." not in Path(unquote(url.path)).parts, f"{self.name} path leaves site: {ref}")
                self.links.append(ref)
        for key in ("aria-controls", "aria-labelledby", "aria-describedby", "data-copy", "for"):
            self.links.extend("#" + x for x in attrs.get(key, "").split())
        if attrs.get("property") in ("og:image", "og:url"):
            self.links.append(attrs["content"])

        if tag == "a":
            href = attrs["href"]
            if self.in_navigation:
                self.navigation.append((href, attrs.get("aria-current")))
            if self.in_chapters:
                self.chapters.append(href)
            path = unquote(urlsplit(href).path)
            if path.endswith(".glb"):
                require("download" in attrs, f"{self.name} links to a model outside the download table: {href}")
            if self.name == "index.html":
                require(not path.endswith(".json"), f"Home links to {href}")
            if self.name == "specification.html":
                require(not path.startswith("examples/"), f"Specification links to fixture {href}")
        if "download" in attrs:
            require(tag == "a" and (self.name == "specification.html" or
                    (self.name == "examples.html" and self.fixture_table)), f"{self.name} misplaced download")
            self.downloads.append(attrs["href"])
        if "data-model" in attrs or "data-texture" in attrs:
            require(self.name == "index.html" and tag == "button" and attrs.get("type") == "button"
                    and "href" not in attrs and attrs.get("aria-controls") == "fox-info",
                    "Expected a showcase inspection button")
            self.model = (attrs["data-model"], attrs["data-texture"])

    def handle_data(self, text):
        require("—" not in text, f"{self.name} contains an em dash")
        if self.in_example:
            self.example += text
        if self.model and text.endswith(" tris"):
            self.models.append((*self.model, text))

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_navigation = False
        elif tag == "ol":
            self.in_chapters = False
        elif tag == "section":
            self.in_fixtures = False
        elif tag == "table":
            self.fixture_table = False
        elif tag == "code":
            self.in_example = False
        elif tag == "button":
            self.model = None


def check_pages(pages, schemas, extra, docs):
    for route, file in PAGES.items():
        page = pages[file]
        require(page.canonical == ORIGIN + route, f"{file} incorrect canonical URL")
        navigation = [(dest[1:], "page" if dest == file else None) for dest in PAGES.values()]
        require(page.navigation == navigation, f"{file} check navigation and aria-current")
        paths = {urlsplit(link).path for link in page.links}
        require({"styles.css", "app.js"} <= paths, f"{file} missing shared assets")
        has_showcase = "showcase.js" in paths
        require(has_showcase == (file in ("/index.html", "/why.html")), f"{file} wrong showcase scripts")

    home = pages["/index.html"]
    require("example-code" in home.copies, "Missing home manifest copy button")
    snippet = json.loads(home.example, object_pairs_hook=unique_keys, parse_constant=reject_constant)
    check_manifest(snippet, schemas, extra, "index.html#example-code")
    require({"avatar", "prop"} <= {asset["kind"] for asset in snippet["assets"].values()}
            and "validate" in snippet.get("endpoints", {}), "Home must show multiple kinds and validation")
    require(len(home.models) == len(FOXES), "Missing showcase models")
    for (url, texture, label), (name, (tris, edge)) in zip(home.models, FOXES.items()):
        require(url == f"examples/{name}.glb" and label == f"{tris:,} tris" and
                texture.startswith(f"{edge} × {edge} "), f"{name} incorrect showcase caption or order")

    require(pages["/why.html"].models == [url for url, _, _ in home.models], "Incorrect essay fox models")
    spec = pages["/specification.html"]
    chapters = "discovery assets coordinates budgets animations validation uploads extensions".split()
    require(spec.chapters == ["#" + chapter for chapter in chapters] and "codes" in spec.ids,
            "Specification contents or validation codes missing")
    require(spec.downloads == [SCHEMA[1:]], "Expected one schema download on the specification")
    examples = pages["/examples.html"]
    sections = "manifests repair responses contributing prance-party quickstart fixtures".split()
    require(set(sections) <= examples.ids, "Missing example section")
    require({"manifest-code", "response-code"} <= examples.copies, "Missing JSON copy button")
    expected = {path[1:] for path in docs}
    expected.update(f"examples/{name}.glb" for name in (*FOXES, "lantern"))
    expected.update(("examples/fox-sheet.webp", "examples/prompt.txt"))
    require(sorted(examples.downloads) == sorted(expected), "Missing, duplicated or unexpected fixture download")
    print(f"Checked {len(PAGES)} pages, the home manifest and {len(expected)} fixture downloads.")


def fetch(url, **headers):
    request = Request(url, headers={"User-Agent": AGENT, **headers})
    try:
        return urlopen(request, timeout=20)
    except OSError as exc:
        raise ValueError(f"{url} failed: {exc}") from exc


def links(live, schemas, extra, docs):
    external = set()
    pages = {"/" + p.name: Page(p) for p in SITE.glob("*.html")}
    check_pages(pages, schemas, extra, docs)
    refs = [(path, link) for path, page in pages.items() for link in page.links]
    for script in SITE.glob("*.js"):
        for src in re.findall(r"""(?:\bfrom\s+|\bimport\s*\(?\s*)['"]([^'"]+)['"]""", script.read_text()):
            require(src.startswith("./"), f"{script.name} non-local module {src}")
            refs.append(("/" + script.name, src))
    refs.extend(("/styles.css", ref) for ref in re.findall(r"url\(\"([^\"]+)\"\)", (SITE / "styles.css").read_text()))
    refs.extend(("/", ref) for ref in re.findall(r"\]\(([^)]+)\)", (SITE / "llms.txt").read_text()))
    refs.extend(("/_headers", ref) for ref in re.findall(r"(?m)^  Link: <([^>]+)>", (SITE / "_headers").read_text()))
    readme = (SITE.parent / "README.md").read_text(encoding="utf-8")
    refs.extend(("/README.md", ref) for ref in re.findall(r"\]\((https://worldfile\.dev[^)]*)\)", readme))
    sitemap = ElementTree.parse(SITE / "sitemap.xml")
    locations = [node.text for node in sitemap.iterfind("{*}url/{*}loc")]
    for route in PAGES:
        require(locations.count(ORIGIN + route) == 1, f"Missing or duplicate sitemap URL for {route}")
    refs.extend(("/sitemap.xml", node.text) for node in sitemap.iterfind(".//{*}loc"))
    ElementTree.parse(SITE / "favicon.svg")
    ElementTree.parse(SITE / "fox-worlds.svg")
    for page, link in refs:
        require(link, f"{page} has an empty link")
        if page == "/404.html":
            # Pages serves this document at the missing URL, at any directory depth.
            require(link.startswith("/") and not link.startswith("//"), f"404 needs a root-relative path: {link}")
        elif page in pages or page == "/styles.css":
            require(not link.startswith("/"), f"{page} needs a relative path for local previews: {link}")
        url = urlsplit(urljoin(ORIGIN + page, link))
        require(url.scheme == "https" and url.hostname, f"Bad link {link}")
        if url.netloc != urlsplit(ORIGIN).netloc:
            if page in pages:
                external.add(url.geturl())
            continue
        path = unquote(url.path) or "/"
        # Only absolute metadata and published URLs can rely on Pages' clean routes.
        if urlsplit(link).netloc:
            path = PAGES.get(path, path)
        require((SITE / path.lstrip("/")).is_file(), f"{page} missing target {link}")
        if url.fragment:
            require(path in pages and unquote(url.fragment) in pages[path].ids, f"{page} unresolved fragment {link}")
    print(f"Checked {len(refs)} references, including HTML anchors and agent links.")
    if live:
        for url in sorted(external):
            with fetch(url) as response:
                require(response.status == 200, f"{url} returned {response.status}")
                print(f"200 {url}")


def headers():
    rules = []
    for line in (SITE / "_headers").read_text().splitlines():
        if line.startswith("/"):
            pattern = line
        elif line.strip() and not line.lstrip().startswith("#"):
            key, value = line.strip().split(": ", 1)
            rules.append((pattern, key.lower(), value))
    for route in PAGES:
        yield route, rules
    for folder in ("examples", "schema", "vendor"):
        for file in (SITE / folder).glob("*"):
            yield "/" + str(file.relative_to(SITE)), rules
    for script in SITE.glob("*.js"):
        yield "/" + script.name, rules
    yield "/fox-worlds-strip.webp", rules
    yield "/fox-worlds.svg", rules
    yield "/llms.txt", rules


def release(live):
    types = {".json": "application/json", ".txt": "text/plain", ".webp": "image/webp",
             ".glb": "model/gltf-binary", ".js": "text/javascript", ".svg": "image/svg+xml"}
    cors = ("/schema/", "/examples/", "/llms.txt")
    media = {}
    for path, rules in headers():
        fields = {}
        for pattern, key, value in rules:
            if fnmatchcase(path, pattern):
                require(key not in fields, f"{path} duplicate {key}")
                fields[key] = value
        if path in PAGES:
            require(fields.get("cache-control") == "public, max-age=0, must-revalidate, no-transform",
                    f"{path} incorrect page cache policy")
            require(fields.get("link") == '</fonts/geist.woff2>; rel=preload; as=font; type="font/woff2"; crossorigin',
                    f"{path} missing font preload")
            media[path] = "text/html"
            continue
        expected = "application/schema+json" if path.startswith("/schema/") else types[Path(path).suffix]
        media[path] = expected
        if path.startswith(cors):
            require(fields["access-control-allow-origin"] == "*", f"{path} missing CORS")
        require(fields["content-type"].split(";")[0] == expected, f"{path} wrong media type")
        if path.endswith("daily-runway.worldfile.json"):
            require(fields["cache-control"] == "no-store", f"{path} cacheable runway")
    image = (SITE / "og.png").read_bytes()
    require(image[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", image[16:24]) == (1200, 630), "Bad social card")
    lamp = (SITE / "examples/lantern.webp").read_bytes()
    require(lamp[:4] == b"RIFF" and lamp[8:16] == b"WEBPVP8X" and struct.unpack_from("<I", lamp, 4)[0] == len(lamp) - 8
            and int.from_bytes(lamp[24:27], "little") == 727 and int.from_bytes(lamp[27:30], "little") == 853,
            "Bad lantern preview")
    strip = (SITE / "fox-worlds-strip.webp").read_bytes()
    require(strip[:4] == b"RIFF" and strip[8:16] == b"WEBPVP8 " and struct.unpack_from("<I", strip, 4)[0] == len(strip) - 8
            and struct.unpack_from("<HH", strip, 26) == (2600, 580), "Bad fox strip")
    if live:
        for file in sorted(SITE.rglob("*")):
            if not file.is_file() or file.name.startswith(("_", ".")) or file.name == "404.html":
                continue
            filename = "/" + file.relative_to(SITE).as_posix()
            path = next((route for route, target in PAGES.items() if target == filename), filename)
            with fetch(ORIGIN + path, Origin="https://example.org") as response:
                require(response.status == 200 and response.read() == file.read_bytes(), f"{path} live bytes differ")
                if path in PAGES:
                    require("no-transform" in response.headers.get("Cache-Control", ""), "Missing live no-transform")
                if path in media:
                    require(response.headers.get_content_type() == media[path], f"{path} live media type")
                if path.startswith(cors):
                    require(response.headers.get("Access-Control-Allow-Origin") == "*", f"{path} live CORS")
                    if path.endswith("daily-runway.worldfile.json"):
                        require("no-store" in response.headers.get("Cache-Control", ""), f"{path} live caching")
                print(f"200 {path} ({response.headers.get_content_type()})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="verify the deployed HTTPS files and headers")
    mode.add_argument("--manifest", type=Path, metavar="FILE", help="check a local manifest without fetching its URLs")
    args = parser.parse_args()
    schemas = {path: load(SITE / path.lstrip("/")) for path in (SCHEMA, PRANCE)}
    for path, schema in schemas.items():
        require(schema["$id"] == ORIGIN + path and schema["$schema"] == "https://json-schema.org/draft/2020-12/schema",
                f"{path} bad schema IDs")
    extra = {}
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        pass
    else:
        for path, schema in schemas.items():
            Draft202012Validator.check_schema(schema)
            extra[path] = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    if args.manifest:
        doc = load(args.manifest)
        check_manifest(doc, schemas, extra, str(args.manifest))
        print(f"Valid Worldfile {doc['worldfile_version']} with asset IDs {', '.join(doc['assets'])}.")
        return

    docs = {}
    for file in SITE.rglob("*.json"):
        path = "/" + file.relative_to(SITE).as_posix()
        if path in schemas:
            continue
        docs[path] = doc = load(file)
        if path.endswith(".worldfile.json"):
            check_manifest(doc, schemas, extra, path)
            if file.name in {"open-plaza.worldfile.json", "daily-runway.worldfile.json", "ps1-surreal.worldfile.json"}:
                prance_profile(doc, path)
        else:
            report(doc, Path(path).name)
    print(f"Checked both schemas and {len(docs)} JSON examples" + (" with jsonschema." if extra else "."))
    for name, expected in FOXES.items():
        model(name, docs["/examples/open-plaza.worldfile.json"], "avatar", expected)
    print(f"Checked {len(FOXES)} fox GLBs against the open plaza profile.")
    village = docs["/examples/static-only.worldfile.json"]
    contract_cases(village, schemas[SCHEMA], extra.get(SCHEMA))
    assets = village["assets"]
    require("endpoints" not in village and assets["avatar"]["animations"]["uploaded_clips"] == "strip"
            and assets["garden_furniture"]["kind"] == assets["handheld"]["kind"] == "prop"
            and assets["cottage"]["kind"] == "structure", "Mosswood must demonstrate local multi-asset use")
    model("lantern", village, "garden_furniture", (1328, 256))
    require(assets["garden_furniture"]["budgets"]["max_triangles"] == 1500
            and assets["garden_furniture"]["budgets"]["max_texture_dimension"] == 256
            and assets["handheld"]["bounds_m"]["max_height_y"] == .5
            and assets["handheld"]["placement"]["type"] == "free",
            "Published prop comparison no longer matches Mosswood")
    handheld = assets["handheld"]["budgets"]
    require(handheld["max_texture_dimension"] == 128 and handheld["max_triangles"] == 500,
            "Handheld limits changed in the lantern comparison")
    print("Checked the static Mosswood lantern against garden_furniture.")
    links(args.live, schemas, extra, docs)
    release(args.live)
    print("Worldfile checks passed.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, IndexError, struct.error) as exc:
        sys.exit(f"Worldfile check failed: {exc}")
