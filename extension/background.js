// 自影 · 多平台自动发布 —— 后台（调度、GitHub、通知、登录、保活）
// 流程：每 5 分钟检查一次 → 到点的栏目从 GitHub 中转仓库下载视频 → 依次在抖音、视频号、快手的上传页里自动填写发布
//      → 结果写回仓库 status.json，并按设置发浏览器通知 / Webhook。

import { metricsFromRaw } from "./shared.js";
import { PLATFORMS, ORDER, channelTag, MAX_ATTEMPTS, JOB_TIMEOUT_MS, CHUNK, DEFAULTS, PRESETS, newChannel, buildVars, buildRequest } from "./shared.js";

// ───────── 存储 / 日志 ─────────
async function getSettings() {
  const { settings } = await chrome.storage.local.get("settings");
  const s = structuredClone(DEFAULTS);
  if (settings) {
    Object.assign(s, settings);
    s.platforms = { ...DEFAULTS.platforms, ...(settings.platforms || {}) };
    s.times = {}; // 发布时间以仓库里各频道的 schedule.publish 为准（在设置页「频道」里改），旧版的本机覆盖不再生效
    s.browserNotify = { ...DEFAULTS.browserNotify, ...(settings.browserNotify || {}) };
    s.channels = Array.isArray(settings.channels) ? settings.channels : [];

    // 旧版单个 Webhook 设置迁移为一个推送渠道
    if (settings.webhook && settings.webhook.url && !settings.channels) {
      const fmt = { wecom: "wecom", feishu: "feishu", dingtalk: "dingtalk" }[settings.webhook.format] || "generic";
      const ch = newChannel(fmt);
      Object.assign(ch, { url: settings.webhook.url, events: { ...ch.events, ...(settings.webhook.events || {}) } });
      s.channels = [ch];
    }
  }
  return s;
}
async function getState() {
  const { state } = await chrome.storage.local.get("state");
  return state || {};
}
async function saveState(state) {
  // 只保留最近 10 天
  const days = Object.keys(state).sort();
  while (days.length > 10) delete state[days.shift()];
  await chrome.storage.local.set({ state });
}
async function log(msg) {
  const line = `[${beijing().stamp}] ${msg}`;
  console.log(line);
  const { logs = [] } = await chrome.storage.local.get("logs");
  logs.push(line);
  await chrome.storage.local.set({ logs: logs.slice(-400) });
}
function beijing(d = new Date()) {
  const f = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const s = f.format(d); // 2026-11-12 19:05:03
  return { date: s.slice(0, 10), hm: s.slice(11, 16), stamp: s };
}

