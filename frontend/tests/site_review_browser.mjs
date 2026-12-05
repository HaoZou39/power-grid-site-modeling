import {spawn} from "node:child_process";
import {once} from "node:events";
import {existsSync, mkdtempSync, readFileSync, rmSync, realpathSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
const browser = process.argv[2];
if (!browser) throw new Error("Pass the path to a Chromium-compatible browser");
const url = process.argv[3] ?? "http://127.0.0.1:5176";
const root = realpathSync(tmpdir());
const pause = (ms) => new Promise(resolve => setTimeout(resolve, ms));
const queries = process.argv.includes("--routing-eraser") ? ["?routing-eraser"] : ["", "?history-regions", "?review-owner", "?routing-eraser"];
for (const query of queries) {
  const profile = realpathSync(mkdtempSync(join(root,"site-review-browser-")));
  const child = spawn(browser,
    ["--headless","--use-angle=swiftshader","--enable-unsafe-swiftshader","--no-first-run","--disable-extensions",
     "--host-resolver-rules=MAP server.arcgisonline.com ~NOTFOUND",
     "--remote-debugging-port=0","--user-data-dir="+profile,"--window-size=1500,950",
     `${url}/tests/site_review_browser.html${query}`],{stdio:"ignore",windowsHide:true});
  let socket;
  try {
    const portFile = join(profile, "DevToolsActivePort");
    for (let attempt = 0; attempt < 100 && !existsSync(portFile); attempt++) await pause(100);
    const port = readFileSync(portFile, "utf8").split("\n")[0];
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    socket = new WebSocket(pages.find(page => page.type === "page").webSocketDebuggerUrl);
    await once(socket, "open");
    const pending = new Map();
    socket.addEventListener("message", ({ data }) => {
      const response = JSON.parse(data);
      pending.get(response.id)?.(response.result?.result?.value);
      pending.delete(response.id);
    });
    socket.addEventListener("close", () => {
      pending.forEach(resolve => resolve(undefined));
      pending.clear();
    });
    let outcome;
    for (let id = 1; id <= 250 && socket.readyState === WebSocket.OPEN; id++) {
      outcome = await new Promise(resolve => {
        pending.set(id, resolve);
        socket.send(JSON.stringify({ id, method: "Runtime.evaluate", params: {
          expression: "document.body?.dataset.error || document.body?.dataset.result",
          returnByValue: true,
        } }));
      });
      if (outcome) break;
      await pause(100);
    }
    if (outcome !== "PASS") throw new Error(`${query || "site review"}: ${outcome ?? "browser timed out"}`);
    console.log(`Map browser passed: ${query || "site review"}`);
  } finally {
    socket?.close();
    child.kill();
    for (let i = 0; i < 30 && child.exitCode === null && child.signalCode === null; i++) await pause(100);
    if (dirname(profile) === root && realpathSync(profile) === profile) rmSync(profile,{recursive:true,force:true,maxRetries:6,retryDelay:300});
  }
}
