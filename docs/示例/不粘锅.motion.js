// 不粘锅涂层怎么粘在锅上：讲原理的示例。整件东西 → 圈出一处放大 → 剖面里一步步演 → 打比方 → 用坏了会怎样
const C = M.C, INK = `stroke="${C.ink}" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"`;
const METAL = "#CDC6BA", COAT = C.green, WOOD = C.brown, SKIN = "#F2C79B";
// ── 锅（剖开的侧面）：灰 = 金属，绿 = 涂层。原点在锅口左上角，宽 480
const U1 = "M20 0 L50 96 Q57 118 82 118 H398 Q423 118 430 96 L460 0", U2 = "M48 -2 L74 80 Q79 92 92 92 H388 Q401 92 406 80 L432 -2";
const handle = `<path d="M446 26 L690 -34 Q716 -38 720 -14 Q722 6 700 12 L438 66Z" fill="${WOOD}" ${INK}/>`;
const metal = `${handle}<path d="${U1}" fill="none" stroke="${C.ink}" stroke-width="50" stroke-linecap="round" stroke-linejoin="round"/><path d="${U1}" fill="none" stroke="${METAL}" stroke-width="34" stroke-linecap="round" stroke-linejoin="round"/>`;
const coat = `<path d="${U2}" fill="none" stroke="${C.ink}" stroke-width="36" stroke-linecap="round" stroke-linejoin="round"/><path d="${U2}" fill="none" stroke="${COAT}" stroke-width="20" stroke-linecap="round" stroke-linejoin="round"/>`;
// 煎蛋（侧面），原点在底边中心
const egg = `<path d="M-130 0 Q-150 -34 -96 -40 Q-60 -62 0 -56 Q70 -64 100 -40 Q150 -32 130 0Z" fill="${C.card}" ${INK}/><path d="M-56 -50 Q-50 -112 4 -112 Q58 -112 62 -50Z" fill="${C.yellow}" ${INK}/><path d="M-22 -88 Q-10 -98 6 -97" fill="none" stroke="${C.card}" stroke-width="8" stroke-linecap="round"/>`;
const flame = `<path d="M0 0 Q-44 -6 -42 -52 Q-38 -84 -12 -116 Q-10 -84 8 -76 Q12 -100 6 -130 Q48 -90 44 -44 Q40 -4 0 0Z" fill="${C.red}" ${INK}/><path d="M0 -8 Q-20 -14 -18 -38 Q-12 -56 2 -66 Q22 -44 20 -30 Q18 -10 0 -8Z" fill="${C.yellow}"/>`;
// 铲子：原点在铲尖，向右上方拿
const spatula = (blade, hand) => `<g transform="rotate(38)"><rect x="-15" y="-520" width="30" height="330" rx="15" fill="${hand}" ${INK}/><path d="M-58 -200 Q-58 -224 -34 -224 H34 Q58 -224 58 -200 V-8 Q58 0 50 0 H-50 Q-58 0 -58 -8Z" fill="${blade}" ${INK}/>${blade === METAL ? `<path d="M-24 -180 V-60 M0 -180 V-60 M24 -180 V-60" ${INK}/>` : ""}</g>`;

