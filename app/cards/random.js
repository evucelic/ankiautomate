// Picks the examples for a review. Sentences are separated by a blank line, and the nth
// of every field belong together. data-shown is how many to show, blank for all. The back
// (with #answer) shows the same ones: Anki desktop keeps `window` between the sides,
// AnkiDroid keeps sessionStorage.
(() => {
  const GAP = /(?:<br\s*\/?>\s*){2}/i;
  const blocks = document.querySelectorAll(".example");
  const split = (block) => [...block.querySelectorAll(".examples")].map((field) => field.innerHTML.split(GAP));
  const count = blocks.length ? split(blocks[0])[0].length : 0;
  const shown = Math.min(Number(document.querySelector(".sheet").dataset.shown) || count, count);
  let picks = window.examplePicks;
  try {
    picks ??= JSON.parse(sessionStorage.getItem("examplePicks"));
  } catch {}
  // without a front first, as in a preview, this can be another card's choice
  if (!document.getElementById("answer") || !picks || picks.some((n) => n >= count)) {
    const order = [...Array(count).keys()];
    for (let i = count - 1; i > 0 && shown < count; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    picks = order.slice(0, shown);
  }
  window.examplePicks = picks;
  try {
    sessionStorage.setItem("examplePicks", JSON.stringify(picks));
  } catch {}
  for (const block of blocks) {
    const fields = split(block);
    block.replaceWith(...picks.map((n) => {
      const copy = block.cloneNode(true);
      copy.querySelectorAll(".examples").forEach((field, i) => (field.innerHTML = fields[i][n] ?? ""));
      return copy;
    }));
  }
})();
