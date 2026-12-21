# On-device Persian speech-to-text for a website

This guide adds **offline, in-browser Persian (Farsi) dictation** to any website. It uses the same engine and model as SOHBAT's Persian mode: [tinyasr](https://github.com/dkaraush/tinyasr) and its `en-fa` model, compiled to WebAssembly.

- Speech never leaves the visitor's device. There is no server API, account, or per-request cost.
- Output includes Persian punctuation (`،` `؟` `.`), Persian digits (`۱۰`), and half-spaces (`می‌خواهم`).
- Visitors download about **32 MB** once. After that the files come from the browser cache, and recognition works offline.
- Works with any front end (plain HTML, React, Vue, Svelte, …). The backend only serves static files.

Everything below was tested end to end in headless Chrome. A fake microphone played a Persian recording and returned *«سلام، امروز هوا خیلی خوب است و من می‌خواهم یک نامه برای دوستم بنویسم.»* word-for-word.

---

## 0. License: read this first

tinyasr **and its model files** are licensed **GPL-3.0-or-later**. A website that serves these files to visitors distributes them. In practice:

- Keep tinyasr's license with the files, and link to its source (`https://github.com/dkaraush/tinyasr`, commit `5ee3fa3c24119d34ef9789da3b27111e1c1d40c8`).
- The JavaScript that uses it (the three files below, plus the client code that calls them) should be offered under GPL-3.0-compatible terms, with source available. Your server-side code is not affected by sending static files.
- If that's a problem for the project, stop here and choose a different model.

---

## 1. What you are adding

```
public/stt/                    ← static files, served as-is
  tinyasr.wasm                 speech engine (WebAssembly, SIMD)
  tinyasr-relaxed.wasm         faster build for browsers with relaxed SIMD (optional)
  en-fa.tzf.data               Persian + English model (gzip data, ~29 MB)
  silero_vad.onnx.data         voice-activity model (gzip data, ~2 MB)
  stt-worker.js                runs the engine in a Web Worker
  stt-worklet.js               microphone → 16 kHz audio (AudioWorklet)
src/persian-stt.js             the class your UI calls (ES module)
```

How it works: the microphone feeds an AudioWorklet, which converts the audio to 16 kHz mono and sends a chunk every 40 ms. A Web Worker runs tinyasr on those chunks, so the page never freezes. The worker sends back live partial text while the visitor speaks, then the final punctuated text when you call `stop()`.

---

## 2. Get the engine and model files

All files come from tinyasr's repository at a pinned commit. Run this in the project root. It uses `bash`; on Windows, Git Bash works.

```bash
SHA=5ee3fa3c24119d34ef9789da3b27111e1c1d40c8
RAW=https://raw.githubusercontent.com/dkaraush/tinyasr/$SHA
mkdir -p public/stt && cd public/stt
curl -fL --retry 5 -o tinyasr.wasm          $RAW/web/tinyasr.wasm
curl -fL --retry 5 -o tinyasr-relaxed.wasm  $RAW/web/tinyasr-relaxed.wasm
curl -fL --retry 5 -o en-fa.tzf.data        $RAW/models/en-fa.tzf.gz
curl -fL --retry 5 -o silero_vad.onnx.data  $RAW/models/silero_vad.onnx.gz
curl -fL --retry 5 -o TINYASR-LICENSE.txt   $RAW/LICENSE
sha256sum tinyasr.wasm tinyasr-relaxed.wasm en-fa.tzf.data silero_vad.onnx.data
```

Expected SHA-256:

```
ef3850040ecbe7a8bddca33b6329f5614d516246224b0dbefcd0df827918c3cf  tinyasr.wasm
1ba95803c4a957b3af683220f527506dcb4eb73cc696824ec12f636d325a68c7  tinyasr-relaxed.wasm
026ec5da9f9eede7619f2c18e1fe2766a389dd6368f998572d2edc7cb9e36411  en-fa.tzf.data
4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13  silero_vad.onnx.data
```

> **Keep the `.data` names. Don't rename them back to `.gz`.** Download managers such as Internet Download Manager intercept browser requests for `.gz`, `.zip`, `.bin` and similar files. The page then receives an empty response and the model fails to load, while the visitor gets a "save file" popup. This happened in testing. The files are still gzip inside; the code unpacks them.

