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
// 1a：壁虎能爬玻璃，爬上涂层就往下滑（比讲分子式直观）
const gecko = `<path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round"/><path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round"/>` +
  [[-1, -40, -60], [1, -40, -60], [-1, 70, 50], [1, 70, 50]].map(([d, y, e]) => `<path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round" stroke-linejoin="round"/><path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>` + [-26, 0, 26].map(k => `<circle cx="${d * 122 + k}" cy="${y + e + (e > 0 ? 24 : -24) + (k ? 0 : e > 0 ? 8 : -8)}" r="13" fill="${C.yellow}" stroke="${C.ink}" stroke-width="6"/>`).join("")).join("") +
  `<path d="M0 -96 C58 -96 66 -20 58 40 C52 100 24 134 0 134 C-24 134 -52 100 -58 40 C-66 -20 -58 -96 0 -96Z" fill="${C.yellow}" ${INK}/><path d="M0 -206 C48 -206 74 -160 62 -116 C52 -80 24 -66 0 -66 C-24 -66 -52 -80 -62 -116 C-74 -160 -48 -206 0 -206Z" fill="${C.yellow}" ${INK}/><circle cx="-40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="-40" cy="-148" r="7" fill="${C.ink}"/><circle cx="40" cy="-148" r="7" fill="${C.ink}"/><path d="M0 -40 V90 M-26 -6 h6 M20 26 h6 M-24 60 h6" stroke="${C.brown}" stroke-width="12" stroke-linecap="round"/>`;