// ───────── 通知：浏览器 + 推送渠道 ─────────
const NOTE_TARGET = {}; // notificationId -> {tabId, windowId} 或 {login: platform}
// info: {platform(key), slot(名称), videoTitle}
async function notify(kind, title, message, target, info = {}) {
  const s = await getSettings();
  if (s.browserNotify[kind] !== false) {
    const id = `ac-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const opts = { type: "basic", iconUrl: "icons/128.png", title, message: message.slice(0, 250), priority: 2, requireInteraction: kind === "verify" || kind === "login" };
    if (target) {
      opts.buttons = [{ title: target.login ? "扫码登录" : "去处理" }];
      NOTE_TARGET[id] = target;
    }
    chrome.notifications.create(id, opts);
  }
  const vars = buildVars(kind, { title, message, platform: PLATFORMS[info.platform]?.name || "", platformKey: info.platform || "", slot: info.slot || "", videoTitle: info.videoTitle || "" }, s.textTemplate, beijing().stamp);
  for (const ch of s.channels) if (ch.enabled && ch.events && ch.events[kind]) await sendChannel(ch, vars);
}
async function sendChannel(ch, vars) {
  try {
    const req = buildRequest(ch, vars);
    const r = await fetch(req.url, { method: req.method, headers: req.headers, body: req.body });
    const text = (await r.text()).slice(0, 300);
    if (!r.ok) await log(`推送「${ch.name}」返回 HTTP ${r.status}：${text}`);
    return { ok: r.ok, status: r.status, text };
  } catch (e) {
    await log(`推送「${ch.name}」失败：${e.message || e}`);
    return { ok: false, text: String(e.message || e) };
  }
}
chrome.notifications.onButtonClicked.addListener((id) => openTarget(id));
chrome.notifications.onClicked.addListener((id) => openTarget(id));
async function openTarget(id) {
  const t = NOTE_TARGET[id];
  if (!t) return;
  if (t.login) return startLogin(t.login);
  try {
    await chrome.windows.update(t.windowId, { focused: true, state: "normal" });
    await chrome.tabs.update(t.tabId, { active: true });
  } catch (_) {}
}

// ───────── GitHub 中转仓库 ─────────
async function gh(path, { method = "GET", body, accept = "application/vnd.github+json" } = {}) {
  const s = await getSettings();
  if (!s.repo) throw new Error("还没有在设置里填写 GitHub 仓库");
  if (!s.token) throw new Error("还没有在设置里填写 GitHub 令牌");
  const r = await fetch(`https://api.github.com/repos/${s.repo}/${path}`, {
    method,
    headers: { Authorization: `Bearer ${s.token}`, Accept: accept, "X-GitHub-Api-Version": "2022-11-28", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const e = new Error(`GitHub ${method} ${path} → HTTP ${r.status}`);
    e.status = r.status;
    throw e;
  }
  return r;
}
async function readStatus(tag) {
  try {
    const j = await (await gh(`contents/status.json?ref=${tag}`)).json();
    const txt = new TextDecoder().decode(Uint8Array.from(atob(j.content.replace(/\n/g, "")), (c) => c.charCodeAt(0)));
    return { sha: j.sha, doc: JSON.parse(txt) };
  } catch (_) {
    return { sha: null, doc: null };
  }
}
async function writeStatus(tag, platform, status, detail = "", attempts = 0, key = platform, info = {}) {
  // status.json：顶层 status 保持与旧版一致（以抖音为准），platforms 按账号记录（key 是账号 id；没配账号时是平台名）
  for (let i = 0; i < 3; i++) {
    const { sha, doc } = await readStatus(tag);
    const d = doc || {};
    d.platforms = d.platforms || {};
    if (d.status === "published" && !Object.keys(d.platforms).length) d.platforms.douyin = { status: "published", time: d.time };
    d.platforms[key] = { platform, status, detail: String(detail).slice(-400), attempts, time: beijing().stamp, ...info };
    if (platform === "douyin" || !d.status) Object.assign(d, { status, detail: String(detail).slice(-400), attempts, time: beijing().stamp });
    const content = btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(d, null, 1))));
    try {
      await gh("contents/status.json", { method: "PUT", body: { message: `status: ${platform} ${status}`, branch: tag, content, ...(sha ? { sha } : {}) } });
      await chrome.storage.local.set({ writeDenied: null });
      return;
    } catch (e) {
      if (e.status === 403 || e.status === 404) {
        // 令牌没有写权限：发布不受影响，但云端看不到发布结果、旧分支也清理不了
        await chrome.storage.local.set({ writeDenied: beijing().stamp });
        return log(`写回状态失败：令牌没有仓库写权限（HTTP ${e.status}）。请把令牌的 Contents 权限改成 Read and write`);
      }
      if (e.status !== 409 && e.status !== 422) return log(`写回状态失败（不影响发布）：${e.message}`);
    }
  }
}
async function cleanup(today) {
  // 只删除「clip-日期-频道」格式、并且超过 7 天的分支；其他任何分支（默认分支、你自己的分支）一律不碰
  const cutoff = new Date(Date.parse(today) - 7 * 864e5).toISOString().slice(0, 10);
  try {
    const heads = await (await gh("git/matching-refs/heads/clip-")).json();
    for (const h of heads) {
      const name = h.ref.replace(/^refs\/heads\//, "");
      const m = name.match(/^clip-(\d{4}-\d{2}-\d{2})-[a-z0-9_]+(?:-\d{4})?$/);
      if (!m || m[1] >= cutoff) continue;
      try {
        await gh(`git/refs/heads/${name}`, { method: "DELETE" });
        await log(`已删除旧分支 ${name}`);
      } catch (e) {
        await log(`删除 ${name} 失败：${e.message}`);
      }
    }
  } catch (e) {
    await log(`清理旧分支失败：${e.message}`);
  }
}

// ───────── 视频缓存（IndexedDB）─────────
function idb() {
  return new Promise((res, rej) => {
    const r = indexedDB.open("kb", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("files");
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}
async function idbPut(key, val) {
  const db = await idb();
  await new Promise((res, rej) => {
    const t = db.transaction("files", "readwrite");
    t.objectStore("files").put(val, key);
    t.oncomplete = res;
    t.onerror = () => rej(t.error);
  });
}
async function idbGet(key) {
  const db = await idb();
  return new Promise((res, rej) => {
    const r = db.transaction("files").objectStore("files").get(key);
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}
async function idbPrune(keep) {
  const db = await idb();
  const keys = await new Promise((res) => {
    const r = db.transaction("files").objectStore("files").getAllKeys();
    r.onsuccess = () => res(r.result);
  });
  const t = db.transaction("files", "readwrite");
  for (const k of keys) if (!keep.some((p) => String(k).startsWith(p))) t.objectStore("files").delete(k);
}
// 下载线路：设置里的镜像（按顺序）→ 直连 GitHub。镜像写法是"前缀"，后面直接拼原始下载地址。
// 下载线路：直连 GitHub（令牌认证，支持续传）和 GitHub API（不支持续传）。
// 按测速结果排序：可用的按速度排前面（不支持续传的降权），测速失败的跳过（只要还有可用线路）。
function buildRoutes(url, rank = {}, { forTest = false } = {}) {
  const list = [];
  if (url) list.push({ key: "direct_auth", name: "直连 GitHub（令牌认证）", url: url.split("?")[0], auth: true });
  list.push({ key: "api", name: "GitHub API", api: true });
  if (forTest) return list;
  const score = (r) => (rank[r.key] == null ? 0 : rank[r.key]);
  let out = list.sort((a, b) => score(b) - score(a));
  if (out.some((r) => score(r) > 0)) out = out.filter((r) => score(r) >= 0);
  return out;
}
async function openRoute(route, tag, item, got, token) {
  if (route.api) return gh(`contents/${item.name}?ref=${tag}`, { accept: "application/vnd.github.raw" });
  const headers = got ? { Range: `bytes=${got}-` } : {};
  if (route.auth) headers.Authorization = `token ${token}`; // 令牌只发给 GitHub，不会发给镜像
  return fetch(route.url, { headers, cache: "no-store" });
}
// 断点续传下载：从国内连 GitHub 下载大文件经常中途断线。
// 用文件的直接下载地址（raw.githubusercontent.com，支持 Range），断了从已下载的位置接着下，并换下一条线路；
// 6 次都失败时把已下载部分存起来，下次检查（5 分钟后）继续。
async function downloadResumable(tag, item) {
  const { routeRank = {} } = await chrome.storage.local.get("routeRank");
  const settings = await getSettings();
  const total = item.size;
  const partial = await idbGet(`${tag}:partial`);
  const parts = partial ? [new Uint8Array(partial)] : [];
  let got = partial ? partial.byteLength : 0;
  if (got) await log(`接着上次的进度继续下载（已有 ${(got / 1048576).toFixed(1)}MB）`);
  let lastMark = Math.floor((got / total) * 4);
  const maxAttempts = 6;
  for (let attempt = 1; attempt <= maxAttempts && got < total; attempt++) {
    try {
      // 每次重新取一次下载地址（私有仓库的地址带临时令牌，会过期）
      const fresh = (await (await gh(`contents?ref=${tag}`)).json()).find((a) => a.name === item.name) || item;
      const rs = buildRoutes(fresh.download_url, routeRank);
      const route = rs[(attempt - 1) % rs.length];
      await log(`下载线路：${route.name}${got ? `（从 ${(got / 1048576).toFixed(1)}MB 处续传）` : ""}`);
      const r = await openRoute(route, tag, item, got, settings.token);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      if (got && r.status === 206) {
        // 续传的这一段必须正好从已下载的位置开始，否则丢弃，换线路
        const m = (r.headers.get("content-range") || "").match(/bytes\s+(\d+)-/);
        if (!m || +m[1] !== got) throw new Error("该线路续传返回的位置不对");
      } else if (got && r.status !== 206) {
        parts.length = 0; // 服务器不支持续传，只能从头下
        got = 0;
      }
      const reader = r.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        parts.push(value);
        got += value.byteLength;
        const mark = Math.floor((got / total) * 4);
        if (mark > lastMark && mark < 4) {
          lastMark = mark;
          const { running } = await chrome.storage.session.get("running");
          if (running) await setRunning({ ...running, stage: `下载视频 ${mark * 25}%` });
          await log(`下载进度 ${mark * 25}%（${(got / 1048576).toFixed(1)}/${(total / 1048576).toFixed(1)}MB）`);
        }
      }
    } catch (e) {
      await log(`下载中断（第 ${attempt} 次，已下 ${(got / 1048576).toFixed(1)}MB）：${e.message || e}，${attempt < maxAttempts ? "换下一条线路接着下" : "下次检查时继续"}`);
      if (attempt < maxAttempts) await new Promise((r) => setTimeout(r, 2000));
    }
  }
  const buf = new Uint8Array(got);
  let off = 0;
  for (const p of parts) {
    buf.set(p, off);
    off += p.byteLength;
  }
  if (got < total) {
    await idbPut(`${tag}:partial`, buf.buffer);
    throw new Error(`视频下载未完成（${(got / 1048576).toFixed(1)}/${(total / 1048576).toFixed(1)}MB），5 分钟后自动继续`);
  }
  await idbPut(`${tag}:partial`, null);
  return buf.buffer;
}
async function fetchPackage(tag) {
  // 返回 {meta, size}；视频存在 IndexedDB 的 `${tag}:video`
  const cached = await idbGet(`${tag}:meta`);
  if (cached && (await idbGet(`${tag}:video`))) return cached;
  const listing = await (await gh(`contents?ref=${tag}`)).json();
  const names = Object.fromEntries(listing.filter((a) => a.type === "file").map((a) => [a.name, a]));
  if (!names["video.mp4"] || !names["meta.json"]) throw new Error(`分支 ${tag} 缺少 video.mp4 或 meta.json`);
  const meta = await (await gh(`contents/meta.json?ref=${tag}`, { accept: "application/vnd.github.raw" })).json();
  const video = await downloadResumable(tag, names["video.mp4"]);
  await idbPut(`${tag}:video`, video);
  const pkg = { meta, size: video.byteLength };
  await idbPut(`${tag}:meta`, pkg);
  await log(`已下载 ${tag}：${(video.byteLength / 1048576).toFixed(1)}MB · ${meta.title}`);
  return pkg;
}
// 这一期 / 这个频道是不是不归插件发：返回原因，归插件发返回空串。没写 kind / publisher 的照旧归插件（视频）
function notMine(kind, publisher) {
  if (kind && kind !== "video") return `是${{ article: "长文", note: "图文", text: "短文案" }[kind] || kind}`;
  if (publisher === "postdeck") return "已交给 PostDeck 发布";
  return "";
}
// 发之前再确认一次归不归插件：分支里的内容清单 post.json（没有就是旧分支），以及默认分支上频道的最新设置
// （频道列表有 30 分钟缓存，刚切到 PostDeck 的频道不能再发）。不缓存：只有真要发时才会走到这里。
// 读不到（网络问题、格式坏了）一律按旧规则当作归插件，不因为抖动漏发。
async function branchNotMine(tag, channelId) {
  const read = async (path, ref) => {
    try {
      return await (await gh(`contents/${path}${ref ? `?ref=${ref}` : ""}`, { accept: "application/vnd.github.raw" })).json();
    } catch (e) {
      if (e.status !== 404) await log(`读取 ${path}${ref ? `（${ref}）` : ""} 失败，按插件发布处理：${e.message}`);
      return null;
    }
  };
  const doc = await read("post.json", tag);
  const why = notMine(doc && doc.kind, doc && doc.publish && doc.publish.publisher);
  if (why) return why;
  const ch = await read(`channels/${channelId}/channel.json`);
  return ch ? notMine(ch.kind, ch.publisher) : "";
}
async function branchExists(tag) {
  try {
    await gh(`branches/${tag}`);
    return true;
  } catch (e) {
    if (e.status === 404) return false;
    throw e;
  }
}

// ───────── 自动化窗口 / 标签页 ─────────
async function workWindow() {
  const { workWin } = await chrome.storage.session.get("workWin");
  if (workWin) {
    try {
      await chrome.windows.get(workWin);
      return workWin;
    } catch (_) {}
  }
  const w = await chrome.windows.create({ url: "about:blank", focused: false, width: 1280, height: 900, state: "normal" });
  await chrome.storage.session.set({ workWin: w.id });
  return w.id;
}
const waiters = {}; // tabId -> {onReady, onResult, onSubmitted}
function waitTab(tabId, kind, ms) {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve({ timeout: true }), ms);
    waiters[tabId] = waiters[tabId] || {};
    waiters[tabId][kind] = (v) => {
      clearTimeout(timer);
      delete waiters[tabId][kind];
      resolve(v);
    };
  });
}
// 只有插件自己打开的任务标签页才会执行自动操作；你平时手动打开平台后台不受影响
async function openPlatformTab(p, url) {
  const windowId = await workWindow();
  const tab = await chrome.tabs.create({ windowId, url: "about:blank", active: true });
  const { workTabs = [] } = await chrome.storage.session.get("workTabs");
  await chrome.storage.session.set({ workTabs: [...workTabs.slice(-20), tab.id] });
  await chrome.tabs.update(tab.id, { url });
  // 偶尔（例如插件刚安装、同时打开设置页时）导航会被吞掉：5 秒后还停在空白页就再导航一次
  setTimeout(async () => {
    try {
      const t = await chrome.tabs.get(tab.id);
      if (!t.url || t.url === "about:blank") await chrome.tabs.update(tab.id, { url });
    } catch (_) {}
  }, 5000);
  return tab;
}
async function isWorkTab(tabId) {
  const { workTabs = [] } = await chrome.storage.session.get("workTabs");
  return workTabs.includes(tabId);
}
async function closeTab(tabId) {
  try {
    await chrome.debugger.detach({ tabId });
  } catch (_) {}
  try {
    await chrome.tabs.remove(tabId);
  } catch (_) {}
  delete waiters[tabId];
}

// ───────── 可信键盘输入（chrome.debugger）─────────
// 抖音/视频号/快手的编辑器不认脚本模拟的键盘事件；用调试协议输入文字最稳定（发布期间浏览器顶部会显示"正在调试"提示，属正常）。
const attached = new Set();
async function ensureDebugger(tabId) {
  if (attached.has(tabId)) return;
  try {
    await chrome.debugger.attach({ tabId }, "1.3");
  } catch (e) {
    if (!String(e).includes("Already attached")) throw e;
  }
  attached.add(tabId);
}
chrome.debugger.onDetach.addListener(({ tabId }) => attached.delete(tabId));
const KEYS = { Enter: 13, Escape: 27, Space: 32, Backspace: 8, Delete: 46 };
async function pressKey(tabId, key) {
  await ensureDebugger(tabId);
  const code = KEYS[key];
  const base = { key: key === "Space" ? " " : key, code: key === "Space" ? "Space" : key, windowsVirtualKeyCode: code, nativeVirtualKeyCode: code };
  await chrome.debugger.sendCommand({ tabId }, "Input.dispatchKeyEvent", { type: "keyDown", ...base, ...(key === "Space" || key === "Enter" ? { text: key === "Space" ? " " : "\r" } : {}) });
  await chrome.debugger.sendCommand({ tabId }, "Input.dispatchKeyEvent", { type: "keyUp", ...base });
}
async function insertText(tabId, text) {
  await ensureDebugger(tabId);
  // 换行要按回车，直接插入 \n 在部分编辑器里会被吞掉
  const parts = String(text).split("\n");
  for (let i = 0; i < parts.length; i++) {
    if (parts[i]) await chrome.debugger.sendCommand({ tabId }, "Input.insertText", { text: parts[i] });
    if (i < parts.length - 1) await pressKey(tabId, "Enter");
  }
}

// ───────── 消息（来自内容脚本 / 弹窗 / 设置页）─────────
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const tabId = sender.tab && sender.tab.id;
  (async () => {
    switch (msg.type) {
      case "hello":
        return reply({ active: !!tabId && (await isWorkTab(tabId)) });
      case "ready": {
        const w = waiters[tabId] && waiters[tabId].ready;
        if (!w) return reply({ retry: true }); // 后台还没开始等待，内容脚本稍后再报
        const ctx = await getCurrentJob();
        if (msg.needLogin) {
          w({ needLogin: true, url: msg.url });
          return reply({ job: null });
        }
        if (!msg.hasForm) return reply({ job: null });
        w({ ok: true, frameId: sender.frameId });
        return reply({ job: ctx && ctx.tabId === tabId ? ctx.job : null });
      }
      case "progress":
        if (msg.msg !== "…") {
          const { running } = await chrome.storage.session.get("running");
          if (running) await setRunning({ ...running, stage: msg.msg });
        }
        if (msg.msg !== "…") await log(`[${PLATFORMS[msg.platform]?.name || msg.platform}] ${msg.msg}`);
        return reply({});
      case "getChunk": {
        const ctx = await getCurrentJob();
        const buf = await idbGet(`${ctx.tag}:video`);
        const part = new Uint8Array(buf, msg.i * CHUNK, Math.min(CHUNK, buf.byteLength - msg.i * CHUNK));
        let bin = "";
        for (let k = 0; k < part.length; k += 0x8000) bin += String.fromCharCode.apply(null, part.subarray(k, k + 0x8000));
        return reply({ b64: btoa(bin), total: Math.ceil(buf.byteLength / CHUNK) });
      }
      case "insertText":
        await insertText(tabId, msg.text);
        return reply({});
      case "key":
        await pressKey(tabId, msg.key);
        return reply({});
      case "verify": {
        const tab = sender.tab;
        const ctx = await getCurrentJob();
        await notify("verify", `${PLATFORMS[msg.platform].name}需要验证`, msg.msg || "请在弹出的窗口里完成短信/滑块验证，完成后会自动继续。", { tabId: tab.id, windowId: tab.windowId },
          { platform: msg.platform, slot: ctx && ctx.job ? ctx.job.slotName : "", videoTitle: ctx && ctx.job ? ctx.job.meta.title : "" });
        await chrome.windows.update(tab.windowId, { focused: true, state: "normal" });
        return reply({});
      }
      case "submitted": {
        const w = waiters[tabId] && waiters[tabId].submitted;
        if (w) w({ ok: true });
        return reply({});
      }
      case "result": {
        const w = waiters[tabId] && waiters[tabId].result;
        if (w) w(msg);
        else await finishOrphan(tabId, msg); // 后台被系统休眠重启过：按保存的任务收尾
        return reply({});
      }
      // —— 弹窗 / 设置页 ——
      case "refreshChannels":
        return reply({ list: await getChannels(true) });
      case "runNow":
        tick({ manual: true });
        return reply({ ok: true });
      case "login":
        startLogin(msg.platform);
        return reply({ ok: true });
      case "checkLogin":
        keepAlive(true);
        return reply({ ok: true });
      case "collectStats":
        return reply(await collectStats({ manual: true }));
      case "commentNow":
        return reply(await maybeComment({ force: true }));
      case "testRoutes": {
        // 用最新一期视频的前 2MB 测每条下载线路的速度
        try {
          const heads = await (await gh("git/matching-refs/heads/clip-")).json();
          const tag = heads.map((h) => h.ref.split("/").slice(2).join("/")).sort((a, b) => a.slice(5, 15).localeCompare(b.slice(5, 15))).pop();
          if (!tag) return reply({ error: "仓库里还没有视频分支" });
          const item = (await (await gh(`contents?ref=${tag}`)).json()).find((a) => a.name === "video.mp4");
          const s = await getSettings();
          const out = [];
          const rank = {};
          for (const rt of buildRoutes(item.download_url, {}, { forTest: true })) {
            const t0 = performance.now();
            try {
              const r = await Promise.race([openRoute(rt, tag, item, 0, s.token), new Promise((_, rej) => setTimeout(() => rej(Object.assign(new Error("timeout"), { name: "TimeoutError" })), 60000))]);
              if (!r.ok) throw new Error(`HTTP ${r.status}${r.status === 404 ? "（找不到文件或令牌无权访问）" : r.status === 401 ? "（令牌无效）" : ""}`);
              let n = 0;
              const reader = r.body.getReader();
              while (n < 2097152) {
                const { done, value } = await reader.read();
                if (done) break;
                n += value.byteLength;
              }
              reader.cancel().catch(() => {});
              const mbps = n / 1048576 / ((performance.now() - t0) / 1000);
              out.push({ key: rt.key, name: rt.name, ok: true, mbps, speed: `${mbps.toFixed(2)} MB/s`, resume: !rt.api });
              rank[rt.key] = rt.api ? mbps / 4 : mbps; // 不支持续传的降权
            } catch (e) {
              const m = e.name === "TimeoutError" ? "60 秒内没下完 2MB（网络太慢或连不上）" : /Failed to fetch/.test(String(e)) ? "连接失败（连不上或被中断）" : String(e.message || e);
              out.push({ key: rt.key, name: rt.name, ok: false, error: m });
              rank[rt.key] = -1;
            }
          }
          await chrome.storage.local.set({ routeRank: rank, routeTest: { at: beijing().stamp, results: out } });
          return reply({ ok: true, results: out });
        } catch (e) {
          return reply({ error: String(e.message || e) });
        }
      }
      case "testChannel": {
        const s = await getSettings();
        const vars = buildVars(msg.event || "published", { title: "推送测试：抖音已发布「热点快报」", message: "如果你收到这条消息，说明推送渠道配置正确。", platform: "抖音", platformKey: "douyin", slot: "热点快报", videoTitle: "热点快报11月12日｜示例标题" }, msg.textTemplate || s.textTemplate, beijing().stamp);
        return reply(await sendChannel(msg.channel, vars));
      }
      case "markDone":
      case "republish": {
        // markDone：你已手动发过，插件不再发；republish：清掉今天的记录重新发（会重复发布，弹窗里已二次确认）
        const st = await getState();
        const d = beijing().date;
        const s = await getSettings();
        const slot = ((st[d] = st[d] || {})[msg.slot] = st[d][msg.slot] || {});
        for (const p of ORDER) if (s.platforms[p]) slot[p] = msg.type === "markDone" ? { ...(slot[p] || {}), published: true, manual: true } : { published: false, attempts: 0 };
        await saveState(st);
        const chs = await getChannels();
        await log(`「${(chs.find((x) => x.key === msg.slot) || { name: msg.slot }).name}」${msg.type === "markDone" ? "已标记为已发布，今天不再自动发" : "已重置，准备重新发布"}`);
        await updateBadge();
        if (msg.type === "republish") {
          // 仓库里的 status.json 也会被当作"已发布"，这里跳过它的判断
          await chrome.storage.session.set({ ignoreStatus: channelTag(d, msg.slot) });
          tick({ manual: true });
        }
        return reply({ ok: true });
      }
      case "identify": {
        // 识别当前登录的账号；rebind = 有意换号，覆盖本机记录
        const p = msg.platform, P = PLATFORMS[p];
        const release = await acquire(`识别${P.name}账号`);
        if (!release) return reply({ error: "正在发布中，稍后再试" });
        let tab;
        try {
          tab = await openPlatformTab(p, P.upload);
          const r = await waitTab(tab.id, "ready", 90000);
          if (r.timeout) return reply({ error: "页面没有加载出来，稍后再试" });
          if (r.needLogin) { await setLogin(p, false); return reply({ error: `${P.name}还没登录，先扫码登录` }); }
          await new Promise((x) => setTimeout(x, 2000));
          const ident = await detectIdentity(p, tab.id);
          if (msg.rebind && ident.id) {
            const A = await accountFor(p);
            if (A) await saveIdent(A.id, ident);
            await log(`已重新记录${P.name}账号：${ident.nickname || ident.id}`);
            return reply({ ident, ok: true, rebound: true });
          }
          const chk = await checkIdentity(p, ident);
          return reply({ ident, ok: chk.ok, expect: chk.expect || null, account: chk.A || null });
        } catch (e) {
          return reply({ error: String(e.message || e) });
        } finally {
          if (tab) await closeTab(tab.id);
          await release();
        }
      }
      case "resetToday": {
        const st = await getState();
        const d = st[beijing().date] || {};
        for (const slot of Object.values(d)) for (const p of Object.values(slot)) if (!p.published) Object.assign(p, { attempts: 0, alerted: null });
        await saveState(st);
        return reply({ ok: true });
      }
    }
    reply({});
  })().catch((e) => {
    log(`消息处理出错：${e}`);
    reply({ error: String(e) });
  });
  return true;
});