Commit these files (about 33 MB; consider Git LFS) or download them in your build/deploy step. If the site already uses a CDN or object storage for big assets, put them there and point `baseUrl` at it (see section 4).

---

## 3. Add the three code files

Copy these files exactly.

### `public/stt/stt-worker.js`

```js
// stt-worker.js — runs tinyasr (WebAssembly) off the main thread.
// Messages in:  {type:"init", wasm, asr, vad, lang, beam}  {type:"start"}  {type:"audio", pcm}  {type:"stop"}  {type:"cancel"}
// Messages out: {type:"ready", langs}  {type:"partial", text}  {type:"final", text}  {type:"error", message}
let x = null;        // wasm exports
let models = 0;      // tinyasr_models*
let session = 0;     // tinyasr_session*
let lang = "fa";
let beam = 0;        // 0: library default (beam 4, best accuracy); 1: greedy (faster)
let committed = [];  // final words
let pending = [];    // words that may still change
let lastPartial = "";
const encoder = new TextEncoder();
const decoder = new TextDecoder();

const heap = () => new Uint8Array(x.memory.buffer);  // re-read after every call: memory can grow

function put(u8) {
  const p = x.tinyasr_alloc(u8.length);
  heap().set(u8, p);
  return p;
}

function withCString(s, f) {
  const b = encoder.encode(s + "\0");
  const p = put(b);
  try { return f(p); } finally { x.tinyasr_dealloc(p, b.length); }
}

function readCString(p) {
  if (!p) return "";
  const m = heap();
  let end = p;
  while (m[end]) end++;
  return decoder.decode(m.slice(p, end));
}

// Words carry "join": true when written without a space before them (punctuation).
function joinWords(words) {
  let text = "";
  for (const w of words) {
    if (!w.text) continue;
    text += w.join || !text ? w.text : " " + w.text;
  }
  return text.trim();
}

function applyEvents(pointer) {
  const json = readCString(pointer);
  if (!json) return;
  for (const ev of JSON.parse(json)) {
    if (ev.type === "commit") { committed.push(...ev.words); pending = []; }
    else if (ev.type === "replace") { committed = [...ev.words]; pending = []; }
    else if (ev.type === "partial") { pending = [...ev.open, ...ev.tail]; }
  }
}

function freeSession() {
  if (session) { x.tinyasr_session_free(session); session = 0; }
}

function init(m) {
  lang = m.lang || "fa";
  beam = m.beam ?? 0;
  const instance = new WebAssembly.Instance(new WebAssembly.Module(m.wasm), {
    env: { now: () => performance.now() / 1000 },
  });
  x = instance.exports;
  const asr = new Uint8Array(m.asr), vad = new Uint8Array(m.vad);
  const pa = put(asr), pv = put(vad), err = x.tinyasr_alloc(512);
  models = x.tinyasr_load(pa, asr.length, pv, vad.length, err, 512);
  x.tinyasr_dealloc(pa, asr.length);
  x.tinyasr_dealloc(pv, vad.length);
  const message = readCString(err);
  x.tinyasr_dealloc(err, 512);
  if (!models) throw new Error(message || "The speech model could not be loaded");
  const langs = [];
  for (let i = 0; i < x.tinyasr_lang_count(models); i++) langs.push(readCString(x.tinyasr_lang(models, i)));
  if (!langs.includes(lang)) throw new Error(`Model has no "${lang}" (it has: ${langs.join(", ")})`);
  postMessage({ type: "ready", langs });
}

function start() {
  freeSession();
  committed = []; pending = []; lastPartial = "";
  session = withCString(lang, p => x.tinyasr_session_new(models, p, p, x.tinyasr_clock(), beam, 0));
  if (!session) throw new Error("Could not start recognition");
}

function audio(pcm) {
  if (!session || !pcm.length) return;
  const bytes = pcm.length * 4;
  const p = x.tinyasr_alloc(bytes);
  new Float32Array(x.memory.buffer, p, pcm.length).set(pcm);
  try { applyEvents(x.tinyasr_session_push(session, p, pcm.length)); }
  finally { x.tinyasr_dealloc(p, bytes); }
  const text = joinWords([...committed, ...pending]);
  if (text !== lastPartial) { lastPartial = text; postMessage({ type: "partial", text }); }
}

function stop() {
  if (!session) { postMessage({ type: "final", text: "" }); return; }
  applyEvents(x.tinyasr_session_finish(session));
  freeSession();
  postMessage({ type: "final", text: joinWords(committed) });
}

self.onmessage = ({ data: m }) => {
  try {
    if (m.type === "init") init(m);
    else if (m.type === "start") start();
    else if (m.type === "audio") audio(m.pcm);
    else if (m.type === "stop") stop();
    else if (m.type === "cancel") freeSession();
  } catch (error) {
    postMessage({ type: "error", message: String(error && error.message || error) });
  }
};
```

