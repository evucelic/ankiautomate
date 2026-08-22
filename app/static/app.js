"use strict";

const LONG_SENTENCE = 40;
const GLOSS = /<b>([^<[]*)\[([^\]]*)\]<\/b>/g;

const el = (id) => document.getElementById(id);
let chosen = [];
let entry = null;
let written = null;
let searched = null;
let point = null;
let sentence = null;
let inputs = {};

const isGrammar = () => el("note-type").value === "grammar";
const deckKey = () => (isGrammar() ? "deck-grammar" : "deck");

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
  el("query-heading").textContent = isGrammar() ? "Grammar" : "Word";
  el("word").placeholder = isGrammar() ? "てしまう" : "新聞";
  el("custom").hidden = isGrammar();
  el("custom-grammar").hidden = !isGrammar();
  pickDeck();
  el("word").value = "";
  el("word").focus();
};

function pickDeck() {
  const saved = localStorage.getItem(deckKey());
  if (saved) el("deck").value = saved;
}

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
    : [empty(`Nothing in JMdict is spelled ${query}. Write it yourself instead.`)]);
  el("custom-written").value = query;
  el("custom").open = !senses.length;
};

// A word JMdict does not have, or a form it does not list. The rest of the flow
// reads these five keys, so a sense written by hand fits it.
el("custom-form").onsubmit = async (event) => {
  event.preventDefault();
  const word = el("custom-written").value.trim();
  if (!word) return;
  reset();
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
    : [empty(`No grammar point matches ${query}. Write it yourself instead.`)]);
  el("custom-grammar-name").value = query;
  el("custom-grammar").open = !points.length;
}

// A point the database does not have. The rest of the flow reads these keys,
// so a point written by hand fits it.
el("custom-grammar-form").onsubmit = async (event) => {
  event.preventDefault();
  const name = el("custom-grammar-name").value.trim();
  if (!name) return;
  reset();
  await usePoint({
    grammar: name,
    meaning: el("custom-grammar-meaning").value.trim(),
    formation: el("custom-grammar-formation").value.trim(),
    level: "",
    source: "",
    pattern: name,
    examples: [],
  });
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
  meaning.textContent = row.meaning;
  item.append(name, level, source, meaning);
  item.onclick = () => usePoint(row, item);
  return item;
}

async function usePoint(row, item) {
  point = row;
  sentence = null;
  for (const node of el("grammar-points").children) {
    node.classList.toggle("chosen", node === item);
  }
  el("step-sentences").hidden = false;
  el("sentence-query").value = row.pattern;
  await findSentences(row.pattern);
  api(`/api/duplicates?model=grammar&q=${encodeURIComponent(row.grammar)}`)
    .then((existing) => show(el("dupe"), existing.length ? `${row.grammar} already has a note.` : ""))
    .catch(() => show(el("dupe"), ""));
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
  el("spellings-row").hidden = false;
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
  api(`/api/duplicates?model=${encodeURIComponent(el("note-type").value)}&q=${encodeURIComponent(form)}`)
    .then((existing) => show(el("dupe"), existing.length ? `${form} already has a note.` : ""))
    .catch(() => show(el("dupe"), ""));
  await buildFields();
}

// The example, or none.

el("sentence-form").onsubmit = (event) => {
  event.preventDefault();
  findSentences(el("sentence-query").value.trim());
};

el("no-sentence").onclick = async () => {
  sentence = null;
  for (const item of el("sentences").children) item.classList.remove("chosen");
  await buildFields();
};

async function findSentences(query) {
  if (!query) return;
  searched = query;
  const found = await api(`/api/sentences?q=${encodeURIComponent(query)}`);
  // A grammar point brings its own examples, sure to use it; Tatoeba matches follow.
  const curated = isGrammar() && point ? point.examples.map((row) => sentenceRow(row, true)) : [];
  const rows = [...curated, ...found.map((row) => sentenceRow(row))];
  replace(el("sentences"), rows.length
    ? rows
    : [empty(`No Tatoeba sentence uses ${query}. The card can go without one.`)]);
}

