"use strict";

// Longer sentences make poor cards, and some sources' longest are page debris.
const LONGEST = 50;
const GLOSS = /<b>([^<[]*)\[([^\]]*)\]<\/b>/g;
// Typed above a grammar card's Meaning and joined onto its first line on submit.
const EXPLANATION = "Meaning (日本語)";
// Grammar fields the Japanese dictionaries offer alternatives for, by what they call it.
const SUGGESTED = { [EXPLANATION]: "meaning", Formation: "formation" };
// Anki's furigana filter: a reading in brackets after the text it reads, as 暑[あつ].
const RUBY = / ?([^ >]+?)\[(.+?)\]/g;
// The fields holding the examples, kept below the rest of the card.
const EXAMPLE_FIELDS = ["Expression", "Reading", "Sentence-Kana", "Sentence-English", "Sentence_Japanese", "Sentence_English"];
const CROSS = '<svg viewBox="0 0 10 10" width="10" height="10" aria-hidden="true"><path d="M1 1l8 8M9 1L1 9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';

const el = (id) => document.getElementById(id);
let chosen = [];
let entry = null;
let written = null;
let point = null;
let sentences = [];
let candidates = [];
let built = {};
let builds = 0;
let inputs = {};
let templates = {};
let side = "back";

const kind = () => document.querySelector('[name="note-type"]:checked').value;
const isGrammar = () => kind() === "Japanese grammar";
const mode = () => document.querySelector('[name="examples"]:checked').value;
const count = (id) => Number(el(id).value) || 1;
const deckKey = () => `deck:${kind()}`;

async function api(path, options) {
  const response = await fetch(path, options);
  // A failure that never reached the routes answers in plain text, not JSON.
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.detail || `${response.status} ${response.statusText}`);
  return body;
}

const send = (path, value) => api(path, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(value),
});

function show(node, message) {
  node.textContent = message || "";
  node.hidden = !message;
}

function replace(list, children) {
  list.replaceChildren(...children);
}

function empty(message) {
  const item = document.createElement("li");
  item.className = "empty";
  item.textContent = message;
  return item;
}

// The note type: each one is its own flow off the same search box.

el("note-type").onchange = () => {
  reset();
  el("word").placeholder = isGrammar() ? "てしまう, te shimau" : "新聞, shinbun";
  el("flow-placeholder").textContent = isGrammar()
    ? "Look up a grammar point, in Japanese, romaji or English."
    : "Look up a word, in kanji, kana or romaji.";
  pickDeck();
  el("word").value = "";
  el("word").focus();
};

// Fixed shows the same examples every review; Random draws that many from a larger set.
el("examples").onchange = async () => {
  localStorage.setItem("examples", mode());
  showExamples();
  if (el("step-sentences").hidden) return;
  drawExamples();
  await buildFields();
};

function showExamples() {
  el("example-picking").hidden = mode() === "none";
  el("pool-row").hidden = mode() !== "random";
}

// Each note type opens on the deck set as its default.
function pickDeck() {
  const deck = localStorage.getItem(deckKey());
  if ([...el("deck").options].some((option) => option.value === deck)) el("deck").value = deck;
  showDefault();
}

function showDefault() {
  const set = el("deck").value === localStorage.getItem(deckKey());
  el("default-deck").disabled = set;
  el("default-deck").textContent = set ? "Default" : "Set default";
}

el("default-deck").onclick = () => {
  localStorage.setItem(deckKey(), el("deck").value);
  showDefault();
};

// The word.

el("word-form").onsubmit = async (event) => {
  event.preventDefault();
  const query = el("word").value.trim();
  if (!query) return;
  reset();
  if (isGrammar()) return findGrammar(query);
  const senses = await api(`/api/lookup?q=${encodeURIComponent(query)}`);
  el("step-senses").hidden = false;
  replace(el("senses"), senses.length
    ? senses.map((row, index) => senseRow(row, senses[index - 1]))
    : [empty(`Nothing in JMdict is spelled ${query}.`)]);
  el("custom-written").value = query;
  el("custom").open = !senses.length;
  await guessReading();
};

