// src/unflincher/static/js/light.js -- the two layers of light: a room behind the page and one line in
// front of it. This file only draws. scene.js decides what shape the line takes on each page.
// tools/build_demo_css.py copies it for the public demo.
const LINE_POINTS = 360;
const ROOM_MAX_WIDTH = 1920;
const REACH = 24; // How far the glow of the line extends, in its own units.

const mix = (from, to, amount) => from + (to - from) * amount;
const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const smooth = (t) => t * t * (3 - 2 * t);

// A wellbeing score as a colour of light: cold when low, white in the middle, warm when high.
const MOOD_STOPS = [
  [34, [0.30, 0.45, 1]], [46, [0.52, 0.72, 1]], [54, [0.93, 0.95, 1]], [62, [1, 0.84, 0.60]], [76, [1, 0.58, 0.42]],
];
const WHITE = [1, 1, 1];

function moodOf(score) {
  if (score == null || Number.isNaN(score)) return WHITE;
  const value = clamp(score, 34, 76);
  const above = Math.max(1, MOOD_STOPS.findIndex(([stop]) => stop >= value));
  const [low, lowColor] = MOOD_STOPS[above - 1];
  const [high, highColor] = MOOD_STOPS[above];
  return lowColor.map((channel, index) => mix(channel, highColor[index], (value - low) / (high - low)));
}

function moodCss(score) {
  return `rgb(${moodOf(score).map((channel) => Math.round(channel * 255)).join(" ")})`;
}

function buildProgram(gl, vertexSource, fragmentSource) {
  const program = gl.createProgram();
  [[gl.VERTEX_SHADER, vertexSource], [gl.FRAGMENT_SHADER, fragmentSource]].forEach(([type, source]) => {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, `#version 300 es\nprecision highp float;\n${source}`);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  });
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
  const uniforms = {};
  for (let index = 0; index < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); index += 1) {
    const {name} = gl.getActiveUniform(program, index);
    uniforms[name] = gl.getUniformLocation(program, name);
  }
  return {program, uniforms};
}

const NOISE_GLSL = `
float hash(vec2 v){ v = fract(v * vec2(123.34, 456.21)); v += dot(v, v + 45.32); return fract(v.x * v.y); }
float noise(vec2 v){ vec2 i = floor(v), f = fract(v); f = f*f*(3.-2.*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }`;

const ROOM_VERTEX = `in vec2 p; void main(){ gl_Position = vec4(p, 0, 1); }`;
const ROOM_FRAGMENT = `
uniform vec2 size, source, mouse; uniform vec3 mood; uniform float time, power; out vec4 o;
${NOISE_GLSL}
void main(){
  vec2 q = gl_FragCoord.xy / size; q.y = 1. - q.y;
  float ratio = size.x / size.y;
  vec2 d = (q - source) * vec2(ratio, 1.);
  float r = length(d);
  float fog = noise(q * vec2(ratio, 1.) * 2.2 + vec2(time * .02, -time * .014)) * .6 + noise(q * vec2(ratio, 1.) * 5. - time * .03) * .4;
  float glow = exp(-r * 2.7) * (.55 + fog * .75) + exp(-r * 9.) * .5;
  // Past the glass edge the light spreads into a faint spectrum.
  float angle = atan(d.y, max(d.x, .0001));
  float fan = step(0., d.x) * exp(-r * 1.9) * smoothstep(0., .25, r) * exp(-pow((angle - .28) * 1.55, 2.));
  vec3 prism = .5 + .5 * cos(6.2831 * ((angle + .5) * .62 + vec3(.98, .68, .36)));
  vec3 tint = mix(vec3(.80, .86, 1.), mood, .55);
  vec3 col = vec3(.0215, .0225, .0255);
  col += tint * glow * .105 * power;
  col += prism * fan * .078 * power * (.6 + fog * .6);
  col += vec3(.75, .82, 1.) * exp(-length((q - mouse) * vec2(ratio, 1.)) * 5.) * .016;
  col *= 1. - .3 * smoothstep(.5, 1.25, length((q - .5) * vec2(1.1, 1.)) * 1.5);
  col += (hash(gl_FragCoord.xy + fract(time) * 71.) - .5) / 110.;
  o = vec4(col, 1);
}`;

