/*
 * Authoring Studio: edit a course file and see what Publish Pages would say.
 *
 * The page loads Pyodide, unpacks kit.zip (the course code, templates, static
 * files, current course and the pure-Python files of the locked libraries,
 * written by `agrarian studio`) and calls the unmodified command line:
 * `validate` after each edit and `build` when the check passes. The checker's
 * messages, the built pages and the learners' answer fingerprints all come from
 * the course's own code; this script only displays them and links the source
 * with the preview. Nothing is sent anywhere or saved to GitHub.
 */
(() => {
  "use strict";

  const PY_GLUE = `
import contextlib, io, json, os, sys, traceback
os.chdir("/course")
sys.path[:0] = ["/packages", "/course"]
from agrarian_builder import cli

def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exit_request:
        code = exit_request.code if isinstance(exit_request.code, int) else 1
    except Exception:
        code = 99
        err.write(traceback.format_exc())
    return json.dumps({"code": code, "stdout": out.getvalue(), "stderr": err.getvalue()})

def studio_check():
    return _run(["validate"])

def studio_build():
    return _run(["build", "--output", "/out"])
`;
  const CHECK_DELAY_MS = 450;
  const $ = (id) => document.getElementById(id);
  const fileSelect = $("file");
  const pageSelect = $("page");
  const statusBox = $("status");
  const problems = $("problems");
  const preview = $("preview");
  const repository = document.body.dataset.repository;

  let editorLib;
  let py;
  let FS;
  let check;
  let build;
  let view;
  let kit;
  let current = null;
  let loadingFile = false;
  let suppressFollow = false;
  const originals = new Map();
  const edits = new Map();
  const states = new Map();
  let pages = [];
  let currentPage = null;
  let lastGoodBuild = false;
  let timer = null;
  let running = false;
  let pending = false;
  let problemLoc = null;
  let pendingReveal = null;
  let baseline = null;
  let noticeTimer = null;

  // ---------- text matching shared with the preview frame ----------

  function normalise(text) {
    return String(text).toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, " ").trim();
  }

  // Reduce one source line to the words a learner sees, for matching against the page.
  const stripMarkdown = (line) => line
    .replace(/<mark class="correct-answer">\[([^\]]+)\]<\/mark>/g, "$1")
    .replace(/_{3,}\s*\[[^\]]+\]|\[[^\]]+\]\s*_{3,}/g, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/^\s*(?:[-*+]|\d+\.)\s+(?:\[[ xX]\]\s+)?/, "")
    .replace(/^\s*>\s?/, "")
    .replace(/^#{1,6}\s+/, "")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[*_`|]/g, " ");

  // ---------- module outline ----------

  const outline = (text) => {
    const lines = text.split("\n");
    const headings = [];
    let inFront = lines[0] === "---";
    let moduleId = null;
    let fence = false;
    lines.forEach((line, index) => {
      if (inFront) {
        if (index > 0 && line === "---") {
          inFront = false;
          return;
        }
        const id = line.match(/^id:\s*([\w-]+)\s*$/);
        if (id && !moduleId) moduleId = id[1];
        return;
      }
      if (/^\s*(```|~~~)/.test(line)) fence = !fence;
      if (fence) return;
      const heading = line.match(/^(#{1,4})\s+(.+?)\s*$/);
      if (heading) {
        headings.push({ level: heading[1].length, title: heading[2], line: index + 1, id: null, end: lines.length });
      }
    });
    for (const heading of headings) {
      for (let i = heading.line; i < Math.min(lines.length, heading.line + 6); i += 1) {
        const id = lines[i].match(/^id:\s*([\w-]+)\s*$/);
        if (id) {
          heading.id = id[1];
          break;
        }
        if (/^#{1,6}\s/.test(lines[i])) break;
      }
    }
    headings.forEach((heading, i) => {
      const next = headings.slice(i + 1).find((other) => other.level <= heading.level);
      heading.end = next ? next.line - 1 : lines.length;
    });
    return { moduleId, headings, lines };
  };
  const within = (parent, heading) => heading.line > parent.line && heading.line <= parent.end;

  // ---------- editor extensions ----------

  let setProblem;
  let setLinked;
  let extensions;

  const createExtensions = () => {
    const { basicSetup, EditorView, EditorState, StateField, StateEffect, Decoration, markdown } = editorLib;
    setProblem = StateEffect.define();
    setLinked = StateEffect.define();
    const lineMarks = (effect, className) => {
      const mark = Decoration.line({ class: className });
      return StateField.define({
        create: () => Decoration.none,
        update(deco, tr) {
          let next = deco.map(tr.changes);
          for (const e of tr.effects) {
            if (!e.is(effect)) continue;
            if (!e.value) {
              next = Decoration.none;
              continue;
            }
            const ranges = [];
            const last = Math.min(e.value.to, tr.state.doc.lines);
            for (let n = Math.max(1, e.value.from); n <= last; n += 1) {
              ranges.push(mark.range(tr.state.doc.line(n).from));
            }
            next = Decoration.set(ranges);
          }
          return next;
        },
        provide: (field) => EditorView.decorations.from(field),
      });
    };

    // Lines holding an ID that learners' saved answers depend on. Positions are
    // tracked through edits, so a newly typed ID stays editable.
    const lockMark = Decoration.line({
      class: "cm-locked-line",
      attributes: { title: "Learners' saved answers depend on this ID, so it cannot be changed here." },
    });
    const idLineStarts = (doc) => {
      const starts = [];
      let front = doc.lines > 0 && doc.line(1).text === "---";
      let comment = false;
      for (let n = 1; n <= doc.lines; n += 1) {
        const line = doc.line(n);
        if (front) {
          if (n > 1 && line.text === "---") {
            front = false;
            continue;
          }
          if (/^id:\s*\S/.test(line.text)) starts.push(line.from);
          continue;
        }
        if (/^<!--\s*agrarian\b/.test(line.text)) {
          comment = !/-->\s*$/.test(line.text);
          continue;
        }
        if (comment) {
          if (/-->\s*$/.test(line.text)) {
            comment = false;
            continue;
          }
          if (/^id:\s*\S/.test(line.text)) starts.push(line.from);
        }
      }
      return starts;
    };
    const lockField = StateField.define({
      create: (state) => Decoration.set(idLineStarts(state.doc).map((pos) => lockMark.range(pos))),
      update(deco, tr) {
        if (!tr.docChanged) return deco;
        return deco.map(tr.changes).update({
          filter: (from) => {
            const line = tr.state.doc.lineAt(from);
            return line.from === from && /^id:\s*\S/.test(line.text);
          },
        });
      },
      provide: (field) => EditorView.decorations.from(field),
    });
    const enclosingBlock = (doc, lineNo) => {
      let top = lineNo;
      let bottom = lineNo;
      while (top > 1 && !/^(<!--|---$)/.test(doc.line(top).text)) top -= 1;
      const closer = doc.line(top).text === "---" ? /^---$/ : /-->\s*$/;
      while (bottom < doc.lines && !closer.test(doc.line(bottom).text)) bottom += 1;
      return { from: doc.line(top).from, to: doc.line(bottom).to };
    };
    // Refuse edits to a protected ID line, unless the whole comment or settings
    // block around it is removed, which is how an exercise is deleted.
    const protectIds = EditorState.changeFilter.of((tr) => {
      if (!tr.docChanged || loadingFile) return true;
      const doc = tr.startState.doc;
      let blocked = false;
      tr.startState.field(lockField).between(0, doc.length, (pos) => {
        const line = doc.lineAt(pos);
        const block = enclosingBlock(doc, line.number);
        tr.changes.iterChangedRanges((fromA, toA) => {
          const touches = fromA <= line.to && toA >= line.from;
          const removesWholeBlock = fromA <= block.from && toA >= block.to;
          if (touches && !removesWholeBlock) blocked = true;
        });
      });
      if (blocked) {
        setTimeout(() => showNotice("IDs connect learners' saved answers to their exercise, so they cannot be edited here. You can still delete a whole exercise."), 0);
      }
      return !blocked;
    });

    const theme = EditorView.theme({
      "&": { height: "100%", fontSize: "13.5px" },
      ".cm-scroller": { fontFamily: "var(--mono)", lineHeight: "1.6" },
      ".cm-problem-line": { backgroundColor: "var(--problem)" },
      ".cm-linked-line": { backgroundColor: "var(--linked)" },
      ".cm-locked-line": { backgroundColor: "var(--locked)" },
      ".cm-locked-line::after": { content: "\"   protected ID\"", color: "#5f6b73", fontSize: "11px", fontFamily: "var(--sans)" },
      ".cm-gutters": { backgroundColor: "#f7f6f1", color: "#6b7772", borderRight: "1px solid #e2e6e0" },
    });
    const problemField = lineMarks(setProblem, "cm-problem-line");
    const linkedField = lineMarks(setLinked, "cm-linked-line");
    extensions = () => [basicSetup, markdown(), EditorView.lineWrapping, theme,
      lockField, protectIds, problemField, linkedField, EditorView.updateListener.of(onUpdate)];
  };

  function onUpdate(update) {
    if (update.docChanged && !loadingFile) {
      edits.set(current, update.state.doc.toString());
      updateChanged();
      schedule();
    }
    if (update.selectionSet && !update.docChanged && !suppressFollow
        && update.transactions.some((tr) => tr.isUserEvent("select"))) {
      followCursor();
    }
  }

  // ---------- where a problem is ----------

  const locateTeamEntry = (file, text, scope) => {
    const lines = text.split("\n");
    const whole = { file, from: 1, to: 1, anchor: 1 };
    const match = (scope || "").match(/^(\w+)(?:\[(\d+)\])?/);
    if (!match) return whole;
    const start = lines.findIndex((line) => line.startsWith(`${match[1]}:`));
    if (start < 0) return whole;
    let end = lines.findIndex((line, i) => i > start && /^\S/.test(line));
    end = end < 0 ? lines.length : end;
    if (!match[2]) return { file, from: start + 1, to: end, anchor: start + 1 };
    const items = [];
    for (let i = start + 1; i < end; i += 1) if (/^\s{2}- /.test(lines[i])) items.push(i);
    const k = Number(match[2]) - 1;  // the checker counts entries from 1
    if (k < 0 || k >= items.length) return { file, from: start + 1, to: end, anchor: start + 1 };
    let last = k + 1 < items.length ? items[k + 1] : end;
    while (last > items[k] + 1 && !lines[last - 1].trim()) last -= 1;
    return { file, from: items[k] + 1, to: last, anchor: items[k] + 1 };
  };

  // Messages read "file, Subsection, Exercise N, Item X, ...: text" or "people.yml, group[n]: text".
  const locate = (message) => {
    const parts = message.split(": ")[0].split(", ");
    const file = parts[0];
    if (!edits.has(file)) return null;
    const text = edits.get(file);
    if (file === "people.yml") return locateTeamEntry(file, text, parts[1]);
    const { headings, lines } = outline(text);
    let scope = null;
    const sub = parts[1] && headings.find((h) => h.level === 2 && h.title === parts[1]);
    if (sub) {
      scope = sub;
      const ex = parts[2] && headings.find((h) => h.level === 3 && h.title === parts[2] && within(sub, h));
      if (ex) {
        scope = ex;
        const item = parts[3] && headings.find((h) => h.level === 4 && h.title === parts[3] && within(ex, h));
        if (item) scope = item;
      }
    }
    if (!scope) return { file, from: 1, to: 1, anchor: 1 };
    let to = scope.end;
    while (to > scope.line && !lines[to - 1].trim()) to -= 1;
    return { file, from: scope.line, to, anchor: scope.line };
  };

  const scrollToLine = (lineNo, linkedRange, problemRange) => {
    const { EditorView } = editorLib;
    const line = view.state.doc.line(Math.min(Math.max(1, lineNo), view.state.doc.lines));
    const effects = [EditorView.scrollIntoView(line.from, { y: "center" })];
    if (linkedRange !== undefined) effects.push(setLinked.of(linkedRange));
    if (problemRange !== undefined) effects.push(setProblem.of(problemRange));
    suppressFollow = true;
    view.dispatch({ selection: { anchor: line.from }, effects });
    suppressFollow = false;
  };

  const jumpTo = (loc) => {
    if (loc.file !== current) selectFile(loc.file);
    scrollToLine(loc.anchor, null, { from: loc.from, to: loc.to });
    view.focus();
    followCursor();
  };

  // ---------- explanations from EDITING.md and AUTHORING.md ----------

  const escapeRe = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  let explainers = [];
  const prepareExplainers = (rows) => {
    explainers = rows.map((row) => ({
      ...row,
      pattern: new RegExp(row.template.split("…").map((part) => escapeRe(part.trim())).join("[\\s\\S]*?")),
      weight: row.template.replace(/…/g, "").length,
    }));
  };
  const explain = (message) => {
    const matches = explainers.filter((row) => row.pattern.test(message));
    matches.sort((a, b) => {
      if (a.source !== b.source) return a.source === "guide" ? -1 : 1;
      return b.weight - a.weight;
    });
    return matches[0] || null;
  };
  const richText = (text) => {
    const fragment = document.createDocumentFragment();
    text.replace(/\*\*/g, "").split(/(`[^`]+`)/).forEach((part) => {
      if (part.length > 1 && part.startsWith("`") && part.endsWith("`")) {
        const code = document.createElement("code");
        code.textContent = part.slice(1, -1);
        fragment.append(code);
      } else if (part) {
        fragment.append(document.createTextNode(part));
      }
    });
    return fragment;
  };
  const explanationBlock = (found) => {
    const box = document.createElement("div");
    box.className = "explain";
    const row = (label, text) => {
      const div = document.createElement("div");
      const strong = document.createElement("span");
      strong.className = "label";
      strong.textContent = `${label} `;
      div.append(strong, richText(text));
      return div;
    };
    const guide = found.source === "guide";
    box.append(row(guide ? "What it means:" : "Cause:", found.means), row(guide ? "How to fix it:" : "Fix:", found.fix));
    if (!guide) {
      const note = document.createElement("div");
      note.className = "source";
      note.textContent = "From the technical reference in AUTHORING.md; the editing guide does not cover this message.";
      box.append(note);
    }
    return box;
  };

  function showNotice(text) {
    const notice = $("notice");
    notice.textContent = text;
    notice.hidden = false;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => {
      notice.hidden = true;
    }, 6000);
  }

  const applyProblemMarks = () => {
    const range = problemLoc && problemLoc.file === current ? { from: problemLoc.from, to: problemLoc.to } : null;
    view.dispatch({ effects: setProblem.of(range) });
  };

  const showProblems = (result) => {
    problems.replaceChildren();
    problemLoc = null;
    for (const raw of result.stderr.split("\n").filter(Boolean)) {
      const message = raw.replace(/^(Validate|Build) failed: /, "");
      const li = document.createElement("li");
      const msg = document.createElement("div");
      msg.className = "msg";
      msg.textContent = message;
      li.append(msg);
      const found = explain(message);
      if (found) li.append(explanationBlock(found));
      const where = locate(message);
      if (where) {
        problemLoc = problemLoc || where;
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Show me where";
        button.addEventListener("click", () => jumpTo(where));
        li.append(button);
      }
      problems.append(li);
    }
    applyProblemMarks();
  };

  // ---------- preview documents ----------

  const MIME = {
    css: "text/css", js: "text/javascript", woff2: "font/woff2", woff: "font/woff", ttf: "font/ttf",
    png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp", svg: "image/svg+xml", gif: "image/gif",
  };
  const dataCache = new Map();
  const read = (path) => FS.readFile(path, { encoding: "utf8" });
  const exists = (path) => {
    try {
      FS.stat(path);
      return true;
    } catch (error) {
      return false;
    }
  };
  const resolvePath = (dir, rel) => {
    if (/^([a-z]+:|#|\/\/)/i.test(rel)) return null;
    const stack = [];
    for (const part of `${dir}/${rel.split(/[?#]/)[0]}`.split("/")) {
      if (!part || part === ".") continue;
      if (part === "..") stack.pop();
      else stack.push(part);
    }
    return `/${stack.join("/")}`;
  };
  const dirname = (path) => path.slice(0, path.lastIndexOf("/"));
  const dataUrl = (path) => {
    if (dataCache.has(path)) return dataCache.get(path);
    const bytes = FS.readFile(path);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    }
    const url = `data:${MIME[path.split(".").pop().toLowerCase()] || "application/octet-stream"};base64,${btoa(binary)}`;
    dataCache.set(path, url);
    return url;
  };
  const inlineCss = (path) => read(path).replace(/url\((["']?)([^"')]+)\1\)/g, (match, quote, ref) => {
    const target = resolvePath(dirname(path), ref);
    return target && exists(target) ? `url("${dataUrl(target)}")` : match;
  });

  // Runs inside the preview: reports clicks and links, and outlines the element
  // that matches the source line under the cursor.
  const FRAME_SCRIPT = `<script>
"use strict";
(() => {
  const normalise = ${normalise.toString()};
  const BLOCKS = "label, li, p, td, th, h1, h2, h3, h4, legend, blockquote, figcaption, dt, dd, summary";
  let flashed = null;
  document.addEventListener("click", (event) => {
    const link = event.target.closest && event.target.closest("a[href]");
    if (link) {
      const href = link.getAttribute("href");
      if (href && !href.startsWith("#")) {
        event.preventDefault();
        parent.postMessage({ studioNavigate: href }, "*");
      }
      return;
    }
    if (event.target.closest("button, select, input[type=text]")) return;
    const block = event.target.closest(BLOCKS);
    if (block && block.closest("[data-page-content]")) parent.postMessage({ studioClicked: block.textContent }, "*");
  }, true);
  const reveal = (snippet) => {
    const want = normalise(snippet).slice(0, 48);
    if (want.length < 6) return;
    const root = document.querySelector("[data-page-content]") || document.body;
    let best = null;
    for (const el of root.querySelectorAll(BLOCKS)) {
      const text = normalise(el.textContent);
      if (!text.includes(want) && !(text.length >= 8 && want.startsWith(text.slice(0, 48)))) continue;
      if (!best || el.textContent.length < best.textContent.length) best = el;
    }
    if (!best) return;
    if (flashed) flashed.style.outline = "";
    best.style.outline = "3px solid #d9a521";
    best.style.outlineOffset = "4px";
    flashed = best;
    best.scrollIntoView({ block: "center" });
  };
  window.addEventListener("message", (event) => {
    if (event.source !== parent || !event.data || typeof event.data.studioReveal !== "string") return;
    reveal(event.data.studioReveal);
  });
  window.addEventListener("load", () => {
    const content = document.querySelector("[data-page-content]");
    if (content) content.scrollIntoView({ block: "start" });
    parent.postMessage({ studioReady: true }, "*");
  });
})();
<\/script>`;

  // A built page made self-contained: styles, scripts and images inlined, so it
  // renders in a sandboxed frame. navigation.js is left out; the frame script
  // routes links back to the Studio instead.
  const pageDocument = (path) => {
    const dir = dirname(path);
    let html = read(path);
    const scripts = [];
    html = html.replace(/<link\b[^>]*\brel="stylesheet"[^>]*>/g, (tag) => {
      const href = (tag.match(/\bhref="([^"]+)"/) || [])[1];
      const target = href && resolvePath(dir, href);
      return target && exists(target) ? `<style>${inlineCss(target)}</style>` : tag;
    });
    html = html.replace(/<link\b[^>]*\brel="(?:icon|apple-touch-icon|preload)"[^>]*>/g, "");
    html = html.replace(/<script\b[^>]*\bsrc="([^"]+)"[^>]*><\/script>/g, (tag, src) => {
      const target = resolvePath(dir, src);
      if (!target || !exists(target)) return tag;
      if (target.endsWith("/navigation.js")) return "";
      scripts.push(read(target).replace(/<\/script/gi, "<\\/script"));
      return "";
    });
    html = html.replace(/(<img\b[^>]*\bsrc=")([^"]+)(")/g, (match, before, src, after) => {
      const target = resolvePath(dir, src);
      return target && exists(target) ? `${before}${dataUrl(target)}${after}` : match;
    });
    const tail = scripts.map((script) => `<script>${script}<\/script>`).join("\n") + FRAME_SCRIPT;
    return html.includes("</body>") ? html.replace("</body>", `${tail}</body>`) : html + tail;
  };

  const collectPages = () => {
    const found = [];
    const walk = (dir) => {
      for (const name of FS.readdir(dir)) {
        if (name === "." || name === ".." || name === "assets") continue;
        const path = `${dir}/${name}`;
        if (FS.isDir(FS.stat(path).mode)) walk(path);
        else if (name === "index.html") found.push(path);
      }
    };
    walk("/out");
    return found.sort();
  };
  const pageLabel = (path) => {
    const rel = path.replace(/^\/out\//, "").replace(/\/?index\.html$/, "");
    return rel === "" ? "Home" : rel.split("/").join(" / ");
  };
  const fillPages = () => {
    pages = collectPages();
    pageSelect.replaceChildren(...pages.map((path) => {
      const option = document.createElement("option");
      option.value = path;
      option.textContent = pageLabel(path);
      return option;
    }));
    if (currentPage && pages.includes(currentPage)) pageSelect.value = currentPage;
  };

  const showPage = (path, reveal) => {
    if (!path || !exists(path)) return;
    pendingReveal = reveal || null;
    currentPage = path;
    pageSelect.value = path;
    preview.srcdoc = pageDocument(path);
  };
  const sendReveal = (snippet) => {
    if (snippet && preview.contentWindow) preview.contentWindow.postMessage({ studioReveal: snippet }, "*");
  };

  // ---------- linking the source and the preview ----------

  const moduleFileFor = (moduleId, texts) => [...texts.keys()].find(
    (rel) => rel.startsWith("exercises/") && outline(texts.get(rel)).moduleId === moduleId,
  );

  const pageForCursor = () => {
    if (!current || !current.startsWith("exercises/")) return null;
    const { moduleId, headings } = outline(view.state.doc.toString());
    if (!moduleId) return null;
    const cursorLine = view.state.doc.lineAt(view.state.selection.main.head).number;
    const reversed = [...headings].reverse();
    const sub = reversed.find((h) => h.level === 2 && h.line <= cursorLine && h.end >= cursorLine);
    const ex = sub && reversed.find((h) => h.level === 3 && h.line <= cursorLine && h.end >= cursorLine && within(sub, h));
    const candidates = [];
    if (sub && sub.id && ex && ex.id) candidates.push(`/out/${moduleId}/${sub.id}/${ex.id}/index.html`);
    if (sub && sub.id) candidates.push(`/out/${moduleId}/${sub.id}/index.html`);
    candidates.push(`/out/${moduleId}/index.html`);
    return candidates.find(exists) || null;
  };

  const cursorSnippet = () => stripMarkdown(view.state.doc.lineAt(view.state.selection.main.head).text);

  function followCursor() {
    if (!$("follow").checked || !lastGoodBuild) return;
    const page = pageForCursor();
    const snippet = cursorSnippet();
    if (page && page !== currentPage) showPage(page, snippet);
    else sendReveal(snippet);
  }

  const sourceBlockForPage = (path) => {
    const segments = path.replace(/^\/out\//, "").replace(/\/?index\.html$/, "").split("/").filter(Boolean);
    if (!segments.length) return null;
    const file = moduleFileFor(segments[0], edits);
    if (!file) return null;
    const { headings, lines } = outline(edits.get(file));
    let scope = { line: 1, end: lines.length };
    const sub = segments[1] && headings.find((h) => h.level === 2 && h.id === segments[1]);
    if (sub) {
      scope = sub;
      const ex = segments[2] && headings.find((h) => h.level === 3 && h.id === segments[2] && within(sub, h));
      if (ex) scope = ex;
    }
    return { file, from: scope.line, to: scope.end, lines };
  };

  const bestLine = (clicked, block) => {
    const wanted = normalise(clicked);
    if (wanted.length < 3) return null;
    let best = null;
    let bestScore = 0;
    for (let n = block.from; n <= block.to; n += 1) {
      const text = normalise(stripMarkdown(block.lines[n - 1] || ""));
      if (text.length < 3) continue;
      let score = 0;
      const k1 = Math.min(48, text.length);
      const k2 = Math.min(48, wanted.length);
      if (wanted.includes(text.slice(0, k1))) score = k1;
      if (text.includes(wanted.slice(0, k2))) score = Math.max(score, k2);
      if (score > bestScore) {
        best = n;
        bestScore = score;
      }
    }
    return bestScore >= Math.min(8, wanted.length) ? best : null;
  };

  const syncSourceToPage = (clickedText) => {
    const block = currentPage && sourceBlockForPage(currentPage);
    if (!block) return;
    if (block.file !== current) selectFile(block.file);
    const line = (clickedText && bestLine(clickedText, block)) || block.from;
    scrollToLine(line, { from: line, to: line });
  };

  // ---------- learners' saved answers ----------

  // Fingerprints and answer keys come from the built exercise pages, so the
  // comparison uses exactly what learners' browsers will use.
  const answerKeys = () => {
    const keys = new Map();
    for (const path of pages) {
      const segs = path.replace(/^\/out\//, "").replace(/\/index\.html$/, "").split("/");
      if (segs.length !== 3) continue;
      const match = read(path).match(/<script id="answer-key" type="application\/json">([\s\S]*?)<\/script>/);
      if (!match) continue;
      const data = JSON.parse(match[1]);
      const expected = JSON.stringify(Object.entries(data.questions || {}).map(([id, q]) => [id, q.expected]));
      keys.set(segs.join("--"), { fingerprint: data.fingerprint, expected, segs });
    }
    return keys;
  };
  const describe = (segs, texts) => {
    const file = moduleFileFor(segs[0], texts);
    if (!file) return segs.join(" / ");
    const text = texts.get(file);
    const { headings } = outline(text);
    const title = (text.match(/^title:\s*(.+)$/m) || [])[1] || segs[0];
    const sub = headings.find((h) => h.level === 2 && h.id === segs[1]);
    const ex = sub && headings.find((h) => h.level === 3 && h.id === segs[2] && within(sub, h));
    return [title.trim(), sub ? sub.title : segs[1], ex ? ex.title : segs[2]].join(" / ");
  };
  const EFFECT_TEXT = {
    cleared: "Saved answers will be cleared on each learner's next visit, because its options, questions or kind of question changed.",
    ignored: "Saved answers will be ignored, because the exercise was removed, moved to another subsection or given a different ID.",
    rescored: "Saved answers stay and will be checked again, because the correct answer changed.",
  };
  const compareAnswers = () => {
    const now = answerKeys();
    if (!baseline) {
      baseline = now;
      return;
    }
    const effects = [];
    for (const [key, before] of baseline) {
      const after = now.get(key);
      if (!after) effects.push({ kind: "ignored", segs: before.segs, label: describe(before.segs, originals) });
      else if (after.fingerprint !== before.fingerprint) effects.push({ kind: "cleared", segs: after.segs, label: describe(after.segs, edits) });
      else if (after.expected !== before.expected) effects.push({ kind: "rescored", segs: after.segs, label: describe(after.segs, edits) });
    }
    const box = $("effects");
    box.replaceChildren();
    box.hidden = effects.length === 0;
    if (!effects.length) return;
    const heading = document.createElement("h2");
    const losing = effects.filter((effect) => effect.kind !== "rescored").length;
    heading.textContent = losing
      ? `Your changes affect learners' saved answers in ${losing} exercise${losing > 1 ? "s" : ""}`
      : "Your changes keep learners' saved answers";
    const list = document.createElement("ul");
    effects.sort((a, b) => (a.kind === "rescored") - (b.kind === "rescored"));
    for (const effect of effects) {
      const li = document.createElement("li");
      li.className = effect.kind;
      const where = document.createElement("span");
      where.className = "where";
      where.textContent = effect.label;
      const what = document.createElement("span");
      what.textContent = EFFECT_TEXT[effect.kind];
      li.append(where, what);
      const block = effect.kind !== "ignored" && sourceBlockForPage(`/out/${effect.segs.join("/")}/index.html`);
      if (block) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Show me";
        button.addEventListener("click", () => {
          if (block.file !== current) selectFile(block.file);
          scrollToLine(block.from, { from: block.from, to: block.from });
          view.focus();
          followCursor();
        });
        li.append(button);
      }
      list.append(li);
    }
    box.append(heading, list);
  };

  // ---------- checking and building ----------

  const setStatus = (kind, strong, rest, aside) => {
    statusBox.className = kind;
    statusBox.replaceChildren();
    const s = document.createElement("strong");
    s.textContent = strong;
    statusBox.append(s);
    if (rest) {
      const r = document.createElement("span");
      r.textContent = rest;
      statusBox.append(r);
    }
    if (aside) {
      const a = document.createElement("span");
      a.className = "aside";
      a.textContent = aside;
      statusBox.append(a);
    }
  };

  const runChecks = () => {
    if (running) {
      pending = true;
      return;
    }
    running = true;
    try {
      for (const [rel, text] of edits) FS.writeFile(`/course/${rel}`, text);
      const started = performance.now();
      const result = JSON.parse(check());
      const elapsed = `Checked in ${Math.round(performance.now() - started)} ms by the course's own checker`;
      if (result.code === 0) {
        problems.replaceChildren();
        problemLoc = null;
        applyProblemMarks();
        const built = JSON.parse(build());
        if (built.code === 0) {
          const first = !lastGoodBuild;
          lastGoodBuild = true;
          dataCache.clear();
          fillPages();
          compareAnswers();
          $("preview-note").hidden = true;
          const target = ($("follow").checked && pageForCursor()) || currentPage;
          showPage(target && exists(target) ? target : pages[0], first ? null : cursorSnippet());
          setStatus("ok", "No problems: this would publish.", result.stdout.trim().split("\n")[0], elapsed);
        } else {
          setStatus("bad", "The check passed but the build failed.", "This needs a developer.");
          showProblems(built);
        }
      } else {
        showProblems(result);
        $("preview-note").hidden = !lastGoodBuild;
        const count = result.stderr.split("\n").filter(Boolean).length;
        setStatus("bad", `${count} problem${count > 1 ? "s" : ""}: this would not publish.`,
          "Publishing would stop at “Check the course files”, and learners would keep seeing the current version.",
          elapsed);
      }
    } finally {
      running = false;
      if (pending) {
        pending = false;
        schedule();
      }
    }
  };
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(runChecks, CHECK_DELAY_MS);
  }

  // ---------- files ----------

  const labelFor = (rel) => {
    if (rel === "people.yml") return "Team list (people.yml)";
    const title = originals.get(rel).match(/^title:\s*(.+)$/m);
    return `${title ? title[1].trim() : rel} (${rel.slice(rel.indexOf("/") + 1)})`;
  };
  function updateChanged() {
    const count = [...edits.keys()].filter((key) => edits.get(key) !== originals.get(key)).length;
    $("changed").textContent = count ? `${count} file${count > 1 ? "s" : ""} changed` : "No changes";
    $("reset").disabled = edits.get(current) === originals.get(current);
  }
  function selectFile(rel) {
    const { EditorState } = editorLib;
    if (current) states.set(current, view.state);
    current = rel;
    fileSelect.value = rel;
    loadingFile = true;
    view.setState(states.get(rel) || EditorState.create({ doc: edits.get(rel), extensions: extensions() }));
    loadingFile = false;
    applyProblemMarks();
    updateChanged();
  }
  const resetFile = () => {
    const { EditorState } = editorLib;
    edits.set(current, originals.get(current));
    states.delete(current);
    loadingFile = true;
    view.setState(EditorState.create({ doc: originals.get(current), extensions: extensions() }));
    loadingFile = false;
    updateChanged();
    schedule();
  };
  const copyCurrent = async () => {
    const text = edits.get(current);
    try {
      await navigator.clipboard.writeText(text);
    } catch (error) {
      const area = document.createElement("textarea");
      area.value = text;
      document.body.append(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    const button = $("copy");
    const label = button.textContent;
    button.textContent = "Copied";
    setTimeout(() => {
      button.textContent = label;
    }, 1500);
  };
  const openOnGitHub = () => {
    window.open(`${repository}/edit/main/${current}`, "_blank", "noopener");
  };

  // ---------- start ----------

  const loadScript = (src) => new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = resolve;
    script.onerror = () => reject(new Error(`could not load ${src}`));
    document.head.append(script);
  });

  const start = async () => {
    editorLib = window.AgrarianEditor;
    if (!editorLib) throw new Error("the code editor did not load");
    createExtensions();
    const description = await fetch("kit.json", { cache: "no-cache" });
    if (!description.ok) throw new Error(`kit.json returned ${description.status}`);
    kit = await description.json();
    prepareExplainers(kit.explanations || []);
    if (kit.revision) $("revision").textContent = `Course as published at ${kit.revision.slice(0, 7)}.`;
    const archive = fetch("kit.zip", { cache: "no-cache" }).then((response) => {
      if (!response.ok) throw new Error(`kit.zip returned ${response.status}`);
      return response.arrayBuffer();
    });
    await loadScript(`https://cdn.jsdelivr.net/pyodide/v${kit.pyodide}/full/pyodide.js`);
    py = await window.loadPyodide();
    FS = py.FS;
    $("loading-step").textContent = "Unpacking the course and its software.";
    py.unpackArchive(await archive, "zip", { extractDir: "/" });
    $("loading-step").textContent = "Starting the course checker.";
    await py.runPythonAsync(PY_GLUE);
    check = py.globals.get("studio_check");
    build = py.globals.get("studio_build");
    // Modules in course order, then the team list.
    const order = (rel) => Number((read(`/course/${rel}`).match(/^order:\s*(\d+)\s*$/m) || [])[1] || 1e6);
    const editable = [...kit.editable].sort((a, b) => order(a) - order(b) || a.localeCompare(b));
    for (const rel of editable) {
      const text = read(`/course/${rel}`);
      originals.set(rel, text);
      edits.set(rel, text);
    }
    fileSelect.replaceChildren(...[...originals.keys()].map((rel) => {
      const option = document.createElement("option");
      option.value = rel;
      option.textContent = labelFor(rel);
      return option;
    }));
    view = new editorLib.EditorView({ parent: $("editor") });
    selectFile([...originals.keys()][0]);
    for (const control of [fileSelect, $("copy"), $("open-github")]) control.disabled = false;
    $("loading").hidden = true;
    // Exposed for the repository's browser tests, which drive the editor directly.
    window.agrarianStudio = { get view() { return view; } };
    runChecks();
  };

  fileSelect.addEventListener("change", () => {
    selectFile(fileSelect.value);
    followCursor();
  });
  pageSelect.addEventListener("change", () => {
    showPage(pageSelect.value);
    if ($("follow").checked) syncSourceToPage(null);
  });
  $("reset").addEventListener("click", resetFile);
  $("copy").addEventListener("click", copyCurrent);
  $("open-github").addEventListener("click", openOnGitHub);
  window.addEventListener("message", (event) => {
    if (event.source !== preview.contentWindow || !event.data) return;
    const data = event.data;
    if (data.studioReady) {
      if (pendingReveal) {
        sendReveal(pendingReveal);
        pendingReveal = null;
      }
      return;
    }
    if (typeof data.studioClicked === "string") {
      if ($("follow").checked) syncSourceToPage(data.studioClicked);
      return;
    }
    if (typeof data.studioNavigate === "string") {
      let target = resolvePath(dirname(currentPage), data.studioNavigate);
      if (!target) return;
      if (!target.endsWith(".html")) target = `${target.replace(/\/$/, "")}/index.html`;
      if (!exists(target)) return;
      showPage(target);
      if ($("follow").checked) syncSourceToPage(null);
    }
  });

  start().catch((error) => {
    const reason = error && error.message ? error.message : String(error);
    $("loading-step").textContent = `The Studio could not start: ${reason}. Check your internet connection and reload the page.`;
    setStatus("bad", "Could not start.", reason);
  });
})();
