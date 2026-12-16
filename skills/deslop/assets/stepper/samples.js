/* deslop stepper: the drawn samples and the motion demos, used by every screen.
   Plain JavaScript, no libraries, no pictures, nothing loaded from elsewhere.
   The other page scripts reach it as window.DeslopSamples. */
(function () {
  "use strict";

  // asked each time, because the owner can change the setting while the page is open
  var motionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  function reduced() { return !!(motionQuery && motionQuery.matches); }

  function onMotionChange(act) {
    if (!motionQuery) { return; }
    if (motionQuery.addEventListener) { motionQuery.addEventListener("change", act); }
    else if (motionQuery.addListener) { motionQuery.addListener(act); }
  }

  function el(tag, props, kids) {
    var n = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) {
      var v = props[k];
      if (v === undefined || v === null || v === false) { return; }
      if (k === "class") { n.className = v; }
      else if (k === "text") { n.textContent = v; }
      else if (k === "value") { n.value = v; }
      else if (k === "checked") { n.checked = !!v; }
      else if (k.slice(0, 2) === "on") { n.addEventListener(k.slice(2), v); }
      else { n.setAttribute(k, v === true ? "" : v); }
    });
    (kids || []).forEach(function (c) {
      if (c !== null && c !== undefined && c !== false) {
        n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
      }
    });
    return n;
  }

  // Every renderer value in the bank has an entry here, under its group, and a
  // .r-<group>-<value> rule in stepper.css. `words` holds what the samples are
  // set in: {name, line}, the owner's name and their one line.
  var DRAW = {
    specimen: { "serif-caps": specimen, "sans-lower": specimen, "condensed-bold": specimen, "hand": handSpecimen },
    swatch: { "kraft": pieces(2), "black-gold": pieces(1), "newsprint": pieces(4), "confetti": pieces(0) },
    wire: { "collage": pieces(5), "single": pieces(1), "big-small": pieces(2), "columns": pieces(3) },
    motion: { "none": cardDemo, "fade": cardDemo, "slide-stagger": cardDemo, "spring": cardDemo,
              "scroll-linked": scrollDemo, "hover-detail": hoverDemo, "page-transition": pagesDemo,
              "cinematic-intro": introDemo },
    words: { "line": wordsLine }
  };
  var DRAW_CLASS = { specimen: "spec", swatch: "sw", wire: "wf", motion: "demo", words: "wl" };

  function draw(group, value, option, words) {
    var make = (DRAW[group] || {})[value];
    if (!make) { group = "words"; value = "line"; make = wordsLine; }
    var box = el("span", { class: DRAW_CLASS[group] + " r-" + group + " r-" + group + "-" + value,
                           "aria-hidden": group === "words" ? null : "true" });
    make(box, option, words || { name: "Your name", line: "" });
    return box;
  }

  function pieces(n) {
    return function (box) { for (var i = 0; i < n; i += 1) { box.appendChild(el("i")); } };
  }

  function specimen(box, option, words) { box.appendChild(el("span", { class: "t", text: words.name })); }

  function handSpecimen(box, option, words) {
    var t = el("span", { class: "t" });
    Array.prototype.forEach.call(words.name, function (ch) { t.appendChild(el("span", { class: "ch", text: ch })); });
    box.appendChild(t);
  }

  function wordsLine(box, option) { box.appendChild(el("span", { class: "wl-text", text: option.label })); }

  function bars(n) {
    var out = [];
    for (var i = 0; i < n; i += 1) { out.push(el("i")); }
    return out;
  }

  function cardDemo(box) { box.appendChild(el("span", { class: "stage" }, [el("span", { class: "card" }, bars(3))])); }

  function hoverDemo(box) {
    box.appendChild(el("span", { class: "stage" }, [el("span", { class: "card" }, bars(3).concat([el("span", { class: "cap", text: "Caption" })]))]));
  }

  function scrollDemo(box) {
    box.appendChild(el("span", { class: "stage" }, [
      el("span", { class: "far" }, [el("i"), el("i"), el("i")]),
      el("span", { class: "page" }, bars(6)),
      el("span", { class: "near" }, [el("i"), el("i")])
    ]));
  }

  function pagesDemo(box) {
    box.appendChild(el("span", { class: "stage" }, [
      el("span", { class: "pg pg-a" }, [el("span", { class: "card" }, bars(3))]),
      el("span", { class: "pg pg-b" }, [el("span", { class: "card card-b" }, bars(2))])
    ]));
  }

  function introDemo(box, option, words) {
    box.appendChild(el("span", { class: "stage" }, [
      el("span", { class: "card" }, bars(3)),
      el("span", { class: "scene" }, [el("span", { class: "title", text: words.name })])
    ]));
  }

  function playDemos(scope) {
    if (!scope) { return; }
    Array.prototype.forEach.call(scope.querySelectorAll(".demo"), function (d) {
      d.classList.add("live");
      d.classList.remove("play");
      void d.offsetWidth; // restart the animation
      d.classList.add("play");
      if (d.classList.contains("r-motion-hover-detail")) {
        window.clearTimeout(d.hoverTimer); // a replay restarts the pointer demo instead of being cut short
        d.classList.add("hovering");
        d.hoverTimer = window.setTimeout(function () { d.classList.remove("hovering"); }, 1800);
      }
    });
  }

  // Lettering that does not fit on one line at a size one can read goes on to several, and shrinks until it fits.
  function fitSpecimens() {
    Array.prototype.forEach.call(document.querySelectorAll(".spec .t"), function (t) {
      var box = t.parentNode;
      function shrink(least) {
        var size = parseFloat(window.getComputedStyle(t).fontSize) || 16;
        function over() { return t.scrollWidth > box.clientWidth - 16 || t.offsetHeight > box.clientHeight - 12; }
        while (size > least && over()) { size -= size > 30 ? 2 : 1; t.style.fontSize = size + "px"; }
        return !over();
      }
      t.style.fontSize = "";
      t.classList.remove("is-long");
      if (shrink(12)) { return; }
      t.style.fontSize = "";
      t.classList.add("is-long");
      shrink(7);
    });
  }

  window.DeslopSamples = { el: el, draw: draw, play: playDemos, fit: fitSpecimens, reduced: reduced,
                           onMotionChange: onMotionChange };
}());