async function getCurrentJob() {
  const { job } = await chrome.storage.session.get("job");
  return job || null;
}
async function setCurrentJob(job) {
  await chrome.storage.session.set({ job });
}

// ───────── 单个平台发布 ─────────
async function publishOne(platform, slot, tag, pkg) {
  const P = PLATFORMS[platform];
  const tab = await openPlatformTab(platform, P.upload);
  const job = { platform, slot: slot.key, slotName: slot.name, tag, meta: pkg.meta, size: pkg.size, chunks: Math.ceil(pkg.size / CHUNK) };
  await setCurrentJob({ tabId: tab.id, tag, platform, slot: slot.key, job, started: Date.now() });
  const ready = await waitTab(tab.id, "ready", 120000);
  if (ready.timeout) {
    await closeTab(tab.id);
    return { ok: false, code: "error", msg: "上传页 2 分钟内没有加载出来（可能网络问题或页面改版）" };
  }
  if (ready.needLogin) {
    await closeTab(tab.id);
    return { ok: false, code: "need_login", msg: `${P.name}登录已失效` };
  }
  // 发布前核对账号：账号 ID 对不上就不发（昵称只用来显示）
  const ident = await detectIdentity(platform, tab.id);
  const chk = await checkIdentity(platform, ident);
  if (chk.ok === false) {
    await closeTab(tab.id);
    await setCurrentJob(null);
    return { ok: false, code: "wrong_account", ident, msg: `当前登录的是「${ident.nickname || "另一个账号"}」，不是「${chk.A.name}」${chk.expect.nickname ? `（${chk.expect.nickname}）` : ""}，为避免发错号没有发布` };
  }
  if (!ident.id) await log(`没能读取到${P.name}的账号 ID，这次无法核对账号${ident.err ? `（${ident.err}）` : ""}；可在设置页「发布平台」点「识别账号」排查`);
  // 视频号：点「发表」后表单所在的 iframe 会被销毁，改为监听页面跳转判断成功
  const submitted = platform === "channels" ? waitTab(tab.id, "submitted", JOB_TIMEOUT_MS) : null;
  const resultP = waitTab(tab.id, "result", JOB_TIMEOUT_MS);
  let res;
  if (submitted) {
    res = await Promise.race([resultP, submitted.then(() => watchLeave(tab.id, "/post/create", 90000))]);
  } else {
    res = await resultP;
  }
  if (res.timeout) res = { ok: false, code: "error", msg: "发布超过 40 分钟仍未完成" };
  res.ident = ident;
  await closeTab(tab.id);
  await setCurrentJob(null);
  return res;
}
function watchLeave(tabId, marker, ms) {
  return new Promise((resolve) => {
    const t0 = Date.now();
    const iv = setInterval(async () => {
      try {
        const t = await chrome.tabs.get(tabId);
        if (t.url && !t.url.includes(marker)) {
          clearInterval(iv);
          return resolve({ ok: true, msg: "已发表" });
        }
      } catch (_) {}
      if (Date.now() - t0 > ms) {
        clearInterval(iv);
        resolve({ ok: false, code: "failed", msg: "点了发表但页面没有跳转，请到视频号后台确认" });
      }
    }, 2000);
  });
}
async function finishOrphan(tabId, msg) {
  const ctx = await getCurrentJob();
  if (!ctx || ctx.tabId !== tabId) return;
  const chs = await getChannels();
  await recordResult(ctx.platform, chs.find((s) => s.key === ctx.slot) || { key: ctx.slot, name: ctx.slot }, ctx.tag, ctx.job.meta, msg);
  await closeTab(tabId);
  await setCurrentJob(null);
  await chrome.storage.session.set({ lock: 0, lockOwner: "", lockId: "" });
}

