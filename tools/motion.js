/* 自影 · 代码动效的公共部分。每一期的画面写在 motion.js 里，用这里的 M.scene / 图标 / 组件搭；写法见 docs/代码动效.md。
   约定：时间全部由口播决定（写短语，不写秒数）；不用随机数、不用当前时间，任何一帧都能单独算出来。 */
(function () {
  const C = { ink: "#221C18", paper: "#F3ECDF", card: "#FFFBF3", red: "#E5432F", green: "#3F7D5B", yellow: "#E3A32F", grey: "#B9AE9F", blue: "#5E9DA0", brown: "#C9854B", ...(window.MOTION.colors || {}) };
  const D = window.MOTION, tl = window.__mtl, NS = "http://www.w3.org/2000/svg";
  const W = 1080, H = 1920, esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const world = document.getElementById("mworld"), cam = "#mcam";
  const strip = s => String(s).replace(/[\s，。、！？；：,.!?;:“”「」《》（）()…—]/g, "");
  // 每个字几秒念到：短语 → 时间
  const chars = [];
  D.pieces.forEach(([t, a, b]) => { const p = [...strip(t)]; p.forEach((c, i) => chars.push([c, a + (b - a) * i / p.length])); });
  const all = chars.map(c => c[0]).join("");
  function when(x, from = 0, off = 0) {
    if (typeof x === "number") return x + off;
    const q = strip(x); let i = -1;
    while ((i = all.indexOf(q, i + 1)) >= 0) if (chars[i][1] >= from - 0.3) return chars[i][1] + off;
    throw new Error(`口播里没有「${x}」（只能从这个镜头开始往后找）`);
  }
  const acts = [], act = (t, d) => acts.push([t, t + d]); // 哪些时刻画面上有动作（浮动和镜头慢推不算）
  const cues = [], cue = (t, kind) => cues.push([Math.round(Math.max(0, t) * 1000) / 1000, kind]); // 动作的声音：撞上、飞过的那一刻（tools/motion_cues.mjs 收集，tools/mix.py 配音）
  const sel = (id, part) => `#${id} .m${part}`;
  const INK = `stroke="${C.ink}" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"`;

  class Thing { // 一个能动的东西。进场、移动、抖动分在三层上，互相不打架
    constructor(s, id) { this.s = s; this.id = id; this.shown = false; }
    _t(t) { return this.s.when(t); }
    _room(max) { const b = document.getElementById(this.id).getBBox(); return Math.max(30, Math.min(max, this.y0 + b.y - (this.s.k ? 320 : 520))); } // 头顶离标题（开场是钩子句）还有多少空
    in(t, how = "pop", d) {
      const el = sel(this.id, "a"); t = this._t(t);
      const V = { pop: [{ scale: 0 }, { scale: 1 }, 0.45, "back.out(1.7)"], up: [{ y: 90 }, { y: 0 }, 0.45, "power3.out"], drop: [{ y: -500 }, { y: 0 }, 0.55, "bounce.out"],
        left: [{ x: -900 }, { x: 0 }, 0.7, "power3.out"], right: [{ x: 900 }, { x: 0 }, 0.7, "power3.out"], fade: [{}, {}, 0.3, "none"], grow: [{ scaleY: 0 }, { scaleY: 1 }, 0.65, "back.out(1.4)"], stamp: [{ scale: 1.6 }, { scale: 1 }, 0.28, "power4.in"] }[how];
      this.t1 = t;
      if (how === "draw") return this.draw(t, d);
      if (!V) throw new Error(`没有「${how}」这种进场`);
      if (how === "drop") V[0] = { y: -this._room(500) }; // 从上面落下来，但不从标题上穿过去
      const early = this.s.k === 0 && t <= 0.15; // 第 0 帧就要有画面：开场的东西已经在场，只差最后一小段动作
      if (early && how !== "fade") for (const p in V[0]) V[0][p] = p.startsWith("scale") ? 0.8 : V[0][p] * 0.15;
      act(t, d || V[2]);
      const n = d || V[2], S = { pop: [0.06, "pop"], drop: [n * 0.36, "thud"], stamp: [n, "stamp"], left: [0, "slide"], right: [0, "slide"] }[how]; // drop 的第一次落地在 36% 处
      if (S && !early) cue(t + S[0], S[1]);
      const org = how === "grow" ? "50% 100%" : "50% 50%";
      if (!this.shown && !early) gsap.set(el, { opacity: 0 });
      this.shown = true;
      if (!early) tl.set(el, { opacity: ["left", "right", "grow"].includes(how) ? 1 : 0 }, t);
      if (!early && !["left", "right", "grow"].includes(how)) tl.to(el, { opacity: 1, duration: 0.15 }, t);
      if (how !== "fade") tl.fromTo(el, { ...V[0], transformOrigin: org }, { ...V[1], duration: d || V[2], ease: V[3], immediateRender: early }, t);
      this._wheels(t, d || V[2], how === "left" ? -500 : how === "right" ? 500 : 0);
      return this;
    }
    draw(t, d = 0.6) { // 线条像用笔画出来
      t = this._t(t); act(t, d); cue(t, "draw");
      document.getElementById(this.id).querySelectorAll("path, line, polyline").forEach(p => {
        const L = Math.ceil(p.getTotalLength()) + 2;
        gsap.set(p, { strokeDasharray: L, strokeDashoffset: L, opacity: 0 });
        tl.set(p, { opacity: 1 }, t); tl.to(p, { strokeDashoffset: 0, duration: d, ease: "power2.out" }, t);
      });
      this.shown = true; return this;
    }
    out(t, how = "fade", d = 0.4) {
      const el = sel(this.id, "a"); t = this._t(t);
      const v = { fade: { opacity: 0 }, up: { y: -this._room(400), opacity: 0 }, down: { y: 1500 }, left: { x: -1300 }, right: { x: 1300 }, shrink: { scale: 0, transformOrigin: "50% 50%" } }[how];
      if (!v) throw new Error(`没有「${how}」这种退场`);
      act(t, d); this.t2 = t; if (!["fade", "shrink"].includes(how)) cue(t, "fly");
      tl.to(el, { ...v, duration: how === "fade" ? d : d + 0.25, ease: "power2.in" }, t); tl.set(el, { opacity: 0 }, t + d + 0.27);
      this._wheels(t, d + 0.25, how === "left" ? 0 : how === "right" ? 700 : 0, true);
      return this;
    }
    move(t, x, y = 0, d = 0.7, ease = "power2.inOut") { t = this._t(t); act(t, d); if (ease === "power4.in") cue(t + d, "thud"); tl.to(sel(this.id, "m"), { x, y, duration: d, ease }, t); this._wheels(t, d, x * 0.9, true); return this; }
    zoom(t, k, d = 0.35) { act(this._t(t), d); tl.to(sel(this.id, "m"), { scale: k, transformOrigin: "50% 50%", duration: d, ease: "back.out(1.6)" }, this._t(t)); return this; }
    /** 从左到右露出来；gone: true 是从左到右擦掉。从 gun() 返回的时刻开始、用同样的秒数，就是枪走到哪里，哪里变样 */
    wipe(t, d = 1.5, { gone = false } = {}) {
      t = this._t(t); act(t, d);
      const g = document.getElementById(this.id), id = `${this.id}_w`, B = 2600;
      g.insertAdjacentHTML("beforeend", `<clipPath id="${id}"><rect x="${-B / 2}" y="${-B}" width="${B}" height="${2 * B}"/></clipPath>`);
      g.querySelector(".me").setAttribute("clip-path", `url(#${id})`);
      tl.fromTo(`#${id} rect`, { attr: gone ? { x: -60 } : { x: -60 - B } }, { attr: gone ? { x: 1140 } : { x: 1140 - B }, duration: d * 1.11, ease: "none" }, t);
      if (!this.shown) this.in(t, "fade", 0.01);
      return this;
    }
    dim(t, v = 0.3) { act(this._t(t), 0.3); tl.to(sel(this.id, "e"), { opacity: v, duration: 0.3 }, this._t(t)); return this; }
    shake(t, n = 5) { act(this._t(t), 0.4); tl.to(sel(this.id, "e"), { keyframes: { x: [0, -14, 14, -10, 10, 0] }, duration: 0.09 * n, ease: "none" }, this._t(t)); return this; }
    hop(t, h = 40) { t = this._t(t); act(t, 0.5); tl.to(sel(this.id, "e"), { y: -h, duration: 0.18, ease: "power2.out" }, t); tl.to(sel(this.id, "e"), { y: 0, duration: 0.32, ease: "bounce.out" }, t + 0.18); return this; }
    float(t0, t1, h = 14) { // 轻轻浮动，画面不发僵
      t0 = this._t(t0); t1 = Math.max(t0 + 1, this._t(t1)); const n = Math.max(1, Math.round((t1 - t0) / 1.2)) * 2;
      tl.to(sel(this.id, "e"), { y: -h, duration: (t1 - t0) / n, ease: "sine.inOut", yoyo: true, repeat: n - 1 }, t0); return this;
    }
    count(t, a, b, { d = 0.8, dec = 0, pre = "", suf = "" } = {}) { // 数字滚动
      act(this._t(t), d); cue(this._t(t), "count");
      const o = { v: a }, el = document.getElementById(this.id).querySelector("text"), put = () => { el.textContent = pre + o.v.toFixed(dec) + suf; };
      put(); tl.fromTo(o, { v: a }, { v: b, duration: d, ease: "power2.out", onUpdate: put, immediateRender: false }, this._t(t)); return this;
    }
    _wheels(t, d, r, add) { if (r && document.getElementById(this.id).querySelector(".wh")) tl.to(`#${this.id} .wh`, { rotation: (add ? "+=" : "") + r, transformOrigin: "50% 50%", duration: d, ease: "power2.out" }, t); }
  }

  class Scene {
    constructor(k, t0, col, row) { this.k = k; this.t0 = t0; this.x = col * W; this.y = row * H; this.g = document.createElementNS(NS, "g"); this.g.setAttribute("id", `ms${k}`); this.g.setAttribute("transform", `translate(${this.x} ${this.y})`); world.appendChild(this.g); this.n = 0; this.words = []; }
    when(x, off = 0) { return when(x, this.t0, off); }
    /** 放一段 SVG，(x,y) 是它的原点。返回能动的东西 */
    put(x, y, svg, k = 1) {
      const id = `m${this.k}_${this.n++}`;
      this.g.insertAdjacentHTML("beforeend", `<g transform="translate(${x} ${y})"><g id="${id}"><g class="mm"><g class="ma"><g class="me"><g transform="scale(${k})">${svg}</g></g></g></g></g></g>`);
      const g = new Thing(this, id); g.y0 = y; return g;
    }
    _say(str, x, y, svg) { const g = this.put(x, y, svg); g.str = str; this.words.push(g); return g; } // 记下来，最后检查有没有一闪而过的字
    icon(name, x, y, { size = 220, color, ...o } = {}) { if (!ICON[name]) throw new Error(`没有「${name}」这个图标，可用：${Object.keys(ICON).join("、")}`); return this.put(x - size / 2, y - size / 2, ICON[name](color, o), size / 200); }
    text(x, y, str, { size = 64, color = C.ink, align = "middle", light = false, width } = {}) {
      if (width) size = Math.min(size, Math.floor(width / Math.max(1, [...String(str)].reduce((a, c) => a + (c.charCodeAt(0) > 255 ? 1 : 0.62), 0))));
      return this._say(str, x, y, `<text text-anchor="${align}" font-size="${size}" fill="${color}"${light ? "" : ` stroke="${color}" stroke-width="${size * 0.045}"`}>${esc(str)}</text>`);
    }
    tag(x, y, str, { color = C.red, size = 48 } = {}) { const w = [...str].reduce((a, c) => a + (c.charCodeAt(0) > 255 ? 1 : 0.62), 0) * size + 48, h = size * 1.7; return this._say(str, x, y, `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="18" fill="${color}" ${INK}/><text text-anchor="middle" y="${size * 0.36}" font-size="${size}" fill="${C.card}" stroke="${C.card}" stroke-width="2">${esc(str)}</text>`); }
    card(x, y, w, h) { return this.put(x, y, `<rect x="12" y="14" width="${w}" height="${h}" rx="28" fill="#d8c9b0"/><rect width="${w}" height="${h}" rx="28" fill="${C.card}" ${INK}/>`); }
    ground(y) { return this.put(0, y, `<path d="M-200 0 H1280" fill="none" ${INK}/>`); }
    line(x1, y1, x2, y2, { color = C.ink, w = 9, dash = false } = {}) { return this.put(0, 0, `<path d="M${x1} ${y1} L${x2} ${y2}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"${dash ? ' stroke-dasharray="20 16"' : ""}/>`); }
    arrow(x1, y1, x2, y2, { color = C.red, w = 12, bend = 0 } = {}) {
      const mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend, a = Math.atan2(y2 - my, x2 - mx), p = q => `${x2 - 40 * Math.cos(a + q)} ${y2 - 40 * Math.sin(a + q)}`;
      return this.put(0, 0, `<path d="M${x1} ${y1} Q${mx} ${my} ${x2} ${y2}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"/><path d="M${p(0.5)} L${x2} ${y2} L${p(-0.5)}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`);
    }
    cross(x, y, size = 160, color = C.red) { const r = size / 2; return this.put(x, y, `<path d="M${-r} ${-r} L${r} ${r}" fill="none" stroke="${color}" stroke-width="20" stroke-linecap="round"/><path d="M${r} ${-r} L${-r} ${r}" fill="none" stroke="${color}" stroke-width="20" stroke-linecap="round"/>`); }
    tick(x, y, size = 160, color = C.green) { const r = size / 2; return this.put(x, y, `<path d="M${-r} 0 L${-r * 0.2} ${r * 0.7} L${r} ${-r * 0.7}" fill="none" stroke="${color}" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>`); }
    /** 柱状图：rows = [{label, value, show, color, at}]，at 是念到哪几个字时长出来 */
    bars(x, y, w, h, rows) {
      const max = Math.max(...rows.map(r => r.value)), bw = Math.min(200, (w / rows.length) * 0.62), step = w / rows.length;
      this.line(x, y, x + w, y, { w: 8 });
      return rows.map((r, i) => { const cx = x + step * (i + 0.5), bh = Math.max(10, (r.value / max) * h), c = r.color || [C.red, C.yellow, C.green, C.blue][i % 4];
        this.text(cx, y + 60, r.label, { size: 40, width: step - 10 });
        const b = this.put(cx - bw / 2, y - bh, `<rect width="${bw}" height="${bh}" rx="10" fill="${c}" ${INK}/>`), v = this.text(cx, y - bh - 24, r.show ?? r.value, { size: 58, width: step - 6 });
        if (r.at !== undefined) { b.in(r.at, "grow"); v.in(typeof r.at === "number" ? r.at + 0.3 : this.when(r.at) + 0.3, "up"); }
        return b; });
    }
  }

  // ── 剖面图组件（讲原理用）：方法见 docs/代码动效.md「讲原理：剖面图」
  const MAT = "#CDC6BA", GRAIN = "#A79E90", DEPTH = [0.85, 1.08, 0.78, 1.02, 0.88, 1.1];
  // 六个小坑：口小肚大，东西流进去变硬就拔不出来。坑口中心在 x = 50 + 158i
  const PITS = DEPTH.map((k, i) => `h${i ? 94 : 78} c6 ${20 * k} -30 ${34 * k} -30 ${74 * k} c0 ${32 * k} 26 ${50 * k} 62 ${50 * k} s62 ${-18 * k} 62 ${-50 * k} c0 ${-40 * k} -36 ${-54 * k} -30 ${-74 * k}`).join(" ");
  Object.assign(Scene.prototype, {
    /** 一块材料的剖面，横贯画面，y 是表面。pits: true 时表面有小坑 */
    slab(y, h = 330, { color = MAT, grain = GRAIN, pits = false } = {}) {
      return this.put(0, y, `<path d="M-60 0 ${pits ? PITS : ""} H1240 V${h} H-60Z" fill="${color}" ${INK}/>` +
        [60, 300, 540, 780].map((x, i) => `<path d="M${x} ${h - 60 - (i % 2) * 30} l60 -50 M${x + 60} ${h - 50 - (i % 2) * 30} l34 -28" stroke="${grain}" stroke-width="8" stroke-linecap="round" fill="none"/>`).join(""));
    },
    /** 沿着小坑贴一层薄的（底漆、油膜），y 和 slab 一样 */
    film(y, { color = C.yellow, w = 22 } = {}) { return this.put(0, y, [[C.ink, w + 14], [color, w]].map(([c, z]) => `<path d="M-60 0 ${PITS} H1240" fill="none" stroke="${c}" stroke-width="${z}" stroke-linejoin="round"/>`).join("")); },
    /** 盖在 slab 上的一层（涂层、水、冰、油）：先写 layer 再写 slab，slab 的小坑会被它填满。depth 是往下灌多深 */
    layer(y, h = 110, { color = C.green, depth = 140, shine = "#FFFFFF66" } = {}) {
      return this.put(0, y, `<path d="M-60 ${-h} H1240 V${depth} H-60Z" fill="${color}" ${INK}/><path d="M20 ${-h + 30} H170 M210 ${-h + 30} H250" stroke="${shine}" stroke-width="10" stroke-linecap="round" fill="none"/>`);
    },
    /** 放大镜头：在整件东西的 (x,y) 圈一下，虚线拉到下面的剖面（y2 是剖面表面）。说明「下面是这里放大后的样子」 */
    lens(t, x, y, y2, { r = 40, color = C.red } = {}) {
      t = this.when(t); const a = [this.put(x, y, `<circle r="${r}" fill="none" stroke="${color}" stroke-width="10"/>`).in(t, "pop"),
        this.line(x - r * 0.75, y + r * 0.7, 70, y2 - 40, { color, w: 7, dash: true }).in(t + 0.1, "fade"), this.line(x + r * 0.75, y + r * 0.7, 890, y2 - 40, { color, w: 7, dash: true }).in(t + 0.1, "fade")];
      return { out: (...v) => a.forEach(g => g.out(...v)) };
    },
    /** 一把朝下的喷枪，从左走到右，边走边喷；喷出来的东西直直落到剖面表面 y2。返回「第一颗落地」的时刻，给 wipe 用 */
    gun(t, y2, { d = 1.8, kind = "drop", color = C.green, label = "", body = C.yellow, n = Math.round(d * 11) } = {}) {
      t = this.when(t); const x0 = 60, run = 820, y = y2 - 300, fall = 0.24;
      for (let i = 0; i < n; i++) {
        const a = t + i * d / n, x = x0 + run * i / n, dx = ((i * 37) % 5 - 2) * 16, r = kind === "grain" ? 12 : 9 + (i % 3) * 3;
        const g = this.put(x, y + 10, `<circle r="${r}" fill="${color}" stroke="${C.ink}" stroke-width="5"/>`);
        g.in(a, "fade", 0.02); g.move(a, dx, y2 - y - 20, fall, "none");
        if (kind === "grain") { g.move(a + fall, dx * 2.2, y2 - y - 120 - (i % 4) * 20, 0.2, "power2.out"); g.out(a + fall + 0.15, "fade", 0.1); } else g.out(a + fall, "fade", 0.02);
      }
      const b = this.put(x0, y, `<path d="M-22 0 L-34 -56 H34 L22 0Z" fill="${C.ink}"/><rect x="-96" y="-200" width="192" height="146" rx="26" fill="${body}" ${INK}/><path d="M0 -200 Q0 -250 60 -250" fill="none" ${INK}/><text y="-106" text-anchor="middle" font-size="62" fill="${C.card}" stroke="${C.card}" stroke-width="2">${esc(label)}</text>`);
      cue(t, "spray");
      b.in(t - 0.35, "fade", 0.2); b.move(t, run, 0, d, "none"); b.out(t + d + 0.1, "fade", 0.2);
      return t + fall;
    },
    /** 一串小颗粒（水滴 drop、砂粒 grain）从 (x,y) 飞到剖面表面 y2，铺满整个宽度。t 写短语；sweep: true 从左到右依次落，d 是总时长 */
    spray(t, x, y, y2, { n = 12, kind = "drop", color = C.green, bounce = false, sweep = false, d = n * 0.1 } = {}) {
      t = this.when(t); const quiet = cues.length;
      const shape = kind === "grain" ? `<circle r="13" fill="${color}" stroke="${C.ink}" stroke-width="5"/>` : `<path d="M0 -30 Q24 0 0 18 Q-24 0 0 -30Z" fill="${color}" stroke="${C.ink}" stroke-width="6"/>`;
      for (let i = 0; i < n; i++) {
        const a = t + i * d / n, to = sweep ? 40 + i * 900 / n : 110 + (i * 173) % 780, g = this.put(x, y, shape);
        g.in(a, "pop", 0.05); g.move(a + 0.02, to - x, y2 - y - 15, 0.3, "power1.in");
        if (bounce) { g.move(a + 0.33, to - x + 30, y2 - y - 130 - (i % 4) * 25, 0.22, "power2.out"); g.out(a + 0.5, "fade", 0.12); } else g.out(a + 0.33, "shrink", 0.03);
      }
      cues.length = quiet; cue(t, "spray"); // 一颗颗的声音合成一声「嘶」
      return this;
    },
  });

  const wheel = x => `<g class="wh"><circle cx="${x}" cy="142" r="24" fill="${C.ink}"/><circle cx="${x}" cy="142" r="10" fill="${C.card}"/><path d="M${x} 130 V154 M${x - 12} 142 H${x + 12}" stroke="${C.ink}" stroke-width="3"/></g>`;
  const P = (d, f, w = 8) => `<path d="${d}" fill="${f}" stroke="${C.ink}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"/>`;
  const R = (x, y, w, h, r, f) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" ${INK}/>`;
  const O = (x, y, r, f) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" ${INK}/>`;
  const T = (x, y, s, z, f = C.ink) => `<text x="${x}" y="${y}" text-anchor="middle" font-size="${z}" fill="${f}" stroke="${f}" stroke-width="2">${esc(s)}</text>`;
  const ICON = { // 都画在 200×200 里
    car: (c = C.green, o) => P("M8 140 V112 Q8 104 20 102 L46 96 L72 64 Q78 58 88 58 H138 Q148 58 154 64 L178 96 Q194 100 194 114 V140Z", c) + P("M84 70 H110 V94 H64Z M120 70 H136 L156 94 H120Z", C.card, 5) + wheel(50) + wheel(152) + (o && o.label ? T(100, 132, o.label, 24, C.card) : ""),
    truck: (c = C.brown) => R(6, 56, 118, 84, 8, C.card) + P("M124 82 H164 L192 110 V140 H124Z", c) + wheel(46) + wheel(154),
    person: (c = C.blue) => P("M40 190 Q40 116 100 116 Q160 116 160 190Z", c) + O(100, 66, 40, "#F2C79B") + P("M60 60 Q64 20 100 22 Q138 20 140 60 Q118 44 60 60Z", C.ink, 4),
    old: (c = C.brown) => P("M40 190 Q40 116 100 116 Q160 116 160 190Z", c) + O(100, 66, 40, "#F2C79B") + P("M58 56 Q52 26 100 22 Q148 26 142 56 Q130 34 100 36 Q70 34 58 56Z", "#E9E4DB", 5) + `<g fill="none" stroke="${C.ink}" stroke-width="5"><circle cx="84" cy="68" r="12"/><circle cx="116" cy="68" r="12"/><path d="M96 68h8"/></g>`,
    coin: (c = C.yellow, o) => O(100, 100, 80, c) + `<circle cx="100" cy="100" r="60" fill="none" stroke="${C.ink}" stroke-width="5"/>` + ((l, z) => T(100, 100 + z * 0.36, l, z))((o && o.label) || "¥", (o && o.label && o.label.length > 1) ? Math.min(84, 108 / o.label.length) : 84),
    bill: (c = C.green, o) => R(10, 50, 180, 100, 12, c) + O(100, 100, 30, C.card) + T(100, 114, (o && o.label) || "¥", 40),
    wallet: (c = C.brown) => R(14, 50, 172, 118, 18, c) + R(120, 88, 74, 42, 14, C.yellow) + `<circle cx="144" cy="109" r="7" fill="${C.ink}"/>`,
    house: (c = C.card) => R(38, 92, 124, 92, 6, c) + P("M16 98 L100 24 L184 98Z", C.red) + R(84, 130, 34, 54, 4, C.brown),
    building: (c = C.blue) => R(44, 20, 112, 164, 8, c) + [0, 1, 2].map(r => [0, 1].map(k => `<rect x="${68 + k * 40}" y="${42 + r * 40}" width="24" height="22" fill="${C.card}" stroke="${C.ink}" stroke-width="5"/>`).join("")).join("") + R(86, 156, 28, 28, 2, C.yellow),
    factory: (c = C.grey) => P("M14 184 V96 L66 64 V96 L118 64 V96 H186 V184Z", c) + R(140, 20, 26, 76, 4, C.red) + `<path d="M40 130h26M88 130h26M136 130h26" stroke="${C.ink}" stroke-width="10"/>`,
    shop: (c = C.card) => R(26, 86, 148, 98, 6, c) + P("M14 86 L34 36 H166 L186 86Z", C.red) + R(110, 116, 42, 68, 4, C.blue) + R(44, 116, 48, 40, 4, C.yellow),
    bank: (c = C.card) => P("M14 80 L100 24 L186 80Z", C.yellow) + [40, 86, 132].map(x => R(x, 90, 26, 66, 2, c)).join("") + R(18, 160, 164, 24, 4, C.grey),
    hospital: (c = C.card) => R(26, 40, 148, 144, 10, c) + `<path d="M100 66 V122 M72 94 H128" stroke="${C.red}" stroke-width="20" stroke-linecap="round"/>` + R(84, 144, 32, 40, 3, C.blue),
    phone: (c = C.ink) => R(52, 10, 96, 180, 18, c) + `<rect x="64" y="32" width="72" height="126" rx="4" fill="${C.card}"/><circle cx="100" cy="174" r="7" fill="${C.card}"/>`,
    doc: (c = C.card, o) => P("M40 14 H128 L164 50 V186 H40Z", c) + P("M128 14 V50 H164", "none", 6) + `<path d="M64 84h76M64 110h76M64 136h50" stroke="${C.grey}" stroke-width="9" stroke-linecap="round"/>` + (o && o.label ? T(100, 176, o.label, 28, C.red) : ""),
    calendar: (c = C.card, o) => R(22, 36, 156, 148, 14, c) + P("M22 78 V50 Q22 36 36 36 H164 Q178 36 178 50 V78Z", C.red) + `<path d="M64 20v30M136 20v30" stroke="${C.ink}" stroke-width="10" stroke-linecap="round"/>` + T(100, 150, (o && o.label) || "1", 60),
    clock: (c = C.card) => O(100, 100, 82, c) + `<path d="M100 52 V100 L134 122" fill="none" stroke="${C.ink}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>`,
    box: (c = C.brown) => P("M20 64 L100 30 L180 64 V150 L100 186 L20 150Z", c) + P("M20 64 L100 98 L180 64 M100 98 V186", "none", 6),
    bag: (c = C.yellow) => P("M34 70 H166 L178 186 H22Z", c) + P("M66 90 V54 Q66 22 100 22 Q134 22 134 54 V90", "none"),
    shield: (c = C.green) => P("M100 14 L176 42 V100 Q176 160 100 190 Q24 160 24 100 V42Z", c) + `<path d="M66 100 L92 128 L138 74" fill="none" stroke="${C.card}" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>`,
    lock: (c = C.yellow) => P("M60 92 V62 Q60 22 100 22 Q140 22 140 62 V92", "none", 14) + R(36, 88, 128, 98, 16, c) + `<circle cx="100" cy="128" r="12" fill="${C.ink}"/><path d="M100 130 V156" stroke="${C.ink}" stroke-width="10"/>`,
    search: (c = C.card) => O(84, 84, 60, c) + `<path d="M130 130 L182 182" stroke="${C.ink}" stroke-width="22" stroke-linecap="round"/>`,
    scale: (c = C.yellow) => `<path d="M100 30 V176 M50 178 H150 M34 58 H166" stroke="${C.ink}" stroke-width="10" stroke-linecap="round"/>` + P("M6 118 L34 60 L62 118 Q34 144 6 118Z", c, 6) + P("M138 118 L166 60 L194 118 Q166 144 138 118Z", c, 6),
    gavel: (c = C.brown) => `<g transform="rotate(-35 100 80)">${R(56, 36, 88, 56, 10, c)}<path d="M100 94 V186" stroke="${C.ink}" stroke-width="18" stroke-linecap="round"/></g>` + R(24, 164, 96, 22, 6, C.grey),
    bolt: (c = C.yellow) => P("M116 10 L40 112 H92 L78 190 L162 82 H108Z", c),
    train: (c = C.card) => P("M10 146 V84 Q10 62 34 60 H132 Q178 64 194 128 Q196 146 178 146Z", c) + P("M140 74 Q166 84 178 112 H140Z", C.blue, 6) + `<path d="M10 124 H188" stroke="${C.red}" stroke-width="9"/><path d="M34 84h22M72 84h22M110 84h14" stroke="${C.ink}" stroke-width="16"/><path d="M0 164H200" stroke="${C.ink}" stroke-width="8"/>`,
    plane: (c = C.card) => P("M8 108 L30 100 L56 112 L104 92 L60 38 L84 32 L144 78 L176 66 Q196 62 192 80 Q188 92 170 98 L48 140 Q30 142 22 130Z", c),
    sun: (c = C.yellow) => O(100, 100, 44, c) + `<path d="M100 14v26M100 160v26M14 100h26M160 100h26M40 40l18 18M142 142l18 18M160 40l-18 18M58 142l-18 18" stroke="${C.ink}" stroke-width="10" stroke-linecap="round"/>`,
    cloud: (c = C.card) => P("M52 150 Q14 150 16 116 Q18 88 48 88 Q56 48 98 50 Q136 52 144 86 Q184 84 186 118 Q186 150 150 150Z", c),
    bulb: (c = C.yellow) => P("M100 16 Q160 18 160 76 Q160 104 134 128 V146 H66 V128 Q40 104 40 76 Q40 18 100 16Z", c) + R(70, 146, 60, 34, 8, C.grey),
    bell: (c = C.yellow) => P("M100 20 Q150 24 150 84 V124 L172 152 H28 L50 124 V84 Q50 24 100 20Z", c) + P("M82 156 Q100 188 118 156", "none"),
    chat: (c = C.card, o) => P("M20 30 H180 V136 H92 L54 176 V136 H20Z", c) + T(100, 100, (o && o.label) || "……", 40),
    hourglass: (c = C.yellow) => P("M50 26 H150 Q150 74 108 100 Q150 126 150 174 H50 Q50 126 92 100 Q50 74 50 26Z", C.card) + P("M66 174 Q72 138 100 128 Q128 138 134 174Z", c, 4) + `<path d="M36 22H164M36 178H164" stroke="${C.ink}" stroke-width="14" stroke-linecap="round"/>`,
  };

  // 镜头：从左到右排开，摄像机从一个推到下一个（只横着走，不会扫过标题和字幕）；旧镜头边走边淡出，不露硬边；每个镜头里再缓慢推近，画面不停住
  const list = [];
  const M = {
    C, cues, icons: Object.keys(ICON),
    /** where：第几段（0 是开场）或一句口播短语；从那一刻起进入这个镜头 */
    scene(where, fn) {
      const prev = list[list.length - 1], k = list.length;
      const t0 = k === 0 ? 0 : typeof where === "number" ? D.starts[where - 1] : when(where, prev.t0) - 0.25;
      if (t0 === undefined || (prev && t0 <= prev.t0)) throw new Error(`第 ${k + 1} 个镜头「${where}」的时间不在上一个镜头之后`);
      const s = new Scene(k, t0, k, 0); list.push(s); fn(s, M); return s;
    },
    _end() {
      if (!list.length) throw new Error("motion.js 里一个镜头都没写");
      list.slice(1).forEach(s => act(s.t0 - 0.25, 0.7));
      acts.push([D.end, D.end]); acts.sort((a, b) => a[0] - b[0]);
      let last = 0;
      acts.forEach(([a, b]) => {
        if (a - last > 3.2 && last < D.end) { const p = D.pieces.filter(x => x[1] < a && x[2] > last).map(x => x[0]).join(" / "); console.error(`画面空档：${last.toFixed(1)}–${a.toFixed(1)} 秒没有任何动作（口播：${p}），给这几句配上动作`); }
        last = Math.max(last, b);
      });
      list.forEach((s, i) => { // 字停得太短看不清；预览的时间是估的，要求留足 0.8 秒，真实配音快一点也够，免得配完音才退回
        const e = i + 1 < list.length ? list[i + 1].t0 - 0.25 : D.end;
        s.words.forEach(g => { const a = g.t1 ?? s.t0, left = Math.min(g.t2 ?? e, e) - a; if (left < (window.__mpreview ? 0.8 : 0.3)) console.error(`「${g.str}」只出现 ${Math.max(0, left).toFixed(1)} 秒就没了，看不清：让它早点进场，或者去掉`); });
      });
      window.__mcuts = list.slice(1).map(s => s.t0);
      list.forEach((s, i) => {
        const e = i + 1 < list.length ? list[i + 1].t0 : D.end, k = 1.045, a = i ? s.t0 + 0.45 : 0;
        if (i) { gsap.set(s.g, { opacity: 0 }); tl.to(s.g, { opacity: 1, duration: 0.22 }, s.t0 - 0.25); } // 不在画面里的镜头藏起来
        if (i + 1 < list.length) tl.to(s.g, { opacity: 0, duration: 0.3 }, list[i + 1].t0 - 0.15);
        if (i) tl.to(cam, { x: -s.x, y: -s.y, scale: 1, duration: 0.7, ease: "power3.inOut" }, s.t0 - 0.25);
        const b = i + 1 < list.length ? e - 0.26 : e;
        if (b - a > 0.5) tl.to(cam, { x: -s.x * k - W * (k - 1) / 2, y: -s.y * k - H * (k - 1) / 2, scale: k, duration: b - a, ease: "sine.inOut" }, a);
      });
    },
  };
  window.M = M;
})();
