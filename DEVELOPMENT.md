# Development guide

This guide is for changing the software that builds the course website. To
change exercises, answers or the team list, use the [Editing guide](EDITING.md)
instead. You need nothing from this page for that.

## How the website is made

Every time `main` changes, GitHub builds the website in four steps:

1. It reads the text files in `exercises/` and the team list in `people.yml`,
   and checks them. Each file in `exercises/` is one module.
2. It turns the exercise files into a structured description of every module,
   subsection, exercise, question and answer.
3. It turns that description into web pages, using the page layouts in
   `templates/`, the styles and scripts in `static/` and the team list.
4. It publishes the finished pages on GitHub Pages.

The website has no server program and no database. Answers are checked in each
learner's browser, and saved answers stay on that learner's device.

## Where things are

| Location | What it does |
| --- | --- |
| `exercises/` | The course content. Editors change it. |
| `people.yml` | The team list on the About page |
| `agrarian_builder/parser.py` | Reads the exercise files and reports authoring mistakes |
| `agrarian_builder/policy.py` | Extra rules for the published course, such as required IDs |
| `agrarian_builder/model.py` | The structured description of the course |
| `agrarian_builder/renderer.py` | Writes the web pages |
| `agrarian_builder/people.py` | Reads and checks `people.yml` |
| `agrarian_builder/cli.py` | The `agrarian` command |
| Other files in `agrarian_builder/` | Course order, page addresses, browser data formats, fingerprints, the course record and safe reading of settings |
| `templates/` | Page layouts, in HTML |
| `static/` | Styles, fonts, images and the browser scripts |
| `tests/` | The automatic tests |
| `studio/` | The Authoring Studio page, which runs the course's checker in the browser |
| `agrarian_builder/studio.py` | Packs the course and its libraries for the Studio |
| `tools/build_studio_editor.mjs` | Rebuilds the Studio's code editor in `studio/vendor/` |
| `package.json`, `package-lock.json` | Pinned Node tools: Pyodide and the Studio's code editor |
| `_site/` | The built website. It is generated, so never edit it. |

[AUTHORING.md](AUTHORING.md) is the complete rulebook for the exercise format
and the team list. Its examples run as tests, so it always matches the
software.

Adding a new kind of exercise needs changes in `parser.py`, `model.py`,
`renderer.py` and `static/exercises.js`, with tests for each.

## Set up your computer

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js
and Git. uv installs the right Python and libraries for you. Then:

```sh
git clone https://github.com/coragrarian/academicwriting.git
cd academicwriting
uv sync --locked
npm ci
```

`npm ci` installs the Pyodide release pinned in `package-lock.json`. Only the
Pyodide comparison test uses it; nothing in the build or the published course
does.

## Everyday commands

Run these from the repository folder.

| To | Run |
| --- | --- |
| Check the course files and the team list | `uv run --frozen agrarian validate` |
| Build the website into `_site/` | `uv run --frozen agrarian build` |
| Build it and open it in your browser | `uv run --frozen agrarian preview` |
| Add the Authoring Studio to `_site/studio/` after a build | `uv run --frozen agrarian studio` |
| Stop the preview | Ctrl+C |
| Redraw the social-card images after changing their artwork | `uv run --frozen python tools/render_publication_assets.py` |

## The two automatic checks on GitHub

**Publish Pages** runs whenever `main` changes, and when someone starts it by
hand from the **Actions** tab. It checks the course files and the team list,
runs the `course` tests, builds the website, adds the Authoring Studio and
publishes it. It runs only checks that a content edit could fail, so editors
are never blocked by tests that belong to the software. If any step fails, the
previous website stays online. The one exception is the Studio step: if it
fails, the course is published without the Studio.

**Validate** runs on every pull request. It runs everything: code style, type
checks, every test and the course-record check. Do not merge a software change
until it passes.

Do not rename these workflows or their jobs. GitHub's branch rules may refer to
them by name.

## Check a software change

Run all of these before you open a pull request. This list includes the checks
that **Validate** runs and a local diff check.

```sh
uv run --frozen agrarian validate
uv run --frozen agrarian inspect --check
uv run --frozen ruff check . --no-cache
uv run --frozen mypy
node --check static/exercises.js
node --check static/navigation.js
node --check static/progress.js
node --check static/home.js
node --check studio/studio.js
node --check tools/build_studio_editor.mjs
uv run --frozen pytest -q
uv run --frozen playwright install --with-deps chromium
uv run --frozen pytest -m browser -q
uv run --frozen pytest -m "pyodide or vendored" -q
uv run --frozen agrarian build
git diff --check
```

If you change the **Publish Pages** workflow, also run the checks it runs:

```sh
uv run --frozen agrarian validate --annotate --summary /tmp/summary.md
uv run --frozen pytest -m "course and not browser" -q
uv run --frozen pytest -m "course and browser" -q
uv run --frozen agrarian build
```

If the browser tests fail to start on your computer, check that Node.js works
and set `PLAYWRIGHT_NODEJS_PATH` to its path, for example `/usr/bin/node`.

## The tests

Tests use live, frozen or invented inputs. Markers identify tests that use live
or frozen inputs.

