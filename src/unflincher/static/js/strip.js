// src/unflincher/static/js/strip.js -- the year strip under an entry, one bar for each entry. The
// server renders bars for two-week slots (see build_year_strip). This replaces them once the page
// has loaded every entry's day: bars rise under the pointer, and a click opens that day. The year
// links stay in place and keep opening the finder. tools/build_demo_css.py copies this file.
const STRIP_BASELINE = 0.6; // Of the strip's height: where bars stand.

function dayOfYear(day) {
  const [year, month, date] = day.split("-").map(Number);
  return (Date.UTC(year, month - 1, date) - Date.UTC(year, 0, 1)) / 86400000;
}

// `days` are {id, day, title, words, score}, oldest first. `open` receives the id of a clicked bar.
function createStrip(nav, days, {current, open, host = document.body}) {
  const years = new Map([...nav.querySelectorAll("[data-year]")].map((link) => [link.dataset.year, link]));
  const bars = days.filter(({day}) => years.has(day.slice(0, 4))).map((entry) => ({
    ...entry, x: 0, height: 0, lift: 0, size: 0.22 + Math.min(1, Math.sqrt(entry.words / 420)) * 0.5,
  }));
  if (!bars.length) return null;
  const canvas = document.createElement("canvas");
  canvas.className = "strip-canvas";
  canvas.setAttribute("aria-hidden", "true");
  nav.append(canvas);
  nav.classList.add("has-days");
  const tip = document.createElement("p");
  tip.className = "strip-tip";
  tip.setAttribute("aria-hidden", "true");
  tip.append(document.createElement("b"), document.createElement("span"));
  host.append(tip);
  const context = canvas.getContext("2d");
  let width = 0, height = 0, unit = 16, pointer = null, nearest = -1, marker = null, age = 0, rested = false;

  const strip = {
    current, target: null,
    resize() {
      const box = nav.getBoundingClientRect();
      ({width, height} = box);
      if (!width) return;
      const ratio = window.devicePixelRatio || 1;
      unit = parseFloat(getComputedStyle(document.documentElement).fontSize);
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      const plots = new Map([...years].map(([year, link]) => [year, link.querySelector("svg").getBoundingClientRect()]));
      bars.forEach((bar) => {
        const plot = plots.get(bar.day.slice(0, 4));
        bar.x = plot.left - box.left + (dayOfYear(bar.day) / 366) * plot.width;
      });
      marker = null;
      rested = false;
    },
    // Where the top of an entry's bar is on the screen, or null while the strip is not shown.
    spot(id) {
      const bar = bars.find((candidate) => candidate.id === id);
      const box = nav.getBoundingClientRect();
      return bar && box.width ? {x: box.left + bar.x, y: box.top + height * STRIP_BASELINE - bar.height - 3} : null;
    },
    wake() { rested = false; },
    draw(dt) {
      if (!width || rested) return;
      age += dt;
      const follow = 1 - Math.exp(-dt * 16);
      const baseline = height * STRIP_BASELINE;
      nearest = -1;
      if (pointer !== null) {
        let best = unit * 1.6;
        bars.forEach((bar, index) => {
          const distance = Math.abs(bar.x - pointer);
          if (distance < best) { best = distance; nearest = index; }
        });
      }
      const here = bars.find((bar) => bar.id === strip.current);
      let moving = age < 2;
      if (here) {
        marker = marker === null ? here.x : mix(marker, here.x, 1 - Math.exp(-dt * 5));
        moving ||= Math.abs(marker - here.x) > 0.2;
      }
      context.clearRect(0, 0, width, height);
      bars.forEach((bar, index) => {
        const wave = pointer === null ? 0 : Math.exp(-(((bar.x - pointer) / (unit * 4.2)) ** 2));
        const isMarked = bar.id === strip.current || bar.id === strip.target;
        const goal = Math.max(wave, isMarked ? 0.72 : 0);
        moving ||= Math.abs(goal - bar.lift) > 0.004;
        bar.lift = mix(bar.lift, goal, follow);
        const grown = smooth(clamp(age / 0.7 - (index / bars.length) * 0.9));
        bar.height = unit * (bar.size * 0.9 + bar.lift * 0.85) * grown;
        context.globalAlpha = 0.34 + bar.lift * 0.66;
        context.fillStyle = isMarked || index === nearest ? "#fff" : bar.lift > 0.03 ? moodCss(bar.score) : "#7c818d";
        context.fillRect(bar.x - unit * 0.07, baseline - bar.height, unit * 0.14, bar.height);
      });
      context.globalAlpha = 1;
      if (here) {
        const y = baseline + unit * 0.35;
        const glow = context.createRadialGradient(marker, y, 0, marker, y, unit * 1.6);
        glow.addColorStop(0, "rgb(255 255 255 / 0.55)");
        glow.addColorStop(0.15, "rgb(210 222 255 / 0.18)");
        glow.addColorStop(1, "transparent");
        context.fillStyle = glow;
        context.fillRect(marker - unit * 2, baseline - unit, unit * 4, unit * 3);
        context.fillStyle = "#fff";
        context.fillRect(marker - unit * 0.42, y, unit * 0.84, Math.max(1, unit * 0.09));
      }
      showTip(bars[nearest] || bars.find((bar) => bar.id === strip.target));
      rested = !moving && pointer === null;
    },
  };

  function showTip(bar) {
    tip.classList.toggle("is-shown", Boolean(bar));
    if (!bar) return;
    if (tip.dataset.entry !== String(bar.id)) {
      tip.dataset.entry = bar.id;
      tip.firstChild.textContent = bar.title;
      tip.lastChild.textContent = bar.day.replaceAll("-", ".");
    }
    const box = nav.getBoundingClientRect(), frame = tip.offsetParent?.getBoundingClientRect() ?? {left: 0, top: 0};
    const half = tip.offsetWidth / 2, edge = document.documentElement.clientWidth - tip.offsetWidth - unit;
    tip.style.left = `${clamp(box.left + bar.x - half, unit, Math.max(unit, edge)) - frame.left}px`;
    tip.style.top = `${box.top - frame.top - tip.offsetHeight + unit * 0.3}px`;
  }

  nav.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse") return;
    // Over a year's own label the link keeps its usual meaning.
    pointer = event.target.closest("a > span") ? null : event.clientX - nav.getBoundingClientRect().left;
    rested = false;
  });
  nav.addEventListener("pointerleave", () => { pointer = null; rested = false; });
  nav.addEventListener("click", (event) => {
    if (pointer === null || nearest < 0 || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    event.stopPropagation();
    open(bars[nearest].id);
  });
  strip.resize();
  return strip;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {dayOfYear};
}