// 开场：煎蛋在锅里一滑，颠出去；涂层自己从锅上浮起来
M.scene(0, s => {
  const body = s.put(120, 1130, metal, 1.25), skin = s.put(120, 1130, coat, 1.25), e = s.put(420, 1215, egg, 1.25);
  body.in(0, "up"); skin.in(0, "up"); e.in(0, "drop");
  e.move("什么都不粘", 70, 0, 0.35); e.move(s.when("什么都不粘") + 0.4, -60, 0, 0.35);
  const go = s.when("涂层"); body.hop(go, 24); skin.hop(go, 24); e.move(go, 60, -330, 0.35, "power2.out"); e.out(go + 0.35, "right", 0.3); // 先颠过锅沿再飞走，不穿锅壁
  skin.move("怎么粘上", 0, -210, 0.45); const q = s.text(420, 1235, "？", { size: 190, color: C.red }); q.in(s.when("怎么粘上") + 0.15, "pop", 0.25);
});
// 1a：壁虎能爬玻璃，爬上涂层就往下滑（比讲分子式直观）；滑完再切走
const gecko = `<path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round"/><path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round"/>` +
  [[-1, -40, -60], [1, -40, -60], [-1, 70, 50], [1, 70, 50]].map(([d, y, e]) => `<path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round" stroke-linejoin="round"/><path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>` + [-26, 0, 26].map(k => `<circle cx="${d * 122 + k}" cy="${y + e + (e > 0 ? 24 : -24) + (k ? 0 : e > 0 ? 8 : -8)}" r="13" fill="${C.yellow}" stroke="${C.ink}" stroke-width="6"/>`).join("")).join("") +
  `<path d="M0 -96 C58 -96 66 -20 58 40 C52 100 24 134 0 134 C-24 134 -52 100 -58 40 C-66 -20 -58 -96 0 -96Z" fill="${C.yellow}" ${INK}/><path d="M0 -206 C48 -206 74 -160 62 -116 C52 -80 24 -66 0 -66 C-24 -66 -52 -80 -62 -116 C-74 -160 -48 -206 0 -206Z" fill="${C.yellow}" ${INK}/><circle cx="-40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="-40" cy="-148" r="7" fill="${C.ink}"/><circle cx="40" cy="-148" r="7" fill="${C.ink}"/><path d="M0 -40 V90 M-26 -6 h6 M20 26 h6 M-24 60 h6" stroke="${C.brown}" stroke-width="12" stroke-linecap="round"/>`;
