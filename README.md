# Worldfile

**Tell creation tools what your world can display.**

Worldfile is an experimental v0.1 convention for contributing 3D assets to games and shared worlds. A path lantern and a handheld lamp can share an art style and need very different limits. One public JSON file tells artists, modeling scripts and coding agents which rules to use for each.

[Read the v0.1.0 specification](https://worldfile.dev/specification.html) · [Explore the examples](https://worldfile.dev/examples.html) · [Why Worldfile](https://worldfile.dev/why.html) · [Try Prance Party](https://prance.party) · [Get the schema](site/schema/v0.1.json)

[![Worldfile, with a low-poly fox inside its measured bounds](site/og.png)](https://worldfile.dev)

## Start with a static file

1. **Discover the world.** GET `/.well-known/worldfile.json`. Check `worldfile_version`, read `world` for art direction and content policy, then read `technical` for the shared GLB format, axes, extension allowlist and any sampling override.
2. **Select an asset ID.** Each key in `assets` has its own `kind` and `budgets`. A host can have several props with different rules or no avatar at all. Use only the selected entry’s placement, bounds, rig and animation rules. There is no inheritance.
3. **Check the export.** Validate a self-contained glTF 2.0 binary locally. A world may also offer `endpoints.validate` for a stateless report. Check `valid` even on HTTP 200. Correct the source, re-export and repeat.
4. **Share with permission.** Use the community’s normal contribution process. When `endpoints.upload` is available, submit the same validated bytes. The host checks them again before review.

For hosted checks and submissions, append `asset=<id>` to both URLs. Preserve existing paths and parameters. Omit the selector only for a single entry. A missing choice among several IDs, an unknown ID, an empty value or a repeated selector returns HTTP 400. The response identifies the selected `asset`.

## Contributing to a world

The [creator guide](https://worldfile.dev/examples.html#contributing) covers two workflows. To adapt a character, pair the target manifest with a reference sheet or GLB. Keep recognizable details and rework geometry, textures and motion. To design something new, start with the camera, tone and content policy. Work directly in Blender or Blockbench, or ask a coding agent or web chat for a local modeling script you can inspect.

Preview at game scale. Respect all published caps and check the rest pose after transforms, morphs and skinning. For an upload, set `asset_name` and `built_with` for attribution. Leave `allow_download` false unless you want others to download the file. Keep private claims out of prompts, files and logs.

### Try a prop in Mosswood Village

The [Mosswood manifest](site/examples/static-only.worldfile.json) describes a villager, two kinds of prop and a cottage. Its `world.style` suggests colors and materials. Its `technical.texture_filtering` describes how the renderer samples textures. It runs without any API.

[Compare the same lantern under two budgets](https://worldfile.dev/examples.html#garden-furniture) or download [lantern.glb](site/examples/lantern.glb).

| Asset ID | Placement | Maximum height | Triangles | Texture edge |
| --- | --- | ---: | ---: | ---: |
| `garden_furniture` | Floor | 1.8 m | 1,500 | 256 px |
| `handheld` | Free, origin at grip | 0.5 m | 500 | 128 px |
| Path lantern | Base at Y = 0 | 1.14 m | 1,328 | 256 px |

Both entries have `kind: "prop"`. The lantern fits `garden_furniture`. Rebuild its silhouette and texture for `handheld`. The [optional source script](scripts/lantern.py) generates the model and painted atlas. To reproduce it with Python 3.12 and Pillow 12.3, run `python3 scripts/lantern.py /tmp/lantern.glb`. The website uses the checked-in binary.

## Try a real character

The [fox courier](site/examples/fox.glb) has 1,534 triangles, a 64 × 64 texture and three clips. Inspect its [six studio views](site/examples/fox-sheet.webp) or try a stateless check against the [Prance Party base profile](https://prance.party/.well-known/worldfile.json?world=default).

~~~sh
curl -fsS 'https://prance.party/.well-known/worldfile.json?world=default'
curl -fsS 'https://worldfile.dev/examples/fox.glb' -o fox.glb
curl -sS -F 'file=@fox.glb' 'https://prance.party/api/validate?world=default&asset=avatar'
~~~

Prance Party returns HTTP 200 for a completed validation, including failures. Read `valid`, `errors`, `warnings` and `stats`. An invalid **upload** returns 422 with the same report plus the submission status. [Repair examples](https://worldfile.dev/examples.html#repair) show the difference.

### Five exports of the same courier

[![The fox in faceted, ink, molded plastic, action and voxel styles](site/fox-worlds-strip.webp)](https://worldfile.dev/#showcase)

All five self-contained files fit the [open plaza sample](site/examples/open-plaza.worldfile.json). They share the courier’s colors and silhouette cues, with different meshes, materials and walks. Check a new destination’s own limits before using one there.

| GLB | Triangles | Textures | In-place walk |
| --- | ---: | --- | --- |
| [Faceted](site/examples/fox.glb) | 1,534 | 64 × 64 | 0.8 s |
| [Cel ink](site/examples/fox-cel.glb) | 4,478 including the ink outline | 512 × 512, unlit | 0.64 s |
| [Plastic toy](site/examples/fox-toy.glb) | 2,320 | 256 × 256 face print | 0.79 s |
| [Action](site/examples/fox-heroic.glb) | 5,104 | 512 × 512 color, 256 × 256 metallic-roughness | 0.62 s |
| [Voxel](site/examples/fox-voxel.glb) | 588 | 64 × 64, nearest sampling | 0.72 s |

## Choose a starting point

| Manifest | Avatar triangle cap | Avatar texture edge | Motion |
| --- | ---: | ---: | --- |
| [Open stylized world](site/examples/open-plaza.worldfile.json) | 10,000 | 1,024 px | Optional `idle`, `walk`, `emote` |
| [Low-poly surreal](site/examples/ps1-surreal.worldfile.json) | 2,000 | 128 px | Optional clips, quirk roll, nearest sampling |
| [Mosswood Village](site/examples/static-only.worldfile.json) | 4,000 | 256 px | Remove clips, keep the rest pose |
| [Daily rotating show](site/examples/daily-runway.worldfile.json) | Varies by show | Varies by show | Read the current show and budget |

The [Prance Party reference](https://worldfile.dev/examples.html#prance-party) covers room routing, claims, rate limits and moderation. The PS1 sample represents Prance Party’s optional `hex-bump-enforced` profile. The public server can disable that route. Its [open Hex Bump room](https://prance.party/worlds/hex-bump/.well-known/worldfile.json) has different budgets. Mosswood is an illustrative discovery-only world. The runway file is a dated snapshot. Fetch the [live runway](https://prance.party/worlds/runway/.well-known/worldfile.json) again when the show changes.

- [Draft 2020-12 JSON Schema](https://worldfile.dev/schema/v0.1.json) and [source](site/schema/v0.1.json)
- [Prance Party extension schema](site/schema/party.prance.json) for show, runway prompt, enforcement and creative quirks
- [Agent guide](https://worldfile.dev/llms.txt) and [annotated prompt](site/examples/prompt.txt)
- [Grounding](site/examples/validate-error-422.json), [triangle](site/examples/validate-triangles-422.json) and [texture](site/examples/validate-texture-422.json) failures
- [Passing report with a non-fatal warning](site/examples/validate-ok-200.json)

The response files were captured from the reference HTTP implementation. The grounding and passing fixtures include an extra exporter track named `Walk` to demonstrate a warning. The downloadable fox has clean clip names.

## Publish a Worldfile

See the [minimal manifest](https://worldfile.dev/#example) and the [publish and test quickstart](https://worldfile.dev/examples.html#quickstart). The [Prance Party discovery URL](https://prance.party/.well-known/worldfile.json) demonstrates a default that can change.

- Copy a profile, set your limits and remove services you do not offer. Serve JSON with CORS `*`. Keep claims and asset selectors out of published URLs.
- Pick stable lowercase IDs and a `kind` of `avatar`, `prop`, `structure` or `other`. Require limits for file bytes, triangles, texture edge and total decoded pixels. Enforce all declared limits, including zero. Omit `placement` to skip placement checks. Omit `animations` for a static model. Remove its clips with a warning.
- Route named profiles at `/worlds/<id>/.well-known/worldfile.json`. Use `Cache-Control: no-store` for a rotating show. Put optional game data under a dotted namespace such as `extensions["party.prance"]`. Keep all required model checks in the core fields.
- For a validator, resolve the requested ID before reading a file. Measure transformed, morphed and skinned geometry, decode images, check clips and remove unsupported optional data. Reuse this pipeline for uploads. Record the selected profile and asset ID through review.
- At Prance Party the `clm_…` session claim is a bearer secret in the `claim` query parameter. Use the trusted HTTPS destination. Redact it from logs. Render and distribute only sanitized bytes. Keep pending reviews private.

### Check a manifest offline

From this checkout, run the following command with the path to your JSON file. The checker prints the asset IDs on success and reports the failing field on errors. It checks the contract, including bounds and clip consistency, without contacting the world or sending a GLB.

~~~sh
python3 scripts/check.py --manifest site/examples/static-only.worldfile.json
~~~

## Help shape v0.1

[Open an issue](https://github.com/ldementhon/worldfile-dev/issues) with the destination or exporter you are building, the case you cannot express, and the smallest JSON example that shows it. Explain how an older reader should behave. Reproducible validation reports are especially useful. Remove all credentials and private session data first.

For a pull request, update the specification, schema, examples and agent guidance together when a field changes. Run the checks and describe any compatibility impact.

## Work on this site

The entire deployable site is [site/](site). The [overview](site/index.html), [specification](site/specification.html), [examples and reference](site/examples.html) and [dev note](site/why.html) share the same stylesheet, navigation and footer. Keep their navigation in sync and update the current page marker when editing the header. Edit the HTML, CSS, JavaScript or example files directly. No install step, build command or package manager is needed.

~~~sh
python3 scripts/check.py
python3 -m http.server 8765 --bind 127.0.0.1 --directory site
~~~

Open [the local preview](http://127.0.0.1:8765/). If the port is in use, change it in both the command and the URL. If your editor serves the repository root, open `/site/`. Opening `site/index.html` directly gives you the static strip and style inspector. Use HTTP for the WebGL animation and interactive JSON panels because browsers restrict module imports and fetches on `file:` URLs.

The checker uses the Python standard library and additionally runs `jsonschema` when available. It checks the published schema constraints, the copyable home example, fixture downloads, cross-page links and fragments, headers and preview dimensions. It measures the five foxes and the path lantern against their selected entries, including indexed meshes, embedded textures, rest poses and walk keys where applicable. This check covers the examples’ rigid hierarchies. Use the destination validator for arbitrary assets and animated bounds.

The [showcase](https://worldfile.dev/#showcase) starts with the static strip. When it comes into view, [showcase.js](site/showcase.js) loads the [renderer](site/fox-stage.js) and the five GLBs if WebGL 2 and motion are enabled. Each gateway clips the two adjacent models at the same plane. Selecting a style pauses the run and shows the triangle count and texture details. Reduced motion and browsers without WebGL keep the strip and style inspector. The [test fixtures table](https://worldfile.dev/examples.html#fixtures) collects the downloadable models, reports, manifests and creator resources.

[Three.js 0.184.0 and GLTFLoader](site/vendor/three-0.184.0.js) ship as a single local ES module. To update that dependency, use the pinned `three` package in a separate directory. Re-export the names imported by `fox-stage.js` from `three` and `GLTFLoader` from `three/examples/jsm/loaders/GLTFLoader.js`. Bundle that entry with `bun build entry.js --target browser --minify`, retain the license notice and update the versioned filename and import together. This is only needed when replacing the vendor file.

After deploying, `python3 scripts/check.py --live` also follows the external links in the HTML and compares the published files and headers with this checkout. The checker identifies itself with a descriptive HTTP `User-Agent`. Use your own client name when fetching examples from Python, as Cloudflare can reject a generic client identifier.

On [Cloudflare Pages](https://developers.cloudflare.com/pages/get-started/git-integration/), select `main`, leave the build command empty and set the output directory to `site`. The `_headers` and `_redirects` files ship with the site. No server code runs on worldfile.dev.

## License

[MIT](LICENSE) for the specification, website and original examples. Three.js and GLTFLoader use the [MIT license](site/vendor/three-license.txt). Geist and Geist Mono are distributed under the [SIL Open Font License](site/fonts/OFL.txt).
