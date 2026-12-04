import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, realpathSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const browser = process.argv[2];
if (!browser) throw new Error("Pass the path to a Chromium-compatible browser");
const tempRoot = realpathSync(tmpdir());
const profile = realpathSync(mkdtempSync(join(tempRoot, "route-favorites-browser-")));
try {
  const result = spawnSync(browser, ["--headless", "--disable-gpu", "--no-first-run", "--disable-extensions",
    `--user-data-dir=${profile}`, "--virtual-time-budget=15000", "--dump-dom",
    `${process.argv[3] ?? "http://127.0.0.1:5176"}/tests/route_favorites_browser.html`],
  { encoding: "utf8", timeout: 40000, windowsHide: true });
  if (result.error) throw result.error;
  assert.equal(/data-result="([^"]*)"/.exec(result.stdout)?.[1], "PASS", result.stdout || result.stderr);
  console.log("route favorites browser: persistence, clear protection, write failure and stale response isolation passed");
} finally {
  const resolved = realpathSync(profile);
  if (resolved !== profile || dirname(resolved) !== tempRoot) throw new Error("Browser profile path changed");
  rmSync(resolved, { recursive: true, force: true });
}
