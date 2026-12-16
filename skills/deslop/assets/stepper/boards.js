/* deslop stepper, second part: Moodboards and Direction. Plain JavaScript, no
   libraries. The only things it loads from elsewhere are the fonts the boards
   show, from the addresses the stepper server lists; everything else stays here. */
(function () {
  "use strict";

  var Samples = window.DeslopSamples;
  var Page = window.DeslopPage;
  var el = Samples.el;
  var arr = Page.arr;
  var reduced = Samples.reduced;
  var focusSoon = Page.focusSoon;
  var say = Page.say;

  // what stands in for a font of each kind until it loads, or when it cannot
  var STACKS = {
    serif: 'Georgia, "Times New Roman", serif',
    sans: 'system-ui, -apple-system, "Segoe UI", Arial, sans-serif',
    mono: '"Courier New", Courier, monospace',
    display: '"Arial Black", Impact, system-ui, sans-serif'
  };
  var FONT_WAIT = 8000;  // a font service that has not answered by then counts as out of reach
  var STOPPED = "This page has lost touch with Claude. Tell Claude, and your choices can be taken in the chat.";

  var P = null;        // the payload from /data
  var S = null;        // the owner's reactions to the boards on show
  var V = null;        // the direction, once there is one
  var ask = null;      // a question that comes before the next step, on a screen of its own
  var QUESTIONS = ["ask", "new", "keep"];  // which giveaways stay; new boards or the closest fit; what stays on new boards
  var screen = "moodboards";
  var sent = false;
  var busy = false;
  var asked = false;   // Next was pressed while a warning had no answer
  var saver = null;
  var fonts = {};      // type option id to {missing: [family], wait: promise}

  // -------------------------------------------------------------- state

  function pick(from, board, axis) { return (from[board] || {})[axis] || ""; }

  function put(into, board, axis, value) {
    if (!into[board]) { into[board] = {}; }
    if (value) { into[board][axis] = value; } else { delete into[board][axis]; }
  }

  function board(id) { return P.boards.filter(function (b) { return b.id === id; })[0]; }

  function carriedAxes() {
    var first = P.boards[0].parts;
    return Object.keys(first).filter(function (ax) { return first[ax].carried; });
  }

  function openAxes() {  // the parts that differ between the boards
    var out = [];
    P.boards.forEach(function (b) {
      Object.keys(b.parts).forEach(function (ax) { if (!b.parts[ax].carried && out.indexOf(ax) < 0) { out.push(ax); } });
    });
    return out;
  }

  function freshState() {
    var s = { favourite: "", reactions: {}, answers: {}, notes: "", use: {}, closest: false };  // use: the parts to swap in, axis to board
    carriedAxes().forEach(function (ax) {  // liked in the first round, so it starts as liked
      P.boards.forEach(function (b) {
        put(s.reactions, b.id, ax, "like");
        if (b.parts[ax].warnings.length) { put(s.answers, b.id, ax, "keep"); }
      });
    });
    return s;
  }

  function restored(p) {
    return { favourite: p.favourite || "", reactions: p.reactions || {}, answers: p.warning_answers || {}, notes: p.notes || "",
             use: p.use || {}, closest: !!p.closest };
  }

  function draft() {
    return { round: P.round, favourite: S.favourite, reactions: S.reactions, warning_answers: S.answers, notes: S.notes, use: S.use, closest: S.closest,
             step: screen === "direction" ? "direction" : "moodboards" };
  }

  // a part carried over is the same one on every board, so one answer counts for all of them
  function boardsWith(id, axis) {
    return board(id).parts[axis].carried ? P.boards.map(function (b) { return b.id; }) : [id];
  }

  function react(id, axis, value) {
    boardsWith(id, axis).forEach(function (b) {
      var next = pick(S.reactions, b, axis) === value ? "" : value;
      put(S.reactions, b, axis, next);
      if (!board(b).parts[axis].warnings.length) { return; }
      if (next === "dislike") { put(S.answers, b, axis, "leave"); }
      else if (pick(S.answers, b, axis) === "leave") { put(S.answers, b, axis, ""); }
    });
    changed();
  }

  function answer(id, axis, value) {
    boardsWith(id, axis).forEach(function (b) {
      var next = pick(S.answers, b, axis) === value ? "" : value;
      put(S.answers, b, axis, next);
      if (next) { put(S.reactions, b, axis, next === "keep" ? "like" : "dislike"); }
      else if (value === "leave") { put(S.reactions, b, axis, ""); }
    });
    changed();
  }

  // a giveaway on the favourite, or on a part that was liked, could end up on the site: it needs a yes or a no
  function unanswered(id, axis) {
    var part = board(id).parts[axis];
    var r = pick(S.reactions, id, axis);
    return !!(part && part.warnings.length && r !== "dislike" && !pick(S.answers, id, axis) && (r === "like" || S.favourite === id));
  }

  function openWarnings() {
    var out = [];
    P.boards.forEach(function (b) {
      Object.keys(b.parts).forEach(function (ax) { if (unanswered(b.id, ax)) { out.push({ board: b.id, axis: ax }); } });
    });
    return out;
  }

  function changed() {
    if (V) { V = null; renderSteps(); }  // the direction was made from other reactions, so it has to be made again
    S.use = {};
    S.closest = false;
    saver.queue();
    refresh();
    say("");
  }

  // the buttons follow the state in place, so nothing on the page jumps or starts again
  function refresh() {
    if (P.fixed) { return; }  // nothing to press on the page written as a file
    Array.prototype.forEach.call(document.querySelectorAll("[data-value]"), function (n) {
      var from = n.getAttribute("data-set") === "answers" ? S.answers : S.reactions;
      var on = pick(from, n.getAttribute("data-board"), n.getAttribute("data-axis")) === n.getAttribute("data-value");
      n.setAttribute("aria-pressed", on ? "true" : "false");
    });
    Array.prototype.forEach.call(document.querySelectorAll(".warning"), function (n) {
      var open = unanswered(n.getAttribute("data-board"), n.getAttribute("data-axis"));
      n.classList.toggle("is-open", open);
      n.classList.toggle("is-asked", open && asked);
      n.querySelector(".warning-open").hidden = !open;
    });
    P.boards.forEach(function (b) {
      var n = document.getElementById("fav-open-" + b.id);
      if (!n) { return; }
      var names = Object.keys(b.parts).filter(function (ax) { return S.favourite === b.id && unanswered(b.id, ax); })
        .map(function (ax) { return b.parts[ax].name; });
      n.hidden = !names.length;
      n.textContent = names.length ? "Answer the warning on " + names.join(" and ") + " before you go on." : "";
    });
  }

  // -------------------------------------------------------------- fonts

  function stack(face) { return (face.family ? '"' + face.family + '", ' : "") + (STACKS[face["class"]] || STACKS.sans); }

  function setFace(node, face) {
    if (!face) { return; }
    node.style.fontFamily = stack(face);
    node.style.fontWeight = face.weight;
  }

  function within(promise, ms) {
    return Promise.race([promise, new Promise(function (done, fail) { window.setTimeout(fail, ms); })]);
  }

  function stylesheet(address) {
    return new Promise(function (done) {
      document.head.appendChild(el("link", { rel: "stylesheet", href: address, crossorigin: "anonymous", referrerpolicy: "no-referrer",
                                             onload: done, onerror: done }));
    });
  }

  function loadFonts(part) {
    if (!part || fonts[part.id]) { return; }
    var state = fonts[part.id] = { missing: [] };
    var faces = [part.fonts.heading, part.fonts.body].filter(function (f) { return f.family; });
    within(Promise.all(part.css.map(stylesheet)), FONT_WAIT).catch(function () {}).then(function () {
      return Promise.all(faces.map(function (f) {
        return within(document.fonts.load(f.weight + ' 20px "' + f.family + '"'), FONT_WAIT)
          .then(function (got) { return got.length ? "" : f.family; }, function () { return f.family; });
      }));
    }).then(function (missing) {
      state.missing = missing.filter(function (f, i) { return f && missing.indexOf(f) === i; });
      Array.prototype.forEach.call(document.querySelectorAll(".font-note"), function (n) {
        if (n.getAttribute("data-type") === part.id) { fontNote(n, part.id); }
      });
    });
  }

  function fontNote(n, id) {
    var missing = fonts[id] ? fonts[id].missing : [];
    n.hidden = !missing.length;
    n.textContent = missing.length ? missing.join(" and ") + " could not be loaded, so a similar font from your computer stands in." : "";
  }

  // ------------------------------------------------------------ samples

  function paint(node, look) {
    var names = { background: "--bg", text: "--tx", muted: "--mu", accent: "--ac", on_accent: "--oa", surface: "--su", tint: "--ti", tone: "--to", deep: "--de", second: "--a2" };
    Object.keys(names).forEach(function (k) { node.style.setProperty(names[k], look[k]); });
    return node;
  }

  function surfaceClass(part) { return part && part.drawing ? " surf-" + part.drawing : ""; }

  // the larger corner for panels, the smaller one for buttons and pictures
  function round(node, part) {
    if (part && part.radius) {
      node.style.setProperty("--r", part.radius + "px");
      node.style.setProperty("--rs", (part.radius_small || part.radius) + "px");
    }
    return node;
  }

  // the owner's own fonts, when the boards leave the type alone
  function ownFonts() {
    var own = arr(P.stays.filter(function (s) { return s.axis === "type"; }).map(function (s) { return arr(s.fonts); })[0]);
    return own.length ? { heading: { family: own[0], weight: 700 }, body: { family: own[1] || own[0], weight: 400 } } : {};
  }

  // What stands for the pictures of each kind; anything not named here is a photograph.
  var PICTURES = { "diagrams-of-real-work": "diagram", "charts-of-real-figures": "chart", "real-screens": "screen", "drawn-illustration": "drawing",
                   "measured-drawings": "measured", "real-maps": "map", "collage": "collage", "two-colour-photographs": "duo" };
  // the arrangement when the boards leave the layout alone
  var PLAIN_PAGE = [["nav", 0, 0, 12, 1], ["title", 0, 2, 7, 3], ["text", 0, 5, 7, 4], ["image", 8, 2, 4, 7], ["footer", 0, 10, 12, 1]]
    .map(function (b) { return { role: b[0], x: b[1], y: b[2], w: b[3], h: b[4] }; });
  var TILE_ROWS = 17;  // the top of the page is enough to tell one layout from another

  // The size that lets a heading fill its box, in a tile `wide` pixels across, and then grows and shrinks with the tile.
  function fitHeading(node, text, box, wide) {
    var room = wide * box.w / 12;
    var longest = Math.max.apply(null, text.split(/\s+/).map(function (w) { return w.length; }));
    var size = Math.min(Math.sqrt(room * Math.max(90, box.h * 30) * wide / 340 / (0.62 * text.length)), room / (0.62 * longest), wide / 7);
    node.style.fontSize = Math.max(15, size) + "px";
    node.style.fontSize = "max(15px, " + size / wide * 100 + "cqw)";
  }

  // The top of the board's own page: the owner's words, a picture and the button where its layout puts them, in its
  // fonts and colours, with its lines, boxes and corners. A sample, not a page.
  function tile(parts, look, shape) {
    var words = P.sample;
    var type = parts.type ? parts.type.fonts : ownFonts();
    var kind = parts.imagery ? parts.imagery.id.replace(/^imagery\./, "") : "";
    var wire = (parts.layout ? parts.layout.wire : PLAIN_PAGE).filter(function (b) { return b.y < TILE_ROWS; })
      .sort(function (a, b) { return a.y - b.y || a.x - b.x; });
    var has = function (role) { return wire.some(function (b) { return b.role === role; }); };
    var titles = wire.filter(function (b) { return b.role === "title"; });
    var main = titles.filter(function (b) { return b.y < 8; }).sort(function (a, b) { return b.w - a.w; })[0] || titles[0];
    if (!main) {  // a layout drawn without a heading still opens with the owner's words
      main = { role: "title", x: 0, y: 1, w: 12, h: 1 };
      wire = [main].concat(wire.map(function (b) { return b.y < 1 ? b : { role: b.role, x: b.x, y: b.y + 1, w: b.w, h: b.h }; }))
        .filter(function (b) { return b.y < TILE_ROWS; }).sort(function (a, b) { return a.y - b.y || a.x - b.x; });
    }
    var read = wire.filter(function (b) { return b.role === "text" && b.w >= 5 && b.y < 8; })[0];  // narrower or lower, and the paragraph goes under the heading
    var count = {};
    var button = function () { return el("div", { class: "tile-foot" }, [el("span", { class: "s-btn", text: words.action })]); };
    var about = function () { return el("div", {}, [el("div", { class: "s-panel" }, [words.paragraph ? el("p", { class: "tile-text", text: words.paragraph }) : el("div", { class: "t-lines" })]), has("action") ? null : button()]); };
    var inner = words.sections.length > 3 ? words.sections.slice(1) : words.sections;  // the first one is the first screen itself
    var section = function (n) { return inner.length ? inner[n % inner.length] : words.name; };
    var fill = {
      nav: function () { return el("div", { class: "tile-top" }, [face(el("span", { class: "tile-name", text: words.name })),
        el("div", { class: "tile-nav" }, inner.slice(0, 3).map(function (t) { return el("span", { text: t }); }))]); },
      title: function (n, b) {
        if (b !== main && b.w < 4) { return el("div", { class: "t-cell is-first" }); }  // too narrow for a word
        if (b !== main) { return face(el("p", { class: "tile-sub", text: section(n) })); }
        var h = face(el("p", { class: "tile-head", text: words.headline }));
        fitHeading(h, words.headline, b, shape === "big" ? 640 : 340);
        return read ? h : el("div", {}, [h, about()]);
      },
      text: function (n, b) { return b === read ? about() : el("div", { class: "t-lines" }); },
      image: function () { return kind === "type-only" ? null : el("div", { class: "s-pic pic-" + (PICTURES[kind] || "photo") }); },
      list: function () { return el("div", { class: "t-list" }, inner.slice(0, 6).map(function (t) { return el("p", { text: t }); })); },
      row: function (n) { return el("div", { class: "t-row" }, [face(el("span", { text: section(n) })), el("i")]); },
      cell: function (n) { return el("div", { class: "t-cell" + (n % 3 ? "" : " is-first") }); },
      rule: function () { return el("div", { class: "t-rule" }); },
      aside: function () { return el("div", { class: "t-lines is-small" }); },
      action: function (n) { return n ? null : button(); },
      contact: function () { return has("action") ? el("div", { class: "t-lines is-small" }) : button(); },
      caption: function () { return el("div", { class: "t-cap" }); },
      footer: function () { return el("div", { class: "t-foot", text: words.name }); }
    };
    function face(node) { setFace(node, type.heading); return node; }
    var page = el("div", { class: "s-page" }, [el("div", { class: "tile-clip" }, [el("div", { class: "tile-grid" }, wire.map(function (b) {
      var n = count[b.role] = (count[b.role] || 0) + 1;
      var cell = el("div", { class: "t-box t-" + b.role + "-box" }, [(fill[b.role] || fill.text)(n - 1, b)]);
      cell.style.gridColumn = (Math.floor(b.x) + 1) + " / span " + Math.max(1, Math.round(b.w));
      cell.style.gridRow = (Math.floor(b.y) + 1) + " / span " + Math.max(1, Math.round(Math.min(b.h, TILE_ROWS - b.y)));
      return cell;
    }))]), look.blocks.length ? el("div", { class: "blocks" }, look.blocks.map(function (b) {
      var n = el("i");
      n.style.backgroundColor = b[0];
      return n;
    })) : null]);
    var box = paint(el("div", { class: "tile" + (shape ? " is-" + shape : "") + surfaceClass(parts.surface), role: "img",
                                "aria-label": "A sample in these fonts, colours and layout: " + words.headline }, [page]), look);
    if (type.body) { box.style.fontFamily = stack(type.body); }
    return round(box, parts.surface);
  }

  function typeSample(part) {
    var h = part.fonts.heading;
    var b = part.fonts.body;
    var one = el("p", { class: "face-h", text: h.family || "Aa" });
    var two = el("p", { class: "face-b", text: (b.family && b.family !== h.family ? b.family + " " : "") + "ABCDEFG abcdefg 0123456789" });
    setFace(one, h);
    setFace(two, b);
    var note = el("p", { class: "font-note", "data-type": part.id, role: "status" });
    fontNote(note, part.id);
    return el("div", { class: "faces" }, [one, two, note]);
  }

  function paletteSample(part) {
    var pair = null;
    if (part.pair) {
      pair = el("p", { class: "pair-sample", text: "How text looks on this colour" });
      pair.style.color = part.pair[0];
      pair.style.backgroundColor = part.pair[1];
    }
    return el("div", {}, [
      part.example ? el("p", { class: "example", text: part.colours_from }) : null,
      el("ul", { class: "swatches" }, part.colours.map(function (c) {
        var dot = el("span", { class: "swatch" });
        dot.style.backgroundColor = c.hex;
        return el("li", {}, [dot, el("span", { class: "swatch-name", text: c.name }), el("span", { class: "swatch-hex", text: c.hex })]);
      })),
      pair
    ]);
  }

  function layoutSample(part) {
    var tall = Math.max.apply(null, part.wire.map(function (b) { return b.y + b.h; }));
    return el("div", { class: "wire", "aria-hidden": "true" }, [el("div", { class: "wire-page" }, part.wire.map(function (b) {
      var n = el("i", { class: "w-" + b.role });
      n.style.left = b.x / 12 * 100 + "%";
      n.style.width = b.w / 12 * 100 + "%";
      n.style.top = b.y / tall * 100 + "%";
      n.style.height = b.h / tall * 100 + "%";
      return n;
    }))]);
  }

  function surfaceSample(part) {
    return round(el("div", { class: "edges" + surfaceClass(part), "aria-hidden": "true" }, [el("div", { class: "s-page" }, [
      el("i", { class: "s-head" }), el("div", { class: "s-panel" }, [el("i"), el("i")]), el("i", { class: "s-pic" }), el("i", { class: "s-btn" })
    ])]), part);
  }

  function motionSample(part) {
    var demo = Samples.draw("motion", part.kind, { label: "" }, { name: P.sample.name, line: P.sample.headline });
    demo.classList.add("m-" + part.id.replace(/^motion\./, ""));
    var box = el("div", { class: "moving" }, [demo]);
    if (part.kind !== "none") {
      box.appendChild(el("button", { type: "button", class: "btn btn-small", text: "Play", "aria-label": "Play the movement: " + part.label,
                                     onclick: function () { Samples.play(box); } }));
      whenSeen(demo, function () { if (!reduced()) { Samples.play(box); } });
    }
    return box;
  }

  function whenSeen(node, act) {
    if (!window.IntersectionObserver) { return; }
    var watch = new IntersectionObserver(function (all) {
      if (all.some(function (e) { return e.isIntersecting; })) { watch.disconnect(); act(); }
    }, { threshold: 0.8 });
    watch.observe(node);
  }

  var SAMPLES = { type: typeSample, palette: paletteSample, layout: layoutSample, surface: surfaceSample, motion: motionSample };

  function sampleFor(part, look) {
    var n = SAMPLES[part.axis] ? SAMPLES[part.axis](part) : null;
    return n ? paint(el("div", { class: "sample sample-" + part.axis }, [n]), look) : null;
  }

  // --------------------------------------------------------- references

  function webAddress(u) { return /^https?:\/\//i.test(u || "") ? u : ""; }

  function pictureAddress(f) { return P.fixed ? f : Page.url("/" + f); }

  function outLink(address, kids, label) {
    return el("a", { href: address, target: "_blank", rel: "noopener noreferrer", "aria-label": label || null }, kids);
  }

  function refRow(r) {
    var address = webAddress(r.url) || (r.picture ? pictureAddress(r.picture) : "");
    var thumb = r.picture ? el("img", { class: "ref-pic", src: pictureAddress(r.picture), alt: "" }) : el("span", { class: "ref-pic is-link", text: "Link" });
    return el("li", { class: "ref" }, [thumb, el("div", { class: "ref-text" }, [
      el("p", { class: "ref-title" }, ["Reference " + r.number + ": ", address ? outLink(address, [r.title]) : r.title]),
      r.note ? el("p", { class: "ref-note", text: r.note }) : null
    ])]);
  }

  function sourceLine(part) {
    var kids = [part.source];
    part.source_refs.forEach(function (id) {
      var r = P.references.filter(function (x) { return x.id === id; })[0];
      var address = r ? webAddress(r.url) || (r.picture ? pictureAddress(r.picture) : "") : "";
      if (address) { kids.push(" ("); kids.push(outLink(address, ["open it"], "Open reference " + r.number)); kids.push(")"); }
    });
    return el("p", { class: "from" }, kids);
  }

  // ------------------------------------------------------------- boards

  function toggle(set, id, axis, value, text, label, act) {
    return el("button", { type: "button", class: "btn btn-small toggle is-" + value, id: value + "-" + id + "-" + axis, text: text, "aria-label": label,
                          "aria-pressed": "false", "data-set": set, "data-board": id, "data-axis": axis, "data-value": value,
                          onclick: function () { act(id, axis, value); } });
  }

  function warningBox(id, part, where) {
    return el("div", { class: "warning", "data-board": id, "data-axis": part.axis }, part.warnings.map(function (w) {
      return el("p", { class: "warning-text", text: w });
    }).concat(P.fixed ? [el("p", { class: "warning-text", text: "Tell Claude whether to keep it anyway or leave it out." })] : [
      el("div", { class: "acts" }, [
        toggle("answers", id, part.axis, "keep", "Keep it anyway", "Keep it anyway: " + where, answer),
        toggle("answers", id, part.axis, "leave", "Leave it out", "Leave it out: " + where, answer)
      ]),
      el("p", { class: "warning-open", hidden: true, text: "This needs an answer before you can go on." })
    ]));
  }

  function partBox(b, part, carried) {
    var where = part.name + (carried ? "" : " on board " + b.id);
    var sample = sampleFor(part, b.look);
    var title = "part-" + b.id + "-" + part.axis;
    var kids = [
      el("h3", { class: "part-name", id: title, text: part.name }),
      sample,
      el("p", { class: "part-label", text: part.label }),
      part.line ? el("p", { class: "part-line", text: part.line }) : null,
      part.does ? el("p", { class: "part-line", text: part.does }) : null,
      part.source ? sourceLine(part) : null,
      part.seen ? el("p", { class: "seen", text: "You have seen this one. Nothing else that fits is left." }) : null,
      part.warnings.length ? warningBox(b.id, part, where) : null,
      P.fixed || part.none ? null : el("div", { class: "acts acts-react" }, [
        toggle("reactions", b.id, part.axis, "like", "Like", "Like: " + where, react),
        toggle("reactions", b.id, part.axis, "dislike", "Not for me", "Not for me: " + where, react)
      ])
    ];
    return el("section", { class: "part part-" + part.axis, "aria-labelledby": title }, kids);
  }

  var ORIGIN_TEXT = {
    wildcard: "Drawn to be unlike the other two, in case you like the surprise.",
    pool: "No part of this one comes from a reference of yours.",
    around: "The new parts of this one come from our library."  // the parts kept from the first set may be yours
  };

  function originText(b) {
    return ORIGIN_TEXT[b.origin === "wildcard" ? "wildcard" : carriedAxes().length ? "around" : "pool"];
  }

  function boardBox(b, axes) {
    loadFonts(b.parts.type);
    var box = el("section", { class: "board", "aria-labelledby": "board-" + b.id }, [
      el("header", { class: "board-head" }, [el("span", { class: "letter", text: b.id }),
        el("h2", { id: "board-" + b.id }, [el("span", { class: "vh", text: "Board " + b.id + ": " }), b.label,
          b.parts.layout && !b.parts.layout.carried ? el("span", { class: "board-sub", text: b.parts.layout.label }) : null])]),
      el("div", { class: "board-tile" }, [tile(b.parts, b.look, ""),
        b.refs.length ? el("ul", { class: "refs" }, b.refs.map(refRow)) : el("p", { class: "hint", text: originText(b) })])
    ].concat(axes.map(function (ax) { return b.parts[ax] ? partBox(b, b.parts[ax]) : el("div", { class: "part" }); })));
    box.style.gridRow = "span " + (axes.length + 2);
    return box;
  }

  function staysLine(s) {
    if (arr(s.css).length) { loadFonts({ id: "own", fonts: ownFonts(), css: s.css }); }
    var late = s.axis === "type" ? el("span", { class: "font-note", "data-type": "own", role: "status" }) : null;
    if (late) { fontNote(late, "own"); }
    return el("li", {}, [s.text].concat(arr(s.colours).map(function (c) {
      var dot = el("span", { class: "dot", "aria-label": c, role: "img" });
      dot.style.backgroundColor = c;
      return dot;
    })).concat(s.note ? [el("span", { class: "stays-note", text: s.note })] : [], late ? [late] : []));
  }

  function screenBoards(main) {
    var second = P.round === 2;
    var axes = openAxes();
    var carried = carriedAxes();
    var intro = P.fixed ? "Samples, not finished pages. Look at each part, then tell Claude in the chat what you like and what is not for you, such as \"A, colour: like\"."
      : second ? (P.why_new || "These take the place of the first three.") + " It is the last set: the plan for your site comes next."
      : "Samples, not finished pages. Say what you like and what is not for you, part by part, then choose the board that is closest.";
    main.appendChild(el("section", { class: "screen" }, Page.heading(second ? "Three new looks to choose from" : "Three looks to choose from", intro).concat([
      P.boards_changed ? el("p", { class: "notice", role: "status", text: "The boards were drawn again since you stopped, so your earlier reactions no longer fit them." }) : null,
      P.stays.length || arr(P.missing).length ? el("ul", { class: "stays" }, P.stays.map(staysLine).concat(arr(P.missing).map(function (m) { return el("li", { text: m }); }))) : null,
      giveWay(P.gave_way),
      axes.indexOf("layout") >= 0 ? el("p", { class: "hint legend", text: "In the layout drawings a solid bar is a heading, thin lines are text and a filled block is a picture." }) : null
    ])));
    main.appendChild(el("div", { class: "boards" }, P.boards.map(function (b) { return boardBox(b, axes); })));
    if (carried.length) {
      main.appendChild(el("section", { class: "block", "aria-labelledby": "carried-title" }, [
        el("h2", { id: "carried-title", text: "Kept from the first set" }),
        el("p", { class: "hint", text: "These are the same on all three boards. " +
          (P.fixed ? "Tell Claude if you have changed your mind about one." : "Turn one down here if you have changed your mind.") }),
        el("div", { class: "kept-parts cols-" + carried.length }, carried.map(function (ax) { return partBox(P.boards[0], P.boards[0].parts[ax], true); }))
      ]));
    }
    if (!P.fixed) { main.appendChild(choiceBlock()); }
    refresh();
  }

  // the liked parts that made way for others, so none goes missing without a word
  function giveWay(said) {
    return arr(said).length ? el("div", { class: "notice" }, said.map(function (t) { return el("p", { text: t }); })) : null;
  }

  function choiceBlock() {
    var options = P.boards.map(function (b) { return favourite(b.id, "Board " + b.id, b.parts.layout && !b.parts.layout.carried ? b.parts.layout.label : b.label, b); });
    if (P.round === 1) { options.push(favourite("none", "None of these", "Claude draws three new ones around the parts you liked.")); }
    return el("section", { class: "block choose" }, [
      el("fieldset", { class: "favourites" }, [
        el("legend", {}, [el("h2", { text: "Which board is closest?" })]),
        el("p", { class: "hint", text: "It is the starting point. Parts you liked on the others can take the place of its own." }),
        el("div", { class: "fav-list" + (options.length === 3 ? " is-three" : "") }, options)
      ]),
      Page.field("notes", "Anything to add, in your own words?", notesBox(), "What is missing, what is wrong, what you hoped to see.")
    ]);
  }

  function favourite(id, title, sub, b) {
    var drawn = b && b.parts.layout;  // a small drawing of the board: with fonts locked, letters would be the same on all three
    var chip = el("span", { class: "fav-chip" + (b ? "" : " is-new") + (drawn ? " is-drawn" : ""), "aria-hidden": "true", text: drawn ? "" : b ? "Aa" : "New" });
    if (b) { paint(chip, b.look); }
    if (drawn) { chip.appendChild(layoutSample(b.parts.layout)); }
    else if (b && b.parts.type) { setFace(chip, b.parts.type.fonts.heading); }
    return el("div", { class: "choice" }, [
      el("input", { type: "radio", class: "vh", name: "favourite", id: "fav-" + id, value: id, checked: S.favourite === id,
                    onchange: function () { S.favourite = id; changed(); } }),
      el("label", { for: "fav-" + id, class: "choice-label fav-label" }, [chip, el("span", {}, [
        el("span", { class: "choice-title", text: title }), el("span", { class: "choice-sub", text: sub }),
        b ? el("span", { class: "fav-open", id: "fav-open-" + id, hidden: true }) : null])])
    ]);
  }

  function notesBox() {
    var n = el("textarea", { class: "input", rows: "5", oninput: function (e) { S.notes = e.target.value; saver.queue(); } });
    n.value = S.notes;
    return n;
  }

  // ------------------------------------------- which giveaways stay

  function screenAsk(main) {
    var chosen = [];
    var boxes = ask.ask_overrides.map(function (a) {
      var id = "stay-" + a.axis;
      var shown = board(a.board);
      return el("li", { class: "stay" }, [
        sampleFor(shown.parts[a.axis], shown.look),
        el("input", { type: "checkbox", id: id, onchange: function (e) {
          if (e.target.checked) { chosen.push(a.axis); } else { chosen.splice(chosen.indexOf(a.axis), 1); }
          Array.prototype.forEach.call(document.querySelectorAll(".stay input"), function (n) {
            n.disabled = !n.checked && chosen.length >= ask.keep;
          });
          say(chosen.length >= ask.keep ? "That is two. Take one off to choose another." : "");
        } }),
        el("label", { for: id }, [el("span", { class: "choice-title", text: a.name + ": " + a.label })].concat(a.warnings.map(function (w) {
          return el("span", { class: "choice-sub", text: w });
        })))
      ]);
    });
    main.appendChild(el("section", { class: "screen" }, Page.heading("Keep up to two of these",
      "You want to keep " + ask.ask_overrides.length + " things from our list. One or two can be a choice; more, and the site starts to look AI-made again. The others are left out.")
      .concat([el("ul", { class: "stay-list" }, boxes)])));
    ask.send = function () {
      if (!chosen.length) { say("Choose up to two to keep."); focusSoon("stay-" + ask.ask_overrides[0].axis); return; }
      var before = JSON.stringify([S.reactions, S.answers]);
      ask.ask_overrides.forEach(function (a) {
        if (chosen.indexOf(a.axis) >= 0) { return; }
        P.boards.forEach(function (b) {
          if (b.parts[a.axis] && b.parts[a.axis].warnings.length) {
            put(S.reactions, b.id, a.axis, "dislike");
            put(S.answers, b.id, a.axis, "leave");
          }
        });
      });
      send({ undo: function () { var old = JSON.parse(before); S.reactions = old[0]; S.answers = old[1]; } });
    };
  }

  // --------------------------------------- new boards, or the closest fit

  // Three or four columns, whichever leaves no part alone on the last row.
  function columns(n) {
    return n < 4 ? n : [3, 4, 2].filter(function (c) { return n % c !== 1; })[0] || 3;
  }

  function screenNew(main) {
    var many = ask.needs_new.length > 1;
    main.appendChild(el("section", { class: "screen" }, Page.heading(many ? "Some parts have no replacement" : "One part has no replacement",
      "You can go on with what fits best, or have new boards drawn.").concat(ask.needs_new.map(function (n) {
        return el("p", { class: "need", text: n.text });
      }))));
    main.appendChild(el("div", { class: "ways block" }, [
      el("section", { class: "way" }, [
        el("h2", { text: "Go on with the closest fit" }),
        el("div", { class: "way-parts cols-" + columns(ask.closest.length) }, ask.closest.map(function (p) {
          return el("div", {}, [el("h3", { class: "part-name", text: p.name }), sampleFor(p, ask.look),
            el("p", { class: "part-label", text: p.label }), p.line ? el("p", { class: "part-line", text: p.line }) : null, p.does ? el("p", { class: "part-line", text: p.does }) : null]);
        })),
        el("button", { type: "button", class: "btn btn-main", id: "closest", text: "Use the closest fit", onclick: function () {
          S.closest = true;
          send({ undo: function () { S.closest = false; } });
        } })
      ]),
      el("section", { class: "way" }, [
        el("h2", { text: "Draw three new boards" }),
        el("p", { text: "You can do this once. The first three boards go, and everything on the new ones is different" +
          (ask.liked.length ? ", apart from what you keep. You can keep up to three of the parts you liked:" : ". You have not liked a part, so nothing stays.") }),
        ask.liked.length ? el("ul", { class: "way-list" }, ask.liked.map(function (t) { return el("li", { text: t }); })) : null,
        el("button", { type: "button", class: "btn", id: "draw-new", text: "Draw new boards", onclick: function () { send({ other: true }); } })
      ])
    ]));
  }

  function screenKeep(main) {
    var kept = {};
    var inputs = [];
    var count = function () { return Object.keys(kept).length; };
    function chosen(e, k) {
      var before = Object.assign({}, kept);
      var text = "";
      if (e.target.checked) { kept[k.axis] = k.board; } else { delete kept[k.axis]; }
      if (ask.looks.length && ask.looks.every(function (ax) { return kept[ax]; })) {
        kept = before;
        text = ask.looks.map(function (ax) { return P.boards[0].parts[ax].name; }).join(", ").replace(/, ([^,]*)$/, " and $1") +
          (ask.looks.length > 1 ? " cannot all stay" : " cannot stay") + ", or the new boards would look like the first.";
      } else if (count() === ask.most) { text = "That is three. Take one off to choose another."; }
      inputs.forEach(function (i) {
        i.node.checked = kept[i.axis] === i.board;
        i.node.disabled = count() >= ask.most && !kept[i.axis];
      });
      say(text);
    }
    var boxes = ask.ask_keep.map(function (k) {
      var shown = board(k.board);
      var p = shown.parts[k.axis];
      var id = "keep-" + k.board + "-" + k.axis + "-tick";
      var tick = el("input", { type: "checkbox", id: id, onchange: function (e) { chosen(e, k); } });
      inputs.push({ node: tick, axis: k.axis, board: k.board });
      return el("li", { class: "stay" }, [
        sampleFor(p, shown.look), tick,
        el("label", { for: id }, [el("span", { class: "choice-title", text: p.name + ", board " + k.board }), el("span", { class: "choice-sub", text: p.label })]
          .concat(p.warnings.map(function (w) { return el("span", { class: "choice-sub", text: w }); })))
      ]);
    });
    main.appendChild(el("section", { class: "screen" }, Page.heading("Three different boards", boxes.length
      ? "You can do this once. Keep up to three of these parts: they come back on all three boards. Everything else is drawn again."
      : "You can do this once. You have not liked a part, so everything is drawn again. To keep something, go back and like it first.")
      .concat([boxes.length ? el("ul", { class: "stay-list cols-" + columns(boxes.length) }, boxes) : null])));
    ask.send = function () { send({ other: true, keep: kept }); };
  }

  // ---------------------------------------------------------- direction

  function list(title, items, none) {
    return el("section", { class: "sum" + (items.length > 1 ? " is-many" : "") }, [el("h2", { text: title }),
      items.length ? el("ul", {}, items.map(function (t) { return el("li", { text: t }); })) : el("p", { class: "hint", text: none })]);
  }

  function directionPart(part) {
    return el("li", { class: "dir-part" }, [
      el("h3", { class: "part-name", id: "dir-" + part.axis, tabindex: "-1", text: part.name }),
      el("div", {}, [
        el("p", { class: "part-label", text: part.label }),
        part.line ? el("p", { class: "part-line", text: part.line }) : null,
        part.does ? el("p", { class: "part-line", text: part.does }) : null,
        part.axis === "palette" ? el("p", { class: "dots" }, part.colours.map(function (c) {
          var dot = el("span", { class: "dot", role: "img", "aria-label": c.name + " " + c.hex });
          dot.style.backgroundColor = c.hex;
          return dot;
        }).concat([part.example ? el("span", { class: "dots-text", text: part.colours_from }) : null])) : null,
        part.from ? el("p", { class: "from", text: part.from }) : null
      ].concat(part.also.map(alsoLiked), [
        part.returned ? el("p", { class: "returned", text: part.returned }) : null
      ]))
    ]);
  }

  // a liked part that is not used: the owner may still want that one, as long as no rule is in the way
  function alsoLiked(a) {
    return el("div", { class: "also" }, [
      el("p", { text: a.text }),
      a.can ? el("button", { type: "button", class: "btn btn-small", id: "use-" + a.axis + "-" + a.board, text: "Use that instead",
                             "aria-label": "Use the " + part(a.axis).name.toLowerCase() + " of board " + a.board + " instead",
                             onclick: function () { swap(a); } }) : null
    ]);
  }

  function part(axis) { return V.parts.filter(function (p) { return p.axis === axis; })[0]; }

  function swap(a) {
    var before = S.use;
    S.use = {};
    Object.keys(before).forEach(function (ax) { if (ax !== a.axis) { S.use[ax] = before[ax]; } });
    S.use[a.axis] = a.board;  // the newest last, so a rule it breaks is told about this one
    send({ undo: function () { S.use = before; }, done: function () {
      render();  // in place: the owner stays at the part they changed
      say(part(a.axis).name + " now comes from board " + a.board + ".");
      focusSoon("dir-" + a.axis);
    } });
  }

  function screenDirection(main) {
    var parts = {};
    V.parts.forEach(function (p) { parts[p.axis] = p; });
    loadFonts(parts.type);
    var st = V.structure;
    main.appendChild(el("section", { class: "screen" }, Page.heading("The plan for your site",
      "This is what Claude builds from. Read it through, then confirm it.")));
    var drawing = parts.layout ? sampleFor(parts.layout, V.look) : null;
    var side = [parts.type, parts.motion].filter(Boolean).map(function (p) { return sampleFor(p, V.look); }).filter(Boolean);
    main.appendChild(el("div", { class: "direction" }, [
      el("div", { class: "dir-sample" }, [
        tile(parts, V.look, "big"),
        drawing || side.length ? el("div", { class: "dir-small" + (drawing && side.length ? "" : " is-one") }, [
          drawing, side.length ? el("div", { class: "dir-side" }, side) : null]) : null
      ]),
      el("div", { class: "dir-list" }, [
        el("ul", { class: "dir-parts" }, V.parts.map(directionPart).concat(V.stays.map(function (s) {
          return el("li", { class: "dir-part" }, [el("h3", { class: "part-name", text: s.name }), el("ul", { class: "stays" }, [staysLine(s)])]);
        }))),
        giveWay(V.unplaced)
      ])
    ]));
    main.appendChild(el("div", { class: "sums block" }, [
      list("What we remove", V.summary.removed, "The scan found nothing that has to go."),
      list("What we keep", V.summary.kept, "You asked for nothing in particular to stay."),
      list("Still needed from you", V.summary.needs_you, "Nothing for now.")
    ]));
    var facts = [["Goal", st.goal], ["What a visitor should do", st.primary_action], ["Who visits", st.visitors], ["First screen", st.first_screen]]
      .filter(function (f) { return f[1]; });
    main.appendChild(el("div", { class: "block last" }, [
      el("section", {}, [el("h2", { text: "The structure, as you set it" }),
        el("ol", { class: "sections-list" }, st.sections.map(function (s) {
          return el("li", { class: s.status === "cut" ? "is-cut" : "" }, [el("span", { class: "sec-title", text: s.name }),
            el("span", { class: "sec-what", text: s.status === "cut" ? "Cut" : s.status === "new" ? "New. " + (s.purpose || "") : s.purpose || "" })]);
        })),
        facts.length ? el("dl", { class: "facts" }, facts.reduce(function (out, f) {
          return out.concat([el("dt", { text: f[0] }), el("dd", { text: f[1] })]);
        }, [])) : null]),
      Page.field("notes", "A note for Claude", notesBox(), "Anything to change or to watch for while building.")
    ]));
  }

  function screenSent(main) {
    main.appendChild(el("section", { class: "screen" }, Page.heading("The plan is confirmed", "It is saved, and you can close this tab.").concat([
      el("p", { text: "Claude builds the site from it next, and shows you the result before anything of yours is replaced." })
    ])));
  }

  // ------------------------------------------------------------ sending

  function failed(text) {
    busy = false;
    renderBar();
    say(text);
  }

  // One round of picks to the stepper; what comes back decides the next screen. `how` may hold: other, to ask for
  // new boards; keep, what stays on them, which draws them; undo, for when it did not work; done, in place of going
  // to the direction.
  function send(how) {
    var other = !!how.other;
    if (busy) { return; }
    busy = true;
    renderBar();
    say(how.keep ? "Drawing new boards." : "One moment.");
    saver.settle();  // the picks go out whole now; a save still waiting would only repeat them
    Page.post("/react", { round: P.round, pick: S.favourite === "none" ? null : S.favourite, reactions: S.reactions,
                          warning_answers: S.answers, notes: S.notes, use: S.use, closest: S.closest,
                          other: other, keep: how.keep || null }).then(function (r) {
      var d = r.data;
      if (!r.ok) {
        if (how.undo) { how.undo(); }
        if (d.unanswered) { askAgain(d.unanswered); return; }
        failed(d.error || "That could not be saved. Tell Claude.");
        return;
      }
      busy = false;
      var question = d.ask_overrides ? "ask" : d.needs_new ? "new" : d.ask_keep ? "keep" : "";
      if (question) {
        ask = d;
        show(question);
      } else if (d.direction) {
        V = d;
        if (how.done) { how.done(); } else { show("direction"); }
      } else {
        P = Object.assign({}, P, { boards: d.boards, round: d.round, missing: d.missing, gave_way: d.gave_way, why_new: d.why_new });
        delete P.boards_changed;
        S = freshState();
        V = null;
        asked = false;
        show("moodboards");
      }
      saver.settle();  // the stepper has just saved what it answered
    }).catch(function () { if (how.undo) { how.undo(); } failed(STOPPED); });
  }

  function askAgain(open) {
    busy = false;
    asked = true;
    if (screen !== "moodboards") { show("moodboards"); } else { renderBar(); refresh(); }
    var first = open[0];
    say("On board " + first.board + ", answer the warning on " + board(first.board).parts[first.axis].name + " first: keep it anyway, or leave it out.");
    focusSoon("keep-" + first.board + "-" + first.axis);
  }

  function next() {
    var open = openWarnings();
    if (!S.favourite) {
      say(P.round === 1 ? "Choose the board that is closest, or None of these." : "Choose the board that is closest.");
      focusSoon("fav-" + P.boards[0].id);
      return;
    }
    if (open.length) { askAgain(open); return; }
    send({});
  }

  function confirm() {
    if (busy) { return; }
    busy = true;
    renderBar();
    say("Saving.");
    Page.post("/submit", { round: P.round, picks: V.direction.picks, notes: S.notes }).then(function (r) {
      if (!r.ok) { failed(r.data.error || "That could not be saved. Tell Claude."); return; }
      sent = true;
      saver.stop();
      render();
      focusSoon("screen-title");
    }).catch(function () { failed(STOPPED); });
  }

  // -------------------------------------------------------------- frame

  function show(name) {
    screen = name;
    render();
    window.scrollTo(0, 0);
    focusSoon("screen-title");
    var target = "#step=" + (name === "direction" ? "direction" : "moodboards");
    if (location.hash !== target) { location.hash = target; }
  }

  function onHash() {
    if (sent || busy) { return; }
    var to = /step=direction/.test(location.hash) ? "direction" : "moodboards";
    if (to === screen || (to === "moodboards" && QUESTIONS.indexOf(screen) >= 0)) { return; }
    if (to === "moodboards" || V) { show(to); saver.queue(); }
  }

  function renderBar() {
    var bar = document.getElementById("bar");
    bar.textContent = "";
    bar.parentNode.hidden = sent || !!P.fixed;
    if (sent || P.fixed) { return; }
    var back = el("button", { type: "button", class: "btn", text: "Back to the boards", disabled: busy, onclick: function () { show("moodboards"); saver.queue(); } });
    var note = el("p", { id: "bar-note", class: "bar-note", role: "status", "aria-live": "polite" });
    var act = { moodboards: ["Next: the plan", next], ask: ["Keep these", function () { ask.send(); }],
                keep: ["Draw three boards", function () { ask.send(); }], direction: ["Confirm", confirm] }[screen];
    bar.appendChild(screen === "moodboards" ? el("span") : back);
    bar.appendChild(note);
    if (screen === "direction" && V.more) {
      bar.appendChild(el("button", { type: "button", class: "link", id: "other", text: "Draw three different boards (you can do this once)", disabled: busy,
                                     onclick: function () { send({ other: true }); } }));
    }
    if (act) { bar.appendChild(el("button", { type: "button", class: "btn btn-main", id: "next", text: act[0], disabled: busy, onclick: act[1] })); }
  }

  function renderSteps() {
    Page.renderSteps(P.steps, P.active, sent ? null : screen === "direction" ? "direction" : "moodboards",
      function (id) { return sent || (id === "moodboards" && !!V); },
      function (id) { return !sent && (id === "moodboards" || !!V); },
      function (id) { show(id); saver.queue(); });
  }

  function render() {
    var main = document.getElementById("main");
    document.title = screen === "direction" ? "The plan for your site" : "Three looks to choose from";
    document.body.classList.add("is-boards");
    renderSteps();
    main.textContent = "";
    if (sent) { screenSent(main); }
    else if (screen === "ask") { screenAsk(main); }
    else if (screen === "new") { screenNew(main); }
    else if (screen === "keep") { screenKeep(main); }
    else if (screen === "direction") { screenDirection(main); }
    else { screenBoards(main); }
    renderBar();
  }

  Page.stage("boards", function (payload) {
    P = payload;
    S = P.progress ? restored(P.progress) : freshState();
    render();
    if (P.fixed) { return; }
    history.replaceState(null, "", location.pathname + location.search + "#step=moodboards");  // so Back and Forward have both screens
    saver = Page.autosave(draft);
    saver.settle();
    if (P.progress) { say("Your earlier reactions are back. Carry on where you stopped."); }
    if (P.progress && P.progress.step === "direction" && S.favourite) { send({}); }  // the direction is made again from them
    window.addEventListener("hashchange", onHash);
    Samples.onMotionChange(function () {
      if (!reduced()) { return; }
      Array.prototype.forEach.call(document.querySelectorAll(".demo.play"), function (n) { n.classList.remove("play"); });
    });
  });
}());
