/* deslop stepper: what both parts of the page share. It talks to the stepper
   server the page came from, keeps the autosave going and starts the part the
   server asks for (stepper.js or boards.js). Plain JavaScript, no libraries. */
(function () {
  "use strict";

  var Samples = window.DeslopSamples;
  var el = Samples.el;
  var TOKEN = new URLSearchParams(location.search).get("t") || "";
  var PAGE_ID = randomId();
  var stages = {};

  function randomId() {
    var a = new Uint8Array(9);
    (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
  }

  function url(path) { return path + "?t=" + encodeURIComponent(TOKEN) + "&p=" + PAGE_ID; }

  function post(path, body) {
    return fetch(url(path), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) { return { ok: r.ok, status: r.status, data: data }; });
    });
  }

  function str(v) { return typeof v === "string" ? v : ""; }

  function arr(v) { return Array.isArray(v) ? v : []; }

  function focusSoon(id) {
    window.requestAnimationFrame(function () {
      var n = document.getElementById(id);
      if (n) { n.focus(); }
    });
  }

  function say(text) {
    var n = document.getElementById("bar-note");
    if (n) { n.textContent = text; }
  }

  function heading(text, sub) {
    return [el("h1", { id: "screen-title", tabindex: "-1", text: text }), sub ? el("p", { class: "lede", text: sub }) : null];
  }

  function field(id, labelText, input, hint) {
    input.id = id;
    var kids = [el("label", { for: id, class: "label", text: labelText })];
    if (hint) {
      kids.push(el("p", { class: "hint", id: id + "-hint", text: hint }));
      input.setAttribute("aria-describedby", id + "-hint");
    }
    kids.push(input);
    return el("div", { class: "field" }, kids);
  }

  // The steps in the header. `active` are the ones this page can show, `open` says which of them can
  // be gone to now; the ones before are done and the ones after come later.
  function renderSteps(steps, active, current, isDone, open, go) {
    var ol = document.getElementById("steps");
    ol.textContent = "";
    var first = steps.indexOf(active[0]);
    steps.forEach(function (name, i) {
      var id = name.toLowerCase();
      var here = active.indexOf(name) >= 0;
      var earlier = !here && i < first;
      var now = id === current;
      var cls = "step" + (now ? " is-current" : "") + (earlier || (here && isDone(id)) ? " is-done" : "") + (here || earlier ? "" : " is-later");
      var label = [el("span", { class: "num", text: String(i + 1) }), el("span", { class: "name", text: name }),
                   here ? null : el("span", { class: "vh", text: earlier ? " (done)" : " (comes later)" })];
      ol.appendChild(el("li", { class: cls, "aria-current": now ? "step" : null }, [
        here && !now && open(id) ? el("button", { type: "button", class: "step-link", onclick: function () { go(id); } }, label)
                                 : el("span", { class: "step-link" }, label)]));
    });
  }

  // Autosave: the answers go to the stepper at most once a second, so a closed tab or a
  // stopped stepper loses nothing; the next run starts where the owner stopped.
  //
  // With `opts` the stepper also keeps two tabs apart. Every save says which revision of the
  // answers it builds on, and carries this page's id and a count, so that the stepper does not take
  // one page's own saves for another tab's when they cross on the way. opts: {revision: the one
  // /data gave, after: the mark of the copy this page started from, kept(mark): keep the answers
  // and this mark in the tab, changed(text): somebody else saved first}.
  function autosave(body, opts) {
    var timer = 0;      // a save waiting to go out
    var sent = "";      // the last save the stepper has, as text
    var over = false;   // the answers were sent for good
    var revision = opts ? opts.revision : 0;
    var after = opts ? opts.after || null : null;
    var count = 0;

    function mark() { return { revision: revision, page: PAGE_ID, n: count, after: after }; }

    function signed(what) {  // the answers with what the stepper needs to tell the tabs apart
      if (!opts) { return what; }
      count += 1;
      return Object.assign({}, what, { revision: revision, save: { page: PAGE_ID, n: count, after: after } });
    }

    function answered(r) {  // what the stepper said to a save; true when another tab was first
      if (!opts) { return false; }
      if (r.ok && typeof r.data.revision === "number") {
        revision = Math.max(revision, r.data.revision);
        after = null;
        opts.kept(mark());
      }
      if (r.status !== 409 || over) { return false; }
      over = true;
      window.clearTimeout(timer);
      opts.changed(r.data.error);
      return true;
    }

    function settle() {  // what is on the page now needs no saving
      window.clearTimeout(timer);
      timer = 0;
      sent = JSON.stringify(body());
    }

    function send() {
      timer = 0;
      if (over) { return; }
      var now = body();
      var text = JSON.stringify(now);
      if (text === sent) { return; }
      sent = text;
      post("/draft", signed(now)).then(function (r) { if (!answered(r) && !r.ok) { sent = ""; } }).catch(function () {
        sent = "";
        say("This page has lost touch with Claude, so the last change is not saved. Ask Claude in the chat to open it again; the rest is kept.");
      });
    }

    window.setInterval(function () { if (!over) { post("/ping", {}).catch(function () {}); } }, 20000);
    window.addEventListener("pagehide", function () {
      if (over || !navigator.sendBeacon) { return; }
      window.clearTimeout(timer);
      timer = 0;
      var now = body();
      if (JSON.stringify(now) !== sent) { navigator.sendBeacon(url("/draft"), JSON.stringify(signed(now))); }  // the last change, not yet saved
      if (opts) { opts.kept(mark()); }
      navigator.sendBeacon(url("/closed"), "closed");
    });
    return {
      queue: function () { if (!over && !timer) { timer = window.setTimeout(send, 1000); } },
      settle: settle,
      mark: mark,
      signed: signed,
      answered: answered,
      stop: function () { over = true; window.clearTimeout(timer); }
    };
  }

  // A file dropped beside the box would open in this tab and close the page, so the whole page
  // refuses files; the box takes them itself. Dragged text still drops into the fields.
  function keepFilesOut(e) {
    var types = e.dataTransfer ? e.dataTransfer.types : [];
    if (Array.prototype.indexOf.call(types, "Files") < 0) { return; }
    e.preventDefault();
    if (e.type === "dragover" && !(e.target.closest && e.target.closest(".drop"))) { e.dataTransfer.dropEffect = "none"; }
  }

  function stop(why, title, text) {
    console.error(why);
    var main = document.getElementById("main");
    main.textContent = "";
    main.appendChild(el("h1", { text: title }));
    main.appendChild(el("p", { text: text }));
  }

  function lost(why) {
    stop(why, "This page has lost touch with Claude",
      "Go back to the chat and say so. Claude can open the page again or ask the questions there. What you have answered so far is kept.");
  }

  // The stepper answered, but with an error or with something this page cannot show.
  function unread(why) {
    stop(why, document.body.getAttribute("data-stage") === "boards" ? "The boards could not be read" : "The questions could not be read",
      "Something went wrong on this page. Go back to the chat and tell Claude. What you have answered so far is kept, and the page can be opened again once this is fixed.");
  }

  function start() {
    var inside = document.getElementById("deslop-data");  // the boards written as one file carry their own data
    function open(payload) {
      document.addEventListener("dragover", keepFilesOut);
      document.addEventListener("drop", keepFilesOut);
      stages[payload.stage](payload);
    }
    if (inside) {
      Promise.resolve(inside.textContent).then(JSON.parse).then(open).catch(unread);
      return;
    }
    fetch(url("/data")).then(function (r) {
      if (r.status === 403 || r.status === 410) { lost(r.status); return null; }  // an address from an earlier run, or one that has ended
      if (!r.ok) { throw new Error("/data answered " + r.status); }
      return r.json().then(open);
    }, lost).catch(unread);
  }

  window.DeslopPage = { token: TOKEN, url: url, post: post, str: str, arr: arr, focusSoon: focusSoon, say: say, heading: heading,
                        field: field, renderSteps: renderSteps, autosave: autosave,
                        stage: function (name, run) { stages[name] = run; } };

  // After the other scripts, which put their stage in `stages`: they are deferred, so the page is
  // "interactive" while they are still on their way, and only DOMContentLoaded waits for them.
  if (document.readyState === "complete") { start(); } else { document.addEventListener("DOMContentLoaded", start); }
}());