M.scene(1, s => {
  const name = s.text(480, 480, "聚四氟乙烯", { size: 130, color: COAT }); name.in(s.when("聚四氟"), "pop");
  const wall = (x, fill, t, ink) => s.put(x, 580, `<rect width="370" height="790" rx="26" fill="${fill}" ${INK}/><path d="M50 60 V300 M84 60 V160" stroke="#FFFFFF88" stroke-width="16" stroke-linecap="round"/><text x="185" y="745" text-anchor="middle" font-size="68" fill="${ink}" stroke="${ink}" stroke-width="2">${t}</text>`);
  wall(500, COAT, "涂层", C.card).in(s.t0 + 0.1, "up"); wall(90, "#CFE3E1", "玻璃", C.ink).in(s.t0 + 0.2, "up");
  const a = s.put(275, 990, gecko), b = s.put(685, 860, gecko), c = s.when("爬上去都");
  a.in(s.when("能爬玻璃") - 0.35, "pop", 0.3); [0, 1, 2].forEach(i => a.move(s.when("能爬玻璃") + 0.1 + i * 0.3, 0, -52 * (i + 1), 0.22)); // 一步一步往上爬
  b.in(c - 0.25, "pop", 0.25); b.shake(c + 0.05, 5); b.move(c + 0.3, 0, 190, 0.7, "power2.in"); // 贴上去就往下滑
  [-60, 60].forEach(x => s.line(685 + x, 690, 685 + x, 800, { color: C.card, w: 12 }).in(c + 0.8, "draw", 0.25));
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
// 2b：喷砂，枪走到哪，坑就出到哪
M.scene("先用细砂", s => {
  const small = s.put(290, 400, metal, 0.72), hit = s.when("高速冲击"); small.in(s.t0 + 0.05, "pop"); s.lens(s.t0 + 0.2, 455, 486, 990).out(hit - 0.45, "fade", 0.15); small.out(hit - 0.45, "fade", 0.15);
  const rough = s.slab(990, 330, { pits: true }), flat = s.slab(990); flat.in(s.t0 + 0.05, "up");
  const land = s.gun(hit, 990, { d: 2, kind: "grain", color: C.yellow, label: "细砂", body: WOOD }); flat.wipe(land, 2, { gone: true }); rough.wipe(land, 2);
  rough.shake("坑坑洼洼", 4);
});
// 2c：喷涂料 → 进炉子融成一片 → 冷下来变硬 → 拽不下来
M.scene("再把涂料", s => {
  const Y = 1010, D = [0.8, 1.05, 0.72, 1, 0.85, 1.08], ball = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${COAT}" stroke="${C.ink}" stroke-width="6"/>`;
  // 刚喷上去是一颗一颗的，还没连起来
  const beads = s.put(0, Y, D.map((k, i) => ball(50 + 158 * i, 92 * k, 30) + ball(36 + 158 * i, 40 * k, 30) + ball(68 + 158 * i, 30 * k, 28)).join("") + Array.from({ length: 24 }, (_, i) => ball(-10 + 50 * i, -24 - (i % 2) * 20, 36)).join(""));
  const cot = s.layer(Y), rough = s.slab(Y, 300, { pits: true }); rough.in(s.t0, "fade");
  beads.wipe(s.gun("涂料喷上去", Y - 40, { d: 1.7, label: "涂料", body: COAT }), 1.7);
  const oven = s.when("送进370"), cold = s.when("等它冷下来"), melt = s.when("融成一片");
  const top = s.put(60, 330, `<path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.ink}" stroke-width="60" stroke-linecap="round"/><path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.brown}" stroke-width="44" stroke-linecap="round"/>`); top.in(oven, "drop");
  [200, 340, 620, 760].forEach((x, i) => { const f = s.put(x, 860, flame, 1.1); f.in(s.when("370多度") + 0.2 + i * 0.06, "pop"); f.float(s.when("370多度") + 0.8, cold - 0.1, 20); f.out(cold + i * 0.06, "shrink", 0.2); });
  const n = s.text(480, 590, "370多℃", { size: 150, color: C.red }); n.in("370多度", "pop"); n.out(cold - 0.1, "fade", 0.15);
  cot.wipe(melt - 0.1, 1); beads.out(melt + 0.95, "fade", 0.1); // 一颗颗化开，连成平整的一层
  top.out(cold + 0.1, "up"); const cool = s.text(480, 590, "370℃", { size: 170, color: C.blue }); cool.in(cold + 0.15, "pop", 0.2); cool.count(cold + 0.3, 370, 25, { d: 0.8, suf: "℃" });
  s.tag(250, 770, "变硬了", { color: COAT, size: 76 }).in("变硬", "pop");
  // 往上拽：涂层带着整块金属一起被提起来，就是分不开
  const k = s.when("卡死"); s.arrow(680, 880, 680, 650, { w: 26 }).in(k - 0.1, "draw", 0.25); [cot, rough].forEach(g => { g.move(k + 0.15, 0, -46, 0.35, "power2.out"); g.move(k + 0.75, 0, 0, 0.3, "bounce.out"); });
});
// 2d：像树根扎进石头缝
M.scene("像树根", s => {
  const rock = s.put(0, 800, `<path d="M-60 60 Q60 20 200 40 T460 30 T760 44 T1010 30 H1240 V520 H-60Z" fill="${METAL}" ${INK}/><path d="M90 170 l70 40 M100 380 l80 -30 M760 130 l80 30 M780 400 l70 -40 M560 470 l50 -20" stroke="#A79E90" stroke-width="10" stroke-linecap="round" fill="none"/>`);
  const tree = s.put(480, 830, `<path d="M-34 20 Q-20 -120 -30 -220 H30 Q20 -120 34 20Z" fill="${C.brown}" ${INK}/><path d="M-170 -210 Q-240 -300 -150 -360 Q-130 -470 -10 -460 Q110 -480 150 -370 Q240 -310 170 -210 Q90 -160 0 -190 Q-90 -160 -170 -210Z" fill="${COAT}" ${INK}/>`);
  rock.in(s.t0 + 0.05, "up", 0.3); tree.in(s.t0 + 0.1, "grow", 0.45);
  const root = `M0 0 C-10 70 -150 60 -170 170 S-240 260 -230 340 M0 0 C6 100 -40 170 -20 260 S10 330 0 400 M0 0 C20 70 140 70 170 180 S230 260 240 330`; // 根画在石头前面才看得见
  s.put(480, 850, `<path d="${root}" fill="none" stroke="${C.ink}" stroke-width="40" stroke-linecap="round"/><path d="${root}" fill="none" stroke="${C.brown}" stroke-width="26" stroke-linecap="round"/>`).in("扎进", "draw", 0.7);
});
// 2e：底漆
M.scene("不少锅还会", s => {
  const cot = s.layer(1010), rough = s.slab(1010, 300, { pits: true }); rough.in(s.t0, "fade");
  const pit = k => `h62 c8 ${40 * k} -34 ${120 * k} 48 ${120 * k} s40 ${-80 * k} 48 ${-120 * k}`;
  const prime = s.put(0, 1010, `<path d="M-60 0 ${[0.8, 1.05, 0.72, 1, 0.85, 1.08].map(pit).join(" ")} h62 H1240" fill="none" stroke="${C.ink}" stroke-width="40" stroke-linejoin="round"/><path d="M-60 0 ${[0.8, 1.05, 0.72, 1, 0.85, 1.08].map(pit).join(" ")} h62 H1240" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linejoin="round"/>`);
  prime.wipe(s.t0 + 0.35, 1.3);
  const lab = s.tag(480, 700, "底漆", { color: C.yellow, size: 90 }); lab.in(s.when("先涂一层") - 0.2, "pop"); s.arrow(480, 790, 480, 880, { w: 18 }).in(s.when("先涂一层"), "draw", 0.3).out(s.when("帮它") - 0.3, "fade", 0.15);
  cot.in(s.when("帮它") - 0.1, "drop", 0.4); [cot, rough, prime].forEach(g => g.hop(s.when("粘得更牢") + 0.1, 16));
});
// 3a：比金属软，一刮就破；碎片从铲子刃口翻起来，落在旁边
M.scene(3, s => {
  const cot = s.layer(1030), rough = s.slab(1030, 300, { pits: true }); cot.in(s.t0, "fade"); rough.in(s.t0, "fade");
  const big = s.text(480, 600, "比金属软", { size: 170, color: C.red }), t = s.when("硬刮"); big.in(s.when("比金属软") - 0.15, "pop"); big.out(s.when("金属铲") - 0.3, "fade", 0.2); [cot, rough].forEach(g => g.hop("卡得再牢", 18)); cot.hop("比金属软", 14);
  const gap = s.put(0, 1030, `<path d="M200 -118 H600 L560 4 H240Z" fill="${C.paper}"/><path d="M200 -110 L240 0 M600 -110 L560 0" ${INK} fill="none"/>`); gap.wipe(t - 0.42, 1.76);
  s.slab(1030, 300, { pits: true }).in(t - 0.1, "fade", 0.1);
  [0, 1, 2, 3].forEach(i => { const a = t + 0.1 + i * 0.16, x = 250 + 430 * (a - t) / 0.7, f = s.put(x, 950, `<path d="M-44 -24 L30 -34 L50 10 L-10 34 L-50 16Z" fill="${COAT}" ${INK} transform="rotate(${i * 50})"/>`, 0.9); f.in(a, "fade", 0.05); f.move(a, 70, -170 - i * 14, 0.25, "power2.out"); f.move(a + 0.25, 690 + i * 62 - x, -62, 0.3, "power2.in"); });
  const sp = s.put(190, 920, spatula(METAL, C.ink), 1.1); sp.in(s.when("金属铲") - 0.2, "left", 0.45); sp.move(t - 0.12, 20, 100, 0.12); sp.move(t, 400, 100, 0.7, "none");
  sp.out(t + 0.95, "fade", 0.2); s.tag(250, 620, "破了", { size: 100 }).in(t + 0.15, "pop", 0.3);
});
// 3b：换木铲、硅胶铲
M.scene("最好用木铲", s => {
  const body = s.put(120, 1120, metal + coat, 1.25); body.in(s.t0 + 0.05, "up");
  const a = s.put(290, 1200, spatula(C.brown, C.brown)), b = s.put(540, 1200, spatula(C.red, C.ink)); a.in(s.when("最好用") + 0.1, "pop", 0.3); b.in(s.when("木铲") + 0.1, "pop", 0.3);
  s.tag(530, 700, "木铲", { color: C.brown, size: 60 }).in(s.when("木铲") - 0.1, "pop"); s.tag(800, 700, "硅胶铲", { size: 60 }).in(s.when("木铲"), "pop");
  s.tick(270, 620, 200).in(s.when("硅胶铲") + 0.1, "draw", 0.3);
});
// 3c：本来是拿来做鱼竿的
M.scene("更意外的是", s => {
  const sea = s.put(0, 1120, `<path d="M-60 0 Q0 -36 60 0 T180 0 T300 0 T420 0 T540 0 T660 0 T780 0 T900 0 T1020 0 T1240 0 V230 H-60Z" fill="#A9CCCB" ${INK}/>`), dock = s.put(40, 1040, `<path d="M0 0 H380 V54 H0Z M50 54 V300 M320 54 V300" fill="${WOOD}" ${INK}/>`), man = s.icon("person", 220, 850, { size: 400, color: C.blue });
  sea.in(s.t0 + 0.05, "up"); dock.in(s.t0 + 0.1, "up"); man.in(s.t0 + 0.3, "pop");
  const hat = s.put(220, 742, `<path d="M-112 20 Q-112 -92 0 -96 Q112 -92 112 20Z M-20 -94 V-40 M20 -94 V-40 M-136 20 H136" fill="${C.yellow}" ${INK}/>`); hat.in(s.when("法国") + 0.15, "pop", 0.3); man.hop(s.when("法国") + 0.5, 12); hat.hop(s.when("法国") + 0.5, 12);
  const when = s.tag(250, 480, "五十年代", { color: WOOD, size: 76 }); when.in("五十年代", "pop");
  const rod = "M300 960 Q560 760 800 480", pole = s.put(0, 0, `<path d="${rod}" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round"/><path d="${rod}" fill="none" stroke="${COAT}" stroke-width="26" stroke-linecap="round"/>`); pole.in(s.when("先拿它") - 0.4, "draw", 0.5);
  s.line(800, 480, 800, 1110, { w: 6 }).in(s.when("先拿它") + 0.1, "draw", 0.3);
  const fish = s.put(800, 1090, `<path d="M0 -10 Q70 30 46 130 L80 190 H-80 L-46 130 Q-70 30 0 -10Z" fill="${C.yellow}" ${INK}/><circle cx="-16" cy="44" r="9" fill="${C.ink}"/><path d="M-20 100 Q0 116 20 100" fill="none" ${INK}/>`); fish.in(s.when("做鱼竿") - 0.1, "up"); fish.move(s.when("做鱼竿") + 0.3, 0, -60, 0.4); s.text(570, 500, "鱼竿", { size: 110, color: COAT }).in(s.when("先拿它"), "pop");
});
// 3d：妻子说，不如涂在锅上
M.scene("是他妻子", s => {
  s.put(250, 860, `<path d="M-116 10 Q-130 -130 0 -136 Q130 -130 116 10 Q126 110 100 150 H-100 Q-126 110 -116 10Z" fill="${C.ink}"/>`).in(s.t0 + 0.05, "pop"); s.icon("person", 250, 960, { size: 460, color: C.red }).in(s.t0 + 0.05, "pop");
  const say = s.put(420, 420, `<path d="M40 0 H440 Q480 0 480 40 V330 Q480 370 440 370 H110 L10 450 L40 370 Q0 370 0 330 V40 Q0 0 40 0Z" fill="${C.card}" ${INK}/>`); say.in(s.when("妻子"), "pop");
  const pan = s.put(460, 620, metal, 0.56), skin = s.put(460, 620, coat, 0.56); pan.in(s.when("不如") - 0.15, "pop"); skin.in(s.when("涂在锅上"), "drop", 0.4);
  [pan, skin].forEach(g => g.hop(s.when("涂在锅上") + 0.5, 20));
});
