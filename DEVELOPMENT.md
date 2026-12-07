# Development guide

```text
exercises/*.md
    |
    v
parser.py -> model.py -> policy.py
    |
    v
renderer.py + templates/ + static/ + people.yml
    |
    v
_site/
```

The parser interprets the Markdown and produces a semantic model. Publication policy validates the model before the renderer generates pages and embeds answer data. The browser checks answers and stores progress locally. The site has no backend.

## Project structure

| Location | Responsibility |
| --- | --- |
| [EDITING.md](EDITING.md) | Browser-based course editing and local preview |
| [AUTHORING.md](AUTHORING.md) | Normative Markdown rules, executable examples and error catalogue |
| `exercises/` | Live teaching content, answer keys and feedback |
| [people.yml](people.yml) | Public team entries in display order |
| `course.manifest.json` | Committed record of course structure, responses, fingerprints and sequence |
| `agrarian_builder/cli.py` | Validate, inspect, build and preview commands |
| `agrarian_builder/parser.py`, `model.py`, `policy.py` | Markdown grammar, semantic representation and publication rules |
| `agrarian_builder/course.py`, `paths.py` | Course order, traversal, site-relative paths and reserved IDs |
| `agrarian_builder/contracts.py` | Typed browser payloads |
| `agrarian_builder/fingerprint.py`, `manifest.py`, `text.py` | Structural digests, manifest derivation and plain-text extraction |
| `agrarian_builder/people.py` | Explicit loader for the public directory |
| `agrarian_builder/renderer.py`, `templates/` | Generated pages, navigation, checking data and HTML structure |
| `static/styles.css`, `static/fonts/` | Presentation and locally served fonts |
| `static/exercises.js`, `static/progress.js`, `static/home.js` | Checking, saved state, progress and home page entry |
| `static/navigation.js` | Partial navigation and browser history |
| `tests/fixtures/course/`, `tests/fixtures/snapshot/` | Synthetic authoring cases and the frozen compiler fixture |
| `tests/test_authoring.py` | Executable guide examples, error catalogue and link checks |
| `tests/test_editor_edits.py` | Publish-gate simulations on disposable source copies |
| `_site/` | Generated output. Make changes in the source. |

## Two gates

