#!/usr/bin/env node
// Headless-Chrome end-to-end smoke test for the exported Web build.
//
//   node tools/web_smoke.mjs <url> <out_dir>
//
// Drives the real page through Chrome DevTools Protocol (no npm deps):
// menu loads -> click START RACE -> countdown -> hold W (manual drive) ->
// toggle autopilot (P) -> hood camera (C) -> full 3-lap race -> results screen.
// Saves screenshots + console transcript + a small JSON summary; exits non-zero
// on JS errors/exceptions or if any expected marker is missing.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const url = process.argv[2] || 'http://127.0.0.1:8123/';
const outDir = path.resolve(process.argv[3] || 'docs/web_checks');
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
const PORT = 9335 + Math.floor(Math.random() * 200);
const profile = path.join(os.tmpdir(), `racer3d_chrome_${process.pid}`);
fs.mkdirSync(outDir, { recursive: true });
let chromeProc = null;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const t0 = Date.now();
const wall = () => ((Date.now() - t0) / 1000).toFixed(2).padStart(7);
const lines = [];          // console transcript (strings)
const errors = [];         // JS exceptions / console errors
const netFailures = [];    // failed requests (ignored: favicon)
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
    await sleep(80);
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

async function mouseClick(x, y) {
  await cd('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
  await cd('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(60);
  await cd('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
}

async function key(type, key, code, vk, text) {
  const p = { type, key, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk };
  if (text !== undefined) p.text = text;
  await cd('Input.dispatchKeyEvent', p);
}

async function tapKey(keyName, code, vk) {
  await key('keyDown', keyName, code, vk, keyName);
  await sleep(90);
  await key('keyUp', keyName, code, vk);
}

const summary = { url, chrome: CHROME, startedAt: new Date().toISOString(), ok: false, checks: {}, shots, errors, netFailures };

async function main() {
  const gpuFlags = process.platform === 'darwin'
    ? ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist']
    : ['--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'];
  chromeProc = spawn(CHROME, [
    '--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--window-size=1280,720',
    ...gpuFlags,
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows', '--autoplay-policy=no-user-gesture-required',
    // extra flags separated by '|' so values with spaces survive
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
  await cd('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
  await cd('Page.navigate', { url });
  summary.t_navigate = wall();

  // 1. wait for the game to boot (wasm + 37 MB pck + import)
  await waitFor((l) => l.includes('[main] Racer3D ready'), 120000, 'game ready');
  summary.t_ready = wall();
  summary.checks.ready = true;
  const audioReady = lines.find((l) => l.includes('[audio] ready'));
  summary.checks.audio_ready = !!audioReady;
  summary.audio_ready = audioReady ? audioReady.replace(/^\[[^\]]+\]\s*log:\s*/, '') : null;
  const backendMsg = lines.find((l) => l.includes('RaceNative gdext not registered'));
  const fallbackReady = lines.find((l) => l.includes('RaceNative (GDScript web fallback) ready'));
  summary.checks.gdscript_fallback = !!(backendMsg && fallbackReady);
  summary.backend = fallbackReady ? fallbackReady.replace(/^\[[^\]]+\]\s*log:\s*/, '') : 'unknown';
  summary.godot = (lines.find((l) => l.includes('Godot Engine 4.')) || '').replace(/^\[[^\]]+\]\s*log:\s*/, '');
  const r = await cd('Runtime.evaluate', { expression: `(()=>{const c=document.querySelector('canvas');const b=c?c.getBoundingClientRect():null;return JSON.stringify({canvas:!!c,rect:b?{x:b.x,y:b.y,w:b.width,h:b.height}:null,inner:[innerWidth,innerHeight],dpr:devicePixelRatio,ua:navigator.userAgent})})()`, returnByValue: true });
  summary.page = JSON.parse(r.result.value);
  await sleep(3200); // let the animated menu camera, sky and textures settle
  await shot('web_01_menu.png');

  // 2. click START RACE (menu item 01, designed at 1280x720 -> scale from canvas rect)
  const rect = summary.page.rect || { x: 0, y: 0, w: 1280, h: 720 };
  const sx = rect.x + 170 / 1280 * rect.w;
  const sy = rect.y + 428 / 720 * rect.h;
  await mouseClick(sx, sy);
  await waitFor((l) => l.includes('[main] start_race'), 8000, 'start_race after click');
  summary.checks.click_start = true;
  const audioUnlocked = await waitFor((l) => l.includes('[audio] unlocked'), 5000, 'audio unlock after first gesture').catch(() => null);
  summary.checks.audio_unlocked = !!audioUnlocked;
  summary.audio_unlocked = audioUnlocked ? audioUnlocked.replace(/^\[[^\]]+\]\s*log:\s*/, '') : null;
  await sleep(1200);
  await shot('web_02_countdown.png');
  await waitFor((l) => l.includes('[main] GO'), 8000, 'GO');
  summary.t_go = wall();

  // 3. manual driving: hold W for 4 seconds, read telemetry
  await sleep(120);
  await key('keyDown', 'w', 'KeyW', 87, 'w');
  await sleep(4000);
  await shot('web_03_manual_drive.png');
  await key('keyUp', 'w', 'KeyW', 87);
  await sleep(350);
  const tel = lines.filter((l) => l.includes('[telemetry]'));
  let maxSpeed = 0;
  for (const l of tel) { const m = l.match(/v=([\d.]+)km\/h/); if (m) maxSpeed = Math.max(maxSpeed, parseFloat(m[1])); }
  summary.checks.manual_drive = { telemetry_lines: tel.length, max_speed_kmh: maxSpeed };
  if (maxSpeed < 60) throw new Error(`manual W-key driving did not accelerate (max ${maxSpeed} km/h)`);
  await waitFor((l) => l.includes('START/FINISH crossed'), 5000, 'start line crossing');
  summary.checks.timing_started = true;

  // 4. hand over to the autopilot (P) and finish the race
  await tapKey('p', 'KeyP', 80);
  await waitFor((l) => l.includes('autopilot=true'), 4000, 'autopilot on');
  summary.checks.autopilot_toggle = true;
  await waitFor((l) => /\[telemetry\].*v=(\d+\.\d)km\/h/.test(l) && parseFloat(l.match(/v=([\d.]+)km\/h/)[1]) > 85, 25000, 'autopilot speed > 85');
  await tapKey('c', 'KeyC', 67);
  await sleep(1100);
  await shot('web_04_hoodcam.png');
  await tapKey('c', 'KeyC', 67);
  summary.checks.camera_toggle = true;

  await waitFor((l) => l.includes('LAP 2 complete'), 90000, 'lap 2 complete');
  await sleep(2500);
  await shot('web_05_lap3.png');
  await waitFor((l) => l.includes('RACE FINISHED'), 90000, 'race finished');
  const fin = lines.find((l) => l.includes('RACE FINISHED'));
  summary.checks.race_finished = fin.replace(/^\[[^\]]+\]\s*log:\s*/, '');
  summary.t_finish = wall();
  await sleep(3600); // orbit camera + results sheet
  await shot('web_06_results.png');
  await waitFor((l) => l.includes('signal race_finished'), 3000, 'race_finished signal');

  // 5. restart from results (R) and confirm a fresh countdown starts
  await tapKey('r', 'KeyR', 82);
  await waitFor((l) => l.includes('[main] start_race: laps=3 autopilot=false'), 6000, 'R restart');
  summary.checks.restart_key = true;
  await sleep(1400);
  await shot('web_07_restart_countdown.png');

  // final error accounting: ignore favicon 404 noise only
  summary.netFailures = netFailures.filter((f) => !/favicon/.test(f));
  summary.errors = errors;
  summary.ok = errors.length === 0 && summary.netFailures.length === 0 && summary.checks.gdscript_fallback && summary.checks.race_finished && summary.checks.restart_key && summary.checks.audio_ready && summary.checks.audio_unlocked;
  summary.finishedAt = new Date().toISOString();
}

try {
  await main();
} catch (e) {
  summary.error = String(e && e.stack || e);
  logLine('FATAL', summary.error);
} finally {
  try { ws && ws.close(); } catch (_) {}
  try { chromeProc && chromeProc.kill(); } catch (_) {}
  fs.writeFileSync(path.join(outDir, 'web_console.log'), lines.join('\n') + '\n');
  fs.writeFileSync(path.join(outDir, 'web_summary.json'), JSON.stringify(summary, null, 2) + '\n');
  console.log(JSON.stringify({ ok: summary.ok, checks: summary.checks, errors: summary.errors.length, netFailures: summary.netFailures, shots: shots.length, error: summary.error || null }, null, 1));
  await sleep(300);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (_) {}
  process.exit(summary.ok ? 0 : 1);
}