function sentenceRow(row, curated) {
  const item = document.createElement("li");
  const jp = document.createElement("div");
  jp.lang = "ja";
  jp.textContent = row.jp;
  if (curated) {
    const tag = document.createElement("span");
    tag.className = "badge";
    tag.textContent = "curated";
    jp.append(tag);
  }
  const en = document.createElement("div");
  en.className = "en";
  en.textContent = row.en;
  item.append(jp, en);
  item.onclick = async () => {
    sentence = row;
    for (const node of el("sentences").children) node.classList.toggle("chosen", node === item);
    await buildFields();
  };
  return item;
}

// The card.

async function buildFields() {
  const built = isGrammar()
    ? await send("/api/grammar/fields", { point, sentence })
    : await send("/api/fields", { senses: chosen, sentence, written });
  el("step-review").hidden = false;
  show(el("error"), "");

  inputs = {};
  replace(el("fields"), Object.entries(built).map(([name, value]) => {
    const row = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = name;
    const box = document.createElement(value.length > 40 ? "textarea" : "input");
    box.value = value;
    box.lang = "ja";
    if (name === "Reading" || name === "Sentence_Japanese") box.oninput = drawChips;
    inputs[name] = box;
    row.append(caption, box);
    return row;
  }));

  drawChips();
  warn();
}

function drawChips() {
  const reading = inputs["Reading"] || inputs["Sentence_Japanese"];
  const found = [...reading.value.matchAll(GLOSS)];
  el("chips-row").hidden = !found.length;
  replace(el("chips"), found.map((match) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.lang = "ja";
    chip.textContent = `${match[1]}[${match[2]}]`;
    chip.onclick = () => {
      reading.value = reading.value.replace(match[0], match[1]);
      drawChips();
    };
    return chip;
  }));
}

function warn() {
  const messages = [];
  if (!sentence) messages.push("No example sentence; those fields stay empty.");
  else {
    if (isGrammar()) {
      // A Tatoeba match is literal, so the pattern may appear by coincidence.
      if (!point.examples.includes(sentence)) {
        messages.push("A Tatoeba match; check it really uses the grammar.");
      }
      if (!sentence.en) messages.push("This example has no translation; Sentence_English stays empty.");
    } else if (searched !== written) {
      // Examples match the word in any inflection, so only the query says whose they are.
      messages.push(`This example was searched for as ${searched}.`);
    }
    if (sentence.jp.length > LONG_SENTENCE) messages.push("The sentence is long for a card.");
  }
  show(el("notes"), messages.join(" "));
}

el("submit").onclick = async () => {
  const values = Object.fromEntries(
    Object.entries(inputs).map(([name, box]) => [name, box.value.trim()]),
  );
  if (!el("deck").value) return show(el("error"), "Choose a deck.");

  const deck = el("deck").value;
  try {
    const added = await send("/api/note", { deck, model: el("note-type").value, fields: values });
    reset();
    show(el("done"), `Added ${values["Vocabulary-Kanji"] || values["Grammar"]} to ${deck}.`);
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
  searched = null;
  point = null;
  sentence = null;
  inputs = {};
  el("spellings-row").hidden = true;
  for (const id of ["step-grammar", "step-senses", "step-sentences", "step-review"]) el(id).hidden = true;
  for (const id of ["dupe", "notes", "error", "done"]) show(el(id), "");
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
  drop.textContent = "×";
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
  try {
    const health = await api("/api/health");
    if (!health.anki) show(el("health"), health.detail);
    else {
      const gaps = Object.entries(health.models)
        .filter(([, missing]) => missing.length)
        .map(([model, missing]) => `${model} is missing ${missing.join(", ")}.`);
      if (gaps.length) show(el("health"), gaps.join(" "));
    }

    const saved = await api("/api/prefs");
    drawKnown(saved.known);
    drawReadings(saved.readings);

    // Only Anki knows the decks, and health has just said whether it is there.
    if (!health.anki) return;
    const decks = await api("/api/decks");
    replace(el("deck"), decks.map((name) => new Option(name, name)));
    pickDeck();
    el("deck").onchange = () => localStorage.setItem(deckKey(), el("deck").value);
  } catch (failure) {
    show(el("health"), failure.message);
  }
})();