async function guessReading() {
  const word = el("custom-written").value.trim();
  el("custom-reading").value = word ? await api(`/api/kana?q=${encodeURIComponent(word)}`) : "";
}

el("custom-written").onchange = guessReading;

// A word JMdict does not have, or a form it does not list. The rest of the flow
// reads these five keys, so a sense written by hand fits it.
el("custom-form").onsubmit = async (event) => {
  event.preventDefault();
  const word = el("custom-written").value.trim();
  if (!word) return;
  entry = null;
  for (const node of el("senses").children) node.classList.remove("chosen");
  chosen = [{
    seq: 0,
    kanji: word,
    reading: el("custom-reading").value.trim(),
    pos: el("custom-pos").value.trim(),
    gloss: el("custom-gloss").value.trim(),
  }];
  await useWord([word]);
};

// The grammar point.

async function findGrammar(query) {
  const points = await api(`/api/grammar?q=${encodeURIComponent(query)}`);
  el("step-grammar").hidden = false;
  replace(el("grammar-points"), points.length
    ? points.map(grammarRow)
    : [empty(`No grammar point matches ${query}.`)]);
  // A point the database lacks starts as its name alone; the rest is written on the card.
  el("own-point").textContent = `Write ${query} yourself`;
  el("own-point").onclick = () => usePoint({
    grammar: query,
    meaning: "",
    formation: "",
    pattern: query.replace(/[～〜~]/g, ""),
    examples: [],
    explanations: [],
  });
}

el("change-point").onclick = () => {
  el("grammar-points").classList.remove("settled");
  el("change-point").hidden = true;
};

function grammarRow(row) {
  const item = document.createElement("li");
  const name = document.createElement("b");
  name.lang = "ja";
  name.textContent = row.grammar;
  const level = document.createElement("span");
  level.className = "reading";
  level.textContent = row.level;
  const source = document.createElement("span");
  source.className = "badge";
  source.textContent = row.source;
  const meaning = document.createElement("div");
  meaning.className = "en";
  // A point only the Japanese dictionaries have is described in Japanese.
  meaning.textContent = row.meaning || row.explanations[0]?.meaning || "";
  item.append(name, level, source);
  if (row.explanations.length) {
    const mark = document.createElement("span");
    mark.className = "explained";
    mark.lang = "ja";
    mark.title = "Has a Japanese explanation";
    mark.textContent = "日";
    item.append(mark);
  }
  item.append(meaning);
  item.onclick = () => usePoint(row, item);
  return item;
}

async function usePoint(row, item) {
  point = row;
  sentences = [];
  drawChosen();
  for (const node of el("grammar-points").children) {
    node.classList.toggle("chosen", node === item);
  }
  // The other results step aside until the point is changed.
  el("grammar-points").classList.add("settled");
  el("change-point").hidden = false;
  el("step-sentences").hidden = false;
  el("sentence-query").value = row.pattern;
  await findSentences(row.pattern);
  drawExamples();
  checkDuplicates(row.grammar);
  await buildFields();
}

function senseRow(row, previous) {
  const item = document.createElement("li");
  // Senses arrive grouped by entry; mark where one word ends and the next begins.
  if (previous && previous.seq !== row.seq) item.classList.add("new-entry");
  const spelling = document.createElement("b");
  spelling.textContent = row.kanji || row.reading;
  const reading = document.createElement("span");
  reading.className = "reading";
  reading.textContent = row.reading;
  const pos = document.createElement("span");
  pos.className = "pos";
  pos.textContent = row.pos;
  const gloss = document.createElement("div");
  gloss.textContent = row.gloss;
  item.append(spelling, reading, pos, gloss);
  item.sense = row;
  item.onclick = () => toggleSense(row);
  return item;
}

// The meaning, one or several.

async function toggleSense(row) {
  // Senses of different entries are different words, so they never share a card.
  if (chosen.length && chosen[0].seq !== row.seq) chosen = [];

  const already = chosen.indexOf(row);
  if (already === -1) chosen.push(row);
  else chosen.splice(already, 1);

  for (const node of el("senses").children) {
    node.classList.toggle("chosen", chosen.includes(node.sense));
  }

  if (!chosen.length) {
    entry = null;
    el("spellings-row").hidden = true;
    el("step-sentences").hidden = el("step-review").hidden = true;
    return;
  }

  if (entry === row.seq) return buildFields();
  entry = row.seq;
  await useWord(await api(`/api/forms?seq=${row.seq}`));
}