const RIBBON_VERTEX = `
in vec2 pos; in vec3 info; in vec4 tint, span; uniform vec2 view; out vec3 k; out vec4 c; flat out vec4 g;
void main(){ k = info; c = tint; g = span; gl_Position = vec4(pos / view * vec2(2, -2) + vec2(-1, 1), 0, 1); }`;
const RIBBON_FRAGMENT = `
in vec3 k; in vec4 c; flat in vec4 g; uniform float time, alpha, unit, reveal, last; uniform vec4 pulse; out vec4 o;
${NOISE_GLSL}
// Champagne to ice blue, with little green.
vec3 prism(float t){
  vec3 a = vec3(1., .36, .26), b = vec3(1., .78, .46), c0 = vec3(.80, .98, .86), d = vec3(.40, .72, 1.), e = vec3(.52, .40, 1.);
  return t < .25 ? mix(a, b, t * 4.) : t < .5 ? mix(b, c0, t * 4. - 1.) : t < .75 ? mix(c0, d, t * 4. - 2.) : mix(d, e, t * 4. - 3.);
}
void main(){
  float along = clamp(k.y / k.z, 0., 1.), beyond = k.y - along * k.z;
  float u = g.x + along * last, split = mix(g.y, g.z, along), shine = mix(c.a, g.w, along);
  float ad = length(vec2(k.x, beyond)), d = k.x < 0. ? -ad : ad;
  float body = .86 * unit;
  float core = 1. - smoothstep(body * .5, body * .5 + 1.1 * max(1., unit * .6), ad);
  float halo = exp(-ad / (2.6 * unit)) * .30 + exp(-ad / (9. * unit)) * .11;
  float beat = 0.;
  for (int i = 0; i < 4; i++) { float x = (u - pulse[i]) * 26.; beat += exp(-x * x * (x > 0. ? 9. : 1.)); }
  vec3 white = mix(vec3(1.), c.rgb, .45);
  vec3 col = white * core * (.82 + beat) + c.rgb * halo * (1. + beat * 2.6);
  // Inside the glass white light opens into its spectrum.
  float w = (1.2 + 13. * split) * unit;
  float t = d / w * .5 + .5;
  float inside = smoothstep(0., .16, t) * smoothstep(1., .84, t);
  float silk = .30 + .70 * pow(noise(vec2(u * 22. - time * .7, t * 13.)), 1.6);
  float threads = .72 + .28 * sin(t * 44. + sin(u * 50. + time) * 1.2);
  vec3 band = prism(t) * inside * silk * threads * (.95 + beat * .9);
  band += vec3(1.) * exp(-abs(d) / (.8 * unit)) * .5;
  float open = smoothstep(.02, .4, split);
  col = mix(col, band + c.rgb * halo * .55, open);
  float tip = (reveal - u) * 60.;
  float seen = smoothstep(0., 1., tip);
  col += vec3(1.) * exp(-abs(tip) * .55) * (core + halo * 2.) * step(reveal, .999) * step(-.05, reveal - u) * 1.6;
  col *= max(seen, step(0., tip)) * alpha * shine;
  float a = clamp(max(col.r, max(col.g, col.b)), 0., 1.);
  o = vec4(min(col, vec3(1.)), a);
}`;

const VEIL_VERTEX = `
in vec2 pos; in vec3 info; in vec4 tint; uniform vec2 view; out vec3 k; out vec4 c;
void main(){ k = info; c = tint; gl_Position = vec4(pos / view * vec2(2, -2) + vec2(-1, 1), 0, 1); }`;
const VEIL_FRAGMENT = `
in vec3 k; in vec4 c; uniform float time, alpha, reveal, probe; out vec4 o;
${NOISE_GLSL}
void main(){
  float v = k.x, u = k.y;
  float rays = noise(vec2(u * 46. + time * .10, time * .16)) * .55 + noise(vec2(u * 170. - time * .16, 3.)) * .45;
  float fall = pow(1. - v, 2.1);
  float near = exp(-pow((u - probe) * 15., 2.));
  float a = fall * (.10 + rays * .40) * (1. + near * 1.6) * smoothstep(reveal, reveal - .06, u);
  a += near * pow(1. - v, .8) * .05;
  a *= alpha;
  a += (hash(gl_FragCoord.xy) - .5) / 160. * alpha * fall;
  vec3 col = mix(c.rgb, vec3(1.), .12) * max(a, 0.);
  o = vec4(col, clamp(max(a, 0.), 0., 1.));
}`;