const HELP = {
  need_login: "点通知上的「扫码登录」，或打开插件弹窗点对应平台的「扫码登录」。登录后会自动补发。",
  failed: "稍后会自动重试。若浏览器里出现验证，请直接完成。",
  gave_up: "已重试 3 次。打开插件弹窗点「立即运行」并盯着自动打开的窗口；仍失败请把插件「运行日志」发给 Claude。",
  declare: "AI 声明没有勾上，为避免违规这次没有发布。打开插件弹窗点「立即运行」重试；仍失败请把运行日志发给 Claude。",
  error: "打开插件弹窗点「立即运行」重试；仍失败请把运行日志发给 Claude。",
  wrong_account: "这个 Chrome 里登录的账号和设置的不一致，为避免发错号没有发布。在这个 Chrome 里退出当前账号、扫码登录正确的账号；如果你是有意换号，到设置页「发布平台」点「重新识别」。",
};
async function recordResult(platform, slot, tag, meta, res) {
  setTimeout(updateBadge, 500);
  const P = PLATFORMS[platform];
  const A = await accountFor(platform);
  const key = A ? A.id : platform;
  const who = A && A.id !== platform ? `${P.name}·${A.name}` : P.name;
  const info = { account: A ? A.name : "", nickname: (res.ident && res.ident.nickname) || "" };
  const state = await getState();
  const today = beijing().date;
  const st = (((state[today] = state[today] || {})[slot.key] = state[today][slot.key] || {})[platform] =
    state[today][slot.key][platform] || { published: false, attempts: 0 });
  if (res.ok) {
    st.published = true;
    st.last = beijing().stamp;
    st.at = Date.now();
    if (platform === "douyin") { // 发布后自动评论（开关在「数据」页）：记下要发的内容，约 10 分钟后由 maybeComment 发
      const ask = ((meta.desc || "").split("\n").find((l) => l.startsWith("💬")) || "").replace(/^💬\s*/, "").trim();
      if (ask) st.comment = { text: ask, title: meta.title, tries: 0 };
    }
    await saveState(state);
    await log(`✅ ${who}「${slot.name}」发布成功：${meta.title}`);
    await writeStatus(tag, platform, "published", "", st.attempts, key, info);
    await notify("published", `${who}已发布「${slot.name}」`, meta.title, null, { platform, slot: slot.name, videoTitle: meta.title });
    return;
  }
  let code = res.code || "failed";
  if (code === "need_login" || code === "wrong_account") st.attempts = Math.max(0, st.attempts - 1); // 登录失效、登错账号不算失败次数
  if (code === "failed" && st.attempts >= MAX_ATTEMPTS) code = "gave_up";
  st.lastError = res.msg;
  await saveState(state);
  await log(`❌ ${who}「${slot.name}」${res.msg}`);
  await writeStatus(tag, platform, code, res.msg, st.attempts, key, info);
  if (st.alerted !== code) {
    st.alerted = code;
    await saveState(state);
    const kind = code === "need_login" || code === "wrong_account" ? "login" : "failed";
    await notify(kind, `${who}「${slot.name}」${code === "need_login" ? "需要重新登录" : code === "wrong_account" ? "登录的不是这个账号" : "发布受阻"}`, `${res.msg}\n${HELP[code] || HELP.error}`, code === "need_login" ? { login: platform } : null, { platform, slot: slot.name, videoTitle: meta.title });
  }
}

// ───────── 账号：一个 Chrome 资料里每个平台登录一个账号；仓库 autoreel.config.json 的 accounts 登记所有账号 ─────────
// 本机设置 settings.acct = {平台: 账号 id}，settings.ident = {账号 id: {id, nickname, time}}（id 是平台账号 ID 或登录指纹，用来核对）
async function getAccounts() {
  const { channels } = await chrome.storage.local.get("channels");
  return (channels && channels.accounts) || [];
}
// 这个浏览器在某平台上代表哪个账号：设置里选了就用；仓库里这个平台只有一个账号就自动用它；仓库没登记账号时沿用旧版（账号 = 平台）
async function accountFor(platform, s) {
  s = s || (await getSettings());
  const accounts = await getAccounts();
  if (!accounts.length) return { id: platform, name: PLATFORMS[platform].name, platform, legacy: true };
  const chosen = (s.acct || {})[platform];
  if (chosen === "") return null; // 明确选了「这个浏览器不发」
  if (chosen) return accounts.find((a) => a.id === chosen && a.platform === platform) || null;
  const mine = accounts.filter((a) => a.platform === platform);
  if (mine.length === 1) return mine[0];
  // 没明确选过：本机记录过其中哪个账号的身份，就是哪个（加了第二个号以后，原来的浏览器继续发原来的号）
  const known = mine.filter((a) => (s.ident || {})[a.id]);
  return known.length === 1 ? known[0] : null;
}
const targets = (slot, A) => !!A && (!slot.to || slot.to.includes(A.id) || (A.legacy && slot.to.some((x) => x === A.platform)));

// 识别当前登录的账号：昵称只用来显示，核对靠平台账号 ID（读不到时用登录 cookie 的指纹，只保存哈希）
const ID_COOKIES = { douyin: [["https://creator.douyin.com/", "uid_tt"], ["https://www.douyin.com/", "uid_tt"]], kuaishou: [["https://cp.kuaishou.com/", "userId"]], channels: [] };
async function sha16(t) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("").slice(0, 16);
}
function pageIdentity(platform) {
  // 在平台页面里执行（页面自己的登录状态）
  return (async () => {
    const res = { uid: "", nickname: "", via: "" };
    const pick = (o, ks) => { for (const k of ks) if (o && o[k] != null && String(o[k]).trim() && String(o[k]) !== "0") return String(o[k]).trim(); return ""; };
    const getJSON = async (u) => { try { const r = await fetch(u, { credentials: "include" }); return r.ok ? await r.json() : null; } catch { return null; } };
    if (platform === "douyin") {
      for (const u of ["/web/api/media/user/info/", "/aweme/v1/creator/user/info/"]) {
        const j = await getJSON(u);
        const user = j && (j.user || j.user_info || (j.data && (j.data.user || j.data.user_info || j.data)));
        if (user && typeof user === "object") {
          res.uid = pick(user, ["uid", "user_id", "sec_uid", "unique_id", "short_id"]);
          res.nickname = pick(user, ["nickname", "nick_name", "name"]);
          if (res.uid || res.nickname) { res.via = u; break; }
        }
      }
    }
    if (platform === "channels") {
      const m = (document.body && document.body.innerText || "").match(/sph[A-Za-z0-9_]{6,}/);
      if (m) { res.uid = m[0]; res.via = "page"; }
    }
    if (!res.nickname) {
      const sel = '[class*="nickname"],[class*="nick-name"],[class*="nickName"],[class*="userName"],[class*="user-name"],[class*="username"],[class*="account-name"],[class*="name"]';
      for (const el of document.querySelectorAll(sel)) {
        const r = el.getBoundingClientRect(), t = (el.innerText || "").trim();
        if (r.width && r.height && r.top < 220 && t && t.length <= 24 && !/\n/.test(t) && !/上传|发布|首页|创作|登录|通知|帮助|数据|管理|设置/.test(t)) { res.nickname = t; break; }
      }
    }
    return res;
  })();
}
async function detectIdentity(platform, tabId) {
  const out = { id: "", nickname: "", via: "" };
  try {
    const [r] = await chrome.scripting.executeScript({ target: { tabId }, world: "MAIN", func: pageIdentity, args: [platform] });
    const v = (r && r.result) || {};
    out.nickname = v.nickname || "";
    if (v.uid) Object.assign(out, { id: `${platform}:${v.uid}`, via: v.via || "page", uid: v.uid });
  } catch (e) {
    out.err = String(e.message || e);
  }
  if (!out.id) {
    for (const [url, name] of ID_COOKIES[platform] || []) {
      const c = await chrome.cookies.get({ url, name }).catch(() => null);
      if (c && c.value) { out.id = `${platform}:fp-${await sha16(name + "=" + c.value)}`; out.via = "cookie"; break; }
    }
  }
  return out;
}
// 核对：返回 {ok:true|false|null, expect}；null = 无法核对（没有记录或读不到 ID）
async function checkIdentity(platform, got, { bindIfNew = true } = {}) {
  const s = await getSettings();
  const A = await accountFor(platform, s);
  if (!A) return { ok: null };
  const ident = s.ident || {};
  const expect = ident[A.id] || (A.pid ? { id: A.pid, nickname: A.nickname || "" } : null);
  if (!got.id) return { ok: null, expect, A };
  if (expect && expect.id) {
    const ok = expect.id === got.id;
    if (ok && got.nickname && got.nickname !== expect.nickname) await saveIdent(A.id, got); // 改了昵称也是同一个号，更新显示
    return { ok, expect, A };
  }
  if (bindIfNew) {
    await saveIdent(A.id, got);
    await log(`已记录${PLATFORMS[platform].name}账号「${A.name}」：${got.nickname || "（没读到昵称）"}，以后发布前会核对是不是这个号`);
  }
  return { ok: null, expect: null, A, bound: true };
}
async function saveIdent(acctId, got) {
  const { settings = {} } = await chrome.storage.local.get("settings");
  settings.ident = { ...(settings.ident || {}), [acctId]: { id: got.id, nickname: got.nickname || "", via: got.via || "", time: beijing().stamp } };
  await chrome.storage.local.set({ settings });
}