// The spelling.

async function useWord(forms) {
  replace(el("spellings"), forms.map(spellingChip));
  el("spellings-row").hidden = forms.length < 2;
  el("step-sentences").hidden = false;
  await useSpelling(forms[0]);
}

function spellingChip(form) {
  const chip = document.createElement("button");
  chip.type = "button";
  chip.lang = "ja";
  chip.textContent = form;
  chip.onclick = () => useSpelling(form);
  return chip;
}

async function useSpelling(form) {
  written = form;
  for (const chip of el("spellings").children) {
    chip.classList.toggle("chosen", chip.textContent === form);
  }
  el("sentence-query").value = form;
  await findSentences(form);
  drawExamples();
  checkDuplicates(form);
  await buildFields();
}

function checkDuplicates(q) {
  api(`/api/duplicates?model=${encodeURIComponent(kind())}&q=${encodeURIComponent(q)}`)
    .then((existing) => show(el("dupe"), existing.length ? `Already in Anki: ${existing.join(", ")}.` : ""))
    .catch(() => show(el("dupe"), ""));
}

// The examples.

// The same Japanese may come with different translations, each its own example.
const same = (a, b) => a.jp === b.jp && a.en === b.en;
const has = (row) => sentences.some((picked) => same(picked, row));

el("sentence-form").onsubmit = (event) => {
  event.preventDefault();
  findSentences(el("sentence-query").value.trim());
};

// Translated candidates at random, taken from the grammar sources in turn, then
// from Tatoeba, whose matches are only literal.
function drawExamples() {
  const size = { fixed: count("shown"), random: Math.max(count("shown"), count("pool")), none: 0 }[mode()];
  const shuffled = (rows = []) => rows.map((row) => [Math.random(), row]).sort((a, b) => a[0] - b[0]).map(([, row]) => row);
  const { Tatoeba, ...curated } = Object.groupBy(candidates.filter((row) => row.en), (row) => row.source ?? row.from);
  const sources = Object.values(curated).map(shuffled);
  const longest = Math.max(0, ...sources.map((rows) => rows.length));
  const turns = Array.from({ length: longest }, (_, n) => sources.map((rows) => rows[n])).flat().filter(Boolean);
  sentences = [...turns, ...shuffled(Tatoeba)].slice(0, size);
  drawChosen();
}

el("shown").onchange = el("pool").onchange = el("redraw").onclick = async () => {
  localStorage.setItem("shown", el("shown").value);
  localStorage.setItem("pool", el("pool").value);
  drawExamples();
  await buildFields();
};

el("own-sentence-form").onsubmit = async (event) => {
  event.preventDefault();
  const row = { jp: el("own-jp").value.trim(), en: el("own-en").value.trim(), from: "own" };
  if (!row.jp) return;
  el("own-jp").value = el("own-en").value = "";
  if (!has(row)) await pickSentence(row);
};

async function findSentences(query) {
  if (!query) return;
  // A grammar point brings its own examples, sure to use it; Tatoeba matches follow.
  const curated = isGrammar() && point ? point.examples.map((row) => ({ ...row, from: "curated" })) : [];
  const matches = await api(`/api/sentences?q=${encodeURIComponent(query)}`);
  candidates = [...curated, ...matches.map((row) => ({ ...row, from: "Tatoeba" }))]
    .filter((row, index, all) => row.jp.length <= LONGEST && all.findIndex((other) => same(other, row)) === index);
  replace(el("sentences"), candidates.length
    ? candidates.map(sentenceRow)
    : [empty(`No example uses ${query}.`)]);
}

function sentenceRow(row) {
  const item = document.createElement("li");
  const jp = document.createElement("div");
  jp.lang = "ja";
  jp.textContent = row.jp;
  if (row.from === "curated") {
    const tag = document.createElement("span");
    tag.className = "badge";
    tag.textContent = row.note ? `${row.source}（${row.note}）` : row.source;
    jp.append(tag);
  }
  const en = document.createElement("div");
  en.className = row.en ? "en" : "en missing";
  en.textContent = row.en || "no translation";
  item.append(jp, en);
  item.row = row;
  item.classList.toggle("chosen", has(row));
  item.onclick = () => pickSentence(row);
  return item;
}

