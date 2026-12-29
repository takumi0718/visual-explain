// Runs in a throwaway page: opens the document at two widths and as presented,
// in two themes, and reports what a reader would see go wrong. Never part of a
// built document.
(async () => {
  const THEMES = ["light", "dark"];
  const READING = [1280, 390].flatMap((width) => THEMES.map((theme) => ({ width, theme })));
  // Documents of an older skeleton cannot be presented.
  const PRESENTED = PROBED_DOCUMENT.includes("FIXED PRESENTING JS")
    ? THEMES.map((theme) => ({ width: 1280, theme, show: true })) : [];
  const SCREEN_HEIGHT = 720;
  const SLACK = 1;
  const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const colours = new Map();

  function rgba(value) {
    if (!colours.has(value)) {
      pen.clearRect(0, 0, 1, 1);
      pen.fillStyle = "rgba(0,0,0,0)";
      pen.fillStyle = value;
      pen.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = pen.getImageData(0, 0, 1, 1).data;
      colours.set(value, [r, g, b, a / 255]);
    }
    return colours.get(value);
  }

  const over = (top, under) => top.slice(0, 3).map((c, i) => c * top[3] + under[i] * (1 - top[3]));

  function luminance(colour) {
    const [r, g, b] = colour.map((c) => {
      const s = c / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  function contrast(a, b) {
    const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
    return (high + 0.05) / (low + 0.05);
  }

  const isShape = (el) => el.namespaceURI === "http://www.w3.org/2000/svg" && el.localName !== "svg";

  // The colour behind a text element at one point; null when that point is not on screen.
  function backdrop(view, el, x, y) {
    const stack = view.document.elementsFromPoint(x, y);
    const at = stack.indexOf(el);
    if (at < 0) return null;
    const layers = [];
    for (const under of stack.slice(at)) {
      const style = view.getComputedStyle(under);
      if (under === el && isShape(el)) continue;
      if (isShape(under) && (under.localName === "text" || style.fill === "none")) continue;
      const colour = rgba(isShape(under) ? style.fill : style.backgroundColor);
      if (colour[3] === 0) continue;
      layers.push(colour);
      if (colour[3] === 1) break;
    }
    return layers.reverse().reduce((under, top) => over(top, under), [255, 255, 255]);
  }

  // Where the glyphs are inked; line boxes are taller than the letters in them.
  function ink(style, text, box) {
    pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const m = pen.measureText(text);
    const scale = box.height / (m.fontBoundingBoxAscent + m.fontBoundingBoxDescent);
    const baseline = box.top + m.fontBoundingBoxAscent * scale;
    return { left: box.left, right: box.right, scale,
             top: baseline - m.actualBoundingBoxAscent * scale, bottom: baseline + m.actualBoundingBoxDescent * scale };
  }

  const shared = (a, b) => Math.min(Math.min(a.right, b.right) - Math.max(a.left, b.left),
                                    Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const inside = (a, b) => a.left >= b.left - SLACK && a.right <= b.right + SLACK &&
                           a.top >= b.top - SLACK && a.bottom <= b.bottom + SLACK;

  function textsOf(view, section) {
    const found = [];
    const walker = view.document.createTreeWalker(section, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.data.trim().replace(/\s+/g, " ");
      const el = node.parentElement;
      if (!text || el.closest(".visually-hidden") || !el.checkVisibility()) continue;
      const style = view.getComputedStyle(el);
      const range = view.document.createRange();
      range.selectNodeContents(node);
      // A number holds its unit in a <tspan>, so the element is wider than its own text.
      const boxes = isShape(el) ? [range.getBoundingClientRect()] : [...range.getClientRects()];
      const lines = boxes.filter((box) => box.width > 0 && box.height > 0).map((box) => ink(style, text, box));
      if (lines.length) found.push({ text, el, style, lines });
    }
    return found;
  }

  function measureSection(view, section, add) {
    const texts = textsOf(view, section);
    const shapes = [...section.querySelectorAll('.ve-fig-box, .ve-fig-dot, [class^="ve-fig-bar-"]')].filter((el) => el.checkVisibility());
    texts.forEach((item, index) => {
      const svg = item.el.closest("svg");
      const frame = (svg || section).getBoundingClientRect();
      if (item.lines.some((line) => !inside(line, svg ? frame : { ...line, left: frame.left, right: frame.right }))) {
        add("outside", { text: item.text });
      }
      for (const other of texts.slice(index + 1)) {
        if (item.lines.some((a) => other.lines.some((b) => shared(a, b) > SLACK))) {
          add("overlap", { text: item.text, other: other.text });
        }
      }
      // A number stands on the corner of a box on purpose; it only has to stay inside its disc.
      const disc = item.el.closest("[data-ve-disc]")?.querySelector(".ve-fig-disc");
      for (const shape of disc ? [disc] : shapes) {
        const box = shape.getBoundingClientRect();
        const own = shape === disc
          || shape.parentElement === item.el.parentElement && shape.parentElement.hasAttribute("data-ve-box");
        if (item.lines.some((line) => shared(line, box) > SLACK && !(own && inside(line, box)))) {
          add("edge", { text: item.text });
        }
      }
      const line = item.lines[0];
      const under = backdrop(view, item.el, (line.left + line.right) / 2, (line.top + line.bottom) / 2);
      if (under) {
        const ratio = contrast(over(rgba(svg ? item.style.fill : item.style.color), under), under);
        const size = parseFloat(item.style.fontSize) * (svg ? line.scale : 1);
        const large = size >= 24 || (size >= 18.66 && Number(item.style.fontWeight) >= 700);
        if (ratio < (large ? 3 : 4.5)) add("contrast", { text: item.text, ratio: Math.floor(ratio * 10) / 10 });
      }
    });
  }

  function widest(doc) {
    const limit = doc.documentElement.clientWidth + SLACK;
    const clipped = (el) => {
      for (let up = el.parentElement; up && up !== doc.body; up = up.parentElement) {
        if (doc.defaultView.getComputedStyle(up).overflowX !== "visible") return true;
      }
      return false;
    };
    const el = [...doc.body.querySelectorAll("*")].find((e) => e.getBoundingClientRect().right > limit && !clipped(e));
    const section = el && el.closest("[data-ve-section-kind]");
    return { tag: el ? el.localName : "", figure: section ? section.id || section.dataset.veInstance || "" : "" };
  }

  // The heading, buttons, picture, words and source have to be in sight; closed details may lie below.
  function runsPast(section, bar) {
    return [...section.children].some((el) => el.localName !== "details" && el.checkVisibility()
      && el.getBoundingClientRect().bottom > bar.getBoundingClientRect().top + SLACK);
  }

  function present(doc, add, look) {
    doc.querySelector(".ve-mode button:last-child").click();
    const bar = doc.querySelector(".ve-bar");
    const next = bar.querySelector("button:last-child");
    for (;;) {
      for (const section of doc.querySelectorAll('.ve-now[data-ve-section-kind="figure"]')) {
        look(section);
        if (runsPast(section, bar)) add(section, "tall", {});
      }
      if (next.disabled) return;
      next.click();
    }
  }

  async function measure({ width, theme, show = false }) {
    const frame = document.createElement("iframe");
    frame.style.cssText = `width:${width}px;height:${show ? SCREEN_HEIGHT : 900}px;border:0`;
    const loaded = new Promise((done) => frame.addEventListener("load", done, { once: true }));
    frame.srcdoc = PROBED_DOCUMENT;
    document.body.append(frame);
    await loaded;
    const view = frame.contentWindow;
    const doc = view.document;
    // A colour on its way from one theme to the other is nothing a reader reads.
    doc.head.append(Object.assign(doc.createElement("style"), { textContent: "* { transition: none !important; }" }));
    doc.documentElement.dataset.theme = theme;
    await doc.fonts.ready;
    const findings = [];
    const add = (section, kind, facts) => findings.push({ kind, figure: section.id, width, theme, show, ...facts });
    const look = (section) => measureSection(view, section, (kind, facts) => add(section, kind, facts));
    if (show) {
      present(doc, add, look);
      return findings;
    }
    const sections = [...doc.querySelectorAll('section[data-ve-section-kind="figure"]')];
    sections.forEach((section) => section.querySelectorAll("details").forEach((el) => { el.open = true; }));
    // elementsFromPoint sees only what is inside the frame.
    frame.style.height = `${doc.documentElement.scrollHeight}px`;
    sections.forEach(look);
    if (doc.documentElement.scrollWidth > doc.documentElement.clientWidth + SLACK) {
      findings.push({ kind: "scroll", width, theme, ...widest(doc) });
    }
    return findings;
  }

  const results = await Promise.all([...READING, ...PRESENTED].map(measure));
  const report = document.createElement("pre");
  report.id = "ve-probe-result";
  report.textContent = JSON.stringify(results.flat());
  document.body.replaceChildren(report);
})();