// ───────── 频道列表（从仓库读取，缓存 30 分钟）─────────
async function getChannels(force = false) {
  const { channels } = await chrome.storage.local.get("channels");
  if (!force && channels && "accounts" in channels && Date.now() - channels.at < 30 * 60000) return channels.list; // 旧版缓存没有账号信息，直接重读
  try {
    const raw = (p) => gh(`contents/${p}`, { accept: "application/vnd.github.raw" }).then((r) => r.json()); // 不带 ref = 仓库默认分支
    const cfg = await raw("autoreel.config.json");
    const list = [];
    for (const id of cfg.channels || []) {
      try {
        const ch = await raw(`channels/${id}/channel.json`);
        // 内容工厂（docs/内容包.md）：插件只发视频；频道写了 publisher = postdeck 就归 PostDeck 发，这里不碰
        const handOff = notMine(ch.kind, ch.publisher);
        if (handOff) {
          if (force) await log(`频道「${ch.name || id}」${handOff}，插件不发`);
          continue;
        }
        const sc = ch.schedule || {};
        // 测试发布时间：填了 publish_alt 就按天轮换（双日用 publish，单日用 publish_alt），复盘时比较时段
        const ord = Math.floor(Date.parse(beijing().date + "T00:00:00Z") / 864e5);
        const at = sc.publish_alt && ord % 2 === 1 ? sc.publish_alt : (sc.publish || "00:00");
        // 速递模式（schedule.mode = live）：一天多条，分支 clip-日期-频道-时分，收到就发；守住每天上限、间隔和夜间不发
        const live = sc.mode === "live" ? { max: sc.max_per_day || 4, gap: sc.min_gap_minutes || 120, quietEnd: sc.quiet_until || "07:00" } : null;
        list.push({ key: id, name: ch.name || id, notBefore: live ? "24:00" : at, live, to: Array.isArray(ch.publish_to) ? ch.publish_to : null });
      } catch (e) {
        await log(`读取频道 ${id} 失败：${e.message}`);
        const prev = channels && Array.isArray(channels.list) && channels.list.find((x) => x.key === id);
        if (prev) list.push(prev); // 网络抖动时沿用上次的设置，不让这个频道漏发
      }
    }
    const accounts = (Array.isArray(cfg.accounts) ? cfg.accounts : []).filter((a) => a && a.id && PLATFORMS[a.platform]);
    await chrome.storage.local.set({ channels: { at: Date.now(), list, accounts } });
    return list;
  } catch (e) {
    if (channels) return channels.list; // 网络不好时先用上次的
    await log(`读取频道配置失败：${e.message}`);
    return [];
  }
}

// ───────── 当前进度（弹窗实时显示）+ 图标角标 ─────────
async function setRunning(r) {
  await chrome.storage.session.set({ running: r ? { ...r, at: beijing().stamp } : null });
  await updateBadge();
}
async function updateBadge() {
  const { running } = await chrome.storage.session.get("running");
  if (running) {
    chrome.action.setBadgeBackgroundColor({ color: "#5b4bff" });
    return chrome.action.setBadgeText({ text: "…" });
  }
  const s = await getSettings();
  const { date, hm } = beijing();
  const day = (await getState())[date] || {};
  const SLOTS = await getChannels();
  const acc = {};
  for (const p of ORDER) acc[p] = s.platforms[p] ? await accountFor(p, s) : null;
  const bad = SLOTS.some((sl) => hm >= (s.times[sl.key] || sl.notBefore) && ORDER.some((p) => {
    const r = s.platforms[p] && targets(sl, acc[p]) && (day[sl.key] || {})[p];
    return r && !r.published && (r.attempts >= MAX_ATTEMPTS || r.alerted === "need_login" || r.alerted === "declare" || r.alerted === "wrong_account");
  }));
  chrome.action.setBadgeBackgroundColor({ color: "#e5484d" });
  chrome.action.setBadgeText({ text: bad ? "!" : "" });
}

// ───────── 任务锁 + 保持后台不被 Chrome 休眠 ─────────
// Chrome 会在后台脚本"闲置"约 30 秒后把它停掉；下载大视频时没有其他事件，可能被中途停掉。
// 任务期间每 20 秒调用一次扩展接口并刷新锁的时间：后台保持活跃，锁超过 3 分钟没刷新就视为失效（不会一直卡住）。
const LOCK_STALE_MS = 3 * 60000;
// 一个任务最多占用这么久：心跳到点就停，3 分钟后锁自然过期，下一次定时检查接手。
// 以前心跳没有上限，某一步卡住（页面不响应、等待永不返回）时锁会一直续期，
// 发布、评论、作品数据采集全部停摆，直到重启 Chrome。
const LOCK_MAX_MS = 60 * 60000;
async function acquire(owner) {
  const { lock, lockOwner } = await chrome.storage.session.get(["lock", "lockOwner"]);
  if (lock && Date.now() - lock < LOCK_STALE_MS) return null;
  if (lock) await log(`上一个任务（${lockOwner || "未知"}）已中断，自动解除占用`);
  const id = `${owner}#${Date.now()}`;
  const t0 = Date.now();
  await chrome.storage.session.set({ lock: t0, lockOwner: owner, lockId: id });
  const iv = setInterval(async () => {
    chrome.runtime.getPlatformInfo(() => {});
    const { lockId } = await chrome.storage.session.get("lockId");
    if (lockId !== id) return clearInterval(iv); // 锁已被接手
    if (Date.now() - t0 > LOCK_MAX_MS) {
      clearInterval(iv);
      await log(`任务「${owner}」超过 ${LOCK_MAX_MS / 60000} 分钟还没结束，不再占用，后面的任务照常进行`);
      return;
    }
    chrome.storage.session.set({ lock: Date.now() });
  }, 20000);
  return async () => {
    clearInterval(iv);
    const { lockId } = await chrome.storage.session.get("lockId");
    if (lockId === id) await chrome.storage.session.set({ lock: 0, lockOwner: "", lockId: "" }); // 只解自己的锁，不解开接手任务的锁
  };
}

// 仓库 status.json 里这个账号是否已发布过。旧版（还没有账号时）按平台名记录的「已发布」，
// 算在这个平台的第一个账号（原来那个号）头上，升级后不会重复发
async function alreadyPublished(doc, A, p) {
  if (!doc || !A) return false;
  const pl = doc.platforms || {};
  if (pl[A.id] && pl[A.id].status === "published") return true;
  const first = (await getAccounts()).find((a) => a.platform === p);
  const isOrig = A.legacy || (first && first.id === A.id);
  if (!isOrig) return false;
  if (pl[p] && pl[p].status === "published" && !pl[p].platform) return true;
  return p === "douyin" && doc.status === "published" && !Object.keys(pl).some((k) => k !== "douyin");
}

// 速递频道这一次检查要发的分支：已发过一部分平台的继续补发；新的每次最多一条，守住上限、间隔、夜间不发
async function liveJobs(slot0, today, hm, state, manual = false, refsOverride = null) {
  if (hm < slot0.live.quietEnd) return [];
  const base = channelTag(today, slot0.key);
  let refs = refsOverride;
  if (!refs) {
    try { refs = await (await gh(`git/matching-refs/heads/${base}`)).json(); } catch (_) { refs = []; }
  }
  const liveTags = refs.map((r) => r.ref.replace("refs/heads/", "")).filter((n) => n === base || /^-\d{4}$/.test(n.slice(base.length))).sort();
  const day = state[today] || {};
  const mine = Object.entries(day).filter(([k]) => k.startsWith(slot0.key + "@"));
  const count = mine.filter(([, v]) => Object.values(v || {}).some((x) => x && x.published)).length;
  const lastAt = Math.max(0, ...mine.flatMap(([, v]) => Object.values(v || {}).map((x) => (x && x.published && x.at) || 0)));
  const out = [];
  for (const tag of liveTags) {
    const key = `${slot0.key}@${tag.slice(base.length + 1) || "0"}`;
    const fresh = !Object.values(day[key] || {}).some((x) => x && x.published);
    if (fresh) {
      if (count >= slot0.live.max) { if (manual) await log(`「${slot0.name}」今天已发 ${count} 条，到上限了，${tag} 不再发`); continue; }
      if (lastAt && Date.now() - lastAt < slot0.live.gap * 60000) { if (manual) await log(`「${slot0.name}」离上一条不到 ${slot0.live.gap} 分钟，${tag} 稍后再发`); break; }
    }
    out.push({ slot: { ...slot0, key }, tag });
    if (fresh) break;
  }
  return out;
}

