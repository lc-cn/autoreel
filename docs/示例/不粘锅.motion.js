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

// 开场：煎蛋在锅里一滑就走；涂层自己从锅上浮起来
M.scene(0, s => {
  const body = s.put(120, 1130, metal, 1.25), skin = s.put(120, 1130, coat, 1.25), e = s.put(420, 1215, egg, 1.25);
  body.in(0, "up"); skin.in(0, "up"); e.in(0, "drop");
  e.move("什么都不粘", 110, 0, 0.5); e.move(s.when("不粘的") + 0.2, -60, 0, 0.5);
  e.out("当初", "right");
  skin.move("怎么粘上", 0, -210, 0.45); const q = s.text(420, 1235, "？", { size: 190, color: C.red }); q.in(s.when("怎么粘上") + 0.15, "pop", 0.25);
});
// 1a：大家以为靠胶水
M.scene(1, s => {
  const body = s.put(120, 1120, metal, 1.25), glued = s.put(420, 1232, `<path d="M-190 0 Q-180 -26 -90 -24 Q0 -40 90 -24 Q180 -26 190 0Z" fill="${C.card}" ${INK}/>`), skin = s.put(120, 1100, coat, 1.25); body.in(s.t0 + 0.1, "up");
  glued.in(s.when("靠的是") + 0.45, "grow"); skin.in(s.when("超强胶水") - 0.35, "drop"); // 先滴胶水，涂层再压上去
  const glue = s.put(420, 480, `<path d="M-90 0 H90 V250 Q90 270 70 270 H-70 Q-90 270 -90 250Z" fill="${C.yellow}" ${INK}/><path d="M-34 270 H34 L14 340 H-14Z" fill="${C.card}" ${INK}/><rect x="-110" y="-46" width="220" height="50" rx="16" fill="${C.red}" ${INK}/><text text-anchor="middle" y="160" font-size="84" fill="${C.ink}" stroke="${C.ink}" stroke-width="4">胶水</text>`, 0.8);
  glue.in("很多人以为", "drop"); glue.shake("超强胶水");
  [0, 1, 2].forEach(i => { const d = s.put(420, 790, `<path d="M0 -40 Q30 0 0 22 Q-30 0 0 -40Z" fill="${C.card}" ${INK}/>`); d.in(s.when("靠的是") + i * 0.35, "pop", 0.15); d.move(s.when("靠的是") + 0.12 + i * 0.35, 0, 400, 0.35, "power2.in"); d.out(s.when("靠的是") + 0.45 + i * 0.35, "shrink", 0.05); });
  s.cross(420, 600, 330).in(s.when("超强胶水") + 0.15, "draw", 0.25);
});
// 1b：壁虎能爬玻璃，爬上涂层就往下滑（比讲分子式直观）
const gecko = `<path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round"/><path d="M-6 118 Q-40 190 20 220 Q64 236 70 200" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round"/>` +
  [[-1, -40, -60], [1, -40, -60], [-1, 70, 50], [1, 70, 50]].map(([d, y, e]) => `<path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.ink}" stroke-width="42" stroke-linecap="round" stroke-linejoin="round"/><path d="M${d * 44} ${y} L${d * 104} ${y + e * 0.3} L${d * 122} ${y + e}" fill="none" stroke="${C.yellow}" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>` + [-26, 0, 26].map(k => `<circle cx="${d * 122 + k}" cy="${y + e + (e > 0 ? 24 : -24) + (k ? 0 : e > 0 ? 8 : -8)}" r="13" fill="${C.yellow}" stroke="${C.ink}" stroke-width="6"/>`).join("")).join("") +
  `<path d="M0 -96 C58 -96 66 -20 58 40 C52 100 24 134 0 134 C-24 134 -52 100 -58 40 C-66 -20 -58 -96 0 -96Z" fill="${C.yellow}" ${INK}/><path d="M0 -206 C48 -206 74 -160 62 -116 C52 -80 24 -66 0 -66 C-24 -66 -52 -80 -62 -116 C-74 -160 -48 -206 0 -206Z" fill="${C.yellow}" ${INK}/><circle cx="-40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="40" cy="-146" r="19" fill="${C.card}" ${INK}/><circle cx="-40" cy="-148" r="7" fill="${C.ink}"/><circle cx="40" cy="-148" r="7" fill="${C.ink}"/><path d="M0 -40 V90 M-26 -6 h6 M20 26 h6 M-24 60 h6" stroke="${C.brown}" stroke-width="12" stroke-linecap="round"/>`;
