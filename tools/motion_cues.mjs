// 自影 · 代码动效的音效时刻：不开浏览器，把 motion.js 空跑一遍，收集每个动作该在几秒出什么声。
//     echo '{"info": {...}, "src": "这一期的 motion.js"}' | node tools/motion_cues.mjs     # 输出 [[秒, 动作], ...]
// 画面相关的调用（gsap、SVG）全部换成空壳，只留时间计算，所以和成片里的动作时间完全一致。
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const { info, src } = JSON.parse(fs.readFileSync(0, "utf8"));
const base = { setAttribute() {}, appendChild() {}, insertAdjacentHTML() {}, querySelectorAll: () => [], getTotalLength: () => 1, getBBox: () => ({ x: 0, y: 0, width: 0, height: 0 }) };
const el = new Proxy(base, { get: (o, k) => k in o ? o[k] : () => el }); // motion.js 以后用到别的 DOM 方法也不会断
const tl = new Proxy({}, { get: () => () => tl });
const window = { MOTION: info, __mtl: tl };
const ctx = vm.createContext({ window, gsap: tl, console: { error() {}, log() {}, warn() {} },
  document: { getElementById: () => el, createElementNS: () => el } });
const run = code => vm.runInContext(code, ctx, { timeout: 5000 });
run(fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "motion.js"), "utf8"));
ctx.M = window.M;
run(`(function () {\n${src}\n})(); M._end();`);
console.log(JSON.stringify(window.M.cues));