### `public/stt/stt-worklet.js`

```js
// stt-worklet.js — AudioWorklet: microphone at the device rate -> 16 kHz mono Float32, posted in 40 ms chunks.
// Open the AudioContext at the device's own rate: forcing 16 kHz gives silence on some setups.
class SttResampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;  // e.g. 3 at 48 kHz
    this.t = 0;                       // read position into the current block (fractional)
    this.prevIn = 0;                  // last raw sample of the previous block
    this.prevSmooth = 0;              // last smoothed sample of the previous block
    this.out = [];
  }

  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input) return true;
    const n = input.length, r = this.ratio;
    // 3-tap average as a simple low-pass before downsampling
    const smooth = new Float32Array(n);
    for (let j = 0; j < n; j++) {
      const a = j > 0 ? input[j - 1] : this.prevIn, b = input[j], c = j + 1 < n ? input[j + 1] : b;
      smooth[j] = r >= 2 ? (a + b + c) / 3 : b;
    }
    // linear interpolation at 16 kHz positions
    let t = this.t;
    while (t < n - 1) {
      const k = Math.floor(t), f = t - k, a = k < 0 ? this.prevSmooth : smooth[k];
      this.out.push(a + (smooth[k + 1] - a) * f);
      t += r;
    }
    this.t = t - n;
    this.prevIn = input[n - 1];
    this.prevSmooth = smooth[n - 1];
    if (this.out.length >= 640) {  // 40 ms at 16 kHz
      const chunk = Float32Array.from(this.out);
      this.out = [];
      this.port.postMessage(chunk, [chunk.buffer]);
    }
    return true;
  }
}
registerProcessor("stt-resampler", SttResampler);
```

### `src/persian-stt.js`

Put this wherever your app keeps modules. It's plain ES2022 and needs no dependencies or bundler configuration.

