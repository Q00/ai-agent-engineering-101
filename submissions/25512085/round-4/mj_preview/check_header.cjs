// Render only the actual header + CSS, in a disposable Chromium profile, without app scripts or accounts.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {spawnSync} = require("node:child_process");
const {pathToFileURL} = require("node:url");

const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(process.argv[2] || path.join(root, "app/index.html"), "utf8");
const style = html.match(/<style>[\s\S]*?<\/style>/)[0];
const header = html.match(/<header>[\s\S]*?<\/header>/)[0];
const browser = [process.env.CHROME_BIN,
  path.join(process.env.ProgramFiles || "", "Google/Chrome/Application/chrome.exe"),
  path.join(process.env["ProgramFiles(x86)"] || "", "Microsoft/Edge/Application/msedge.exe")
].find(x => x && fs.existsSync(x));
assert.ok(browser, "set CHROME_BIN to an installed Chromium browser");

// Fixed-width frames also test phone-sized layout when Chrome clamps its outer window width.
function measure(fragment) {
  const results = [];
  for (const width of [375, 900]) {
    const frame = document.createElement("iframe");
    frame.style.width = width + "px";
    document.body.appendChild(frame);
    const d = frame.contentDocument, w = frame.contentWindow;
    d.open(); d.write(fragment); d.close();
    // dump-dom has no keyboard input. Mirror the actual focus-visible selectors
    // onto a test attribute to check that all three get the same focus CSS.
    for (const sheet of Array.from(d.styleSheets)) {
      for (const rule of Array.from(sheet.cssRules)) {
        if (rule.selectorText?.includes(":focus-visible")) sheet.insertRule(
          rule.cssText.replaceAll(":focus-visible", "[data-test-focus-visible]"), sheet.cssRules.length);
      }
    }
    const nodes = ["#polBtn", 'a[href="/mj-observation/index.html"]', "#act"].map(s => d.querySelector(s));
    const controls = nodes.map(el => {
      const cs = w.getComputedStyle(el), box = el.getBoundingClientRect();
      const range = d.createRange(); range.selectNodeContents(el);
      const text = range.getBoundingClientRect();
      el.setAttribute("data-test-focus-visible", "");
      return {label: el.textContent.trim(), height: box.height, top: box.y,
        offsetY: text.y + text.height/2 - (box.y + box.height/2),
        offsetX: text.x + text.width/2 - (box.x + box.width/2),
        style: [cs.color, cs.backgroundColor, cs.textDecorationLine, cs.fontFamily, cs.fontSize, cs.fontWeight,
          cs.lineHeight, cs.borderTop, cs.borderRadius, cs.paddingInlineStart, cs.paddingInlineEnd],
        focus: [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.outlineOffset]};
    });
    results.push({width: w.innerWidth, dark: w.matchMedia("(prefers-color-scheme: dark)").matches, controls});
  }
  document.getElementById("result").textContent = JSON.stringify(results);
}

const privateDir = path.join(root, ".kit"); fs.mkdirSync(privateDir, {recursive: true});
const tmp = fs.mkdtempSync(path.join(privateDir, "header-render-"));
try {
  const doc = path.join(tmp, "fixture.html");
  const fragment = `<!doctype html><meta charset="utf-8">${style}<div class="app"><div>${header}</div></div>`;
  fs.writeFileSync(doc, `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" ` +
    `content="default-src 'none'; frame-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">` +
    `<body><pre id="result"></pre><script>(${measure})(${JSON.stringify(fragment)})</script>`);
  for (const dark of [false, true]) {
    const run = spawnSync(browser, ["--headless", "--disable-gpu", "--disable-background-networking",
      "--disable-component-update", "--disable-sync", "--disable-extensions", "--no-first-run",
      "--no-default-browser-check", "--window-size=1100,800", `--user-data-dir=${path.join(tmp,"profile")}`,
      ...(dark ? ["--force-dark-mode"] : []), "--dump-dom", pathToFileURL(doc).href],
      {encoding:"utf8", timeout:30000, maxBuffer:2**20});
    assert.equal(run.status, 0, run.error?.message || "Chromium did not render the fixture");
    const result = JSON.parse(run.stdout.match(/<pre id="result">([^<]+)<\/pre>/)[1]);
    assert.deepEqual(result.map(r => r.width), [375, 900]);
    for (const {width, dark: actualDark, controls: [left, link, right]} of result) {
      assert.equal(actualDark, dark, "theme override was not applied");
      console.log(`viewport=${width} theme=${actualDark ? "dark" : "light"} height=${link.height}px ` +
        `color=${link.style[0]} decoration=${link.style[2]} labelOffsetY=${link.offsetY}px focusRule=${link.focus.slice(0,2)}`);
      for (const other of [left, right]) {
        assert.deepEqual(link.style, other.style);
        assert.deepEqual(link.focus, other.focus);
        assert.equal(link.height, other.height);
        assert.equal(link.top, other.top);
        assert.ok(Math.abs(link.offsetY - other.offsetY) <= 1);
      }
      assert.equal(link.style[2], "none");
      assert.ok(Math.abs(link.offsetX) <= 1 && Math.abs(link.offsetY) <= 1);
      assert.deepEqual(link.focus.slice(0,2), ["solid","2px"]);
    }
  }
} finally {
  fs.rmSync(tmp, {recursive: true, force: true, maxRetries: 5, retryDelay: 200});
}
