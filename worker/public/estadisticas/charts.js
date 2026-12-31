// The flat charts. Each one fills a section with a title, the drawing and the same data as a table.

export function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  const { text, style, ...rest } = options;
  if (text !== undefined) node.textContent = text;
  if (style) for (const [name, value] of Object.entries(style)) node.style.setProperty(name, value);
  for (const [name, value] of Object.entries(rest)) {
    if (value !== undefined && value !== false) node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c != null));
  return node;
}

const SVG = "http://www.w3.org/2000/svg";
function shape(tag, attributes, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

export const decimal = (x) => x.toLocaleString("es-AR", { maximumFractionDigits: 1 });

export function table(head, rows, open = false) {
  return el("details", { open }, el("summary", { text: "Ver en tabla" }), el("div", { class: "scroll" },
    el("table", {},
      el("thead", {}, el("tr", {}, ...head.map((text) => el("th", { scope: "col", text })))),
      el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((text, i) => (
        i ? el("td", { text }) : el("th", { scope: "row", text })))))))));
}

const legend = (series) => el("div", { class: "key" },
  ...series.map(({ label, color }) => el("span", { class: color, text: label })));

/**
 * Horizontal bars, one row per item, stacked when there are several series.
 * rows: [{ label, note, values: [number], color, onpick, current }]. A full bar is `most`, or else
 * the longest row.
 */
export function bars({ rows, series, most }) {
  const top = most ?? Math.max(1, ...rows.map((r) => r.values.reduce((a, b) => a + b, 0)));
  const list = el("ul", { class: "bars" }, ...rows.map((row) => {
    const name = row.onpick ? el("button", { text: row.label }) : el("span", { text: row.label });
    if (row.onpick) name.addEventListener("click", row.onpick);
    if (row.note) name.append(el("small", { text: row.note }));
    const said = series.map((s, i) => `${s.label}: ${row.values[i]}`).join(", ");
    return el("li", { "aria-current": row.current },
      el("div", { class: "name" }, name),
      el("div", { class: "track", title: said }, ...row.values.map((value, i) => value > 0 && el("i", {
        class: row.color ?? series[i].color, style: { width: `${(value / top) * 100}%` },
      })).filter(Boolean)),
      el("b", { text: row.values.join(" + ") }));
  }));
  return series.length > 1 ? [legend(series), list] : [list];
}

/**
 * One column per match and one block per goal or assist, in a row for each venue.
 * rows: [{ label, matches: [{ order, gameweek, values: [number], said }] }]. Below, what the last match
 * touched or pointed at says; at first, the latest one.
 */
export function strips({ rows, series }) {
  const all = rows.flatMap((r) => r.matches);
  const slots = Math.max(...rows.map((r) => r.matches.length));
  const height = Math.max(1, ...all.map((m) => m.values.reduce((a, b) => a + b, 0)));
  const note = el("p", { class: "reading" });
  let chosen = null;
  const nodes = new Map();
  const read = (match) => {
    chosen?.classList.remove("on");
    chosen = nodes.get(match);
    chosen.classList.add("on");
    note.textContent = match.said;
  };
  const drawn = rows.map((row) => el("div", {},
    el("h3", { text: row.label }),
    row.matches.length ? el("div", { class: "strip", style: { "--slots": slots, "--height": height } },
      ...row.matches.map((match) => {
        const column = el("div", { class: "column", title: match.said },
          el("div", { class: "blocks" }, ...match.values.flatMap((n, i) => (
            Array.from({ length: n }, () => el("i", { class: series[i].color }))))),
          el("small", { text: match.gameweek }));
        for (const event of ["pointerenter", "click"]) column.addEventListener(event, () => read(match));
        nodes.set(match, column);
        return column;
      })) : el("p", { text: "Todavía no jugó." })));
  read(all.reduce((a, b) => (b.order > a.order ? b : a)));
  return [legend(series), ...drawn, note];
}