```js
// persian-stt.js — on-device Persian speech-to-text for the browser (tinyasr, WebAssembly).
// Usage:
//   const stt = new PersianSTT({ baseUrl: "/stt/", onPartial: t => ..., onProgress: p => ... });
//   await stt.load();                 // once; ~30 MB the first time, then from the browser cache
//   await stt.start();                // asks for the microphone, starts listening
//   const text = await stt.stop();    // final text with punctuation
const CACHE = "tinyasr-v1";  // change when you replace the model files

export class PersianSTT {
  constructor({ baseUrl = "/stt/", language = "fa", beam = 0, onPartial, onProgress } = {}) {
    this.base = baseUrl.endsWith("/") ? baseUrl : baseUrl + "/";
    this.language = language;
    this.beam = beam;
    this.onPartial = onPartial || (() => {});
    this.onProgress = onProgress || (() => {});
    this.worker = null;
    this.mic = null;
    this.loading = null;
    this.pendingStop = null;
  }

  get listening() {
    return !!this.mic;
  }

  static isSupported() {
    return typeof WebAssembly === "object" && typeof Worker === "function" &&
      !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) &&
      typeof AudioWorkletNode === "function" && typeof DecompressionStream === "function";
  }

  load() {
    this.loading ||= this.#load().catch(error => { this.loading = null; throw error; });
    return this.loading;
  }

  async #load() {
    // gzip files named .data: download managers (IDM etc.) grab .gz/.zip/.bin requests and the page gets nothing
    const files = ["en-fa.tzf.data", "silero_vad.onnx.data"];
    const received = new Map();
    const report = (name, done, total) => {
      received.set(name, [done, total]);
      let d = 0, t = 0;
      for (const [a, b] of received.values()) { d += a; t += b; }
      this.onProgress(t ? Math.min(1, d / t) : 0);
    };
    const [wasm, asr, vad] = await Promise.all([
      this.#wasm(),
      this.#download(files[0], report).then(gunzip),
      this.#download(files[1], report).then(gunzip),
    ]);
    this.worker = new Worker(this.base + "stt-worker.js");
    await new Promise((resolve, reject) => {
      this.worker.onmessage = ({ data }) => {
        if (data.type === "ready") resolve();
        else if (data.type === "error") reject(new Error(data.message));
      };
      this.worker.onerror = event => reject(new Error(event.message || "Speech worker failed"));
      this.worker.postMessage({ type: "init", wasm, asr, vad, lang: this.language, beam: this.beam }, [asr, vad]);
    });
    this.worker.onmessage = ({ data }) => this.#message(data);
    this.onProgress(1);
  }

  // The relaxed-SIMD build is faster where the browser supports it; same results.
  async #wasm() {
    for (const name of ["tinyasr-relaxed.wasm", "tinyasr.wasm"]) {
      try {
        const buf = await (await cachedFetch(this.base + name)).arrayBuffer();
        if (WebAssembly.validate(buf)) return buf;
      } catch { /* try the next build */ }
    }
    throw new Error("This browser cannot run the speech engine (WebAssembly SIMD is required).");
  }

  async #download(name, report) {
    const response = await cachedFetch(this.base + name);
    const total = Number(response.headers.get("Content-Length")) || 0;
    if (!response.body || !total) {
      const buf = await response.arrayBuffer();
      report(name, buf.byteLength, buf.byteLength);
      return buf;
    }
    const reader = response.body.getReader();
    const parts = [];
    let done = 0;
    for (;;) {
      const { value, done: finished } = await reader.read();
      if (finished) break;
      parts.push(value);
      done += value.length;
      report(name, Math.min(done, total), total);
    }
    return new Blob(parts).arrayBuffer();
  }

  #message(data) {
    if (data.type === "partial") this.onPartial(data.text);
    else if (data.type === "final" && this.pendingStop) { this.pendingStop.resolve(data.text); this.pendingStop = null; }
    else if (data.type === "error") {
      if (this.pendingStop) { this.pendingStop.reject(new Error(data.message)); this.pendingStop = null; }
      else console.error("Speech recognition:", data.message);
    }
  }

  async start() {
    await this.load();
    if (this.mic) return;
    // The model was trained on raw audio: turn off the browser's voice processing.
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
    });
    const context = new AudioContext();
    try {
      await context.audioWorklet.addModule(this.base + "stt-worklet.js");
      const source = context.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(context, "stt-resampler");
      this.worker.postMessage({ type: "start" });
      node.port.onmessage = ({ data }) => this.worker.postMessage({ type: "audio", pcm: data }, [data.buffer]);
      source.connect(node);
      if (context.state === "suspended") await context.resume();
      this.mic = { stream, context, node };
    } catch (error) {
      stream.getTracks().forEach(track => track.stop());
      context.close();
      throw error;
    }
  }

  #closeMic() {
    const mic = this.mic;
    this.mic = null;
    if (!mic) return;
    mic.node.port.onmessage = null;
    mic.stream.getTracks().forEach(track => track.stop());
    mic.context.close();
  }

  // Resolves with the final text (Persian punctuation and digits included).
  stop() {
    if (!this.mic) return Promise.resolve("");
    this.#closeMic();
    return new Promise((resolve, reject) => {
      this.pendingStop = { resolve, reject };
      this.worker.postMessage({ type: "stop" });
    });
  }

  cancel() {
    this.#closeMic();
    this.worker?.postMessage({ type: "cancel" });
  }

  dispose() {
    this.cancel();
    this.worker?.terminate();
    this.worker = null;
    this.loading = null;
  }
}

// Model files are large: keep them in Cache Storage so later visits work offline and start instantly.
async function cachedFetch(url) {
  const cache = typeof caches === "object" ? await caches.open(CACHE).catch(() => null) : null;
  const hit = cache && await cache.match(url);
  if (hit) return hit;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status} ${response.statusText}`);
  // Not awaited: the copy streams into the cache while the caller reads (and reports progress on) the original.
  if (cache) cache.put(url, response.clone()).catch(() => {});
  return response;
}

// Unpack gzip unless the server already did (Content-Encoding: gzip makes fetch return plain bytes).
async function gunzip(buf) {
  const head = new Uint8Array(buf, 0, Math.min(2, buf.byteLength));
  if (head[0] !== 0x1f || head[1] !== 0x8b) return buf;
  return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}
