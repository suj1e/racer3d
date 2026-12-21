#!/usr/bin/env node
// Headless-Chrome mobile/touch end-to-end smoke test for the exported Web build.
//
//   node tools/web_mobile_smoke.mjs <url> <out_dir>
//
// Emulates a 844x390 phone (DPR 2, touch events, mobile UA), then drives the
// real page through CDP with real touch sequences:
//   menu loads (auto LOW quality + touch UI + PWA manifest) ->
//   tap mute widget (unlocks browser audio + toggles mute) ->
//   tap START RACE -> countdown -> hold GAS + LEFT (multi-touch) -> telemetry ->
//   tap AUTO (autopilot) -> full 3-lap race -> results ->
//   tap BACK TO MENU -> verify menu returns.
// Saves screenshots, console transcript, summary JSON; exits non-zero on JS
// errors, failed requests, or missing checks.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const url = process.argv[2] || 'http://127.0.0.1:8123/';
const outDir = path.resolve(process.argv[3] || 'docs/web_mobile_checks');
function defaultChrome() {
  if (process.platform === 'darwin') return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  if (process.platform === 'win32') {
    for (const p of ['C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe']) {
      if (fs.existsSync(p)) return p;
    }
    return 'chrome.exe';
  }
  return '/usr/bin/google-chrome';
}
const CHROME = process.env.CHROME || defaultChrome();
const PORT = 9535 + Math.floor(Math.random() * 200);
const profile = path.join(os.tmpdir(), `racer3d_chrome_mobile_${process.pid}`);
fs.mkdirSync(outDir, { recursive: true });
let chromeProc = null;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const t0 = Date.now();
const wall = () => ((Date.now() - t0) / 1000).toFixed(2).padStart(7);
const lines = [];
const errors = [];
const netFailures = [];
const shots = [];
let ws; let msgId = 0; const pending = new Map();

function logLine(kind, text) {
  const s = `[${wall()}] ${kind}: ${text}`;
  lines.push(s);
  if (!process.env.QUIET) console.log(s);
}

function cd(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++msgId;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    ws = new WebSocket(wsUrl);
    ws.onopen = () => resolve();
    ws.onerror = (e) => reject(new Error('ws error ' + (e.message || '')));
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && pending.has(m.id)) {
        const { resolve, reject } = pending.get(m.id); pending.delete(m.id);
        if (m.error) reject(new Error(m.error.message)); else resolve(m.result);
        return;
      }
      if (m.method === 'Runtime.consoleAPICalled') {
        const text = m.params.args.map((a) => (a.value !== undefined ? String(a.value) : (a.description || a.type))).join(' ');
        logLine(m.params.type, text);
        if (m.params.type === 'error') errors.push(text);
      } else if (m.method === 'Runtime.exceptionThrown') {
        const d = m.params.exceptionDetails;
        const text = (d.exception && (d.exception.description || d.exception.value)) || d.text || 'exception';
        logLine('EXCEPTION', text);
        errors.push(String(text));
      } else if (m.method === 'Log.entryAdded') {
        const e = m.params.entry;
        logLine('LOG-' + e.level, `[${e.source}] ${e.text}`);
        if (e.level === 'error') errors.push(`[${e.source}] ${e.text}`);
      } else if (m.method === 'Network.loadingFailed') {
        if (!m.params.canceled) netFailures.push(`${m.params.errorText} ${m.params.requestId}`);
      } else if (m.method === 'Network.responseReceived') {
        const r = m.params.response;
        if (r.status >= 400) netFailures.push(`HTTP ${r.status} ${r.url}`);
      }
    };
  });
}

async function waitFor(pred, timeoutMs, label) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const hit = lines.find(pred);
    if (hit) return hit;
    await sleep(70);
  }
  throw new Error(`timeout waiting for ${label} after ${timeoutMs} ms`);
}