M.scene("可这层涂层", s => {
  const name = s.text(480, 480, "聚四氟乙烯", { size: 130, color: COAT }); name.in(s.when("聚四氟"), "pop");
  const wall = (x, fill, t) => s.put(x, 580, `<rect width="370" height="790" rx="26" fill="${fill}" ${INK}/><path d="M50 60 V300 M84 60 V160" stroke="#FFFFFF88" stroke-width="16" stroke-linecap="round"/><text x="185" y="745" text-anchor="middle" font-size="68" fill="${t === "玻璃" ? C.ink : C.card}" stroke="${t === "玻璃" ? C.ink : C.card}" stroke-width="2">${t}</text>`);
  const coatW = wall(500, COAT, "涂层"), glass = wall(90, "#CFE3E1", "玻璃"); coatW.in(s.t0 + 0.15, "up"); glass.in(s.t0 + 0.3, "up");
  const a = s.put(275, 990, gecko), b = s.put(685, 900, gecko), c = s.when("爬上去都");
  a.in(s.when("特别滑"), "pop", 0.3); [0, 1, 2].forEach(i => a.move(s.when("爬玻璃") + 0.2 + i * 0.25, 0, -52 * (i + 1), 0.2)); // 一步一步往上爬
  b.in(c - 0.4, "pop", 0.25); b.shake(c - 0.1, 5); b.move(c + 0.1, 0, 190, 0.7, "power2.in"); // 贴上去就往下滑
  [-60, 60].forEach(x => s.line(685 + x, 760, 685 + x, 880, { color: C.card, w: 12 }).in(c + 0.25, "draw", 0.35));
});
// 1c：鸡蛋滑走，锅底也滑走
M.scene("鸡蛋粘不住", s => {
  const lay = s.put(90, 840, `<rect width="780" height="86" rx="24" fill="${COAT}" ${INK}/><text x="390" y="62" text-anchor="middle" font-size="54" fill="${C.card}" stroke="${C.card}" stroke-width="2">涂层</text>`); lay.in(s.t0 + 0.1, "pop");
  const e = s.put(330, 834, egg, 1.5); e.in(s.t0 + 0.2, "drop"); e.move(s.when("粘不住它"), 180, 0, 0.35); e.out(s.when("粘不住它") + 0.45, "right", 0.3);
  const g = s.put(480, 836, `<path d="M-150 0 Q-150 -40 -80 -40 Q-10 -70 60 -44 Q150 -40 150 0Z" fill="${C.card}" ${INK}/><text y="-84" text-anchor="middle" font-size="64" fill="${C.ink}" stroke="${C.ink}" stroke-width="3">胶水</text>`); g.in(s.when("胶水粘"), "pop", 0.25); g.move(s.when("胶水粘") + 0.4, -190, 0, 0.3); g.out(s.when("胶水粘") + 0.75, "left", 0.3);
  const pan = s.put(90, 940, `<rect width="780" height="150" rx="20" fill="${METAL}" ${INK}/><text x="390" y="98" text-anchor="middle" font-size="64" fill="${C.ink}" stroke="${C.ink}" stroke-width="2">金属锅底</text>`);
  pan.in("金属锅底", "up"); pan.move("也一样粘不住", 0, 230, 0.5); pan.shake(s.when("也一样粘不住") + 0.6);
  const fac = s.icon("factory", 360, 560, { size: 400 }); fac.in("那工厂", "drop"); s.text(700, 640, "？", { size: 300, color: C.red }).in("怎么办到", "pop");
});
// 2a：不靠粘，靠卡
M.scene(2, s => {
  const a = s.text(480, 690, "靠粘", { size: 240, color: C.grey }); a.in(s.t0 + 0.1, "pop"); s.line(200, 615, 760, 595, { color: C.red, w: 22 }).in(s.when("不靠粘") - 0.15, "draw", 0.25).out(s.when("先用细砂") - 0.4, "fade", 0.12);
  const up = s.put(130, 800, `<path d="M0 0 H700 V190 H560 q-20 0 -14 26 q20 74 -56 74 q-76 0 -56 -74 q6 -26 -14 -26 H280 q-20 0 -14 26 q20 74 -56 74 q-76 0 -56 -74 q6 -26 -14 -26 H0Z" fill="${COAT}" ${INK}/>`);
  const dn = s.put(130, 990, `<path d="M0 0 H140 q20 0 14 26 q-20 74 56 74 q76 0 56 -74 q-6 -26 14 -26 H420 q20 0 14 26 q-20 74 56 74 q76 0 56 -74 q-6 -26 14 -26 H700 V250 H0Z" fill="${METAL}" ${INK}/>`);
  dn.in(s.t0 + 0.3, "up"); up.in("不靠粘", "drop"); up.hop(s.when("靠卡") + 0.45, 12); dn.hop(s.when("靠卡") + 0.45, 12);
  a.out(s.when("先用细砂") - 0.4, "fade", 0.12);
});
// 2b：喷砂，打出小坑
M.scene("先用细砂", s => {
  const small = s.put(290, 400, metal, 0.72); small.in(s.t0 + 0.05, "pop"); s.lens(s.t0 + 0.3, 455, 486, 990);
  const rough = s.slab(990, 330, { pits: true }), flat = s.slab(990); flat.in(s.t0 + 0.1, "up"); s.text(480, 1265, "放大看锅面", { size: 62 }).in(s.t0 + 0.4, "fade");
  const gun = s.put(160, 660, `<path d="M-110 -40 H60 L110 -18 V18 L60 40 H-110Z" fill="${C.yellow}" ${INK}/><rect x="-60" y="36" width="52" height="90" rx="14" fill="${WOOD}" ${INK} transform="rotate(12)"/>`); gun.in(s.t0 + 0.3, "left");
  s.spray("高速冲击", 280, 665, 990, { kind: "grain", color: C.yellow, n: 20, d: 2, bounce: true, sweep: true });
  const hit = s.when("高速冲击") + 0.3; flat.wipe(hit, 2, { gone: true }); rough.wipe(hit, 2); rough.shake("坑坑洼洼", 4); // 砂子打到哪，坑就出在哪
});
// 2c：涂料流进小坑，进炉子烤
M.scene("涂料喷上去", s => {
  const cot = s.layer(1010), rough = s.slab(1010, 300, { pits: true }); rough.in(s.t0, "fade");
  const can = s.put(480, 420, `<path d="M-80 -60 H80 V150 Q80 170 60 170 H-60 Q-80 170 -80 150Z" fill="${COAT}" ${INK}/><rect x="-44" y="170" width="88" height="44" rx="10" fill="${C.card}" ${INK}/><text text-anchor="middle" y="74" font-size="62" fill="${C.card}" stroke="${C.card}" stroke-width="2">涂料</text>`); can.in(s.t0 + 0.05, "drop");
  s.spray("喷上去", 480, 660, 1020, { n: 10 });
  cot.in("流进这些", "grow", 1.0);
  can.out(s.when("再送进") - 0.3, "up", 0.25);
  const top = s.put(60, 330, `<path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.ink}" stroke-width="60" stroke-linecap="round"/><path d="M0 560 V90 Q0 0 90 0 H750 Q840 0 840 90 V560" fill="none" stroke="${C.brown}" stroke-width="44" stroke-linecap="round"/>`); top.in("再送进", "drop");
  [200, 340, 620, 760].forEach((x, i) => { const f = s.put(x, 860, flame, 1.1); f.in(s.when("多度的炉子") + i * 0.08, "pop"); f.float(s.when("烤几分钟"), s.when("等它冷下来") - 0.1, 20); f.out(s.when("等它冷下来") + i * 0.08, "shrink", 0.25); });
  const n = s.text(480, 590, "370多℃", { size: 170, color: C.red }); n.in("370多度", "stamp"); n.out(s.when("涂料融成一片") - 0.3, "fade", 0.2);
  const m = s.text(480, 590, "钻满每个缝", { size: 130, color: COAT }); m.in("涂料融成一片", "stamp"); m.out(s.when("等它冷下来") - 0.25, "fade", 0.2); cot.hop("涂料融成一片", 16); rough.shake("钻满每个缝", 4);
  // 冷下来：炉子升走，温度往下掉，涂层敲一下是硬的，往上拽也拽不动
  top.out(s.when("等它冷下来") + 0.1, "up"); const cool = s.text(480, 590, "370℃", { size: 190, color: C.blue }); cool.in(s.when("等它冷下来") + 0.15, "pop", 0.2); cool.count(s.when("等它冷下来") + 0.35, 370, 25, { d: 0.9, suf: "℃" });
  const hard = s.tag(480, 760, "变硬了", { color: COAT, size: 76 }); hard.in("变硬", "stamp"); hard.move(s.when("卡死") - 0.15, 0, -220, 0.2);
  const pull = s.arrow(480, 880, 480, 670, { w: 24 }); cool.out(s.when("卡死") - 0.4, "fade", 0.2); pull.in("卡死", "draw", 0.3); cot.shake("卡死", 7); rough.shake("卡死", 7);
});
// 2d：像树根扎进石头缝
M.scene("像树根", s => {
  const rock = s.put(0, 800, `<path d="M-60 60 Q60 20 200 40 T460 30 T760 44 T1010 30 H1240 V520 H-60Z" fill="${METAL}" ${INK}/><path d="M90 170 l70 40 M100 380 l80 -30 M760 130 l80 30 M780 400 l70 -40 M560 470 l50 -20" stroke="#A79E90" stroke-width="10" stroke-linecap="round" fill="none"/>`);
  const tree = s.put(480, 830, `<path d="M-34 20 Q-20 -120 -30 -220 H30 Q20 -120 34 20Z" fill="${C.brown}" ${INK}/><path d="M-170 -210 Q-240 -300 -150 -360 Q-130 -470 -10 -460 Q110 -480 150 -370 Q240 -310 170 -210 Q90 -160 0 -190 Q-90 -160 -170 -210Z" fill="${COAT}" ${INK}/>`);
  rock.in(s.t0 + 0.05, "up"); tree.in(s.t0 + 0.2, "grow");
  // 根画在石头前面才看得见
  const r2 = s.put(480, 850, `<path d="M0 0 C-10 70 -150 60 -170 170 S-240 260 -230 340 M0 0 C6 100 -40 170 -20 260 S10 330 0 400 M0 0 C20 70 140 70 170 180 S230 260 240 330" fill="none" stroke="${C.ink}" stroke-width="40" stroke-linecap="round"/><path d="M0 0 C-10 70 -150 60 -170 170 S-240 260 -230 340 M0 0 C6 100 -40 170 -20 260 S10 330 0 400 M0 0 C20 70 140 70 170 180 S230 260 240 330" fill="none" stroke="${C.brown}" stroke-width="26" stroke-linecap="round"/>`);
  r2.in("树根", "draw", 0.8);
  tree.shake("拔都拔不动", 8); s.arrow(760, 690, 760, 460, { w: 20 }).in(s.when("拔都拔") - 0.25, "draw", 0.4);
});
// 3a：金属铲划破涂层，碎片掉下来
M.scene(3, s => {
  const cot = s.layer(1030), rough = s.slab(1030, 300, { pits: true }); cot.in(s.t0, "fade"); rough.in(s.t0, "fade");
  const big = s.text(480, 560, "最怕硬刮", { size: 170, color: C.red }); big.in("最怕的", "pop"); big.out(s.when("金属铲") - 0.25, "fade", 0.2);
  const t = s.when("划破涂层");
  const gap = s.put(0, 1030, `<path d="M200 -118 H600 L560 4 H240Z" fill="${C.paper}"/><path d="M200 -110 L240 0 M600 -110 L560 0" ${INK} fill="none"/>`); gap.in(t + 0.3, "fade", 0.2); 
  const rough2 = s.slab(1030, 300, { pits: true }); rough2.in(t + 0.3, "fade", 0.2);
  const sp = s.put(190, 920, spatula(METAL, C.ink), 1.1); sp.in(s.when("金属铲") - 0.1, "left", 0.45);
  sp.move(t - 0.15, 20, 60, 0.15); sp.move(t, 430, 60, 0.6, "power1.in"); sp.out("破口边上", "fade");
  const ar = s.arrow(690, 560, 440, 1000, { bend: -0.15 }); ar.in("底下的金属", "draw"); ar.out(s.when("破口边上") - 0.1, "fade", 0.2); s.text(690, 520, "金属露出来了", { size: 72 }).in("底下的金属", "up");
  [[180, 860, -14], [620, 850, 12], [110, 830, 20], [690, 840, -18]].forEach(([x, y, r], i) => { const f = s.put(x, y, `<path d="M-44 -24 L30 -34 L50 10 L-10 34 L-50 16Z" fill="${COAT}" ${INK} transform="rotate(${r})"/>`); f.in(s.when("破口边上") + i * 0.3, "pop", 0.2); f.move(s.when("破口边上") + 0.3 + i * 0.3, x < 400 ? 120 + i * 30 : -110 - i * 20, 110, 0.5, "power2.in"); });
});
// 3b：换木铲、硅胶铲
M.scene("想让它用得久", s => {
  const body = s.put(120, 1120, metal + coat, 1.25); body.in(s.t0 + 0.05, "up");
  s.text(480, 480, "想用得久", { size: 130 }).in(s.t0 + 0.1, "pop");
  const a = s.put(250, 1090, spatula(C.brown, C.brown), 1.0), b = s.put(560, 1090, spatula(C.red, C.ink), 1.0); a.in("换成木铲", "drop"); b.in(s.when("木铲") + 0.15, "drop");
  s.tag(230, 720, "木铲", { color: C.brown, size: 60 }).in(s.when("木铲"), "stamp"); s.tag(650, 608, "硅胶铲", { size: 60 }).in(s.when("木铲") + 0.1, "stamp");
  s.tick(790, 1000, 170).in(s.when("硅胶铲") + 0.3, "draw"); body.hop(s.when("硅胶铲") + 0.3, 14);
});
// 3c：螃蟹贝壳少放，空锅别干烧
M.scene("带硬壳的", s => {
  const crab = s.put(270, 600, `<path d="M-120 20 L-170 70 M-110 50 L-150 110 M120 20 L170 70 M110 50 L150 110" ${INK} fill="none" stroke-width="14"/><path d="M-110 -30 Q-170 -60 -160 -120 M110 -30 Q170 -60 160 -120" ${INK} fill="none"/><path d="M-160 -110 Q-220 -130 -190 -190 L-164 -160 L-140 -196 Q-112 -140 -160 -110Z M160 -110 Q220 -130 190 -190 L164 -160 L140 -196 Q112 -140 160 -110Z" fill="${C.red}" ${INK}/><path d="M-130 10 Q-130 -76 0 -76 Q130 -76 130 10 Q120 84 0 84 Q-120 84 -130 10Z" fill="${C.red}" ${INK}/><path d="M-36 -74 V-108 M36 -74 V-108" ${INK}/><circle cx="-36" cy="-116" r="18" fill="${C.card}" ${INK}/><circle cx="36" cy="-116" r="18" fill="${C.card}" ${INK}/><path d="M-34 26 Q0 50 34 26" fill="none" ${INK}/>`);
  const shell = s.put(700, 600, `<path d="M0 110 L-30 86 Q-150 40 -130 -50 Q-90 -130 0 -130 Q90 -130 130 -50 Q150 40 30 86Z" fill="${C.yellow}" ${INK}/><path d="M0 80 V-120 M-16 80 L-76 -96 M16 80 L76 -96 M-26 74 L-122 -26 M26 74 L122 -26" fill="none" stroke="${C.ink}" stroke-width="6" stroke-linecap="round"/>`);
  crab.in(s.t0 + 0.15, "drop"); crab.hop("螃蟹"); shell.in("贝壳", "drop"); s.line(110, 760, 850, 420, { color: C.red, w: 20 }).in("少往里放", "draw"); crab.dim("少往里放", 0.5); shell.dim("少往里放", 0.5);
  const body = s.put(120, 1080, metal + coat, 1.25); body.in(s.t0 + 0.05, "up");
  [250, 380, 510, 640].forEach((x, i) => { const f = s.put(x, 1385, flame, 0.9); f.in(s.when("开大火") + i * 0.06, "pop"); f.float(s.when("开大火") + 0.5, M.end || s.when("干烧") + 1.2, 14); });
  body.shake("干烧", 6); s.text(420, 1130, "空锅", { size: 110 }).in("空锅", "pop"); s.cross(420, 1180, 300).in(s.when("干烧") + 0.1, "draw");
});
