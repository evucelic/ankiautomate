// Long readings stick out over the next word. Where two would touch, move the kanji
// so there is a quarter of a kana between them.
(() => {
  let last;
  for (const rt of document.querySelectorAll("rt")) {
    const text = document.createRange();
    text.selectNodeContents(rt);
    const box = text.getBoundingClientRect();
    const kana = parseFloat(getComputedStyle(rt).fontSize);
    const over = last && Math.abs(last.top - box.top) < kana ? last.right + kana / 4 - box.left : 0;
    if (over > 0) rt.parentElement.style.marginLeft = `${over}px`;
    last = text.getBoundingClientRect();
  }
})();
