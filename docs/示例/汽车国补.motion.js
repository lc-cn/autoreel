const C = M.C;
// 开场：两辆车并排，国补的牌子从燃油车头上飞走
M.scene(0, s => {
  s.ground(1240);
  const fuel = s.icon("car", 265, 1130, { size: 410, color: C.brown }), ev = s.icon("car", 695, 1130, { size: 410, color: C.green });
  fuel.in(0, "left"); ev.in(0.1, "right");
  const a = s.tag(265, 830, "国补", { size: 84 }), b = s.tag(695, 830, "国补", { color: C.green, size: 84 });
  a.in(0.5, "drop"); b.in(0.6, "drop");
  a.out("一分钱国补", "up"); fuel.dim("一分钱国补", 0.35); fuel.shake("一分钱国补");
  const no = s.text(265, 850, "没了", { size: 150, color: C.red }); no.in(s.when("都没了") - 0.25, "stamp");
  ev.hop("都没了"); b.hop("都没了");
});
// 1：通知，名单逐行出现，燃油车被划掉
M.scene(1, s => {
  const bank = s.icon("bank", 210, 440, { size: 260 }), d = s.card(70, 590, 820, 790);
  bank.in(s.t0 + 0.2, "drop");
  d.in(s.t0 + 0.35, "up"); const w0 = s.icon("doc", 480, 1050, { size: 500 }); w0.in(s.t0 + 0.6, "pop"); w0.shake("财政部"); w0.out("补贴名单里", "shrink", 0.05);
  const t = s.text(480, 690, "2027 以旧换新", { size: 80 }); t.in("以旧换新通知", "up");
  const e = s.icon("car", 240, 900, { size: 290, color: C.green }), et = s.text(570, 920, "新能源车", { size: 84 });
  const f = s.icon("car", 240, 1210, { size: 290, color: C.brown }), ft = s.text(570, 1230, "燃油车", { size: 84 });
  e.in("补贴名单里", "left"); et.in("补贴名单里", "up"); f.in("补贴名单里", "left"); ft.in("补贴名单里", "up");
  s.tick(810, 900, 100).in("新能源车还在", "draw");
  s.line(95, 1230, 860, 1215, { color: C.red, w: 14 }).in("燃油车被划掉", "draw"); f.dim("被划掉了"); ft.dim("被划掉了");
  bank.float("今年买", "明年一分");
  const coin = s.icon("coin", 700, 440, { size: 240 }); coin.in("还能补", "pop"); coin.out("明年一分都没有", "down");
});
// 2a：报废补 12%
M.scene("怎么补", s => {
  s.ground(1290);
  const old = s.icon("car", 290, 1175, { size: 440, color: C.grey }); old.in(s.t0 + 0.2, "left");
  const press = s.put(50, 640, `<rect x="190" y="-190" width="100" height="190" fill="${C.grey}" stroke="${C.ink}" stroke-width="8"/><rect width="480" height="80" rx="10" fill="${C.yellow}" stroke="${C.ink}" stroke-width="8"/>`);
  press.in("把旧车报废", "fade"); press.move(s.when("旧车报废") + 0.2, 0, 565, 0.35, "power4.in"); old.out(s.when("旧车报废") + 0.5, "shrink", 0.05);
  const cube = s.icon("box", 220, 1205, { size: 190, color: C.grey }); cube.in(s.when("旧车报废") + 0.62, "pop"); press.out(s.when("旧车报废") + 1.0, "fade", 0.3);
  const q = s.text(480, 640, "怎么补？", { size: 220 }); q.in(s.t0 + 0.2, "pop"); q.out("把旧车报废", "fade", 0.2);
  const ev = s.icon("car", 640, 1165, { size: 470, color: C.green }); ev.in("再买新能源车", "right");
  const p = s.text(330, 600, "0%", { size: 270, color: C.red }); p.in("补车价的", "up"); p.count("补车价的12", 0, 12, { suf: "%" });
  const c = s.icon("coin", 740, 760, { size: 290, label: "2万" }); c.in("最高2万元", "drop"); ev.hop("2万元");
});
// 2b：置换补 8%，两种对比
M.scene("旧车卖掉", s => {
  const old = s.icon("car", 225, 500, { size: 340, color: C.brown }), nw = s.icon("car", 735, 500, { size: 340, color: C.green });
  old.in(s.t0 + 0.2, "left"); s.arrow(415, 500, 545, 500).in("卖掉", "draw"); nw.in("换新车", "pop");
  s.bars(80, 1310, 800, 480, [{ label: "报废换新", value: 2, show: "2万", at: s.t0 + 0.4 }, { label: "旧车置换", value: 1.5, show: "1.5万", color: C.yellow, at: "最高1.5万元" }]);
  s.text(680, 770, "补 8%", { size: 120, color: C.red }).in("补8%", "stamp");
  old.shake("车价越低"); nw.hop("补得就越少");
});
// 3：一半以上已经是新能源
M.scene(3, s => {
  const cars = []; const w = s.icon("wallet", 260, 1060, { size: 400 }); const why = s.text(480, 1060, "为什么？", { size: 220, color: C.red }); why.in(s.t0 + 0.3, "pop"); why.out("一半以上", "fade", 0.1);
  const half = s.text(480, 1060, "一半以上", { size: 210, color: C.green }); half.in(s.when("一半以上") + 0.15, "stamp"); half.out("补贴的钱", "fade", 0.15);
  for (let r = 0; r < 2; r++) for (let k = 0; k < 4; k++) cars.push(s.icon("car", 160 + k * 213, 480 + r * 220, { size: 200, color: C.brown }));
  cars.forEach((c, i) => c.in(s.t0 + 0.2 + i * 0.1, "pop"));
  [0, 1, 2, 3, 4].forEach((i, k) => { const x = 160 + (i % 4) * 213, y = 480 + Math.floor(i / 4) * 220; cars[i].out(s.when("一半以上") + k * 0.12, "fade", 0.1); s.icon("car", x, y, { size: 200, color: C.green }).in(s.when("一半以上") + k * 0.12, "pop"); });
  w.in("补贴的钱", "up"); w.shake("有限的");
  const ev = s.icon("car", 690, 1260, { size: 400, color: C.green }); ev.in("国家想", "right");
  [0, 1, 2].forEach(i => { const c = s.icon("coin", 280, 1040, { size: 170 }); c.in(s.when("把钱集中") + i * 0.2, "pop"); c.move(s.when("把钱集中") + 0.35 + i * 0.2, 400, 120, 0.6); c.out(s.when("把钱集中") + 0.95 + i * 0.2, "shrink", 0.1); });
  const l = s.tag(690, 990, "省油减排", { color: C.green, size: 76 }); l.in("省油又减排", "stamp"); ev.hop("省油又减排");
});