// ───────── 调度 ─────────
async function tick({ manual = false } = {}) {
  const s = await getSettings();
  await chrome.storage.local.set({ lastTick: beijing().stamp });
  if (s.paused && !manual) return;
  if (!s.token || !s.repo) return;
  const release = await acquire(manual ? "手动运行" : "定时发布");
  if (!release) {
    if (manual) await log("上一个任务还在进行中，这次先跳过");
    return;
  }
  try {
    const { date: today, hm } = beijing();
    const state = await getState();
    const tags = [];
    const SLOTS = await getChannels(manual);
    if (!SLOTS.length && manual) await log("仓库的 autoreel.config.json 里没有启用任何频道");
    const jobs = [];
    for (const slot0 of SLOTS) {
      if (!slot0.live) {
        if (hm < (s.times[slot0.key] || slot0.notBefore)) continue;
        jobs.push({ slot: slot0, tag: channelTag(today, slot0.key) });
        continue;
      }
      jobs.push(...(await liveJobs(slot0, today, hm, state, manual)));
    }
    for (const { slot, tag } of jobs) {
      tags.push(tag);
      const acc = {};
      for (const p of ORDER) acc[p] = s.platforms[p] ? await accountFor(p, s) : null;
      const todo = ORDER.filter((p) => {
        if (!s.platforms[p] || !targets(slot, acc[p])) return false;
        const st = state[today]?.[slot.key]?.[p];
        return !(st && st.published) && !(st && st.attempts >= MAX_ATTEMPTS && !manual);
      });
      if (!todo.length) continue;
      if (!(await branchExists(tag))) {
        if (manual) await log(`还没有「${slot.name}」的视频（${tag}），稍后再查`);
        continue;
      }
      // 分支里的内容清单 post.json 说这一期不归插件发（不是视频，或者归 PostDeck），就跳过
      const handOff = await branchNotMine(tag, slot.key.split("@")[0]);
      if (handOff) {
        if (manual) await log(`${tag}：${handOff}，插件不发`);
        continue;
      }
      // 已在旧版 Mac 程序或别处发布过的，以仓库 status.json 为准，避免重复发
      const { ignoreStatus } = await chrome.storage.session.get("ignoreStatus");
      const { doc } = ignoreStatus === tag ? { doc: null } : await readStatus(tag);
      await log(`「${slot.name}」视频已就绪，开始下载（${tag}）`);
      await setRunning({ slot: slot.name, platform: PLATFORMS[todo[0]].name, stage: "下载视频" });
      const pkg = await fetchPackage(tag);
      const { titles = {} } = await chrome.storage.local.get("titles");
      titles[tag] = pkg.meta.title;
      await chrome.storage.local.set({ titles: Object.fromEntries(Object.entries(titles).slice(-12)) });
      for (const p of todo) {
        const done = await alreadyPublished(doc, acc[p], p);
        const st0 = await getState();
        const rec = (((st0[today] = st0[today] || {})[slot.key] = st0[today][slot.key] || {})[p] = st0[today][slot.key][p] || { published: false, attempts: 0 });
        if (done) {
          rec.published = true;
          await saveState(st0);
          continue;
        }
        if (rec.attempts >= MAX_ATTEMPTS && manual) rec.attempts = 0;
        rec.attempts += 1;
        await saveState(st0);
        await log(`开始发布 ${PLATFORMS[p].name}${acc[p].legacy ? "" : "·" + acc[p].name}「${slot.name}」（第 ${rec.attempts} 次）：${pkg.meta.title}`);
        await setRunning({ slot: slot.name, platform: PLATFORMS[p].name, stage: "打开上传页" });
        let res;
        try {
          res = await publishOne(p, slot, tag, pkg);
        } catch (e) {
          res = { ok: false, code: "error", msg: String(e) };
        }
        await recordResult(p, slot, tag, pkg.meta, res);
      }
    }
    await idbPrune(tags);
    if (tags.length) await cleanup(today);
  } catch (e) {
    await log(`调度出错：${e.message || e}`);
    if (manual) await notify("failed", "自动发布出错", String(e.message || e));
  } finally {
    await setRunning(null);
    await release();
  }
}

// ───────── 登录（插件内弹出扫码窗口）/ 保活 ─────────
async function startLogin(platform) {
  const P = PLATFORMS[platform];
  if (!P || !(await getSettings()).platforms[platform]) return log(`${P ? P.name : platform}已在设置中停用，不打开登录窗口`);
  const w = await chrome.windows.create({ url: P.login, type: "popup", width: 520, height: 760, focused: true });
  const tabId = w.tabs[0].id;
  await log(`打开${P.name}扫码登录窗口`);
  const listener = async (id, info, tab) => {
    if (id !== tabId || !info.url) return;
    if (P.loggedIn(info.url)) {
      chrome.tabs.onUpdated.removeListener(listener);
      await setLogin(platform, true);
      await new Promise((r) => setTimeout(r, 2500)); // 等页面把用户信息加载出来
      const ident = await detectIdentity(platform, tabId);
      const chk = await checkIdentity(platform, ident);
      const nm = ident.nickname ? `「${ident.nickname}」` : "";
      await log(`${P.name}登录成功${nm}${ident.id ? "" : "（没读到账号 ID，发布前将无法核对账号）"}`);
      if (chk.ok === false) {
        await notify("login", `${P.name}登录的不是「${chk.A.name}」`, `刚登录的是${nm || "另一个账号"}，和这个浏览器设置的账号${chk.expect.nickname ? `（${chk.expect.nickname}）` : ""}不一致，插件不会用它发布。请退出后扫码登录正确的账号；有意换号就到设置页「发布平台」点「重新识别」。`, { login: platform }, { platform });
      } else chrome.notifications.create({ type: "basic", iconUrl: "icons/128.png", title: `${P.name}登录成功${nm}`, message: "登录状态已保存，插件会自动保持登录。" });
      setTimeout(() => chrome.windows.remove(w.id).catch(() => {}), 2500);
      tick(); // 登录后立即补发
    }
  };
  chrome.tabs.onUpdated.addListener(listener);
}
async function setLogin(platform, ok) {
  const { login = {} } = await chrome.storage.local.get("login");
  login[platform] = { ok, time: beijing().stamp };
  await chrome.storage.local.set({ login });
}
async function keepAlive(force = false) {
  const s = await getSettings();
  const { lastKeepAlive = 0 } = await chrome.storage.local.get("lastKeepAlive");
  if (!force && (s.paused || Date.now() - lastKeepAlive < s.keepAliveHours * 3600e3)) return;
  if (!ORDER.some((p) => s.platforms[p])) return;
  const release = await acquire("登录检查");
  if (!release) return; // 正在发布，下次再检查
  await chrome.storage.local.set({ lastKeepAlive: Date.now() });
  try {
  for (const p of ORDER) {
    if (!s.platforms[p]) continue;
    const P = PLATFORMS[p];
    const tab = await openPlatformTab(p, P.upload);
    await setCurrentJob({ tabId: tab.id, probe: true });
    const r = await waitTab(tab.id, "ready", 90000);
    await closeTab(tab.id);
    await setCurrentJob(null);
    const ok = !r.timeout && !r.needLogin;
    await setLogin(p, ok);
    await log(`${P.name}登录状态：${ok ? "正常" : r.timeout ? "页面未加载（稍后重试）" : "已失效"}`);
    if (r.needLogin) await notify("login", `${P.name}登录已失效`, "点「扫码登录」用 App 扫码即可，插件之后会自动保持登录。", { login: p }, { platform: p });
  }
  } finally {
    await release();
  }
}

// ───────── 作品数据采集（只读）─────────
// 每天深夜在你的浏览器里打开抖音「数据中心 → 作品分析」，只看不点（翻页除外），读出每条作品的播放、2 秒跳出、完播、
// 平均播放时长、点赞、评论等，写进仓库默认分支的 history/数据.jsonl，供每周复盘按「频道 × 形式」对比。
// 读法有两种：页面上的表格（按列名对应），以及页面加载的数据（找标题和发布记录对得上的作品，取其中的数字）。
// 都读不到时把页面结构写进 history/数据采集诊断.json（只有列名、字段名和接口路径，不含账号信息），方便修。
const STATS_URL = "https://creator.douyin.com/creator-micro/data-center/content";
const MANAGE_URL = "https://creator.douyin.com/creator-micro/content/manage"; // 作品管理：有点赞、评论、分享等
const STATS_FILE = "history/数据.jsonl";
const STATS_DIAG = "history/数据采集诊断.json";
const COLS = [["title", /^(作品|作品名称|视频|标题|作品标题|内容)$/], ["published", /发布时间|发布日期/], ["plays", /播放(量|次数)?$|^播放/], ["bounce2s", /2\s*[sS秒].*跳出/],
  ["completion5s", /5\s*[sS秒].*完播/], ["completion", /^(?!.*5\s*[sS秒]).*完播率/], ["avg_watch", /平均(播放|观看)时长|均播/], ["likes", /点赞/], ["comments", /评论/], ["shares", /分享/], ["favorites", /收藏/], ["follows", /涨粉|新增粉丝/], ["cover_ctr", /封面点击率/]];
const sleepMs = (ms) => new Promise((r) => setTimeout(r, ms));
const normTitle = (t) => String(t || "").replace(/\s+/g, "").replace(/[｜|].*$/, (m) => m); // 保留整段，比较时去空白

function readStatsPage(clickNext) { // 在抖音页面里运行：读表格，必要时点「下一页」
  const txt = (e) => (e.innerText || e.textContent || "").replace(/\s+/g, " ").trim();
  let headers = [], rows = [];
  for (const t of document.querySelectorAll("table")) {
    const hs = [...t.querySelectorAll("thead th")].map(txt);
    if (hs.some((h) => /播放|完播|跳出/.test(h))) {
      headers = hs;
      rows = [...t.querySelectorAll("tbody tr")].map((tr) => [...tr.querySelectorAll("td")].map(txt)).filter((r) => r.length >= 3);
      break;
    }
  }
  if (!headers.length) {
    const rws = [...document.querySelectorAll('[role="row"]')];
    if (rws.length > 1) {
      headers = [...rws[0].querySelectorAll('[role="columnheader"],[role="cell"],[role="gridcell"]')].map(txt);
      rows = rws.slice(1).map((r) => [...r.querySelectorAll('[role="cell"],[role="gridcell"]')].map(txt)).filter((r) => r.length >= 3);
    }
  }
  const next = document.querySelector(".semi-page-next:not(.semi-page-item-disabled)") ||
    [...document.querySelectorAll("li,button")].find((e) => txt(e) === "下一页" && !/disabled/.test(e.className) && !e.disabled);
  if (clickNext && next) next.click();
  const labels = [...new Set([...document.querySelectorAll("th,[role=columnheader],[class*=header] span,[class*=title]")].map(txt).filter((x) => x && x.length <= 12))].slice(0, 60);
  return { url: location.href, headers, rows, hasNext: !!next, tables: document.querySelectorAll("table").length, labels };
}

async function repoText(path) {
  try {
    const j = await (await gh(`contents/${encodeURI(path)}`)).json();
    return { sha: j.sha, text: new TextDecoder().decode(Uint8Array.from(atob(j.content.replace(/\n/g, "")), (c) => c.charCodeAt(0))) };
  } catch (e) {
    if (e.status === 404) return { sha: null, text: "" };
    throw e;
  }
}
async function repoPut(path, text, message, sha) {
  let bin = "";
  const bytes = new TextEncoder().encode(text);
  for (let k = 0; k < bytes.length; k += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(k, k + 0x8000));
  await gh(`contents/${encodeURI(path)}`, { method: "PUT", body: { message, content: btoa(bin), ...(sha ? { sha } : {}) } });
}

function parseNum(v) {
  const t = String(v || "").trim();
  if (!t || t === "-" || t === "--") return null;
  const d = t.match(/^(?:(\d+)\s*(?:分|分钟|min))?\s*(?:(\d+(?:\.\d+)?)\s*(?:秒|s))?$/); // 「2分37秒」「12秒」「12s」→ 秒
  if (d && (d[1] || d[2])) return (parseInt(d[1] || 0, 10) * 60) + parseFloat(d[2] || 0);
  const hms = t.match(/^(\d+):(\d{2})(?::(\d{2}))?$/); // 「02:37」
  if (hms) return hms[3] ? (+hms[1]) * 3600 + (+hms[2]) * 60 + (+hms[3]) : (+hms[1]) * 60 + (+hms[2]);
  const m = t.match(/^(-?[\d.,]+)\s*(万|w|W)?\s*(%|％)?/);
  if (m) {
    let n = parseFloat(m[1].replace(/,/g, ""));
    if (m[2]) n *= 10000;
    return m[3] ? Math.round(n * 100) / 100 : n; // 百分比保留数值（例如 45.31）
  }
  return null;
}