M.scene(1, s => {
  const wall = (x, fill, t, ink) => s.put(x, 580, `<rect width="370" height="790" rx="26" fill="${fill}" ${INK}/><path d="M50 60 V300 M84 60 V160" stroke="#FFFFFF88" stroke-width="16" stroke-linecap="round"/><text x="185" y="745" text-anchor="middle" font-size="68" fill="${ink}" stroke="${ink}" stroke-width="2">${t}</text>`);
  wall(500, COAT, "涂层", C.card).in(s.t0 + 0.05, "up", 0.3); wall(90, "#CFE3E1", "玻璃", C.ink).in(s.t0 + 0.05, "up", 0.3);
  const a = s.put(275, 990, gecko), b = s.put(685, 860, gecko), c = s.when("爬到这层");
  a.in(s.t0 + 0.2, "pop", 0.3); [0, 1, 2].forEach(i => a.move(s.t0 + 0.6 + i * 0.32, 0, -52 * (i + 1), 0.24)); // 一步一步往上爬
  b.in(c, "pop", 0.25); b.shake(c + 0.35, 6); b.move(s.when("都打滑") - 0.2, 0, 125, 1.2, "power1.in"); // 贴上去就一路往下滑
  [-60, 60].forEach(x => s.line(685 + x, 690, 685 + x, 800, { color: C.card, w: 12 }).in(s.when("都打滑") + 0.6, "draw", 0.3));
  s.text(480, 480, "聚四氟乙烯", { size: 130, color: COAT }).in(s.when("它叫") - 0.1, "pop");
});
// 1b：胶水一推就走，金属一贴就掉
M.scene("胶水粘不住", s => {
  const lay = s.put(90, 840, `<rect width="780" height="110" rx="24" fill="${COAT}" ${INK}/><text x="390" y="76" text-anchor="middle" font-size="62" fill="${C.card}" stroke="${C.card}" stroke-width="2">涂层</text>`); lay.in(s.t0 + 0.05, "pop", 0.3);
  const g = s.put(560, 836, `<path d="M-190 0 Q-190 -60 -100 -60 Q-10 -96 80 -64 Q190 -60 190 0Z" fill="${C.card}" ${INK}/><text y="-118" text-anchor="middle" font-size="84" fill="${C.ink}" stroke="${C.ink}" stroke-width="4">胶水</text>`); g.in(s.t0 + 0.25, "drop", 0.4); g.move(s.when("粘不住它"), -140, 0, 0.3); g.out(s.when("粘不住它") + 0.35, "left", 0.25);
  const pan = s.put(90, 964, `<rect width="780" height="170" rx="20" fill="${METAL}" ${INK}/><text x="390" y="112" text-anchor="middle" font-size="76" fill="${C.ink}" stroke="${C.ink}" stroke-width="2">金属</text>`);
  pan.in(s.when("金属") - 0.1, "up", 0.3); pan.move(s.when("也粘不住"), 0, 230, 0.35, "power2.in"); pan.shake(s.when("也粘不住") + 0.35, 4);
});
// 2a：主要靠卡
M.scene(2, s => {
  const up = s.put(130, 800, `<path d="M0 0 H700 V190 H560 q-20 0 -14 26 q20 74 -56 74 q-76 0 -56 -74 q6 -26 -14 -26 H280 q-20 0 -14 26 q20 74 -56 74 q-76 0 -56 -74 q6 -26 -14 -26 H0Z" fill="${COAT}" ${INK}/>`);
  const dn = s.put(130, 990, `<path d="M0 0 H140 q20 0 14 26 q-20 74 56 74 q76 0 56 -74 q-6 -26 14 -26 H420 q20 0 14 26 q-20 74 56 74 q76 0 56 -74 q-6 -26 14 -26 H700 V250 H0Z" fill="${METAL}" ${INK}/>`);
  dn.in(s.t0 + 0.05, "up", 0.3); up.in(s.when("主要靠") - 0.1, "drop", 0.4); s.text(480, 660, "卡住", { size: 240, color: C.red }).in(s.t0 + 0.05, "pop", 0.3);
  up.hop(s.when("主要靠卡") + 0.55, 12); dn.hop(s.when("主要靠卡") + 0.55, 12);
});
// 2b：喷砂 → 底漆 → 喷涂料 → 进炉子融成一片 → 冷下来变硬。同一块金属从头演到尾，不换镜头
M.scene("先用细砂", s => {
  const Y = 1010, D = [0.85, 1.08, 0.78, 1.02, 0.88, 1.1], ball = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${COAT}" stroke="${C.ink}" stroke-width="6"/>`;
  // 涂料刚喷上去是一颗一颗的，还没连起来
  const beads = s.put(0, Y, D.map((k, i) => ball(50 + 158 * i, 94 * k, 27) + ball(24 + 158 * i, 66 * k, 24) + ball(76 + 158 * i, 62 * k, 24) + ball(50 + 158 * i, 24 * k, 25)).join("") + Array.from({ length: 24 }, (_, i) => ball(-10 + 50 * i, -24 - (i % 2) * 20, 36)).join(""));
  const cot = s.layer(Y), rough = s.slab(Y, 310, { pits: true }), film = s.film(Y), flat = s.slab(Y, 310), hit = s.when("高速冲击"); flat.in(s.t0 + 0.05, "up");
  const small = s.put(290, 400, metal, 0.72); small.in(s.t0 + 0.05, "pop"); s.lens(s.t0 + 0.2, 455, 486, Y).out(hit - 0.45, "fade", 0.15); small.out(hit - 0.45, "fade", 0.15);
  const land = s.gun(hit, Y, { d: 1.9, kind: "grain", color: C.yellow, label: "细砂", body: WOOD }); flat.wipe(land, 1.9, { gone: true }); rough.wipe(land, 1.9); // 枪走到哪，坑就出到哪
  const pr = s.when("不少锅"); film.wipe(pr + 0.1, 1.3); const lab = s.tag(480, 660, "底漆", { color: C.yellow, size: 90 }); lab.in(pr, "pop"); lab.out(s.when("再把涂料") - 0.35, "fade", 0.15);
  beads.wipe(s.gun("涂料喷上去", Y - 40, { d: 1.7, label: "涂料", body: COAT }), 1.7);
  const oven = s.when("送进370"), cold = s.when("等它冷下来"), melt = s.when("融成一片");
  const top = s.put(60, 330, `<path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.ink}" stroke-width="60" stroke-linecap="round"/><path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.brown}" stroke-width="44" stroke-linecap="round"/>`); top.in(oven, "drop");
  [200, 340, 620, 760].forEach((x, i) => { const f = s.put(x, 860, flame, 1.1); f.in(s.when("370多度") + 0.2 + i * 0.06, "pop"); f.float(s.when("370多度") + 0.8, cold - 0.1, 20); f.out(cold - 0.25, "shrink", 0.15); });
  const n = s.text(480, 590, "370多℃", { size: 150, color: C.red }); n.in("370多度", "pop"); n.out(cold - 0.1, "fade", 0.15);
  cot.wipe(melt - 0.1, 1); beads.out(melt + 0.95, "fade", 0.1); // 一颗颗化开，连成平整的一层
  top.out(cold + 0.1, "up"); const cool = s.text(480, 590, "370℃", { size: 170, color: C.blue }); cool.in(cold + 0.05, "pop", 0.2); cool.count(cold + 0.15, 370, 25, { d: 0.7, suf: "℃" });
  s.tag(480, 770, "变硬了", { color: COAT, size: 76 }).in(cold + 0.3, "pop", 0.25);
});
// 2c：高潮。夹子抓住涂层使劲往上拽，整口锅都被提起来，涂层还是不掉
M.scene("就卡死", s => {
  const body = s.put(120, 1160, metal, 1.25), skin = s.put(120, 1160, coat, 1.25), t = s.when("拽都拽"); [body, skin].forEach(g => g.in(s.t0 + 0.05, "up", 0.3));
  const hook = s.put(420, 1262, `<path d="M-26 -150 V-400 H-76 L0 -510 L76 -400 H26 V-150Z" fill="${C.red}" ${INK}/><path d="M-70 -150 H70 V-96 H-70Z" fill="${C.red}" ${INK}/><path d="M-58 -96 L-92 -30 L-40 0 M58 -96 L92 -30 L40 0" fill="none" stroke="${C.ink}" stroke-width="40" stroke-linecap="round" stroke-linejoin="round"/><path d="M-58 -96 L-92 -30 L-40 0 M58 -96 L92 -30 L40 0" fill="none" stroke="${C.red}" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>`);
  hook.in(s.when("卡死") - 0.1, "drop", 0.4);
  const all = [body, skin, hook]; all.forEach(g => { g.shake(t - 0.35, 6); g.move(t + 0.1, 0, -330, 0.55, "back.out(1.5)"); g.shake(t + 0.75, 7); }); // 先绷紧发抖，再整个提起来，再抖两下也不掉
  [[190, 1360], [420, 1380], [650, 1360]].forEach(([x, y]) => s.line(x, y, x, y - 90, { color: C.grey, w: 14 }).in(t + 0.2, "draw", 0.3));
});
// 3a：早先用在渔具上
M.scene(3, s => {
  const sea = s.put(0, 1120, `<path d="M-60 0 Q0 -36 60 0 T180 0 T300 0 T420 0 T540 0 T660 0 T780 0 T900 0 T1020 0 T1240 0 V230 H-60Z" fill="#A9CCCB" ${INK}/>`), dock = s.put(40, 1040, `<path d="M0 0 H380 V54 H0Z M50 54 V300 M320 54 V300" fill="${WOOD}" ${INK}/>`), man = s.icon("person", 220, 850, { size: 400, color: C.blue });
  sea.in(s.t0 + 0.05, "up"); dock.in(s.t0 + 0.1, "up"); man.in(s.t0 + 0.3, "pop");
  const hat = s.put(220, 742, `<path d="M-112 20 Q-112 -92 0 -96 Q112 -92 112 20Z M-20 -94 V-40 M20 -94 V-40 M-136 20 H136" fill="${C.yellow}" ${INK}/>`); hat.in(s.when("法国") + 0.15, "pop", 0.3); man.hop(s.when("法国") + 0.5, 12); hat.hop(s.when("法国") + 0.5, 12);
  const when = s.tag(250, 480, "五十年代", { color: WOOD, size: 76 }); when.in("五十年代", "pop");
  const rod = "M300 960 Q560 760 800 480", pole = s.put(0, 0, `<path d="${rod}" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round"/><path d="${rod}" fill="none" stroke="${COAT}" stroke-width="26" stroke-linecap="round"/>`); pole.in(s.when("先把它") - 0.4, "draw", 0.5);
  s.line(800, 480, 800, 1110, { w: 6 }).in(s.when("先把它") + 0.1, "draw", 0.3);
  const fish = s.put(800, 1090, `<path d="M0 -10 Q70 30 46 130 L80 190 H-80 L-46 130 Q-70 30 0 -10Z" fill="${C.yellow}" ${INK}/><circle cx="-16" cy="44" r="9" fill="${C.ink}"/><path d="M-20 100 Q0 116 20 100" fill="none" ${INK}/>`); fish.in(s.when("用在渔具") - 0.1, "up"); fish.move(s.when("用在渔具") + 0.3, 0, -60, 0.4); s.text(570, 500, "渔具", { size: 110, color: COAT }).in(s.when("先把它"), "pop");
});
// 3b：妻子说，不如涂在锅上
M.scene("是他妻子", s => {
  s.put(250, 860, `<path d="M-116 10 Q-130 -130 0 -136 Q130 -130 116 10 Q126 110 100 150 H-100 Q-126 110 -116 10Z" fill="${C.ink}"/>`).in(s.t0 + 0.05, "pop"); s.icon("person", 250, 960, { size: 460, color: C.red }).in(s.t0 + 0.05, "pop");
  const say = s.put(420, 420, `<path d="M40 0 H440 Q480 0 480 40 V330 Q480 370 440 370 H110 L10 450 L40 370 Q0 370 0 330 V40 Q0 0 40 0Z" fill="${C.card}" ${INK}/>`); say.in(s.when("妻子"), "pop");
  const pan = s.put(460, 620, metal, 0.56), skin = s.put(460, 620, coat, 0.56); pan.in(s.when("妻子") + 0.3, "pop"); skin.in(s.when("不如"), "drop", 0.4);
  [pan, skin].forEach(g => g.hop(s.when("涂在锅上") + 0.1, 20));
});
// 3c：回扣开头，还是那口锅、那层涂层，这回是卡上去的
M.scene("说回这口锅", s => {
  const body = s.put(120, 1130, metal, 1.25), skin = s.put(120, 920, coat, 1.25); body.in(s.t0 + 0.05, "up", 0.3); skin.in(s.t0 + 0.2, "drop", 0.4);
  const k = s.when("卡上去"); const e = s.put(420, 1018, egg), n = s.when("什么都不粘"); e.in(n - 0.35, "drop", 0.4); skin.hop(n + 0.5, 24); e.move(n + 0.5, 60, -250, 0.3, "power2.out"); e.out(n + 0.8, "right", 0.25); // 还是什么都不粘：鸡蛋照样被颠走
  skin.move(k - 0.1, 0, 210, 0.3, "power3.in"); body.shake(k + 0.2, 4); body.hop(k + 0.2, 14);
  s.text(420, 800, "卡住", { size: 200, color: C.red }).in(s.when("主要是卡") + 0.1, "pop", 0.3);
});
// 3d：比金属软，一刮就破；碎片从铲子刃口翻起来，落在旁边
M.scene("可它比金属软", s => {
  const cot = s.layer(1030), rough = s.slab(1030, 300, { pits: true }), film = s.film(1030); [cot, rough, film].forEach(g => g.in(s.t0, "fade"));
  const big = s.text(480, 600, "比金属软", { size: 170, color: C.red }), t = s.when("硬刮"); big.in(s.t0 + 0.2, "pop", 0.3); big.out(s.when("金属铲") - 0.3, "fade", 0.2); cot.hop("比金属软", 14);
  const gap = s.put(0, 1030, `<path d="M200 -118 H600 L560 -12 H240Z" fill="${C.paper}"/><path d="M200 -110 L240 -16 M600 -110 L560 -16" ${INK} fill="none"/>`); gap.wipe(t - 0.42, 1.76);
  [0, 1, 2, 3].forEach(i => { const a = t + 0.1 + i * 0.16, x = 250 + 430 * (a - t) / 0.7, f = s.put(x, 950, `<path d="M-44 -24 L30 -34 L50 10 L-10 34 L-50 16Z" fill="${COAT}" ${INK} transform="rotate(${i * 50})"/>`, 0.9); f.in(a, "fade", 0.05); f.move(a, 70, -170 - i * 14, 0.25, "power2.out"); f.move(a + 0.25, 690 + i * 62 - x, -62, 0.3, "power2.in"); });
  const sp = s.put(190, 920, spatula(METAL, C.ink), 1.1); sp.in(s.when("金属铲") - 0.2, "left", 0.45); sp.move(t - 0.12, 20, 100, 0.12); sp.move(t, 400, 100, 0.7, "none");
  sp.out(t + 0.95, "fade", 0.2); s.tag(250, 620, "破了", { size: 100 }).in(t + 0.15, "pop", 0.3);
});
