// Run tests/pyodide_driver.py inside Pyodide on a prepared course tree.
//
// Usage: node tests/pyodide_runner.mjs TREE PACKAGES SPEC REPORT
//
// TREE is a folder laid out like the repository. PACKAGES holds the pure-Python
// files of the builder's locked runtime dependencies. Both are copied into
// Pyodide's in-memory file system, so the run reads nothing from the network
// and nothing outside these two folders, the driver and the specification.
// The Pyodide release is the one pinned in package-lock.json.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";

const [tree, packages, spec, report] = process.argv.slice(2);
if (!tree || !packages || !spec || !report) {
  console.error("usage: node tests/pyodide_runner.mjs TREE PACKAGES SPEC REPORT");
  process.exit(2);
}

const driver = path.join(path.dirname(fileURLToPath(import.meta.url)), "pyodide_driver.py");
const pyodide = await loadPyodide();

function copyTree(source, target) {
  if (fs.statSync(source).isDirectory()) {
    pyodide.FS.mkdirTree(target);
    for (const entry of fs.readdirSync(source)) {
      copyTree(path.join(source, entry), `${target}/${entry}`);
    }
  } else {
    pyodide.FS.mkdirTree(path.posix.dirname(target));
    pyodide.FS.writeFile(target, fs.readFileSync(source));
  }
}

copyTree(tree, "/course");
copyTree(packages, "/packages");
copyTree(driver, "/driver/pyodide_driver.py");
pyodide.globals.set("SPEC_TEXT", fs.readFileSync(spec, "utf8"));

const reportText = await pyodide.runPythonAsync(`
import json
import sys
from pathlib import Path

sys.path[:0] = ["/packages", "/driver"]
from pyodide_driver import run_all

json.dumps(run_all(Path("/course"), json.loads(SPEC_TEXT)), indent=2, sort_keys=True)
`);
fs.writeFileSync(report, reportText);