async function pickSentence(row) {
  if (has(row)) sentences = sentences.filter((picked) => !same(picked, row));
  else sentences = [...sentences, row];
  drawChosen();
  await buildFields();
}

function drawChosen() {
  for (const node of el("sentences").children) {
    node.classList.toggle("chosen", Boolean(node.row && has(node.row)));
  }
  el("chosen").hidden = !isGrammar();
  replace(el("chosen"), sentences.map(chosenRow));
}

function chosenRow(row) {
  const item = document.createElement("li");
  const jp = document.createElement("span");
  jp.lang = "ja";
  jp.textContent = row.jp;
  const drop = document.createElement("button");
  drop.type = "button";
  drop.title = "Take it off the card";
  drop.innerHTML = CROSS;
  drop.onclick = () => pickSentence(row);
  const en = document.createElement("div");
  en.className = "en";
  en.textContent = row.en;
  const note = document.createElement("input");
  note.placeholder = "Nuance, shown as [nuance] after the translation";
  note.value = row.note || "";
  note.oninput = () => {
    row.note = note.value;
    buildFields();
  };
  item.append(jp, drop, en, note);
  return item;
}

// The card.

async function buildFields() {
  // Nuances rebuild on every keystroke, so only the latest build may draw.
  const mine = ++builds;
  const fresh = isGrammar()
    ? await send("/api/grammar/fields", { point, sentences })
    : await send("/api/fields", { senses: chosen, sentences, written });
  if (mine !== builds) return;
  const explained = isGrammar() ? point.explanations.find((e) => e.meaning)?.meaning ?? "" : "";
  const fields = isGrammar() ? { Grammar: fresh.Grammar, [EXPLANATION]: explained, ...fresh } : fresh;
  el("step-review").hidden = false;
  show(el("error"), "");

  // A field keeps what was typed into it until what it is built from changes.
  const typed = {};
  for (const [name, box] of Object.entries(inputs)) {
    if (built[name] === fields[name]) typed[name] = box.value;
  }
  built = fields;
  inputs = {};
  const rows = Object.entries(fields).map(([name, value]) => {
    const row = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = name;
    // Line breaks show as lines here and go back to <br> on submit.
    const box = document.createElement("textarea");
    box.value = typed[name] ?? value.replace(/<br\s*\/?>/gi, "\n");
    box.rows = box.value.split("\n").length;
    box.lang = "ja";
    if (name === "Reading" || name === "Sentence_Japanese") box.oninput = drawChips;
    box.addEventListener("input", preview);
    inputs[name] = box;
    row.append(caption, box);
    if (name === EXPLANATION) {
      box.placeholder = "Write one, or pick one below";
      // The dictionaries below keep every explanation, so leaving one off loses nothing.
      const clear = document.createElement("button");
      clear.type = "button";
      clear.className = "clear";
      clear.textContent = "Clear";
      clear.onclick = () => {
        box.value = "";
        box.dispatchEvent(new Event("input"));
      };
      caption.append(clear);
    }
    return [name, [row, ...suggestions(name, box)]];
  });
  const part = (examples) => rows.filter(([name]) => EXAMPLE_FIELDS.includes(name) === examples).flatMap(([, nodes]) => nodes);
  replace(el("fields"), part(false));
  replace(el("sentence-fields"), part(true));
  el("example-fields").hidden = !sentences.length;

  drawChips();
  warn();
  preview();
}