function rowsFromTable(pages) {
  const out = [];
  for (const pg of pages) {
    if (!pg || !pg.headers.length) continue;
    const idx = {};
    pg.headers.forEach((h, i) => {
      const c = COLS.find(([, re]) => re.test(h));
      if (c && !(c[0] in idx)) idx[c[0]] = i;
    });
    for (const r of pg.rows) {
      const rec = { metrics: {}, cells: {} };
      pg.headers.forEach((h, i) => (rec.cells[h] = r[i]));
      rec.title = idx.title != null ? r[idx.title] : r[0];
      if (idx.published != null) rec.published = r[idx.published];
      for (const [k] of COLS) if (!["title", "published"].includes(k) && idx[k] != null) rec.metrics[k] = parseNum(r[idx[k]]);
      out.push(rec);
    }
  }
  return out;
}

// 页面只显示标题后半段时也认得出来；但太短的片段（例如「400」）会误认成别的作品，至少要 8 个字且含文字
const partOfTitle = (nv) => nv.length >= 8 && /[\u4e00-\u9fa5A-Za-z]/.test(nv);
// 在页面加载的数据里找标题对得上的作品：返回 [{title, metrics, raw}]，raw 只留数字字段
function rowsFromJson(bodies, titles) {
  const found = new Map(), shapes = [];
  const want = titles.map((t) => [t, normTitle(t)]);
  const visit = (o, depth) => {
    if (!o || typeof o !== "object" || depth > 8) return;
    if (Array.isArray(o)) return o.forEach((x) => visit(x, depth + 1));
    const strs = Object.values(o).filter((v) => typeof v === "string");
    const hit = want.find(([, n]) => strs.some((v) => { const nv = normTitle(v); return nv && (nv === n || nv.startsWith(n) || (partOfTitle(nv) && n.endsWith(nv))); }));
    if (hit) {
      const prev = found.get(hit[0]);
      const raw = prev ? prev.raw : {};
      const flat = (x, pre, d) => {
        if (!x || typeof x !== "object" || d > 3) return;
        for (const [k, v] of Object.entries(x)) {
          if (/token|cookie|sign|secret|passw/i.test(k)) continue;
          if (typeof v === "number") raw[pre + k] = v;
          else if (typeof v === "string" && /^-?\d+(\.\d+)?%?$/.test(v) && v.length < 16 && !/id$/i.test(k)) raw[pre + k] = parseFloat(v);
          else if (typeof v === "object") flat(v, pre + k + ".", d + 1);
        }
      };
      flat(o, "", 0);
      found.set(hit[0], { title: hit[0], metrics: metricsFromRaw(raw), raw, source: "data" });
      if (shapes.length < 3) shapes.push(Object.keys(raw).slice(0, 80));
      return;
    }
    for (const v of Object.values(o)) if (v && typeof v === "object") visit(v, depth + 1);
  };
  for (const b of bodies) visit(b.json, 0);
  return { rows: [...found.values()], shapes };
}

async function collectStats({ manual = false } = {}) {
  const s = await getSettings();
  if (!s.platforms.douyin) return { error: "抖音已停用" };
  if (!s.token || !s.repo) return { error: "还没有设置 GitHub 仓库和令牌" };
  const release = await acquire("采集作品数据");
  if (!release) return { error: "正在发布或检查登录，稍后再采集" };
  let tabId = null;
  const bodies = [], seen = [];
  const onEv = async (src, method, p) => {
    if (src.tabId !== tabId) return;
    if (method === "Network.responseReceived" && /json/.test(p.response.mimeType || "") && /douyin\.com/.test(p.response.url)) {
      seen.push({ id: p.requestId, path: new URL(p.response.url).pathname });
    } else if (method === "Network.loadingFinished" && seen.some((x) => x.id === p.requestId) && bodies.length < 200) {
      try {
        const r = await chrome.debugger.sendCommand({ tabId }, "Network.getResponseBody", { requestId: p.requestId });
        const txt = r.base64Encoded ? atob(r.body) : r.body;
        if (txt.length < 3e6) bodies.push({ path: seen.find((x) => x.id === p.requestId).path, json: JSON.parse(txt) });
      } catch (_) {}
    }
  };
  const result = { time: beijing().stamp };
  const night = statsDue(); // 这次采集算哪一晚的
  try {
    return await within((async () => {
      await setRunning({ slot: "作品数据", platform: "抖音", stage: "打开数据中心" });
      const windowId = await workWindow();
      const tab = await chrome.tabs.create({ windowId, url: "about:blank", active: true });
      tabId = tab.id;
      await ensureDebugger(tabId);
      chrome.debugger.onEvent.addListener(onEv);
      await chrome.debugger.sendCommand({ tabId }, "Network.enable", { maxResourceBufferSize: 8e6, maxTotalBufferSize: 6e7 });
      await chrome.tabs.update(tabId, { url: STATS_URL });
      await sleepMs(15000);
      const cur = await chrome.tabs.get(tabId);
      if (!/creator-micro/.test(cur.url || "")) {
        await setLogin("douyin", false);
        result.error = "抖音登录已失效，没能打开数据中心";
        await notify("login", "抖音登录已失效", "作品数据没采集到。点「扫码登录」用 App 扫码即可。", { login: "douyin" }, { platform: "douyin" });
        return result;
      }
      const pages = [];
      for (let i = 0; i < 8; i++) {
        const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: readStatsPage, args: [i < 7] });
        pages.push(r && r.result);
        if (!r || !r.result || !r.result.hasNext) break;
        await sleepMs(3500);
      }
      // 作品管理页：点赞、评论、分享（数据中心的作品分析里没有这些）；往下滚几次加载更多作品
      await setRunning({ slot: "作品数据", platform: "抖音", stage: "读取作品管理" });
      await chrome.tabs.update(tabId, { url: MANAGE_URL });
      await sleepMs(12000);
      for (let i = 0; i < 6; i++) {
        await chrome.scripting.executeScript({ target: { tabId }, func: () => { const el = [...document.querySelectorAll("*")].filter((e) => e.scrollHeight > e.clientHeight + 200 && /auto|scroll/.test(getComputedStyle(e).overflowY)).sort((a, b) => b.scrollHeight - a.scrollHeight)[0] || document.scrollingElement; el.scrollTop = el.scrollHeight; } }).catch(() => {});
        await sleepMs(2500);
      }
      // 发布记录里的标题：用来在页面数据里认出我们的作品
      const hist = (await repoText("history/发布记录.jsonl")).text.split("\n").filter(Boolean).map((l) => { try { return JSON.parse(l); } catch (_) { return null; } }).filter(Boolean);
      const titles = [...new Set(hist.map((h) => h.title).filter(Boolean))];
      let rows = rowsFromTable(pages).filter((r) => r.title);
      let source = "表格";
      const fromJson = rowsFromJson(bodies, titles);
      if (!rows.some((r) => Object.values(r.metrics).some((v) => v != null))) {
        rows = fromJson.rows;
        source = "页面数据";
      } else { // 表格为主，页面数据里多出来的指标补进去
        const byT = new Map(fromJson.rows.map((r) => [normTitle(r.title), r]));
        for (const r of rows) { const j = byT.get(normTitle(r.title)); if (j) { for (const [k, v] of Object.entries(j.metrics)) if (r.metrics[k] == null) r.metrics[k] = v; r.raw = j.raw; } }
      }
      result.n = rows.length;
      result.source = rows.length ? source : "";
      if (rows.length) {
        const cur = await repoText(STATS_FILE);
        const map = new Map();
        for (const l of cur.text.split("\n")) {
          try { const o = JSON.parse(l); map.set(normTitle(o.title), o); } catch (_) {}
        }
        for (const r of rows) {
          const old = map.get(normTitle(r.title)) || {};
          const metrics = { ...(old.metrics || {}) };
          for (const [k, v] of Object.entries(r.metrics || {})) if (v != null) metrics[k] = v;
          map.set(normTitle(r.title), { title: r.title, published: r.published || old.published || "", collected: result.time, source, metrics, ...(r.raw ? { raw: r.raw } : { cells: r.cells }) });
        }
        const text = [...map.values()].map((o) => JSON.stringify(o)).join("\n") + "\n";
        await repoPut(STATS_FILE, text, `插件：作品数据 ${rows.length} 条`, cur.sha);
      }
      // 诊断信息：第一次采集，或者什么都没读到时写一份，方便对照页面结构修正读法
      const { statsDiagDone } = await chrome.storage.local.get("statsDiagDone");
      if (!rows.length || !statsDiagDone || manual) {
        const diag = { time: result.time, url: cur.url, result: { n: rows.length, source },
          table: pages.filter(Boolean).map((p) => ({ headers: p.headers, rows: p.rows.length, firstRow: p.rows[0] || [], tables: p.tables, hasNext: p.hasNext })),
          labels: (pages[0] || {}).labels || [], jsonPaths: [...new Set(seen.map((x) => x.path))].slice(0, 80), matchedShapes: fromJson.shapes, knownTitles: titles.length };
        const d = await repoText(STATS_DIAG);
        await repoPut(STATS_DIAG, JSON.stringify(diag, null, 1) + "\n", "插件：作品数据采集诊断", d.sha);
        await chrome.storage.local.set({ statsDiagDone: true });
      }
      await log(rows.length ? `作品数据已采集 ${rows.length} 条（来自${source}），写进仓库 ${STATS_FILE}` : `作品数据没读到（页面结构可能不同），诊断信息已写进仓库 ${STATS_DIAG}`);
      return result;
    })(), STATS_TIMEOUT_MS, "采集作品数据");
  } catch (e) {
    result.error = String(e.message || e);
    await log(`采集作品数据出错：${result.error}`);
    return result;
  } finally {
    chrome.debugger.onEvent.removeListener(onEv);
    if (tabId) await closeTab(tabId);
    // 成功：记下这一晚已采集（白天手动采集算昨晚的，不会让今晚的定时采集跳过）；失败：半小时后再试
    await chrome.storage.local.set({ statsLast: result, ...(result.error ? { statsFailAt: Date.now() } : { statsDate: night, statsFailAt: 0 }) });
    await setRunning(null);
    await release();
  }
}
// 每晚 23:10 以后采集一次。以前只有 23:10–23:59 这一个窗口，这段时间里电脑睡着、Chrome 关着、
// 插件被别的任务占着或者采集出错，这一晚就丢了（12-06 就是这样）；现在错过的那一晚第二天打开浏览器后补采。
const STATS_AT = "23:10";
const STATS_RETRY_MS = 30 * 60000; // 出错后隔半小时再试，避免登录失效时每 5 分钟提醒一次
const STATS_TIMEOUT_MS = 10 * 60000; // 正常一两分钟；卡住就放弃，不占着锁
// 到现在为止应该采集过的那一晚：23:10 以后是今晚，之前是昨晚
function statsDue(now = new Date()) {
  const { date, hm } = beijing(now);
  return hm >= STATS_AT ? date : beijing(new Date(now.getTime() - 86400e3)).date;
}
function within(p, ms, what) {
  let t;
  return Promise.race([p, new Promise((_, rej) => (t = setTimeout(() => rej(new Error(`${what}超过 ${Math.round(ms / 60000)} 分钟没有完成`)), ms)))]).finally(() => clearTimeout(t));
}
async function maybeCollectStats() {
  const s = await getSettings();
  if (s.paused || s.statsCollect === false) return;
  const { hm } = beijing();
  const { statsDate, statsFailAt = 0 } = await chrome.storage.local.get(["statsDate", "statsFailAt"]);
  if (!statsDate && hm < STATS_AT) return; // 从没采集过：等到当晚再开始
  const due = statsDue();
  if (statsDate && statsDate >= due) return;
  if (Date.now() - statsFailAt < STATS_RETRY_MS) return;
  if (statsDate && statsDate < due && hm < STATS_AT) await log(`${due} 晚上的作品数据没采集到，现在补采`);
  await collectStats();
}