```

---

## 4. Use it in your UI

### API

```js
import { PersianSTT } from "./persian-stt.js";

const stt = new PersianSTT({
  baseUrl: "/stt/",        // where the files from section 1 are served (any origin works if CORS allows it)
  onPartial: text => {},   // live text while speaking (replace, don't append: earlier words can still change)
  onProgress: p => {},     // 0..1 while the model downloads (first visit only)
  // language: "fa",       // the model also does "en"
  // beam: 0,              // 0 = best accuracy (default); 1 = greedy, drops punctuation, not faster
});

PersianSTT.isSupported();     // false on browsers that can't run it: hide the mic button
await stt.load();             // downloads/caches the model, starts the worker (call early, e.g. on hover/focus)
await stt.start();            // asks for microphone permission, starts listening
const text = await stt.stop();// stops the mic, resolves with the final text
stt.cancel();                 // stop without a result
stt.dispose();                // free the worker (e.g. when leaving the page)
stt.listening;                // true between start() and stop()
```

### Plain HTML example: hold-to-talk into a textarea

```html
<textarea id="message" dir="auto" rows="4"></textarea>
<button id="mic" type="button" disabled>🎤 Loading…</button>
<span id="live" dir="rtl"></span>

<script type="module">
  import { PersianSTT } from "/src/persian-stt.js";

  const mic = document.getElementById("mic");
  const box = document.getElementById("message");
  const live = document.getElementById("live");

  if (!PersianSTT.isSupported()) {
    mic.hidden = true;
  } else {
    const stt = new PersianSTT({
      baseUrl: "/stt/",
      onPartial: text => (live.textContent = text),
      onProgress: p => (mic.textContent = `🎤 ${Math.round(p * 100)}%`),
    });
    stt.load().then(() => { mic.disabled = false; mic.textContent = "🎤 Hold to talk"; })
              .catch(err => { mic.textContent = "Speech unavailable"; console.error(err); });

    let held = false;
    const begin = async e => {
      e.preventDefault();
      held = true;
      live.textContent = "";
      await stt.start();               // the first time, this waits for the permission prompt
      if (!held) return end();         // released while the prompt was open
      mic.textContent = "● Listening…";
    };
    const end = async () => {
      held = false;
      if (!stt.listening) return;
      mic.textContent = "…";
      const text = await stt.stop();
      live.textContent = "";
      if (text) {
        // insert at the cursor, with a space if needed
        const { selectionStart: a, selectionEnd: b, value } = box;
        const before = value.slice(0, a), spacer = before && !/\s$/.test(before) ? " " : "";
        box.setRangeText(spacer + text, a, b, "end");
        box.dispatchEvent(new Event("input", { bubbles: true }));  // let frameworks see the change
        box.focus();
      }
      mic.textContent = "🎤 Hold to talk";
    };
    mic.addEventListener("pointerdown", begin);
    mic.addEventListener("pointerup", end);
    mic.addEventListener("pointerleave", end);
  }
</script>
```

For a click-to-start / click-to-stop button, call `start()` on the first click and `stop()` on the second.

### React

```jsx
import { useEffect, useRef, useState } from "react";
import { PersianSTT } from "./persian-stt.js";