// What the Japanese dictionaries say for a field, each a click away from filling it.
function suggestions(name, box) {
  const key = SUGGESTED[name];
  if (!isGrammar() || !key) return [];
  const seen = new Set();
  const found = point.explanations.filter((e) => e[key] && !seen.has(e[key]) && seen.add(e[key]));
  if (!found.length) return [];

  const list = document.createElement("details");
  list.className = "suggestions";
  const summary = document.createElement("summary");
  summary.textContent = `${found.length} from the dictionaries`;
  list.append(summary, ...found.map((e) => {
    const item = document.createElement("div");
    item.className = "suggestion";
    item.lang = "ja";
    item.title = "Use this";
    const source = document.createElement("span");
    source.className = "badge";
    source.textContent = e.usage ? `${e.source}（${e.usage}）` : e.source;
    const text = document.createElement("div");
    text.textContent = e[key];
    item.append(source, text);
    if (key === "meaning" && e.detail) {
      const detail = document.createElement("div");
      detail.className = "detail";
      detail.textContent = e.detail;
      item.append(detail);
    }
    if (e.url) {
      const link = document.createElement("a");
      link.href = e.url;
      link.target = "_blank";
      link.rel = "noreferrer";
      link.textContent = "source";
      link.onclick = (event) => event.stopPropagation();
      item.append(link);
    }
    item.onclick = () => {
      box.value = e[key];
      box.dispatchEvent(new Event("input"));
    };
    return item;
  }));
  return [list];
}

for (const name of ["front", "back"]) {
  el(`show-${name}`).onclick = () => {
    side = name;
    preview();
  };
}

// The card as Anki will draw it, from the note type's own template and styling.
async function preview() {
  const model = kind();
  templates[model] ??= await api(`/api/template?model=${encodeURIComponent(model)}`).catch(() => null);
  const card = templates[model];
  const frame = el("preview");
  el("preview").hidden = el("sides").hidden = !card;
  el("show-front").classList.toggle("chosen", side === "front");
  el("show-back").classList.toggle("chosen", side === "back");
  if (!card || el("step-review").hidden) return;

  const values = fieldValues();
  const doc = frame.contentDocument;
  doc.querySelector("style").textContent = card.css;
  // Anki draws a card inside #qa, the one child a card's own layout sees.
  const front = render(card.front, values);
  const html = side === "front" ? front : render(card.back, { ...values, FrontSide: front });
  doc.body.innerHTML = `<div id="qa">${html}</div>`;
  // Anki runs a card's scripts once its HTML is in place, which innerHTML alone does not.
  for (const old of doc.querySelectorAll("script")) {
    const script = doc.createElement("script");
    script.textContent = old.textContent;
    old.replaceWith(script);
  }
  // Measured at no height, so a card styled to fill the window fits its content instead.
  frame.style.height = "0";
  frame.style.height = `${doc.documentElement.scrollHeight}px`;
}

