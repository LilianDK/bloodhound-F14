// Interactive part of the timeline (rendered by timeline_svg.py into an iframe).
//
// Reads the JSON in <script id="tl-data"> and
//   - lays out the month groups (expanded or collapsed) next to each other,
//   - draws the finding curves (conflict / repeat / relation) between result boxes,
//   - lets the time axis ripple like a wave every few seconds,
//   - opens popups: a result's source record, or a curve's explanation by the LLM.
(function () {
  const data = JSON.parse(document.getElementById("tl-data").textContent);
  const svg = document.getElementById("tl");
  const NS = "http://www.w3.org/2000/svg";
  const open = new Set(data.expanded);
  const offsets = {};

  function anchor(id) {
    const key = data.itemMonth[id];
    if (key === undefined) return null;
    if (open.has(key)) {
      const g = document.getElementById("it-" + id);
      const x = offsets[key] + parseFloat(g.dataset.x);
      return { key, x, y: parseFloat(g.dataset.y), w: parseFloat(g.dataset.w),
               h: parseFloat(g.dataset.h) };
    }
    const width = data.months.find((m) => m.key === key).cw;
    const r = data.summaryR, spineY = data.spineYs[data.itemLane[id]];
    return { key: key + "/" + data.itemLane[id], x: offsets[key] + width / 2 - r,
             y: spineY - r, w: 2 * r, h: 2 * r };
  }

  const DASHES = { inconsistency: "7,5", duplicate: "2,4", relation: "10,3,2,3" };

  function svgElement(tag, attributes, text) {
    const element = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    if (text !== undefined) element.textContent = text;
    return element;
  }

  // Bezier curve between two boxes: its path and the position of the label at its middle.
  function curve(a, b) {
    const y1 = a.y + a.h / 2, y2 = b.y + b.h / 2;
    let x1, x2, c1x, c2x, c1y = y1, c2y = y2;
    if (Math.abs(a.x - b.x) < 1) {
      // same column (same meeting): bulge out to the right of the boxes
      x1 = a.x + a.w; x2 = b.x + b.w; c1x = x1 + 70; c2x = x2 + 70;
    } else {
      const forward = a.x < b.x;
      x1 = forward ? a.x + a.w : a.x;
      x2 = forward ? b.x : b.x + b.w;
      const dx = Math.max(40, Math.abs(x2 - x1) * 0.35) * (forward ? 1 : -1);
      const lift = Math.abs(y1 - y2) < 30 ? 50 : 0;
      c1x = x1 + dx; c2x = x2 - dx; c1y = y1 - lift; c2y = y2 - lift;
    }
    return {
      d: `M${x1},${y1} C${c1x},${c1y} ${c2x},${c2y} ${x2},${y2}`,
      labelX: (x1 + 3 * c1x + 3 * c2x + x2) / 8,
      labelY: (y1 + 3 * c1y + 3 * c2y + y2) / 8 - 4,
    };
  }

  function drawFinding(layer, index, a, b) {
    const f = data.findings[index];
    const color = data.colors[f.kind];
    const { d, labelX, labelY } = curve(a, b);
    const title = svgElement("title", {}, f.explanation + ` (${data.texts["click for details"]})`);
    const line = svgElement("path", {
      d, fill: "none", stroke: color, "stroke-width": "2.5",
      "stroke-dasharray": DASHES[f.kind], "marker-end": `url(#arrow-${f.kind})`,
    });
    line.appendChild(title);
    // wide invisible twin of the curve, so it is easy to hover and click
    const hit = svgElement("path", {
      d, fill: "none", stroke: "transparent", "stroke-width": "14", class: "edge",
      "data-f": index,
    });
    hit.appendChild(title.cloneNode(true));
    const label = svgElement("text", {
      x: labelX, y: labelY, "text-anchor": "middle", "font-size": "11", "font-weight": "bold",
      fill: color, "paint-order": "stroke", stroke: data.halo, "stroke-width": "4",
      class: "edge", "data-f": index,
    }, data.labels[f.kind] + " ⓘ");
    layer.append(line, hit, label);
  }

  function drawFindings() {
    const layer = document.getElementById("findings");
    layer.innerHTML = "";
    data.findings.forEach((f, index) => {
      for (let n = 0; n + 1 < f.ids.length; n++) {
        const a = anchor(f.ids[n]), b = anchor(f.ids[n + 1]);
        const sameSummary = a && b && a.key === b.key && a.w === 2 * data.summaryR;
        if (a && b && !sameSummary) drawFinding(layer, index, a, b);
      }
    });
  }

  // The time axis is one path. Every few seconds a wave runs along it (a short ripple).
  const axis = document.getElementById("axis");
  const axisStart = data.left - 20;
  let axisEnd = data.left;
  function drawAxis(phase) {
    const y0 = data.axisY;
    if (phase <= 0 || phase >= 1) {
      axis.setAttribute("d", `M${axisStart},${y0} H${axisEnd}`);
      return;
    }
    const len = axisEnd - axisStart;
    const center = axisStart + phase * (len + 400) - 200;  // wave travels left to right
    const pts = [];
    for (let px = axisStart; px <= axisEnd; px += 6) {
      const envelope = Math.exp(-Math.pow((px - center) / 140, 2));
      pts.push(`${px},${(y0 + 5 * envelope * Math.sin((px - center) / 18)).toFixed(1)}`);
    }
    pts.push(`${axisEnd},${y0}`);
    axis.setAttribute("d", "M" + pts.join(" L"));
  }
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function ripple() {
    const duration = 2200, t0 = performance.now();
    function frame(now) {
      const phase = (now - t0) / duration;
      drawAxis(phase);
      if (phase < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }
  if (!reduceMotion) {
    setTimeout(ripple, 1500);
    setInterval(ripple, 9000);
  }

  function layout() {
    let x = data.left;
    for (const m of data.months) {
      const g = document.getElementById("m-" + m.key);
      const isOpen = open.has(m.key);
      g.setAttribute("transform", `translate(${x},0)`);
      g.querySelector(".exp").style.display = isOpen ? "" : "none";
      g.querySelector(".col").style.display = isOpen ? "none" : "";
      offsets[m.key] = x;
      x += isOpen ? m.ew : m.cw;
    }
    axisEnd = x + 40;
    drawAxis(0);
    document.getElementById("axis-t").setAttribute("x", x + 46);
    svg.setAttribute("width", x + 70);
    drawFindings();
  }

  const pop = document.getElementById("pop");
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const heading = (label, color, topic) =>
    `<span class="term" style="color:${color}">${esc(label).toUpperCase()}</span>`
    + `<span class="topic">${esc(topic)}</span>`;

  // Show the popup at a position on the page, moved left if it would leave the page.
  function openPopup(content, left, top) {
    pop.innerHTML = `<button class="close" aria-label="${data.texts["Close"]}">×</button>` + content;
    pop.style.display = "block";
    const maxLeft = document.documentElement.scrollWidth - pop.offsetWidth - 10;
    pop.style.left = Math.max(10, Math.min(left, maxLeft)) + "px";
    pop.style.top = Math.max(40, top) + "px";
  }
  function closePopup() {
    pop.style.display = "none";
  }

  // Popup with the source record of a result.
  function showSource(id, box) {
    const d = data.details[id];
    if (!d) return;
    const source = d.url ? `<a href="${esc(d.url)}" target="_blank">${esc(d.source)} ↗</a>`
                         : esc(d.source);
    const quote = d.quote ? `<blockquote>“${esc(d.quote)}”</blockquote>`
                          : `<div class="meta"><i>${data.texts["No source passage recorded."]}</i></div>`;
    const findings = d.findings.map((f) =>
      `<p class="f"><b style="color:${data.colors[f.kind]}">${esc(data.labels[f.kind])}</b> `
      + `(${esc(f.topic)}): ${esc(f.text)}</p>`).join("");
    const r = box.getBoundingClientRect();
    openPopup(
      heading(d.term, d.color, d.topic)
      + `<div class="text">${esc(d.text)}</div>`
      + `<div class="meta">${data.texts["Meeting"]}: <b>${esc(d.meeting)}</b>, ${esc(d.date)}<br>`
      + `${data.texts["Document"]}: ${source}</div>` + quote + findings,
      r.right + 10 + window.scrollX, r.top + window.scrollY);
  }

  // Popup for a curve: what the LLM found and why, with the results it connects.
  function showFinding(index, event) {
    const f = data.findings[index];
    const rows = f.ids.map((id) => data.details[id]).filter(Boolean).map((d) =>
      `<li>${heading(d.term, d.color, d.topic)}<br>${esc(d.text)}`
      + `<div class="meta">${esc(d.meeting)}, ${esc(d.date)}</div></li>`).join("");
    openPopup(
      heading(data.labels[f.kind], data.colors[f.kind], f.topic)
      + `<div class="why">${data.texts["Explanation by the LLM"]}</div>`
      + `<div class="text">${esc(f.explanation || data.texts["No explanation given."])}</div>`
      + `<ul class="linked">${rows}</ul>`,
      event.pageX + 12, event.pageY - 20);
  }

  pop.addEventListener("click", (e) => {
    if (e.target.closest(".close")) closePopup();
    e.stopPropagation();
  });
  document.addEventListener("click", closePopup);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closePopup();
  });

  svg.addEventListener("click", (event) => {
    const edge = event.target.closest(".edge");
    if (edge) {
      event.stopPropagation();
      showFinding(Number(edge.dataset.f), event);
      return;
    }
    const item = event.target.closest(".item");
    if (item) {
      event.stopPropagation();
      showSource(item.dataset.id, item);
      return;
    }
    closePopup();
    const toggle = event.target.closest(".toggle");
    if (!toggle) return;
    const key = toggle.dataset.key;
    open.has(key) ? open.delete(key) : open.add(key);
    layout();
  });
  document.getElementById("expand-all").onclick = () => {
    data.months.forEach((m) => open.add(m.key));
    layout();
  };
  document.getElementById("collapse-all").onclick = () => {
    open.clear();
    layout();
  };
  layout();
})();
