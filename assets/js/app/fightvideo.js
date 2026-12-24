/* =====================================================================
   OWCS Comp Tracker — app/fightvideo.js
   The Twitch video of one fight, with a clock the 2D map can follow.

     P.fightVideo.open(box, {video, start, end, label, onTime, onState})
         put the video in box, at start seconds, muted and playing.
         The same video in the same box again keeps its player and seeks.
     P.fightVideo.seek(t)   go to t seconds; stays paused if it was paused
     P.fightVideo.play()    P.fightVideo.pause()
     P.fightVideo.close()   take the player out, stop every timer

   onTime(t)    the video's second, about 10 times a second while it plays
                and once after a seek
   onState(s)   loading, playing, paused, ended (the fight is over, or the
                video is), failed (box shows a link to Twitch instead)

   Twitch tells the page the time only now and then, so the clock here
   runs on its own and leans toward each new reading: the marker glides
   and never steps back unless the video did. It waits while the video
   buffers. At the end of the fight the video pauses once; pressing play
   goes on from there.

   Twitch's script loads when the first video opens, never before. Twitch
   forbids covering its player, so nothing is ever drawn over it, and it
   will not play by itself in a box under 400 by 300 px or out of sight.
   ===================================================================== */
(function () {
  "use strict";
  const P = window.OWCS;
  if (!P) return;
  const SCRIPT = "https://player.twitch.tv/js/embed/v1.js";
  const TICK = 100;      // ms between clock updates
  const READY_MS = 10000; // no player by then: show the link
  const AUTO_MS = 6000;  // ready but silent for this long: it is paused
  const JUMP = 2;        // seconds off before the clock jumps, not leans
  const SETTLE_MS = 5000; // how long old readings are doubted after a seek

  let box = null, opts = null, player = null, ready = false, state = "", go = true;
  let guard = null, timer = null, scriptP = null, turn = 0;
  let armed = false; // the pause at the end is still to come
  /* The clock: t is the second shown, drift what it still has to make up. */
  let t = 0, drift = 0, last = 0, raw = null, rawAt = 0, gap = 1000, held = true;
  let want = null, wantAt = 0; // where a seek is heading, until Twitch agrees
  let ownSeek = -1e9;

  const now = () => performance.now();
  const embeddable = () => !!location.hostname && /^https?:$/.test(location.protocol);
  const vid = (v) => String(v).replace(/\D/g, "");
  const endOf = (o) => (isFinite(o.end) && o.end !== null ? +o.end : Infinity);

  function script() {
    if (window.Twitch && window.Twitch.Player) return Promise.resolve();
    if (scriptP) return scriptP;
    scriptP = new Promise((ok, no) => {
      const s = document.createElement("script");
      s.src = SCRIPT;
      s.async = true;
      s.onload = () => (window.Twitch && window.Twitch.Player ? ok() : no());
      s.onerror = () => { s.remove(); no(); };
      document.head.appendChild(s);
    });
    return scriptP;
  }

  function setState(s) {
    state = s;
    run();
    if (opts && opts.onState) opts.onState(s);
  }
  function tell() { if (opts && opts.onTime) opts.onTime(t); }

  /* The clock ticks only while the video plays in a tab someone can see. */
  function run() {
    const on = state === "playing" && !document.hidden;
    if (on && !timer) {
      last = rawAt = now();
      timer = setInterval(tick, TICK);
    } else if (!on && timer) {
      clearInterval(timer);
      timer = null;
    }
  }

  function aim(to) {
    t = Math.max(0, to);
    want = t;
    wantAt = now();
    drift = 0;
    held = true;
  }

  function read(at) {
    let r;
    try { r = player.getCurrentTime(); } catch (e) { return; }
    if (typeof r !== "number" || !isFinite(r) || r === raw) return;
    const first = raw === null;
    raw = r;
    if (want !== null) {
      const since = (at - wantAt) / 1000;
      /* Just after a seek Twitch may still report the old place. */
      if (at - wantAt < SETTLE_MS && (r < want - 1 || r > want + since + 0.8)) return;
      /* Arrived, but not moving yet. */
      if (held && Math.abs(r - want) < 0.05) { rawAt = at; return; }
      want = null;
      held = false;
    } else {
      if (!first && !held) gap = gap * 0.7 + Math.min(2000, at - rawAt) * 0.3;
      held = false;
    }
    rawAt = at;
    drift = r - t;
    if (Math.abs(drift) > JUMP) { t = r; drift = 0; }
  }

  function tick() {
    const at = now(), dt = (at - last) / 1000;
    last = at;
    read(at);
    /* No new reading for longer than usual: the video is buffering. */
    if (held || (want === null && at - rawAt > gap * 1.5 + 300)) return;
    const lean = Math.max(-0.7 * dt, Math.min(1.5 * dt, drift * Math.min(1, dt / 0.6)));
    drift -= lean;
    t += dt + lean;
    const over = armed && t >= endOf(opts), me = turn;
    tell();
    if (!over || me !== turn || !armed || !player) return;
    armed = false;
    try { player.pause(); } catch (e) { /* the viewer can pause it */ }
    setState("ended");
  }

  function watch(ms, then) {
    clearTimeout(guard);
    guard = document.hidden ? null : setTimeout(then, ms);
  }
  function watchLoad() {
    if (ready) watch(AUTO_MS, () => { if (state === "loading") setState("paused"); });
    else watch(READY_MS, fail);
  }

  /* Take the player out of the page. Anything it still says is ignored. */
  function drop() {
    turn++;
    clearTimeout(guard);
    clearInterval(timer);
    guard = timer = null;
    const old = player;
    player = null;
    ready = false;
    if (old && typeof old.destroy === "function") {
      try { old.destroy(); } catch (e) { /* emptying the box removes it */ }
    }
    if (box) box.innerHTML = "";
  }

  function fail() {
    drop();
    scriptP = null; // the next open tries again
    const a = document.createElement("a");
    a.className = "fight-video__link";
    a.href = "https://www.twitch.tv/videos/" + vid(opts.video) + "?t=" + Math.floor(opts.start) + "s";
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = "Watch on Twitch";
    box.appendChild(a);
    setState("failed");
  }

  function build() {
    const me = turn, T = window.Twitch.Player, from = Math.floor(opts.start);
    const slot = document.createElement("div");
    slot.id = "fight-video-embed";
    slot.style.cssText = "width:100%;height:100%";
    box.appendChild(slot);
    try {
      player = new T(slot.id, {
        video: "v" + vid(opts.video),
        time: Math.floor(from / 3600) + "h" + Math.floor(from / 60) % 60 + "m" + from % 60 + "s",
        parent: [location.hostname], width: "100%", height: "100%", muted: true, autoplay: true,
      });
    } catch (e) { fail(); return; }
    const on = (name, fn) => player.addEventListener(name, (e) => { if (me === turn) fn(e); });
    on(T.READY, () => {
      if (ready) return;
      ready = true;
      const f = box.querySelector("iframe");
      if (f && opts.label) f.title = opts.label;
      ownSeek = now();
      /* A second open or a seek while loading moved the start. */
      if (Math.floor(t) !== from) player.seek(t);
      if (!go) { player.pause(); setState("paused"); return; }
      if (state === "loading") watchLoad();
    });
    on(T.PLAY, () => { if (state !== "playing") { held = true; playing(); } });
    on(T.PLAYING, () => {
      held = false;
      if (want !== null) wantAt = now();
      playing();
    });
    on(T.PAUSE, () => { if (state === "playing") setState("paused"); });
    on(T.ENDED, () => { armed = false; if (state !== "ended") setState("ended"); });
    on(T.PLAYBACK_BLOCKED, () => { clearTimeout(guard); setState("paused"); });
    on(T.SEEK, (e) => {
      const to = e && e.position;
      if (now() - ownSeek < 1500 || typeof to !== "number") return;
      /* The viewer moved past the end on purpose: let the video run on. */
      if (to >= endOf(opts)) armed = false;
      aim(to);
      if (state === "ended") setState("paused");
      tell();
    });
  }

  function playing() {
    clearTimeout(guard);
    if (state !== "playing") setState("playing");
  }

  function open(node, o) {
    o = Object.assign({}, o, { start: Math.max(0, +o.start || 0) });
    if (player && node === box && vid(o.video) === vid(opts.video)) {
      opts = o;
      const f = box.querySelector("iframe");
      if (f && o.label) f.title = o.label;
      go = true;
      setState(state === "playing" ? "playing" : "loading");
      if (!ready) { aim(o.start); armed = o.start < endOf(o); tell(); return; }
      seek(o.start);
      play();
      if (state === "loading") watchLoad();
      return;
    }
    close();
    box = node;
    opts = o;
    box.innerHTML = "";
    go = true;
    raw = null;
    gap = 1000;
    aim(o.start);
    armed = o.start < endOf(o);
    if (!embeddable()) { fail(); return; }
    const me = turn;
    setState("loading");
    if (me !== turn) return;
    watchLoad();
    script().then(() => { if (me === turn) build(); }, () => { if (me === turn) fail(); });
  }

  function seek(to) {
    if (!opts || state === "failed" || !isFinite(to)) return;
    aim(+to);
    armed = t < endOf(opts);
    if (ready) {
      ownSeek = now();
      try { player.seek(t); } catch (e) { /* the next reading puts the clock right */ }
    }
    if (state === "ended") setState("paused");
    tell();
  }

  function play() {
    go = true;
    if (player && ready) player.play();
  }
  function pause() {
    go = false;
    if (player && ready) player.pause();
  }

  function close() {
    drop();
    box = opts = null;
    state = "";
  }

  document.addEventListener("visibilitychange", () => {
    if (!opts) return;
    run();
    if (state !== "loading") return;
    if (document.hidden) clearTimeout(guard);
    else watchLoad();
  });

  P.fightVideo = { open: open, seek: seek, play: play, pause: pause, close: close };
})();
