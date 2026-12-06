import { runMapBrowser } from "./map_browser.mjs";

const queries = process.argv.includes("--routing-eraser") ? ["?routing-eraser"] : ["", "?history-regions", "?review-owner", "?routing-eraser"];
for (const query of queries) {
  await runMapBrowser("site_review_browser", process.argv[2], process.argv[3], query);
}