| Marker | Reads | Checks |
| --- | --- | --- |
| None | Small invented examples, including those in `tests/fixtures/course/` | The software itself |
| `course` | The live course in `exercises/` and the live `people.yml` | That whatever editors write still builds and works. **Publish Pages** runs these. |
| `snapshot` | A frozen copy of the course and the team list in `tests/fixtures/snapshot/` | Exact details such as counts, answers, names and wording |
| `manifest` | The live course and `course.manifest.json` | That the course record is up to date |

`browser` is a separate marker for tests that use a real browser. The Studio's
browser tests also need `npm ci`, because they load Pyodide from
`node_modules/` instead of the internet.

`pyodide` is a separate marker for the comparison with Pyodide, a build of
Python that runs in web browsers and Node.js. It runs the command line under
Pyodide and under ordinary Python and requires the same exit codes, messages,
step summaries and built files, byte for byte. Under Pyodide it uses the
pure-Python files of the libraries locked in `uv.lock`. It needs Node.js and
`npm ci`, and reads nothing from the network.

`vendored` is a separate marker for the check that the Studio's committed code
editor was built from the versions in `package-lock.json`. It also needs
`npm ci`.

Never update the frozen copy to follow editors' changes. It exists so that
their changes cannot break the software tests. Before running any tests, pytest
checks the required markers on tests that use the shared live or frozen inputs,
including the live case of the paired course tests. The rule is in
`tests/conftest.py`.

## The Authoring Studio

The Studio, at `/studio/` on the course site, lets editors try a change before
committing it. It runs this repository's own checker and builder in the
browser with [Pyodide](https://pyodide.org/), so its messages are the ones
Publish Pages gives, and it shows the built page beside the source. Editors'
guide to it is in [EDITING.md](EDITING.md#try-a-change-before-committing-it-optional).

- **What it runs.** `agrarian studio` writes the page from `studio/`, a
  `kit.zip` with `agrarian_builder/`, `templates/`, `static/`, the course and
  the pure-Python files of the libraries in `uv.lock`, and `kit.json` with the
  Pyodide version from `package.json` and the error explanations from
  `EDITING.md` and `AUTHORING.md`. The `pyodide` test proves the command line
  gives the same results under Pyodide, so the Studio cannot drift from the
  publish check.
- **What it never does.** It saves nothing and sends nothing anywhere. Editors
  copy the finished file into GitHub's editor themselves.
- **Publishing.** Publish Pages adds the Studio after building the course, with
  `continue-on-error`. Keep it that way: the Studio is optional, and a fault in
  it must never stop the course from publishing.
- **The code editor.** `studio/vendor/codemirror.js` is CodeMirror, bundled by
  `tools/build_studio_editor.mjs`. To change its version, edit `package.json`,
  run `npm install` and then `npm run build:studio-editor`, and commit the
  updated lock file and both files in `studio/vendor/`.
- **The Studio's address.** The module ID `studio` is reserved, so no module
  can take over `/studio/`.

To try the Studio on your computer, build the site, add the Studio and serve
the folder, then open <http://127.0.0.1:8000/studio/>:

```sh
uv run --frozen agrarian build
uv run --frozen agrarian studio
uv run --frozen python -m http.server --directory _site 8000
```

`agrarian preview` rebuilds `_site/` and removes the Studio, so use this instead.

## After editors have changed the course

`course.manifest.json` is a written record of the course structure: its
modules, exercises, questions and answers. It lets a reviewer see exactly what
changed. Editors leave this file to programmers. A change to the course
structure or answers can make the record out of date. **Validate** reports
a mismatch on your next pull request. Bring it up to date in that pull
request if needed:

```sh
uv run --frozen agrarian inspect --check
uv run --frozen agrarian inspect --write
```

The first command shows the differences. Read them, run the second command to
update the record, and commit the updated file. Changes to the team list do
not affect the record.

## Things that are easy to break

- **Saved answers.** Learners' answers are stored in their browsers under each
  exercise's ID. Changing how IDs or answers are stored would separate every
  learner from their saved work. The rules are in
  [AUTHORING.md](AUTHORING.md#7-identity-and-learner-data). The browser side is
  described in comments in `static/exercises.js` and
  `agrarian_builder/fingerprint.py`.
- **Previous and Next.** They lead through every module, subsection and
  exercise page once, and the last page returns to Home. Never link the last
  page back to an earlier one: learners would go round in a circle.
- **The `_site/` folder.** The builder deletes an old `_site/` only if it finds
  the `.agrarian-built` marker it left there, and it builds into a separate
  folder first, so a rendering failure leaves the old site intact.
- **Typed answers.** Checking ignores spaces at either end, capital letters and
  repeated spaces between words. Everything else counts, including punctuation
  and spelling.
- **Links.** Pages link to each other with relative addresses, so the site works
  at its GitHub Pages address. `static/navigation.js` swaps pages without a full
  reload where it can, but every link must also work as an ordinary link. The
  404 page uses full addresses on purpose, so it works at any depth.

## Things that are not in the course files

- The first Introduction matching exercise shows its purposes in the order D,
  B, A, C. That order is set in `_display_blocks` in
  `agrarian_builder/renderer.py`.
- The About page's wording is in `templates/about.html`.

## GitHub settings this project needs

| Setting | Required value |
| --- | --- |
| Pages source | **GitHub Actions** |
| Deployment environment | `github-pages` |
| Editors' access | Write access to the repository |
| Branch protection on `main` | Must let editors commit directly to `main` for the steps in the editing guide |

These settings could not be checked when this guide was written. Check them in
the repository's **Settings** before handing the course over.
