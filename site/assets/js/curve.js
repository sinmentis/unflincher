// src/unflincher/static/js/curve.js -- lets the reader move along the wellbeing curve month by month,
// with a pointer or the arrow keys. Used by the Life Report and, through tools/build_demo_css.py, by
// the public demo. Without it the curve is a picture with links at its turning points.

// `months` is sorted by `x`, the position from 0 to 1.
function nearestMonth(months, x) {
  let best = 0;
  months.forEach((month, index) => {
    if (Math.abs(month.x - x) < Math.abs(months[best].x - x)) best = index;
  });
  return best;
}

// `open(month)` shows the entry that stands for the chosen month.
function initCurve(figure, open) {
  const months = JSON.parse(figure.querySelector("[data-curve-months]").textContent);
  const plot = figure.querySelector(".curve-plot");
  const scrub = figure.querySelector(".curve-scrub");
  const range = figure.querySelector(".curve-range");
  const line = scrub.querySelector("line");
  const dot = scrub.querySelector("circle");
  const text = scrub.querySelector("text");
  const [label, score, title] = text.querySelectorAll("tspan");
  let current = months.length - 1;

  const show = (index) => {
    const month = months[index];
    const x = `${(month.x * 100).toFixed(2)}%`;
    const y = `${(month.y * 100).toFixed(2)}%`;
    current = index;
    line.setAttribute("x1", x);
    line.setAttribute("x2", x);
    line.setAttribute("y1", y);
    dot.setAttribute("cx", x);
    dot.setAttribute("cy", y);
    [text, label, score, title].forEach((element) => element.setAttribute("x", x));
    text.setAttribute("text-anchor", month.x > 0.85 ? "end" : month.x < 0.15 ? "start" : "middle");
    label.textContent = month.month;
    score.textContent = month.score;
    title.textContent = month.title;
    range.value = index;
    range.setAttribute("aria-valuetext", `${month.month}, ${month.score}, ${month.title}`);
    figure.classList.add("is-scrubbing");
  };
  const hide = () => figure.classList.remove("is-scrubbing");
  const follow = (event) => {
    const box = plot.getBoundingClientRect();
    show(nearestMonth(months, (event.clientX - box.left) / box.width));
  };

  range.max = months.length - 1;
  range.value = current;
  range.hidden = false;
  range.addEventListener("focus", () => show(current));
  range.addEventListener("input", () => show(Number(range.value)));
  range.addEventListener("blur", hide);
  range.addEventListener("keydown", (event) => {
    if (event.key === "Enter") open(months[current]);
  });
  plot.addEventListener("pointermove", follow);
  plot.addEventListener("pointerdown", follow);
  plot.addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") hide(); });
  plot.addEventListener("click", (event) => {
    if (event.target.closest("a") || event.ctrlKey || event.metaKey) return;
    follow(event);
    open(months[current]);
  });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {nearestMonth};
}