// ───────── 发布后自动评论（只评论，网页端不能置顶）─────────
// 抖音网页端没有「置顶评论」入口（创作者中心和 douyin.com 都没有），只能在 App 里置顶；插件发完评论后提醒你去 App 置顶。
// 在「创作者中心 → 互动管理 → 评论管理」里操作：核对选中的作品 → 写入本期结尾的互动问题 → 发送 → 在评论列表里确认。
const COMMENT_URL = "https://creator.douyin.com/creator-micro/interactive/comment";
const COMMENT_DELAY_MS = 10 * 60000; // 刚发布的作品可能还在审核，评论区未开放
const COMMENT_TRIES = 3;

async function commentOnPage(text, key) { // 在抖音页面里运行
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const txt = (e) => (e.innerText || e.textContent || "").replace(/\s+/g, " ").trim();
  const flat = (t) => String(t).replace(/\s+/g, "");
  const waitFor = async (fn, ms = 20000) => { const t = Date.now(); while (Date.now() - t < ms) { const v = fn(); if (v) return v; await sleep(400); } return null; };
  const editor = () => [...document.querySelectorAll('[contenteditable="true"]')].find((e) => e.offsetParent !== null);
  if (!(await waitFor(editor, 25000))) return { ok: false, reason: "没找到评论输入框（页面可能改版，或抖音没登录）" };
  await sleep(1500);
  const comments = () => [...document.querySelectorAll('[class*="comment-content-text-"]')].map((e) => flat(txt(e)));
  const pageHas = () => flat(txt(document.body)).includes(key);
  if (!pageHas()) { // 默认选中最新作品；不是这条就到「选择作品」里找
    const btn = [...document.querySelectorAll("button")].find((b) => txt(b) === "选择作品");
    if (!btn) return { ok: false, reason: "页面上没找到「选择作品」" };
    btn.click();
    const sheet = await waitFor(() => document.querySelector(".douyin-creator-interactive-sidesheet"), 8000);
    if (!sheet) return { ok: false, reason: "作品列表没打开" };
    await sleep(1500);
    const item = [...sheet.querySelectorAll('[class*="card-"]')].find((c) => flat(txt(c)).includes(key));
    if (!item) { document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); return { ok: false, reason: "作品列表里还没有这条作品（可能还在审核）" }; }
    item.click();
    await sleep(3500);
    if (!pageHas()) return { ok: false, reason: "切换作品后页面上没看到这条作品的标题" };
  }
  if (comments().includes(flat(text))) return { ok: true, already: true };
  const ed = editor();
  ed.focus();
  document.execCommand("insertText", false, text);
  await sleep(800);
  const send = () => [...document.querySelectorAll('[class*="footer-"] button')].find((b) => txt(b) === "发送" && !b.disabled && !/button-disabled/.test(b.className));
  const b = await waitFor(send, 6000);
  if (!b) return { ok: false, reason: "写入文字后「发送」按钮没有变成可用" };
  b.click();
  if (await waitFor(() => comments().includes(flat(text)), 15000)) return { ok: true, sent: true };
  return { ok: false, sent: true, reason: "点了发送，但评论列表里没看到这条评论" };
}

async function postComment(rec) {
  const c = rec.comment;
  const key = (String(c.title).split("｜").pop() || c.title).replace(/\s+/g, "").slice(0, 10);
  let tabId = null, r;
  try {
    await setRunning({ slot: "互动评论", platform: "抖音", stage: "打开评论管理" });
    const windowId = await workWindow();
    tabId = (await chrome.tabs.create({ windowId, url: COMMENT_URL, active: true })).id;
    await sleepMs(8000);
    const cur = await chrome.tabs.get(tabId);
    if (!/creator-micro/.test(cur.url || "")) r = { ok: false, reason: "抖音登录已失效" };
    else [{ result: r }] = await chrome.scripting.executeScript({ target: { tabId }, func: commentOnPage, args: [c.text, key] });
  } catch (e) {
    r = { ok: false, reason: String(e.message || e) };
  } finally {
    if (tabId) await closeTab(tabId);
    await setRunning(null);
  }
  r = r || { ok: false, reason: "页面脚本没有返回结果" };
  c.tries = (c.tries || 0) + 1;
  if (r.ok) {
    c.done = beijing().stamp;
    await log(`💬 已在「${c.title}」下发评论：${c.text}${r.already ? "（之前已发过）" : ""}`);
    if (!r.already) chrome.notifications.create({ type: "basic", iconUrl: "icons/128.png", title: "已发互动评论，记得去 App 置顶", message: `「${c.title}」下已发：${c.text}\n网页端不能置顶：打开抖音 App → 这条作品 → 长按这条评论 → 置顶。` });
  } else {
    if (r.sent) c.tries = COMMENT_TRIES; // 已点过发送：不再重试，避免重复评论
    c.lastError = r.reason;
    await log(`💬 评论没发成（第 ${c.tries} 次）：${r.reason}`);
    if (c.tries >= COMMENT_TRIES) chrome.notifications.create({ type: "basic", iconUrl: "icons/128.png", title: "互动评论没发成", message: `「${c.title}」：${r.reason}。${r.sent ? "请到作品下看一眼是否已发出，避免重复。" : "可以在 App 里手动发。"}` });
  }
  return r;
}

async function maybeComment({ force = false } = {}) {
  const s = await getSettings();
  if (!force && (s.paused || !s.autoComment)) return { error: "自动评论没有开启" };
  const state = await getState();
  const todo = [];
  for (const [date, slots] of Object.entries(state)) for (const [key, recs] of Object.entries(slots || {})) {
    const rec = recs && recs.douyin;
    if (rec && rec.published && rec.comment && !rec.comment.done && (rec.comment.tries || 0) < COMMENT_TRIES && (force || Date.now() - (rec.at || 0) > COMMENT_DELAY_MS)) todo.push({ date, key, rec });
  }
  if (!todo.length) return { error: force ? "最近没有待评论的作品（发布成功、结尾有互动问题、还没评论过的）" : "" };
  todo.sort((a, b) => (b.rec.at || 0) - (a.rec.at || 0));
  const release = await acquire("发互动评论");
  if (!release) return { error: "正在发布或采集，稍后再试" };
  let last;
  try {
    for (const t of force ? todo.slice(0, 1) : todo) {
      last = await postComment(t.rec);
      const fresh = await getState(); // 发评论要半分钟左右：重新读状态，只更新这一条的评论记录，不覆盖期间的发布记录
      const r0 = fresh[t.date] && fresh[t.date][t.key] && fresh[t.date][t.key].douyin;
      if (r0) { r0.comment = t.rec.comment; await saveState(fresh); }
    }
  } finally {
    await release();
  }
  return last;
}

// ───────── 定时器 ─────────
chrome.runtime.onInstalled.addListener(async () => {
  getChannels(true).catch(() => {}); // 安装、更新、重新加载后立即按新版重读仓库的频道和账号
  chrome.alarms.create("tick", { periodInMinutes: 5 });
  chrome.alarms.create("keepalive", { periodInMinutes: 60 });
  const { settings } = await chrome.storage.local.get("settings");
  if (!settings || !settings.token) chrome.runtime.openOptionsPage();
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("tick", { periodInMinutes: 5 });
  chrome.alarms.create("keepalive", { periodInMinutes: 60 });
  setTimeout(() => tick(), 20000);
});
// 后台每次启动都确认定时器存在（防止被清掉后再也不触发）
(async () => {
  if (!(await chrome.alarms.get("tick"))) chrome.alarms.create("tick", { periodInMinutes: 5 });
  if (!(await chrome.alarms.get("keepalive"))) chrome.alarms.create("keepalive", { periodInMinutes: 60 });
})();
chrome.alarms.onAlarm.addListener((a) => {
  updateBadge();
  // 三件事各自兜底：前面出错不影响后面（以前发布出错会连带当晚不采集）
  const safe = (f, what) => () => f().catch((e) => log(`${what}出错：${String((e && e.message) || e)}`).catch(() => {}));
  if (a.name === "tick") tick().catch(() => {}).then(safe(maybeComment, "发互动评论")).then(safe(maybeCollectStats, "采集作品数据"));
  if (a.name === "keepalive") keepAlive();
});

// 供自动化测试调用（不影响正常使用）
self.__kb = { statsDue, maybeCollectStats, acquire, liveJobs, maybeComment, commentOnPage, collectStats, rowsFromTable, rowsFromJson, parseNum, metricsFromRaw, tick, publishOne, keepAlive, fetchPackage, recordResult, beijing, idbPut, newChannel, startLogin, accountFor, targets, detectIdentity, checkIdentity, getChannels, alreadyPublished };