/** Two lines that add up over the gameweeks, with the values of the one under the pointer. */
export function lines({ points, series }) {
  const box = el("div", { class: "lines" });
  const note = el("p", { class: "reading" });
  const read = (p) => {
    note.textContent = `Fecha ${p.gameweek}: ${series.map((s) => `${decimal(p[s.key])} ${s.label === "G+A" ? s.label : s.label.toLowerCase()}`).join(", ")}`;
  };
  let drawn = 0;

  function draw() {
    const width = box.clientWidth, height = 240;
    if (!width || width === drawn) return;
    drawn = width;
    const edge = { left: 30, right: 92, top: 14, bottom: 26 };
    const last = points.at(-1);
    const most = Math.max(1, ...series.map((s) => last[s.key]));
    const step = [1, 2, 5, 10, 20, 50].find((n) => most / n <= 5) ?? 100;
    const top = Math.ceil(most / step) * step;
    const x = (i) => edge.left + (points.length > 1 ? i / (points.length - 1) : 0.5)
      * (width - edge.left - edge.right);
    const y = (v) => height - edge.bottom - (v / top) * (height - edge.top - edge.bottom);
    const svg = shape("svg", {
      viewBox: `0 0 ${width} ${height}`, role: "img",
      "aria-label": series.map((s) => `${s.label}: ${decimal(last[s.key])}`).join(", "),
    });
    for (let v = 0; v <= top; v += step) {
      svg.append(shape("line", { class: "grid", x1: edge.left, x2: width - edge.right, y1: y(v), y2: y(v) }),
        shape("text", { x: edge.left - 8, y: y(v) + 4, "text-anchor": "end" }, v));
    }
    const every = Math.ceil(points.length / 8);
    points.forEach((p, i) => {
      if (i % every === 0) svg.append(shape("text", { x: x(i), y: height - 6, "text-anchor": "middle" }, p.gameweek));
    });
    // Names at the end of each line, pushed apart when the lines finish close together.
    const ends = series.map((s) => ({ ...s, at: y(last[s.key]) })).sort((a, b) => a.at - b.at);
    if (ends[1].at - ends[0].at < 32) {
      const middle = Math.max(edge.top + 16, Math.min(height - edge.bottom - 16, (ends[0].at + ends[1].at) / 2));
      ends[0].at = middle - 16;
      ends[1].at = middle + 16;
    }
    const cursor = shape("line", { class: "cursor", y1: edge.top, y2: height - edge.bottom, visibility: "hidden" });
    svg.append(cursor);
    for (const s of ends) {
      svg.append(shape("polyline", {
        class: `line ${s.color}`, points: points.map((p, i) => `${x(i)},${y(p[s.key])}`).join(" "),
      }), shape("circle", { class: `dot ${s.color}`, r: 4.5, cx: x(points.length - 1), cy: y(last[s.key]) }));
      const label = shape("text", { class: "end", x: width - edge.right + 12, y: s.at }, decimal(last[s.key]));
      label.append(shape("tspan", { x: width - edge.right + 12, dy: 14 }, s.label));
      svg.append(label);
    }
    svg.addEventListener("pointermove", (e) => {
      const at = (e.clientX - svg.getBoundingClientRect().left - x(0)) / Math.max(1, x(1) - x(0));
      const i = Math.max(0, Math.min(points.length - 1, Math.round(at)));
      cursor.setAttribute("x1", x(i));
      cursor.setAttribute("x2", x(i));
      cursor.setAttribute("visibility", "visible");
      read(points[i]);
    });
    svg.addEventListener("pointerleave", () => {
      cursor.setAttribute("visibility", "hidden");
      read(last);
    });
    box.replaceChildren(svg);
  }
  read(points.at(-1));
  new ResizeObserver(draw).observe(box);
  return [box, note];
}

export function fill(id, title, ...content) {
  document.getElementById(id).replaceChildren(el("h2", { text: title }), ...content.flat());
}
