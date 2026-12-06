import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";

export function runMapBrowser(fixture, browser = process.argv[2], url = process.argv[3] ?? "http://127.0.0.1:5176") {
  if (!browser) throw new Error("Pass the path to a Chromium-compatible browser");
  const root = realpathSync(tmpdir());
  const profile = realpathSync(mkdtempSync(join(root, fixture + "-")));
  try {
    const result = spawnSync(browser, [
      "--headless", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run",
      "--disable-extensions", "--disable-background-networking", "--disable-component-update",
      "--host-resolver-rules=MAP server.arcgisonline.com ~NOTFOUND",
      "--user-data-dir=" + profile, "--window-size=1500,950", "--virtual-time-budget=30000", "--dump-dom",
      `${url}/tests/${fixture}.html`,
    ], { encoding: "utf8", timeout: 35000, windowsHide: true });
    if (result.error) throw result.error;
    const outcome = /data-result="([^"]*)"/.exec(result.stdout)?.[1];
    if (outcome !== "PASS") throw new Error(/data-error="([^"]*)"/.exec(result.stdout)?.[1] ?? result.stderr);
    console.log(fixture + ": PASS");
  } finally {
    if (dirname(profile) === root && realpathSync(profile) === profile) {
      rmSync(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 });
    }
  }
}