export function useStt() {
  const ref = useRef(null);
  const [state, setState] = useState("loading");   // loading | ready | listening | busy | unsupported | error
  const [partial, setPartial] = useState("");
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!PersianSTT.isSupported()) { setState("unsupported"); return; }
    const stt = new PersianSTT({ baseUrl: "/stt/", onPartial: setPartial, onProgress: setProgress });
    ref.current = stt;
    stt.load().then(() => setState("ready"), () => setState("error"));
    return () => stt.dispose();
  }, []);

  const start = async () => { setPartial(""); await ref.current.start(); setState("listening"); };
  const stop = async () => { setState("busy"); const text = await ref.current.stop(); setPartial(""); setState("ready"); return text; };
  return { state, partial, progress, start, stop };
}
```

In StrictMode, React runs the effect twice in development. The cleanup calls `dispose()`, so the first worker is discarded and that's harmless.

### Displaying Persian text

- Give inputs and outputs `dir="auto"` (or `dir="rtl"`) so Persian text aligns and orders correctly.
- Use a font with good Persian shaping, for example [Vazirmatn](https://github.com/rastikerdar/vazirmatn) (OFL): `font-family: "Inter", "Vazirmatn", sans-serif;`.

---

## 5. Hosting requirements

| Requirement | Why |
|---|---|
| **HTTPS** (or `localhost` during development) | Browsers only allow microphone access in secure contexts. |
| Serve files as static assets, no auth redirects | The worker and worklet are loaded by URL. |
| Long cache headers on `/stt/*` (e.g. `Cache-Control: public, max-age=31536000, immutable`) | About 32 MB per visitor; the class also keeps a copy in Cache Storage. |
| CSP, if you use one: `script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'` (plus your CDN origin if `baseUrl` points there) | The engine compiles WebAssembly; the worker and worklet are same-origin scripts. |
| Cross-origin `baseUrl` (CDN) | The CDN must send `Access-Control-Allow-Origin` for the `.data` and `.wasm` files. Workers must be same-origin: keep `stt-worker.js` and `stt-worklet.js` on your own origin, or serve all of `/stt/` from your own domain. |

Hosts that add `Content-Encoding: gzip` on their own (Netlify, Vercel, Cloudflare and others) are fine: the code checks for gzip bytes itself. No special `Content-Type` is needed either, because the code reads the WebAssembly as raw bytes.

**Changing the model later:** bump `CACHE` at the top of `persian-stt.js` (e.g. `"tinyasr-v2"`) so visitors don't keep the old files.

---

## 6. Browser support and performance

Needs WebAssembly SIMD, Web Workers, AudioWorklet, and `DecompressionStream`:
**Chrome/Edge 91+, Firefox 113+, Safari 16.4+** (desktop and mobile). `PersianSTT.isSupported()` checks the APIs. If SIMD is missing, `load()` rejects with a readable error.

Measured in headless Chrome on a desktop PC, single-threaded:

| Step | Time |
|---|---|
| Load engine + model (first visit, files local) | ~0.6 s plus download time for 32 MB |
| Load on later visits (Cache Storage) | ~0.5 s |
| Live partial text | updates several times per second while speaking |
| `stop()` → final text | ~0.7–1.2 s (a final full-context pass over the last sentence) |

Phones are slower; test on a mid-range device. Call `load()` early, for example when the text field gets focus, so the model is ready by the time the user taps the mic.

Optional speed-up: tinyasr also ships a multi-threaded build (`web/tinyasr-mt.wasm`). It requires cross-origin isolation (`Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp` on every page) plus a thread pool of extra Workers. tinyasr reports up to about 2× faster, but those headers can break embedded third-party content. See `web/index.html` in the tinyasr repository for a working implementation before adopting it.

---

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `load()` fails with "truncated" or "not a tinyasr model file", and a download dialog appears | A download manager grabbed the file. Keep the `.data` names from section 2. Also check that the URL doesn't return an HTML 404 page. |
| `NotAllowedError` from `start()` | The user denied microphone permission, or the page isn't HTTPS. Show a message asking them to allow the microphone. |
| `start()` works but text never appears | The wrong input device is selected, or it's muted. Test with the OS sound settings. In some browsers the AudioContext stays suspended until a user gesture; call `start()` from a click or pointer handler. |
| `CompileError` / `wasm-unsafe-eval` in the console | Add `'wasm-unsafe-eval'` to `script-src` in your CSP. |
| Worker fails to load from a CDN | Workers must be same-origin. Serve `stt-worker.js` and `stt-worklet.js` from your own domain. |
| English words come out as Persian script | The session is fixed to Persian (`language: "fa"`). For English dictation, create another instance with `language: "en"`. |
| Text quality worse than expected | Keep the browser's voice processing off (the class already does: `echoCancellation`, `noiseSuppression`, `autoGainControl` = false). The model was trained on raw audio. Don't use `beam: 1`. |

---

## 8. Checklist

- [ ] Files from section 2 in `public/stt/`, hashes match, `.data` names kept
- [ ] `stt-worker.js` and `stt-worklet.js` in `public/stt/`, `persian-stt.js` in your source
- [ ] Mic button hidden when `PersianSTT.isSupported()` is false
- [ ] `load()` called early, progress shown on the first visit
- [ ] Text fields use `dir="auto"` and a Persian-capable font
- [ ] HTTPS, CSP (`'wasm-unsafe-eval'`), cache headers
- [ ] tinyasr's GPL license and source link included; client code offered under GPL-compatible terms