**Publish Pages** runs on pushes to `main` and can also be started from GitHub. It validates the course, runs the `course` tests with and without Chromium, builds the site and deploys it. Editors commit to `main` from the GitHub web editor. When a check fails, the published site stays in place. See [When publishing fails](EDITING.md#when-publishing-fails).

**Validate** runs on pull requests. It checks the manifest, runs Ruff, mypy and JavaScript syntax checks, runs the full ordinary and browser suites, and builds the complete site. Keep the workflow and job names stable because repository rules can require their status checks.

| Marker | Input | Assertions |
| --- | --- | --- |
| None | Synthetic sources | Compiler, behaviour and rejection checks |
| `course` | Live course | General rendering and browser invariants |
| `snapshot` | Frozen course fixture | Fixed counts, answer keys, copy and page positions |
| `manifest` | Live course and committed manifest | The two agree |

`browser` is independent of these categories. The collection hook in [tests/conftest.py](tests/conftest.py) requires `course` or `manifest` for live fixtures, requires `snapshot` for snapshot fixtures, and rejects mixing the two inputs. The four Markdown files in the snapshot preserve the approved inputs for compiler regressions. Keep them frozen as editors change the live course.

## After editors have changed content

On your next developer pull request, run the check and review the reported diff. Expect a mismatch until the committed manifest is refreshed if an editor changed facts it records.

```sh
uv run --frozen agrarian inspect --check
uv run --frozen agrarian inspect --write
git diff -- course.manifest.json
```

Run `--write` after reviewing the intended changes and commit the resulting manifest with the pull request. Wording-only edits to instructions and feedback can leave the manifest current.

## Where to make changes

| Change | Start here |
| --- | --- |
| Exercise wording, keys, feedback or public team | [Editing guide](EDITING.md) |
| Authoring syntax, publication rules or messages | `parser.py`, `policy.py` and [AUTHORING.md](AUTHORING.md) |
| Semantic answers, identities and groups | `model.py` and `contracts.py` |
| Module order, traversal and URLs | `course.py`, `paths.py` and `renderer.py` |
| Checking, retry, saved state and progress | `static/exercises.js`, `static/progress.js` and `static/home.js` |
| Page layout and partial navigation | `templates/`, `static/styles.css` and `static/navigation.js` |
| Directory schema | `people.yml` and `agrarian_builder/people.py` |
| Manifest and fingerprints | `manifest.py`, `fingerprint.py` and `tests/test_manifest.py` |

Add a response kind through the parser, semantic model, renderer and browser checking code. Cover the grammar, generated controls and browser interactions. Keep saved response identities and shapes stable when changing presentation.

## Build and verification

Use Python 3.12 or newer, uv and Node.js. Install the locked environment, then build or preview.

```sh
uv sync --locked
uv run --frozen agrarian build
uv run --frozen agrarian preview
```

`uv run --frozen python build.py` is the compatibility entry point for a full build. Preview binds to `127.0.0.1`, and accepts `--port` and `--no-open`.

Run the developer gate before submitting a pull request.

```sh
uv run --frozen agrarian validate
uv run --frozen agrarian inspect --check
uv run --frozen ruff check . --no-cache
uv run --frozen mypy
node --check static/exercises.js
node --check static/navigation.js
node --check static/progress.js
node --check static/home.js
uv run --frozen pytest -q
uv run --frozen playwright install --with-deps chromium
uv run --frozen pytest -m browser -q
uv run --frozen agrarian build
git diff --check
```

Run the publish checks independently when changing them.

```sh
uv run --frozen agrarian validate --annotate --summary /tmp/summary.md
uv run --frozen pytest -m "course and not browser" -q
uv run --frozen pytest -m "course and browser" -q
uv run --frozen agrarian build
```

If Playwright's bundled Node fails locally, verify the installed Node and set `PLAYWRIGHT_NODEJS_PATH=/usr/bin/node` for browser tests. The normal pytest command excludes browser tests. Fixtures and simulations build in temporary directories.

Regenerate the committed social-card and touch-icon assets only when their source artwork changes.

```sh
uv run --frozen python tools/render_publication_assets.py
```

## Things that are easy to break

### Saved state and fingerprints

Saved module state merges changes across attempts one exercise at a time and keeps unsaved work in the mounted page while storage is unavailable. See [exercises.js](static/exercises.js) for write, refresh and re-scoring behaviour.

Each exercise's [structural fingerprint](agrarian_builder/fingerprint.py) describes its scored controls and lets the browser clear incompatible saved attempts on the next visit. [exercises.js](static/exercises.js) describes the handling of changed and older attempts.

Storage uses `agrarian-writing-v2:<module-id>`. Choice responses store zero-based option indices and typed gaps store raw text. Progress counts only current exercise IDs. Keep explicit IDs with headings and see [AUTHORING.md](AUTHORING.md#7-identity-and-learner-data) for saved-answer effects.

### Course navigation

Previous and Next traverse module, subsection and exercise pages in order. Home terminates the sequence in both directions. About and the 404 page are outside it. A link from the final exercise back to an earlier module overview would introduce a cycle.

### Protected output

The builder replaces existing output only when it contains `.agrarian-built`. It builds in a marked sibling directory first, leaving existing output intact on a rendering failure. Final removal and rename are separate filesystem operations. Leave generated pages, markers and staging directories to the builder.

### Typed gaps

Checking trims surrounding whitespace, lowercases answers and collapses repeated internal spaces. Punctuation, wording and grammatical form remain significant.

### Normal links

Relative links work under the GitHub Pages project path. Partial navigation enhances eligible same-module links and falls back to a normal page load on error. Direct URLs, reloads and new tabs use ordinary links. Shared header and footer links retain their destinations across changes in page depth.

The production site identity in `renderer.py` supplies directory canonicals, social metadata and the sitemap. The 404 page has `noindex` and absolute production links for recovery from nested missing URLs. Only normal content enters the sitemap.

## Content held in code

`_display_blocks` in [renderer.py](agrarian_builder/renderer.py) shows the first Introduction matching purposes in the order D, B, A, C. The source table, question identities, option order and answer keys stay as authored.

The About page's prose is in [templates/about.html](templates/about.html). Public team lists are in [people.yml](people.yml), and portraits live under `static/people/`.

## Repository settings this project depends on

| Setting | Required value |
| --- | --- |
| Pages source | **GitHub Actions** |
| Deployment environment | `github-pages` for the Pages deploy job |
| Editor access | Write access to the repository |
| Branch protection on `main` | Permits authorised editors to commit directly to `main` so a commit can trigger publishing |

The repository settings were outside the available access for this handover. Check the values by hand before handing the course to editors.