function render(template, values) {
  return template
    .replace(/{{([#^])\s*(.+?)\s*}}([\s\S]*?){{\/\s*\2\s*}}/g, (_, kind, name, inner) =>
      (Boolean(values[name]) === (kind === "#") ? inner : ""))
    .replace(/{{(.+?)}}/g, (_, tag) => {
      const filters = tag.split(":").map((part) => part.trim());
      const value = values[filters.pop()] ?? "";
      return filters.includes("furigana") ? value.replace(RUBY, "<ruby><rb>$1</rb><rt>$2</rt></ruby>") : value;
    });
}

function drawChips() {
  const reading = inputs["Reading"] || inputs["Sentence_Japanese"];
  // One chip per distinct reading, which drops it wherever it occurs.
  const found = new Map([...reading.value.matchAll(GLOSS)].map((match) => [match[0], match]));
  el("chips-row").hidden = !found.size;
  replace(el("chips"), [...found.values()].map((match) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.lang = "ja";
    chip.textContent = `${match[1]}[${match[2]}]`;
    chip.onclick = () => {
      reading.value = reading.value.replaceAll(match[0], match[1]);
      reading.dispatchEvent(new Event("input"));
    };
    return chip;
  }));
}

function warn() {
  show(el("notes"), sentences.some((row) => !row.en) ? "An example has no translation." : "");
}

function fieldValues() {
  const values = Object.fromEntries(
    Object.entries(inputs).map(([name, box]) => [name, box.value.trim().replaceAll("\n", "<br>")]),
  );
  if (isGrammar()) {
    values.Meaning = [values[EXPLANATION], values.Meaning].filter(Boolean).join("<br>");
    delete values[EXPLANATION];
  }
  values.Shown = mode() === "random" ? String(count("shown")) : "";
  return values;
}

el("submit").onclick = async () => {
  const values = fieldValues();
  if (!el("deck").value) return show(el("error"), "Choose a deck.");

  const deck = el("deck").value;
  try {
    const added = await send("/api/note", { deck, model: kind(), fields: values });
    reset();
    el("done-text").textContent = `Added ${values["Vocabulary-Kanji"] || values["Grammar"]} to ${deck}.`;
    el("browse").onclick = () => send("/api/browse", { id: added.id });
    el("done").hidden = false;
    el("word").value = "";
    el("word").focus();
  } catch (failure) {
    show(el("error"), failure.message);
  }
};

function reset() {
  chosen = [];
  entry = null;
  written = null;
  point = null;
  sentences = [];
  candidates = [];
  built = {};
  inputs = {};
  el("spellings-row").hidden = el("change-point").hidden = true;
  el("grammar-points").classList.remove("settled");
  for (const id of ["step-grammar", "step-senses", "step-sentences", "step-review"]) el(id).hidden = true;
  for (const id of ["dupe", "notes", "error"]) show(el(id), "");
  el("done").hidden = true;
}

// Preferences.

el("known-form").onsubmit = async (event) => {
  event.preventDefault();
  const word = el("known-word").value.trim();
  if (!word) return;
  drawKnown(await send("/api/known", { word }));
  el("known-word").value = "";
  if (chosen.length || point) await buildFields();
};

el("reading-form").onsubmit = async (event) => {
  event.preventDefault();
  const word = el("reading-word").value.trim();
  const kana = el("reading-kana").value.trim();
  if (!word || !kana) return;
  drawReadings(await send("/api/readings", { word, kana }));
  el("reading-word").value = el("reading-kana").value = "";
  if (chosen.length || point) await buildFields();
};

function tag(text, remove) {
  const item = document.createElement("li");
  item.lang = "ja";
  item.textContent = text;
  const drop = document.createElement("button");
  drop.type = "button";
  drop.title = "Remove";
  drop.innerHTML = CROSS;
  drop.onclick = async () => {
    await remove();
    if (chosen.length || point) await buildFields();
  };
  item.append(drop);
  return item;
}

function drawKnown(words) {
  replace(el("known"), words.map((word) => tag(word, async () =>
    drawKnown(await api(`/api/known/${encodeURIComponent(word)}`, { method: "DELETE" })))));
}

function drawReadings(readings) {
  replace(el("readings"), Object.entries(readings).map(([word, kana]) =>
    tag(`${word} → ${kana}`, async () =>
      drawReadings(await api(`/api/readings/${encodeURIComponent(word)}`, { method: "DELETE" })))));
}

// Start.

// A failure nothing else caught still has to reach the page.
window.onunhandledrejection = (event) => show(el("health"), event.reason.message);

(async function start() {
  // A standards-mode document the preview redraws in place.
  const doc = el("preview").contentDocument;
  doc.open();
  doc.write('<!doctype html><html><head><base target="_blank"><style></style></head><body class="card"></body></html>');
  doc.close();

  try {
    const health = await api("/api/health");
    if (!health.anki) show(el("health"), health.detail);
    else {
      const gaps = Object.entries(health.models)
        .filter(([, missing]) => missing.length)
        .map(([model, missing]) => `${model} is missing ${missing.join(", ")}.`);
      if (gaps.length) show(el("health"), gaps.join(" "));
    }

    const examples = localStorage.getItem("examples");
    if (examples) document.querySelector(`[name="examples"][value="${examples}"]`).checked = true;
    el("shown").value = localStorage.getItem("shown") || el("shown").value;
    el("pool").value = localStorage.getItem("pool") || el("pool").value;
    showExamples();
    const saved = await api("/api/prefs");
    drawKnown(saved.known);
    drawReadings(saved.readings);

    // Only Anki knows the decks, and health has just said whether it is there.
    if (!health.anki) return;
    const decks = await api("/api/decks");
    replace(el("deck"), decks.map((name) => new Option(name, name)));
    pickDeck();
    el("deck").onchange = showDefault;
  } catch (failure) {
    show(el("health"), failure.message);
  }
})();