async function shot(name) {
  const res = await cd('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  const buf = Buffer.from(res.data, 'base64');
  const file = path.join(outDir, name);
  fs.writeFileSync(file, buf);
  shots.push({ file, bytes: buf.length });
  logLine('shot', `${name} (${buf.length} bytes)`);
}

// ---------------- layout mapping: logical canvas -> CSS page pixels ----------------
let pageRect = { x: 0, y: 0, w: 844, h: 390 };
let uiScale = 390 / 720;
let uiWidth = 844 / uiScale;
function uiToPage(ux, uy) { return { x: pageRect.x + ux * uiScale, y: pageRect.y + uy * uiScale }; }
function refreshLayoutFromLogs() {
  // content_scale_size log tells us the base height (720 in landscape)
  const m = lines.map((l) => l.match(/content_scale_size=\((\d+), (\d+)\)/)).filter(Boolean).pop();
  const baseH = m ? parseInt(m[2], 10) : 720;
  uiScale = pageRect.h / baseH;
  uiWidth = pageRect.w / uiScale;
}

// ---------------- real multi-touch via CDP ----------------
const activeTouches = new Map();
function touchPoints(mutator) {
  mutator();
  return [...activeTouches.entries()].map(([id, p]) => ({ x: p.x, y: p.y, radiusX: 6, radiusY: 6, force: 1, id }));
}
async function touchStart(id, ux, uy) {
  const p = uiToPage(ux, uy);
  const pts = touchPoints(() => activeTouches.set(id, p));
  await cd('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: pts });
}
async function touchEnd(id) {
  activeTouches.delete(id);
  const pts = [...activeTouches.entries()].map(([tid, p]) => ({ x: p.x, y: p.y, radiusX: 6, radiusY: 6, force: 1, id: tid }));
  await cd('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: pts });
}
async function tap(ux, uy, id = 1, holdMs = 90) {
  await touchStart(id, ux, uy);
  await sleep(holdMs);
  await touchEnd(id);
  await sleep(120);
}

async function evalValue(expr, awaitPromise = false) {
  const r = await cd('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise });
  if (r.exceptionDetails) throw new Error('eval failed: ' + JSON.stringify(r.exceptionDetails));
  return r.result ? r.result.value : undefined;
}

const summary = { url, mode: 'mobile-touch', chrome: CHROME, startedAt: new Date().toISOString(), ok: false, checks: {}, shots, errors, netFailures };

async function main() {
  const gpuFlags = process.platform === 'darwin'
    ? ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist']
    : ['--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'];
  chromeProc = spawn(CHROME, [
    '--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--window-size=844,390',
    ...gpuFlags,
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows',
    ...(process.env.CHROME_FLAGS || '').split('|').map((f) => f.trim()).filter(Boolean),
    'about:blank',
  ], { stdio: 'ignore' });
  summary.chrome_pid = chromeProc.pid;

  let targets = null;
  for (let i = 0; i < 100 && !targets; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const j = await r.json();
      const page = j.find((t) => t.type === 'page');
      if (page) targets = page;
    } catch (_) { /* not up yet */ }
    if (!targets) await sleep(150);
  }
  if (!targets) throw new Error('Chrome DevTools endpoint did not start');
  await connect(targets.webSocketDebuggerUrl);
  await cd('Page.enable'); await cd('Runtime.enable'); await cd('Log.enable'); await cd('Network.enable');
  // instrument AudioContext so we can report the real browser audio state
  await cd('Page.addScriptToEvaluateOnNewDocument', {
    source: `(() => {
      try {
        const Orig = window.AudioContext || window.webkitAudioContext;
        if (!Orig) return;
        const Wrapped = function(...args) {
          const ctx = new Orig(...args);
          window.__racer3dAudioCtx = ctx;
          window.__racer3dAudioStates = window.__racer3dAudioStates || [];
          window.__racer3dAudioStates.push('created:' + ctx.state);
          ctx.addEventListener('statechange', () => window.__racer3dAudioStates.push('change:' + ctx.state));
          return ctx;
        };
        Wrapped.prototype = Orig.prototype;
        window.AudioContext = Wrapped;
        if (window.webkitAudioContext) window.webkitAudioContext = Wrapped;
      } catch (e) {}
    })();`,
  });
  await cd('Emulation.setDeviceMetricsOverride', {
    width: 844, height: 390, deviceScaleFactor: 2, mobile: true,
    screenOrientation: { type: 'landscapePrimary', angle: 90 },
  });
  await cd('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await cd('Emulation.setUserAgentOverride', {
    userAgent: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36',
    platform: 'Linux armv8l',
  });
  await cd('Page.navigate', { url });
  summary.t_navigate = wall();

  // 1. boot
  await waitFor((l) => l.includes('[main] Racer3D ready'), 120000, 'game ready');
  summary.t_ready = wall();
  summary.checks.ready = true;
  const touchProbe = lines.find((l) => l.includes('[display] web touch probe'));
  const touchMode = lines.find((l) => l.includes('[display] touch_detected='));
  const audioReady = lines.find((l) => l.includes('[audio] ready'));
  const qualityLog = lines.find((l) => l.includes('[quality] active='));
  summary.touch_probe = touchProbe || null;
  summary.touch_mode = touchMode || null;
  summary.audio_ready = audioReady || null;
  summary.quality = qualityLog || null;
  summary.checks.touch_detected = !!(touchMode && /touch_detected=true/.test(touchMode) && /touch_active=true/.test(touchMode));
  summary.checks.auto_low_quality = !!(qualityLog && /active=LOW/.test(qualityLog) && /far_trees=false/.test(qualityLog));
  summary.checks.audio_ready = !!audioReady;
  summary.checks.autoplay_guard = lines.some((l) => l.includes('browser autoplay guard active'));
  summary.checks.audio_locked_before_gesture = lines.some((l) => l.includes('browser autoplay guard active')) && !lines.some((l) => l.includes('[audio] unlocked'));

  const pageInfo = JSON.parse(await evalValue(`(()=>{const c=document.querySelector('canvas');const b=c?c.getBoundingClientRect():null;return JSON.stringify({canvas:!!c,rect:b?{x:b.x,y:b.y,w:b.width,h:b.height}:null,inner:[innerWidth,innerHeight],dpr:devicePixelRatio,ua:navigator.userAgent,coarse:matchMedia('(pointer: coarse)').matches,maxTouch:navigator.maxTouchPoints,manifest:!!document.querySelector('link[rel=manifest]'),viewport:document.querySelector('meta[name=viewport]')?document.querySelector('meta[name=viewport]').content:null})})()`));
  summary.page = pageInfo;
  pageRect = pageInfo.rect || pageRect;
  refreshLayoutFromLogs();
  summary.layout = { pageRect, uiScale, uiWidth };
  summary.checks.mobile_viewport = pageInfo.dpr === 2 && pageInfo.rect && Math.abs(pageInfo.rect.w - 844) < 2 && Math.abs(pageInfo.rect.h - 390) < 2 && /Mobile/.test(pageInfo.ua);
  summary.checks.pwa_manifest = !!pageInfo.manifest;
  let swCount = 0;
  try { swCount = await evalValue(`navigator.serviceWorker ? navigator.serviceWorker.getRegistrations().then(r=>r.length) : 0`, true); } catch (_) {}
  summary.checks.pwa_service_worker = swCount > 0;
  summary.pwa = { manifest: pageInfo.manifest, viewport: pageInfo.viewport, service_workers: swCount };
  const audioBefore = await evalValue(`(()=>{const c=window.__racer3dAudioCtx;return c?c.state:'no-ctx'})()`);
  summary.audio_context_before = audioBefore;

  await sleep(3200);
  await shot('mob_01_menu.png');

  // 2. audio widget: first tap unlocks browser audio + toggles mute
  // Touch menu layout: settings row y = H-96 .. H-46 (H=720) -> mute button at x=56..106
  await tap(81, 649, 1);
  const unlockLine = await waitFor((l) => l.includes('[audio] unlocked'), 6000, 'audio unlock after first tap');
  summary.checks.audio_unlocked = true;
  summary.audio_unlocked = unlockLine.replace(/^\[[^\]]+\]\s*log:\s*/, '');
  await waitFor((l) => l.includes('[audio] mute=true'), 4000, 'mute toggle on');
  summary.checks.mute_button = true;
  // AudioContext.resume() is asynchronous; poll briefly for the browser state.
  let ctxState = 'suspended';
  for (let i = 0; i < 40; i++) {
    ctxState = await evalValue(`(()=>{const c=window.__racer3dAudioCtx;return c?c.state:'no-ctx'})()`);
    if (ctxState === 'running') break;
    await sleep(150);
  }
  summary.audio_context_after = ctxState;
  summary.audio_states = await evalValue(`window.__racer3dAudioStates || []`);
  summary.checks.audio_context_running = ctxState === 'running';
  summary.checks.web_audio_resume_hook = await evalValue(`typeof window.__racer3dResumeAudio === 'function'`);
  await tap(81, 649, 2);
  await waitFor((l) => l.includes('[audio] mute=false'), 4000, 'unmute toggle');
  summary.checks.unmute_button = true;
  await sleep(300);
  await shot('mob_01b_audio_unmuted.png');

  // 3. tap START RACE (touch menu row 01: x ~ 300, y ~ 411 logical)
  await tap(300, 411, 3);
  await waitFor((l) => l.includes('[main] start_race'), 8000, 'start_race after touch tap');
  summary.checks.touch_start = true;
  await sleep(1300);
  await shot('mob_02_countdown_touch.png');
  await waitFor((l) => l.includes('[main] GO'), 9000, 'GO');
  summary.t_go = wall();
  summary.checks.go = true;

  // 4. manual touch driving: hold GAS with finger 1, add LEFT with finger 2 (multi-touch)
  await sleep(150);
  const baseY = 720 - 12;
  const gas = { x: uiWidth - 14 - 58, y: baseY - 66 };       // GAS pedal centre
  const left = { x: 14 + 48, y: baseY - 12 - 96 - 12 + 48 }; // LEFT steer centre
  summary.touch_ui = { gas: uiToPage(gas.x, gas.y), left: uiToPage(left.x, left.y) };
  await touchStart(1, gas.x, gas.y);
  await sleep(1000);
  await touchStart(2, left.x, left.y);
  await sleep(900);
  await shot('mob_03_touch_multitouch.png');
  await touchEnd(2);
  await sleep(1500);
  await shot('mob_04_touch_gas.png');
  await touchEnd(1);
  const telLines = lines.filter((l) => l.includes('[telemetry]'));
  let maxSpeed = 0;
  for (const l of telLines) { const m = l.match(/v=([\d.]+)km\/h/); if (m) maxSpeed = Math.max(maxSpeed, parseFloat(m[1])); }
  summary.checks.touch_drive = { telemetry_lines: telLines.length, max_speed_kmh: maxSpeed };
  if (telLines.length === 0 || maxSpeed < 35) throw new Error(`touch GAS did not accelerate (telemetry=${telLines.length}, max=${maxSpeed})`);
  summary.checks.touch_throttle = true;

  // 5. tap AUTO utility button (centre bottom: x = uiWidth/2 - 88, y = baseY - 58 - 10 + 29)
  const autoBtn = { x: uiWidth / 2 - 88, y: baseY - 58 - 10 + 29 };
  await tap(autoBtn.x, autoBtn.y, 3);
  await waitFor((l) => l.includes('autopilot=true'), 5000, 'autopilot enabled by touch AUTO button');
  summary.checks.touch_auto = true;
  await sleep(1200);
  await shot('mob_05_autopilot.png');

  // let autopilot finish the 3-lap race (results screen with touch action row)
  await waitFor((l) => l.includes('LAP 2 complete'), 120000, 'lap 2 complete');
  await sleep(1400);
  await shot('mob_06_lap3.png');
  await waitFor((l) => l.includes('RACE FINISHED'), 120000, 'race finished');
  const fin = lines.find((l) => l.includes('RACE FINISHED'));
  summary.checks.race_finished = fin.replace(/^\[[^\]]+\]\s*log:\s*/, '');
  await waitFor((l) => l.includes('signal race_finished'), 4000, 'race_finished signal');
  await sleep(2600);
  await shot('mob_07_results.png');

  // 6. tap BACK TO MENU in the touch results action row
  // Wide results layout: panel rw=clamp(W*.41,490,560)=560; x0=W-560; x=x0+52; rx=W-52;
  // touch action row: row_y = 720-16-72=632, height 72, three equal buttons across; button 2 = BACK TO MENU.
  const rw = Math.min(Math.max(uiWidth * 0.41, 490), 560);
  const x0 = uiWidth - rw;
  const x = x0 + 52;
  const rx = uiWidth - 52;
  const gap = 10;
  const bw = (rx - x - gap * 2) / 3;
  const btn2 = { x: x + (bw + gap) + bw / 2, y: 632 + 36 };
  await tap(btn2.x, btn2.y, 4);
  await waitFor((l) => l.includes('[main] back to menu'), 6000, 'back to menu via touch results');
  summary.checks.touch_results_menu = true;
  await sleep(700);
  await shot('mob_08_back_menu.png');

  // final error accounting (favicon noise ignored)
  summary.netFailures = netFailures.filter((f) => !/favicon/.test(f));
  summary.errors = errors;
  summary.ok = errors.length === 0 && summary.netFailures.length === 0 &&
    summary.checks.ready && summary.checks.touch_detected && summary.checks.auto_low_quality &&
    summary.checks.audio_ready && summary.checks.autoplay_guard && summary.checks.audio_unlocked &&
    summary.checks.audio_context_running && summary.checks.mute_button && summary.checks.unmute_button &&
    summary.checks.touch_start && summary.checks.touch_throttle && summary.checks.touch_auto &&
    summary.checks.race_finished && summary.checks.touch_results_menu &&
    summary.checks.mobile_viewport && summary.checks.pwa_manifest;
  summary.finishedAt = new Date().toISOString();
}

try {
  await main();
} catch (e) {
  summary.error = String((e && e.stack) || e);
  logLine('FATAL', summary.error);
} finally {
  try { ws && ws.close(); } catch (_) {}
  try { chromeProc && chromeProc.kill(); } catch (_) {}
  fs.writeFileSync(path.join(outDir, 'web_console.log'), lines.join('\n') + '\n');
  fs.writeFileSync(path.join(outDir, 'web_mobile_summary.json'), JSON.stringify(summary, null, 2) + '\n');
  console.log(JSON.stringify({ ok: summary.ok, checks: summary.checks, errors: summary.errors.length, netFailures: summary.netFailures, shots: shots.length, error: summary.error || null }, null, 1));
  await sleep(250);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (_) {}
  process.exit(summary.ok ? 0 : 1);
}
