import { spawn } from "node:child_process";
import { on, once } from "node:events";
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

export async function runMapBrowser(fixture, browser = process.argv[2], url = process.argv[3] ?? "http://127.0.0.1:5176", query = "") {
  if (!browser) throw new Error("Pass the path to a Chromium-compatible browser");
  const root = realpathSync(tmpdir());
  const profile = realpathSync(mkdtempSync(join(root, fixture + "-")));
  const label = fixture + query;
  const child = spawn(browser, [
    "--headless", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run",
    "--disable-extensions", "--disable-background-networking", "--disable-component-update",
    "--host-resolver-rules=MAP server.arcgisonline.com ~NOTFOUND", "--remote-debugging-port=0",
    "--user-data-dir=" + profile, "--window-size=1500,950", `${url}/tests/${fixture}.html${query}`,
  ], { stdio: "ignore", windowsHide: true });
  let socket;
  try {
    await once(child, "spawn");
    const portFile = join(profile, "DevToolsActivePort");
    for (let i = 0; i < 100 && !existsSync(portFile); i++) await delay(100);
    if (!existsSync(portFile)) throw new Error(label + ": Chromium did not start its debugging endpoint");
    const port = readFileSync(portFile, "utf8").split("\n")[0];
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const page = pages.find(target => target.type === "page");
    if (!page) throw new Error(label + ": Chromium did not open the fixture");
    socket = new WebSocket(page.webSocketDebuggerUrl);
    const signal = AbortSignal.timeout(40_000);
    await once(socket, "open", { signal });
    const replies = on(socket, "message", { signal, close: ["close"] });
    let id = 0;
    const probe = () => socket.send(JSON.stringify({ id: ++id, method: "Runtime.evaluate", params: {
      expression: "document.body?.dataset.error || document.body?.dataset.result", returnByValue: true,
    } }));
    try {
      probe();
      for await (const [event] of replies) {
        const reply = JSON.parse(event.data);
        if (reply.id !== id) continue;
        const outcome = reply.result?.result?.value;
        if (outcome === "PASS") {
          console.log(label + ": PASS");
          return;
        }
        if (outcome) throw new Error(label + ": " + outcome);
        await delay(100);
        if (socket.readyState !== WebSocket.OPEN) break;
        probe();
      }
    } catch (error) {
      if (signal.aborted) throw new Error(label + ": timed out waiting for the fixture result", { cause: error });
      throw error;
    }
    throw new Error(label + ": Chromium closed before the fixture reported its result");
  } finally {
    socket?.close();
    child.kill();
    for (let i = 0; i < 30 && child.exitCode === null && child.signalCode === null; i++) await delay(100);
    if (dirname(profile) === root && realpathSync(profile) === profile) {
      rmSync(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 });
    }
  }
}
