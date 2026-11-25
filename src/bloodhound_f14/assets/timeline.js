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

  function drawFindings() {
    const layer = document.getElementById("findings");
    layer.innerHTML = "";
    for (const [fi, f] of data.findings.entries()) {
      for (let n = 0; n + 1 < f.ids.length; n++) {
        const a = anchor(f.ids[n]), b = anchor(f.ids[n + 1]);
        if (!a || !b || (a.key === b.key && a.w === 2 * data.summaryR)) continue;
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
        const color = data.colors[f.kind];
        const path = document.createElementNS(NS, "path");
        path.setAttribute("d", `M${x1},${y1} C${c1x},${c1y} ${c2x},${c2y} ${x2},${y2}`);
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", color);
        path.setAttribute("stroke-width", "2.5");
        const dash = { inconsistency: "7,5", duplicate: "2,4", relation: "10,3,2,3" }[f.kind];
        path.setAttribute("stroke-dasharray", dash);
        path.setAttribute("marker-end", `url(#arrow-${f.kind})`);
        const title = document.createElementNS(NS, "title");
        title.textContent = f.explanation + " (click for details)";
        path.appendChild(title);
        layer.appendChild(path);
        // wide invisible twin of the curve, so it is easy to hover and click
        const hit = document.createElementNS(NS, "path");
        hit.setAttribute("d", path.getAttribute("d"));
        hit.setAttribute("fill", "none");
        hit.setAttribute("stroke", "transparent");
        hit.setAttribute("stroke-width", "14");
        hit.setAttribute("class", "edge");
        hit.dataset.f = fi;
        hit.appendChild(title.cloneNode(true));
        layer.appendChild(hit);
        const mx = (x1 + 3 * c1x + 3 * c2x + x2) / 8, my = (y1 + 3 * c1y + 3 * c2y + y2) / 8 - 4;
        const label = document.createElementNS(NS, "text");
        label.setAttribute("x", mx);
        label.setAttribute("y", my);
        label.setAttribute("text-anchor", "middle");
        label.setAttribute("font-size", "11");
        label.setAttribute("font-weight", "bold");
        label.setAttribute("fill", color);
        label.setAttribute("paint-order", "stroke");
        label.setAttribute("stroke", data.halo);
        label.setAttribute("stroke-width", "4");
        label.textContent = data.labels[f.kind] + " ⓘ";
        label.setAttribute("class", "edge");
        label.dataset.f = fi;
        layer.appendChild(label);
      }
    }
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

  // Popup with the source record of a result.
  const pop = document.getElementById("pop");
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  function showSource(id, box) {
    const d = data.details[id];
    if (!d) return;
    const findings = d.findings.map((f) =>
      `<p class="f"><b style="color:${data.colors[f.kind]}">${esc(data.labels[f.kind])}</b> `
      + `(${esc(f.topic)}): ${esc(f.text)}</p>`).join("");
    pop.innerHTML =
      `<button class="close" aria-label="Close">×</button>`
      + `<span class="term" style="color:${d.color}">${esc(d.term).toUpperCase()}</span>`
      + `<span class="topic">${esc(d.topic)}</span>`
      + `<div class="text">${esc(d.text)}</div>`
      + `<div class="meta">Meeting: <b>${esc(d.meeting)}</b>, ${esc(d.date)}<br>`
      + `Document: ${d.url ? `<a href="${esc(d.url)}" target="_blank">${esc(d.source)} ↗</a>`
                         : esc(d.source)}</div>`
      + (d.quote ? `<blockquote>“${esc(d.quote)}”</blockquote>`
                 : `<div class="meta"><i>No source passage recorded.</i></div>`)
      + findings;
    pop.style.display = "block";
    const r = box.getBoundingClientRect();
    const left = Math.min(r.right + 10 + window.scrollX,
                          document.documentElement.scrollWidth - pop.offsetWidth - 10);
    pop.style.left = Math.max(10, left) + "px";
    pop.style.top = Math.max(40, r.top + window.scrollY) + "px";
  }
  // Popup for a curve: what the LLM found and why, with the results it connects.
  function showFinding(fi, event) {
    const f = data.findings[fi];
    const rows = f.ids.map((id) => {
      const d = data.details[id];
      if (!d) return "";
      return `<li><span class="term" style="color:${d.color}">${esc(d.term).toUpperCase()}</span>`
        + `<span class="topic">${esc(d.topic)}</span><br>${esc(d.text)}`
        + `<div class="meta">${esc(d.meeting)}, ${esc(d.date)}</div></li>`;
    }).join("");
    pop.innerHTML =
      `<button class="close" aria-label="Close">×</button>`
      + `<span class="term" style="color:${data.colors[f.kind]}">`
      + `${esc(data.labels[f.kind]).toUpperCase()}</span>`
      + `<span class="topic">${esc(f.topic)}</span>`
      + `<div class="why">Explanation by the LLM</div>`
      + `<div class="text">${esc(f.explanation || "No explanation given.")}</div>`
      + `<ul class="linked">${rows}</ul>`;
    pop.style.display = "block";
    const left = Math.min(event.pageX + 12,
                          document.documentElement.scrollWidth - pop.offsetWidth - 10);
    pop.style.left = Math.max(10, left) + "px";
    pop.style.top = Math.max(40, event.pageY - 20) + "px";
  }

  pop.addEventListener("click", (e) => {
    if (e.target.closest(".close")) pop.style.display = "none";
    e.stopPropagation();
  });
  document.addEventListener("click", () => { pop.style.display = "none"; });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") pop.style.display = "none";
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
    pop.style.display = "none";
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