// The room: film grain and a soft glow that follows the line. All positions run from 0 to 1.
function createRoom(canvas) {
  // Chromium skips clearing the screen under an opaque canvas, and where a sticky one had moved the
  // panes above it piled up to white. A canvas with an alpha channel is not taken for opaque.
  const gl = canvas.getContext("webgl2", {alpha: true, antialias: false});
  if (!gl) return null;
  const state = {
    x: 0.5, y: 0.35, targetX: 0.5, targetY: 0.35, power: 0, targetPower: 0.8,
    mood: WHITE, targetMood: WHITE, pointerX: 0.5, pointerY: 0.5,
  };
  let shader;
  const setup = () => {
    shader = buildProgram(gl, ROOM_VERTEX, ROOM_FRAGMENT);
    gl.useProgram(shader.program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(shader.program, "p");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  };
  setup();
  return {
    state,
    setup,
    resize(width, height) {
      const scale = Math.min(window.devicePixelRatio || 1, ROOM_MAX_WIDTH / width, 1.25);
      canvas.width = Math.max(1, Math.round(width * scale));
      canvas.height = Math.max(1, Math.round(height * scale));
      gl.viewport(0, 0, canvas.width, canvas.height);
    },
    draw(time, dt) {
      const follow = 1 - Math.exp(-dt * 3.2);
      state.x = mix(state.x, state.targetX, follow);
      state.y = mix(state.y, state.targetY, follow);
      state.power = mix(state.power, state.targetPower, 1 - Math.exp(-dt * 1.8));
      state.mood = state.mood.map((channel, index) => mix(channel, state.targetMood[index], follow * 0.6));
      const {uniforms} = shader;
      gl.uniform2f(uniforms.size, canvas.width, canvas.height);
      gl.uniform2f(uniforms.source, state.x, state.y);
      gl.uniform2f(uniforms.mouse, state.pointerX, state.pointerY);
      gl.uniform3fv(uniforms.mood, state.mood);
      gl.uniform1f(uniforms.time, time);
      gl.uniform1f(uniforms.power, state.power);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
  };
}

// How far a point has travelled from its old place to its new one: quick, with one small overshoot.
function glide(t) {
  return t <= 0 ? 0 : 1 - Math.exp(-6.2 * t) * (Math.cos(4.6 * t) + 1.3 * Math.sin(4.6 * t));
}

const RIBBON_LAYOUT = [["pos", 2, 0], ["info", 3, 8], ["tint", 4, 20], ["span", 4, 36]];
const VEIL_LAYOUT = [["pos", 2, 0], ["info", 3, 8], ["tint", 4, 20]];
const QUAD = [[0, -1], [1, -1], [0, 1], [0, 1], [1, -1], [1, 1]];

// The line. A caller fills `goal` and calls turn() to change shape. A point's position is the
// passage from the old shape to the new one plus a wave with its own weight, kept apart so that a
// tight turn never ties the line in knots.
function createLine(canvas) {
  const gl = canvas.getContext("webgl2", {alpha: true, premultipliedAlpha: true, antialias: false});
  if (!gl) return null;
  const list = () => new Float32Array(LINE_POINTS);
  const x = list(), y = list(), fromX = list(), fromY = list();
  const waveX = list(), waveY = list(), speedX = list(), speedY = list();
  const goal = {
    x: list(), y: list(), split: list(), glow: list(), hold: list(), tint: new Float32Array(LINE_POINTS * 3).fill(1),
  };
  const shown = {split: list(), glow: list(), tint: new Float32Array(LINE_POINTS * 3).fill(1)};
  const state = {
    alpha: 0, targetAlpha: 0, veil: 0, targetVeil: 0, veilBase: 0, pulses: [], settle: 0, reveal: 1, unit: 1, time: 0,
  };
  const veilData = new Float32Array(LINE_POINTS * 2 * 9);
  const ribbonData = new Float32Array((LINE_POINTS - 1) * 6 * 13);
  let ribbon, veil, buffer;
  let width = 1, height = 1;

  const setup = () => {
    buffer = gl.createBuffer();
    ribbon = buildProgram(gl, RIBBON_VERTEX, RIBBON_FRAGMENT);
    veil = buildProgram(gl, VEIL_VERTEX, VEIL_FRAGMENT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  };
  setup();

  const bind = (shader, layout, stride) => {
    gl.useProgram(shader.program);
    layout.forEach(([name, size, offset]) => {
      const location = gl.getAttribLocation(shader.program, name);
      if (location < 0) return;
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
    });
    gl.uniform2f(shader.uniforms.view, width, height);
    gl.uniform1f(shader.uniforms.time, state.time);
    gl.uniform1f(shader.uniforms.reveal, state.reveal);
  };

  const stepWave = (dt) => {
    for (let i = 0; i < LINE_POINTS; i += 1) {
      const before = Math.max(0, i - 1), after = Math.min(LINE_POINTS - 1, i + 1);
      const stiffness = 60 + goal.hold[i] * 700;
      const drag = Math.exp(-(4.5 + goal.hold[i] * 14) * dt);
      speedX[i] = (speedX[i] + (-waveX[i] * stiffness + (waveX[before] + waveX[after] - 2 * waveX[i]) * 2600) * dt) * drag;
      speedY[i] = (speedY[i] + (-waveY[i] * stiffness + (waveY[before] + waveY[after] - 2 * waveY[i]) * 2600) * dt) * drag;
    }
    for (let i = 0; i < LINE_POINTS; i += 1) { waveX[i] += speedX[i] * dt; waveY[i] += speedY[i] * dt; }
  };

  const drawVeil = (probe) => {
    for (let i = 0; i < LINE_POINTS; i += 1) {
      for (let side = 0; side < 2; side += 1) {
        veilData.set([
          x[i], side ? state.veilBase : y[i], side, i / (LINE_POINTS - 1), 0,
          shown.tint[i * 3], shown.tint[i * 3 + 1], shown.tint[i * 3 + 2], shown.glow[i],
        ], (i * 2 + side) * 9);
      }
    }
    gl.bufferData(gl.ARRAY_BUFFER, veilData, gl.DYNAMIC_DRAW);
    bind(veil, VEIL_LAYOUT, 36);
    gl.uniform1f(veil.uniforms.alpha, state.veil);
    gl.uniform1f(veil.uniforms.probe, probe);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, LINE_POINTS * 2);
  };

  // One quad for each short segment, keeping the brightest value where quads overlap.
  const drawRibbon = () => {
    const reach = REACH * state.unit;
    let at = 0;
    for (let i = 0; i < LINE_POINTS - 1; i += 1) {
      const dx = x[i + 1] - x[i], dy = y[i + 1] - y[i];
      const length = Math.hypot(dx, dy) || 0.001;
      const alongX = dx / length, alongY = dy / length;
      for (const [end, side] of QUAD) {
        const t = end ? length + reach : -reach, s = side * reach;
        ribbonData[at++] = x[i] + alongX * t - alongY * s;
        ribbonData[at++] = y[i] + alongY * t + alongX * s;
        ribbonData[at++] = s;
        ribbonData[at++] = t;
        ribbonData[at++] = length;
        ribbonData[at++] = shown.tint[i * 3];
        ribbonData[at++] = shown.tint[i * 3 + 1];
        ribbonData[at++] = shown.tint[i * 3 + 2];
        ribbonData[at++] = shown.glow[i];
        ribbonData[at++] = i / (LINE_POINTS - 1);
        ribbonData[at++] = shown.split[i];
        ribbonData[at++] = shown.split[i + 1];
        ribbonData[at++] = shown.glow[i + 1];
      }
    }
    gl.bufferData(gl.ARRAY_BUFFER, ribbonData, gl.DYNAMIC_DRAW);
    gl.blendEquation(gl.MAX);
    bind(ribbon, RIBBON_LAYOUT, 52);
    gl.uniform1f(ribbon.uniforms.alpha, state.alpha);
    gl.uniform1f(ribbon.uniforms.unit, state.unit);
    gl.uniform1f(ribbon.uniforms.last, 1 / (LINE_POINTS - 1));
    gl.uniform4f(ribbon.uniforms.pulse, ...[0, 1, 2, 3].map((index) => state.pulses[index]?.at ?? -9));
    gl.drawArrays(gl.TRIANGLES, 0, (LINE_POINTS - 1) * 6);
    gl.blendEquation(gl.FUNC_ADD);
  };

  return {
    state, goal, x, y, setup,
    resize(nextWidth, nextHeight, unit) {
      width = nextWidth;
      height = nextHeight;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(height * ratio));
      gl.viewport(0, 0, canvas.width, canvas.height);
      state.unit = unit;
    },
    // Start the passage to the shape in `goal`.
    turn(sway = 1) {
      fromX.set(x);
      fromY.set(y);
      [waveX, waveY, speedX].forEach((values) => values.fill(0));
      for (let i = 0; i < LINE_POINTS; i += 1) {
        const t = i / LINE_POINTS;
        speedY[i] = Math.sin(t * Math.PI) * Math.sin(t * 9 + state.time) * 220 * sway * state.unit;
      }
      state.settle = 0;
    },
    // Take the shape in `goal` at once.
    snap() {
      [[x, goal.x], [y, goal.y], [fromX, goal.x], [fromY, goal.y], [shown.split, goal.split],
        [shown.glow, goal.glow], [shown.tint, goal.tint]].forEach(([target, source]) => target.set(source));
      [waveX, waveY, speedX, speedY].forEach((values) => values.fill(0));
      state.settle = 9;
    },
    pulse(at = 0, speed = 0.9) {
      state.pulses = [...state.pulses.slice(-3), {at, speed}];
    },
    // A push from the pointer. Points that hold on to text barely move.
    pluck(atX, atY, pushX, pushY, reach) {
      for (let i = 0; i < LINE_POINTS; i += 1) {
        const distance = (x[i] - atX) ** 2 + (y[i] - atY) ** 2;
        const force = Math.exp(-distance / (reach * reach)) * (1 - goal.hold[i] * 0.85);
        speedX[i] += pushX * force;
        speedY[i] += pushY * force;
      }
    },
    draw(time, dt, probe = -1) {
      state.time = time;
      state.settle += dt;
      const steps = clamp(Math.ceil(dt / 0.008), 1, 6);
      for (let step = 0; step < steps; step += 1) stepWave(dt / steps);
      const follow = 1 - Math.exp(-dt * 6);
      for (let i = 0; i < LINE_POINTS; i += 1) {
        const passed = glide(state.settle - (i / LINE_POINTS) * 0.1);
        x[i] = mix(fromX[i], goal.x[i], passed) + waveX[i];
        y[i] = mix(fromY[i], goal.y[i], passed) + waveY[i];
        shown.split[i] = mix(shown.split[i], goal.split[i], follow);
        shown.glow[i] = mix(shown.glow[i], goal.glow[i], follow);
      }
      for (let i = 0; i < LINE_POINTS * 3; i += 1) shown.tint[i] = mix(shown.tint[i], goal.tint[i], follow);
      state.alpha = mix(state.alpha, state.targetAlpha, 1 - Math.exp(-dt * 7));
      state.veil = mix(state.veil, state.targetVeil, 1 - Math.exp(-dt * (state.targetVeil ? 2.2 : 9)));
      state.pulses.forEach((pulse) => { pulse.at += pulse.speed * dt; });
      state.pulses = state.pulses.filter((pulse) => pulse.at < 1.2);

      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      if (state.veil > 0.004) drawVeil(probe);
      if (state.alpha > 0.004) drawRibbon();
    },
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {clamp, glide, mix, moodCss, moodOf, smooth};
}
