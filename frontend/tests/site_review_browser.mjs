import {spawnSync} from "node:child_process";
import {mkdtempSync, rmSync, realpathSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
const browser = process.argv[2];
if (!browser) throw new Error("Pass the path to a Chromium-compatible browser");
const url = process.argv[3] ?? "http://127.0.0.1:5176";
const root = realpathSync(tmpdir());
const profile = realpathSync(mkdtempSync(join(root,"site-review-browser-")));
try {
  for (const query of ["", "?history-regions"]) {
    const result = spawnSync(browser,
      ["--headless","--use-angle=swiftshader","--enable-unsafe-swiftshader","--no-first-run","--disable-extensions",
       "--host-resolver-rules=MAP server.arcgisonline.com ~NOTFOUND",
       "--user-data-dir="+profile,"--window-size=1500,950","--virtual-time-budget=30000","--dump-dom",
       `${url}/tests/site_review_browser.html${query}`],{encoding:"utf8",timeout:35000,windowsHide:true});
    if (result.error) throw result.error;
    const outcome = /data-result="([^"]*)"/.exec(result.stdout)?.[1];
    if (outcome !== "PASS") throw new Error(/data-error="([^"]*)"/.exec(result.stdout)?.[1] ?? result.stderr);
  }
  console.log("site review browser: current scene regions after historical recovery, pending colors, exports, scoped submission, failure retention, retry and shared transparent map settings passed");
} finally {
  if (dirname(profile) === root && realpathSync(profile) === profile) rmSync(profile,{recursive:true,force:true,maxRetries:6,retryDelay:300});
}
