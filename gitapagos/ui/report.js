"use strict";
const $ = id => document.getElementById(id);
const run = JSON.parse($("run").textContent);
const { trials, holdout, winner } = run;
const finalist = trials[winner];
const num = i => String(i).padStart(2, "0");
let selected = winner;
let view = winner ? "diff" : "training";
let timer = null;

// Run data is untrusted text, including file names, model output and patches.
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + name);
  svg.append(use);
  return svg;
}

function download(filename, data, type) {
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([data], {type}));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function values(node, entries) {
  for (const [label, value] of entries) {
    node.append(el("dt", label), el("dd", value));
  }
  return node;
}

function headline() {
  document.title = run.name + " · Gitápagos";
  $("title").textContent = run.name;
  $("goal").textContent = run.objective;
  $("count").textContent = trials.length + " tested";
  $("save").hidden = !run.ready;
  if (run.ready) {
    $("decision").append(icon("tick"), "Ready for review");
    $("save").title = "Download the finalist’s patch against the original harness";
    $("save").onclick = () => download("candidate.patch", finalist.patch, "text/plain");
  } else {
    $("decision").textContent = "Keep original";
    $("decision").className = "hold";
    $("verdict").hidden = false;
    $("verdict").textContent = run.reason;
  }
  for (const [id, score] of [["train", finalist.train], ["holdout", holdout]]) {
    $(id).append(el("i", score.before + "/" + score.total), icon("arrow"), score.after + "/" + score.total);
    $(id).setAttribute("aria-label", score.before + " to " + score.after + " of " + score.total);
  }
  $("lost").textContent = finalist.train.lost.length + holdout.lost.length;
  $("json").onclick = () => download("run.json", JSON.stringify(run, null, 2) + "\n", "application/json");
  values($("details"), [
    ["Engine", run.engine],
    ["Model ID", run.model],
    ["Proposal limit", run.budget],
    ["Targets", run.files.join("\n")],
    ["Finalist", winner ? "#" + num(winner) : "None"],
    ["Run SHA-256", run.fingerprint],
  ]);
  $("rule").textContent = "The headline compares the training winner to the original. Only those two see the holdout. A patch needs more passes on both sets and no new failures.";
}

function trail() {
  for (const t of trials) {
    const button = el("button", undefined, "trial" + (t.train.lost.length ? " bad" : ""));
    const title = el("span", t.title, "trial-name");
    const bar = el("span", undefined, "bar");
    const fill = el("span");
    fill.style.width = 100 * t.train.after / t.train.total + "%";
    bar.append(fill);
    title.append(bar);
    button.append(el("span", num(t.id), "num"), title, el("span", t.train.after + "/" + t.train.total, "score"));
    button.onclick = () => { stop(); select(t.id); };
    $("trials").append(button);
    $("chooser").append(new Option(num(t.id) + " · " + t.title + "  (" + t.train.after + "/" + t.train.total + ")", t.id));
  }
  $("replay").hidden = trials.length < 2;
  $("return").onclick = () => { stop(); view = "diff"; select(winner); };
  $("chooser").onchange = () => { stop(); select(Number($("chooser").value)); };
  $("prev").onclick = () => { stop(); select(selected - 1); };
  $("next").onclick = () => { stop(); select(selected + 1); };
}

function showDiff(t) {
  if (!t.id) {
    $("content").append(el("p", "This is the original harness. Open Training to inspect its misses or choose a change to compare."));
    return;
  }
  let code;
  const lines = t.patch.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;
    if (line.startsWith("diff --git ")) {
      const filename = lines[i + 1].slice(6);
      i += 2;
      const diff = el("div", undefined, "diff");
      const header = el("div", undefined, "file");
      header.append(el("b", filename), el("span", "vs original"));
      code = el("code");
      const pre = el("pre");
      pre.tabIndex = 0;
      pre.append(code);
      diff.append(header, pre);
      $("content").append(diff);
    } else {
      const cls = ({"+": "ins", "-": "del", "@": "hunk"})[line[0]];
      code.append(el("span", line, cls));
    }
  }
}

function showCases(t, test) {
  if (test && t.id !== winner && t.id !== 0) {
    $("content").append(el("p", "Held back. Only the original and the selected finalist run on these cases."));
    return;
  }
  const before = test ? holdout.baseline : trials[0].cases;
  const after = test ? (t.id ? holdout.final : holdout.baseline) : t.cases;
  const rows = after.map((item, i) => {
    const old = before[i];
    const label = item.pass ? (old.pass ? "Passed" : "Fixed") : (old.pass ? "Lost" : "Missed");
    const details = el("details");
    const summary = el("summary");
    const row = el("span", item.name, "row");
    row.append(el("span", label, "outcome" + (item.pass ? "" : " bad")));
    summary.append(row);
    const input = typeof item.item === "string" ? item.item : JSON.stringify(item.item, null, 2);
    const data = [["Input", input], ["Expected", item.expected], ["Original", old.actual]];
    if (t.id) data.push(["Candidate", item.actual]);
    details.append(summary, values(el("dl"), data));
    return {label, details};
  });
  const priority = ["Lost", "Fixed", "Missed", "Passed"];
  rows.sort((a, b) => priority.indexOf(a.label) - priority.indexOf(b.label));
  const passed = after.filter(r => r.pass).length;
  $("content").append(el("p", passed + "/" + after.length + " passed. Expand a case to see the input and verdicts."));
  for (const r of rows) $("content").append(r.details);
}

function showView() {
  for (const tab of document.querySelectorAll("[data-view]")) {
    tab.setAttribute("aria-pressed", tab.dataset.view === view);
  }
  $("content").replaceChildren();
  if (view === "diff") showDiff(trials[selected]);
  else showCases(trials[selected], view === "test");
}

function select(id) {
  selected = id;
  $("chooser").value = String(id);
  $("prev").disabled = id === 0;
  $("next").disabled = id === trials.length - 1;
  $("save").hidden = !run.ready || id !== winner;
  $("return").hidden = !winner || id === winner;
  const t = trials[id];
  const active = $("trials").children[id];
  for (const button of $("trials").children) {
    button.setAttribute("aria-pressed", button === active);
  }
  const scroller = $("trials");
  const rect = active.getBoundingClientRect();
  const box = scroller.getBoundingClientRect();
  if (rect.left < box.left || rect.right > box.right) {
    scroller.scrollLeft += rect.left - box.left - (box.width - rect.width) / 2;
  }
  if (rect.top < box.top || rect.bottom > box.bottom) {
    scroller.scrollTop += rect.top - box.top - (box.height - rect.height) / 2;
  }
  const lost = t.train.lost.length;
  let label = "Alternative";
  if (id === 0) label = "Baseline";
  else if (id === winner) label = run.ready ? "Finalist" : "Held back";
  else if (lost) label = "Rejected · " + lost + (lost === 1 ? " regression" : " regressions");
  else if (!t.train.fixed.length) label = "No gain";
  $("tag").textContent = label;
  $("tag").classList.toggle("bad", Boolean(lost) || (id > 0 && id === winner && !run.ready));
  $("lineage").replaceChildren();
  if (id) $("lineage").append(icon("fork"), "From #" + num(t.parent));
  $("candidate").textContent = t.title;
  $("why").textContent = t.reason;
  showView();
}

function stop() {
  clearInterval(timer);
  timer = null;
  $("replay").replaceChildren(icon("play"), "Replay");
}

$("replay").onclick = () => {
  if (timer) { stop(); return; }
  view = "training";
  select(0);
  $("replay").replaceChildren(icon("pause"), "Pause");
  timer = setInterval(() => {
    if (selected + 1 < trials.length) {
      view = "diff";
      select(selected + 1);
    } else {
      stop();
      view = winner ? "diff" : "training";
      select(winner);
    }
  }, 2200);
};

for (const tab of document.querySelectorAll("[data-view]")) {
  tab.onclick = () => { stop(); view = tab.dataset.view; showView(); };
}

headline();
trail();
select(selected);
