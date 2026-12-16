/* deslop stepper, first part: Found, About, Taste, References and Structure.
   Plain JavaScript, no libraries. The page talks only to the local stepper
   server it came from; search links open other sites only when clicked. */
(function () {
  "use strict";

  var Samples = window.DeslopSamples;
  var Page = window.DeslopPage;
  var el = Samples.el;
  var url = Page.url;
  var post = Page.post;
  var str = Page.str;
  var arr = Page.arr;
  var focusSoon = Page.focusSoon;
  var say = Page.say;
  var heading = Page.heading;
  var field = Page.field;
  var playDemos = Samples.play;
  var fitSpecimens = Samples.fit;
  var reduced = Samples.reduced;

  var PARTS = [["type", "Lettering"], ["palette", "Colour"], ["layout", "Layout"], ["surface", "Lines, boxes and corners"],
               ["imagery", "Pictures"], ["motion", "Movement"]];
  var SITE_TYPE_TEXT = {
    personal: ["A person", "A portfolio or personal site"],
    business: ["A business", "A shop, studio, practice or service"],
    product: ["A product", "An app or tool people sign up for or buy"],
    other: ["Something else", "A blog, a club, a cause or anything else"]
  };
  var TIER_TEXT = { broken: "Broken or left over", tell: "Looks AI-made", soft: "Small sign" };
  var GUESS_TEXT = { personal: "a person's site", business: "a business", product: "a product", other: "something else" };
  var KIND_TEXT = { place: "a place", object: "an object or material", interest: "a habit, sport or interest",
                    story: "a person or story", craft: "a craft", domain: "the field you work in" };
  var DEFAULT_KINDS = { personal: ["place", "object", "interest"], other: ["place", "object", "interest"],
                        business: ["place", "story", "craft"], product: ["place", "story", "craft"] };
  var HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;
  var LOOK_LIKE = "Looks I like: ";
  var LOOK_HATE = "Looks I cannot stand: ";

  var P = null;          // the payload from /data
  var S = null;          // the owner's answers so far
  var submitted = false;
  var skipArmed = false; // Next pressed once on an unanswered question
  var fixing = null;     // the step Send stopped on: what is missing is put right there, and sent from there
  var saver = null;      // the autosave, from page.js
  var replaced = "";     // why this page may not go on: the answers were changed in another tab

  // ------------------------------------------------------------ helpers

  function lines(text) {
    return String(text || "").split(/\n/).map(function (s) { return s.trim(); }).filter(Boolean);
  }

  function words(text) {
    return String(text || "").split(/[\s,]+/).map(function (s) { return s.trim(); }).filter(Boolean);
  }

  function isBusiness() { return S.site_type === "business" || S.site_type === "product"; }

  function displayName() {
    var n = (S.name || "").trim();
    return n || (isBusiness() ? "Company name" : "Your name");
  }

  function save() {
    keepInTab(saver ? saver.mark() : S.at);
    if (saver) { saver.queue(); }  // not before the page is up: opening it is not a change
  }

  // The tab's own copy, for a reload. `at` says which saved answers it builds on.
  function keepInTab(at) {
    if (replaced) { return; }
    S.at = at;
    try { sessionStorage.setItem("deslop-" + Page.token, JSON.stringify(S)); } catch (e) { /* storage full or off */ }
  }

  function dropFromTab() {
    try { sessionStorage.removeItem("deslop-" + Page.token); } catch (e) { /* ignore */ }
  }

  // Whether the tab's copy holds everything the stepper was last given: by this tab, or before it.
  function upToDate(at) {
    if (!at) { return false; }
    var last = P.saved_by || {};
    return at.revision === P.revision || (at.page === last.page && at.n >= last.n) || upToDate(at.after);
  }

  function draftBody() {  // what the autosave sends
    var d = buildIntake(true);
    d.step = S.step;
    if (S.step === "taste") { d.question = S.q + 1; }
    return d;
  }

  var COUNT_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];

  // Why a resumed page is not exactly where the owner left it: the stepper found the quiz
  // drawn again, or the site scanned again, since the answers were saved.
  function resumeNotes(resume) {
    var notes = {};
    var n = resume && resume.new_questions;
    if (n > 0) {
      var count = COUNT_WORDS[n] || String(n);
      notes.taste = "The taste questions were drawn again since you stopped. " +
        newToYou(n, count.charAt(0).toUpperCase() + count.slice(1), resume.from_here !== false) + " Your other answers are kept.";
    }
    if (resume && resume.sections_changed) {
      notes.structure = "The site was scanned again since you stopped, so the sections list starts again from the site as it is now. Your other answers here are kept.";
    }
    return notes;
  }

  function newToYou(n, count, fromHere) {
    if (n === 1) { return fromHere ? "This one is new to you." : "One further on is new to you."; }
    return count + " are new to you, starting " + (fromHere ? "with this one." : "further on.");
  }

  function noteFor(step) {
    var text = S.notes && S.notes[step];
    return text ? el("p", { class: "notice", role: "status", text: text }) : null;
  }

  // -------------------------------------------------------------- state

  function initState(src, resumed) {
    var d = src || {};
    var subj = d.subject || {};
    var locks = d.locks || {};
    var site = [];
    var owner = [];
    var siteType = resumed && P.site_types.indexOf(d.site_type) >= 0 ? d.site_type : P.site_type;
    arr(d.anchors).forEach(function (a) {
      if (a && typeof a.text === "string" && a.text.trim()) {
        (a.source === "owner" ? owner : site).push({ text: a.text.trim(), kind: a.kind, source: a.source || "site" });
      }
    });
    var kinds = DEFAULT_KINDS[siteType] || DEFAULT_KINDS.personal;
    var rows = [0, 1, 2].map(function (i) {
      var a = owner[i];
      return a ? { text: a.text, kind: KIND_TEXT[a.kind] ? a.kind : "interest" } : { text: "", kind: kinds[i] };
    });
    var brief = [];
    var like = "";
    var hate = "";
    str(d.brief).split("\n").forEach(function (line) {
      if (line.indexOf(LOOK_LIKE) === 0) { like = line.slice(LOOK_LIKE.length); }
      else if (line.indexOf(LOOK_HATE) === 0) { hate = line.slice(LOOK_HATE.length); }
      else { brief.push(line); }
    });
    var answers = {};
    var qa = d.quiz_answers || {};
    P.quiz.questions.forEach(function (q) { if (typeof qa[q.id] === "string") { answers[q.id] = qa[q.id]; } });
    var refs = arr(d.references).filter(function (r) { return r && (str(r.url) || str(r.file)); }).map(function (r, i) {
      return { id: "r" + (i + 1), kind: r.kind === "image" ? "image" : "link", url: str(r.url), file: str(r.file),
               name: str(r.name), likes: arr(r.likes).slice(), dislikes: arr(r.dislikes).slice(), note: str(r.note), thumb: "" };
    });
    var unsent = (resumed && d.unsent) || {};
    var steps = activeSteps();
    var at = resumed ? Math.max(0, steps.indexOf(d.step)) : 0;
    var visited = {};
    steps.slice(0, at + 1).forEach(function (n) { visited[n] = true; });
    var ds = resumed && d.structure && Array.isArray(d.structure.sections) ? d.structure : null;
    var base = ds || P.structure;
    var sections = ds ? ds.sections.filter(function (x) { return x && (str(x.name) || str(x.purpose) || str(x.was)); }) : P.structure.sections;
    return {
      seed: P.quiz.seed, step: steps[at], q: resumed && d.question > 0 ? d.question - 1 : 0, visited: visited,
      site_type: siteType,
      name: str(subj.name), one_line: str(subj.one_line), audience: str(subj.audience),
      proof: arr(d.proof).filter(function (p) { return p && p.claim && p.source; }),
      proofClaim: str(unsent.proof_claim), proofSource: str(unsent.proof_source),
      anchors: rows.slice(0, 3).concat(owner.slice(3).map(function (a) { return { text: a.text, kind: a.kind }; })),
      siteAnchors: site,
      must_keep: arr(d.must_keep).join("\n"),
      keep_axes: arr(d.keep_axes).slice(),
      lockFonts: arr((locks.type || {}).families).join(", "),
      lockColors: arr((locks.palette || {}).colors).join(", "),
      lockLogo: !!locks.logo,
      private_terms: arr(d.private_terms).join("\n"),
      lookLike: like, lookHate: hate,
      answers: answers,
      refs: refs, refSeq: refs.length, linkDraft: str(unsent.link), brief: brief.join("\n").trim(),
      words: resumed && Array.isArray(d.search_words) ? d.search_words.join(", ") : null,  // null until the owner edits the box
      autoWords: [], leftOut: [], queries: null, queriesKey: "", round: 0,
      structure: {
        goal: str(base.goal), primary_action: str(base.primary_action),
        visitors: str(base.visitors), first_screen: str(base.first_screen),
        sections: sections.map(function (s) {
          var status = ["keep", "new", "cut"].indexOf(s.status) >= 0 ? s.status : "keep";
          return { name: str(s.name), purpose: str(s.purpose), status: status, was: str(s.was) || (status === "new" ? "" : str(s.name)) };
        })
      },
      pages: Array.isArray(d.pages) ? d.pages : (P.draft || {}).pages,
      notes: resumed ? resumeNotes(d.resume) : {}
    };
  }

  function anchorsList() {
    var out = [];
    S.anchors.forEach(function (a) {
      if (a.text.trim()) { out.push({ text: a.text.trim(), kind: a.kind, source: "owner" }); }
    });
    S.siteAnchors.forEach(function (a) { out.push({ text: a.text, kind: a.kind || "interest", source: "site" }); });
    return out;
  }

  function privateList() {
    var out = lines(S.private_terms);
    var name = S.name.trim();
    if (name && out.map(function (t) { return t.toLowerCase(); }).indexOf(name.toLowerCase()) < 0) { out.push(name); }
    return out;
  }

  function colourCodes() {
    var good = [];
    var bad = [];
    words(S.lockColors).forEach(function (c) { (HEX.test(c) ? good : bad).push(c); });
    return { good: good, bad: bad };
  }

  function buildIntake(raw) {
    var intake = {
      site_type: S.site_type,
      subject: { name: S.name.trim(), one_line: S.one_line.trim(),
                 audience: raw ? S.audience.trim() : S.audience.trim() || S.structure.visitors.trim() },
      brief: [S.brief.trim(), S.lookLike.trim() ? LOOK_LIKE + S.lookLike.trim() : "",
              S.lookHate.trim() ? LOOK_HATE + S.lookHate.trim() : ""].filter(Boolean).join("\n"),
      anchors: anchorsList(),
      proof: S.proof.slice(),
      references: S.refs.map(function (r) {
        var out = { id: r.id, kind: r.kind, likes: r.likes.slice(), dislikes: r.dislikes.slice(), note: r.note.trim() };
        if (r.kind === "image") { out.file = r.file; } else { out.url = r.url; }
        if (raw && r.name) { out.name = r.name; }
        return out;
      }),
      structure: {
        goal: S.structure.goal.trim(), primary_action: S.structure.primary_action.trim(),
        visitors: S.structure.visitors.trim(), first_screen: S.structure.first_screen.trim(),
        // a row with nothing in it is no section; one with a description and no name stays, and stops Send
        sections: S.structure.sections.filter(function (s) { return s.name.trim() || s.purpose.trim() || s.was; }).map(function (s) {
          var out = { name: s.name.trim() || (s.status === "cut" ? s.was : ""), purpose: s.purpose.trim(), status: s.status };
          if (s.was && s.was !== s.name.trim()) { out.was = s.was; }
          return out;
        })
      },
      must_keep: lines(S.must_keep),
      keep_axes: S.keep_axes.slice(),
      private_terms: raw ? lines(S.private_terms) : privateList(),
      quiz_answers: S.answers
    };
    if (S.words !== null) { intake.search_words = boxWords(); }
    else if (!raw && S.autoWords.length) { intake.search_words = S.autoWords.slice(); }
    var locks = {};
    var fonts = S.lockFonts.split(",").map(function (s) { return s.trim(); }).filter(Boolean);
    var colors = raw ? words(S.lockColors) : colourCodes().good;
    if (fonts.length) { locks.type = { families: fonts }; }
    if (colors.length) { locks.palette = { colors: colors }; }
    if (S.lockLogo) { locks.logo = true; }
    if (Object.keys(locks).length) { intake.locks = locks; }
    if (Array.isArray(S.pages) && S.pages.length) { intake.pages = S.pages; }
    var unsent = {};  // typed and not added yet
    if (S.proofClaim.trim() || S.proofSource.trim()) { unsent.proof_claim = S.proofClaim; unsent.proof_source = S.proofSource; }
    if (S.linkDraft.trim()) { unsent.link = S.linkDraft; }
    if (Object.keys(unsent).length) { intake.unsent = unsent; }
    return intake;
  }

  // --------------------------------------------------------- navigation

  function activeSteps() { return P.active.map(function (n) { return n.toLowerCase(); }); }

  function parseHash() {
    var h = new URLSearchParams(location.hash.replace(/^#/, ""));
    var step = h.get("step");
    var q = parseInt(h.get("q") || "1", 10);
    return { step: activeSteps().indexOf(step) >= 0 ? step : null, q: isNaN(q) ? 0 : q - 1 };
  }

  function hashFor(step, q) { return "#step=" + step + (step === "taste" ? "&q=" + (q + 1) : ""); }

  function go(step, q) {
    leave();
    var target = hashFor(step, q === undefined ? 0 : q);
    if (location.hash === target) { show(step, q || 0, true); }
    else { location.hash = target; }
  }

  function show(step, q, moved) {
    if (fixing !== step) { fixing = null; }
    S.step = step;
    S.q = Math.max(0, Math.min(q || 0, P.quiz.questions.length - 1));
    S.visited[step] = true;
    skipArmed = false;
    save();
    render();
    if (moved) { focusSoon("screen-title"); }
  }

  function onHash() {
    if (submitted || replaced) { return; }
    var h = parseHash();
    if (h.step) { show(h.step, h.q, true); }
  }

  function leave() {
    if (S.notes && S.notes[S.step]) { delete S.notes[S.step]; }  // said once, on the screen it is about
    takeTyped();
    save();
  }

  // A result or a link that is complete but was never added is added now.
  function takeTyped() {
    if (S.proofClaim.trim() && S.proofSource.trim()) {
      S.proof.push({ claim: S.proofClaim.trim(), source: S.proofSource.trim() });
      S.proofClaim = "";
      S.proofSource = "";
    }
    var link = webAddress(S.linkDraft);
    if (link) { addReference({ kind: "link", url: link }); S.linkDraft = ""; }
  }

  // What the owner typed as a full web address, or "" when it is not one.
  function webAddress(text) {
    var raw = text.trim();
    var made;
    if (/\s/.test(raw)) { return ""; }
    if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(raw)) { raw = "https://" + raw; }
    try { made = new URL(raw); } catch (e) { return ""; }
    return /^https?:$/.test(made.protocol) && !made.username && /^[^.]+(\.[^.]+)+$/.test(made.hostname) ? raw : "";
  }

  function addReference(r) {
    S.refSeq += 1;
    S.refs.push(Object.assign({ id: "r" + S.refSeq, kind: "link", url: "", file: "", likes: [], dislikes: [], note: "", thumb: "" }, r));
    return "ref-" + S.refSeq;
  }

  function next() {
    if (fixing === S.step) { send(); return; }
    var steps = activeSteps();
    if (S.step === "taste") {
      var q = P.quiz.questions[S.q];
      if (!S.answers[q.id] && !skipArmed) {
        skipArmed = true;
        say("Pick one, or press Next again to skip this question.");
        return;
      }
      if (S.q < P.quiz.questions.length - 1) { go("taste", S.q + 1); return; }
    }
    var i = steps.indexOf(S.step);
    if (i < steps.length - 1) { go(steps[i + 1]); } else { send(); }
  }

  function back() {
    var steps = activeSteps();
    if (S.step === "taste" && S.q > 0) { go("taste", S.q - 1); return; }
    var i = steps.indexOf(S.step);
    if (i <= 0) { return; }
    var prev = steps[i - 1];
    go(prev, prev === "taste" ? P.quiz.questions.length - 1 : 0);
  }

  // ------------------------------------------------------------ chrome

  function renderSteps() {
    var open = !submitted && !replaced;
    Page.renderSteps(P.steps, P.active, submitted ? null : S.step, function (id) { return S.visited[id]; },
      function (id) { return open && S.visited[id]; }, function (id) { go(id); });
  }

  function tell(node, text, isError) {
    if (!node) { return; }
    node.textContent = text;
    node.classList.toggle("is-error", !!isError);
  }

  function renderBar() {
    var bar = document.getElementById("bar");
    bar.textContent = "";
    bar.parentNode.hidden = submitted || !!replaced;
    if (submitted || replaced) { return; }
    var steps = activeSteps();
    var i = steps.indexOf(S.step);
    var nextLabel = "Next";
    if (fixing === S.step) { nextLabel = "Send to Claude"; }
    else if (S.step === "taste" && S.q < P.quiz.questions.length - 1) { nextLabel = "Next question"; }
    else if (i < steps.length - 1) { nextLabel = "Next: " + P.active[i + 1]; }
    else { nextLabel = "Send to Claude"; }
    var first = i === 0;
    bar.appendChild(first ? el("span") : el("button", { type: "button", class: "btn", onclick: back, text: "Back" }));
    bar.appendChild(el("p", { id: "bar-note", class: "bar-note", role: "status", "aria-live": "polite" }));
    bar.appendChild(el("button", { type: "button", class: "btn btn-main", id: "next", onclick: next, text: nextLabel }));
  }

  function textInput(value, onInput, attrs) {
    var a = Object.assign({ type: "text", class: "input", value: value || "",
                            oninput: function (e) { onInput(e.target.value); save(); } }, attrs || {});
    return el("input", a);
  }

  function textArea(value, onInput, rows) {
    return el("textarea", { class: "input", rows: String(rows || 3), value: value || "",
                            oninput: function (e) { onInput(e.target.value); save(); } });
  }

  function render() {
    renderSteps();
    var main = document.getElementById("main");
    main.textContent = "";
    if (submitted) { screenSent(main); } else if (replaced) { screenReplaced(main); } else { SCREENS[S.step](main); main.appendChild(el("div", { id: "problems" })); }
    renderBar();
    fitSpecimens();
  }

  // -------------------------------------------------------------- Found

  function countSentence(s) {
    var broken = s.broken === 0 ? "Nothing is broken" : s.broken === 1 ? "1 thing is broken" : s.broken + " things are broken";
    var tell = s.tell === 0 ? "nothing makes the site look AI-made" : s.tell === 1 ? "1 thing makes the site look AI-made" : s.tell + " things make the site look AI-made";
    var soft = s.soft === 0 ? "" : s.soft === 1 ? "1 smaller sign is worth a look" : s.soft + " smaller signs are worth a look";
    return broken + (soft ? ", " : ", and ") + tell + (soft ? ", and " + soft : "") + ".";
  }

  function screenFound(main) {
    var f = P.found;
    var pages = typeof f.pages === "number" ? (f.pages === 1 ? "1 page" : f.pages + " pages") : "";
    main.appendChild(el("section", { class: "screen" }, heading("What we found on your site",
      "First this, then a few questions about you, seven quick picks, the looks you like and the sections of the site. " +
      "It takes 15 to 20 minutes, longer if you go looking for examples. Your answers are saved as you go.").concat([
      f.scanned ? el("p", { class: "big", text: countSentence(f.summary) })
                : el("p", { class: "big", text: "Claude has not looked through the site yet, so there is nothing to show here." }),
      f.scanned && pages ? el("p", { class: "hint", text: "From " + pages + " of the site, compared with habits we counted on real AI-built sites." }) : null
    ])));
    if (f.top.length) {
      var list = el("ol", { class: "findings" }, f.top.map(function (x) {
        return el("li", { class: "finding tier-" + x.tier }, [
          el("span", { class: "tag", text: TIER_TEXT[x.tier] || x.tier }),
          el("span", { class: "finding-title" }, [x.says, x.example ? el("span", { class: "finding-eg", text: "For example: " + x.example }) : null]),
          el("span", { class: "finding-count", text: x.count === 1 ? "found once" : x.count > 1 ? "found " + x.count + " times" : "" })
        ]);
      }));
      var count = ["", "", "two", "three", "four", "five"][f.top.length] || String(f.top.length);
      main.appendChild(el("section", { class: "block" }, [el("h2", { text: f.top.length === 1 ? "The most serious" : "The " + count + " most serious" }), list]));
    }
    var guess = f.site_type ? GUESS_TEXT[f.site_type] : "";
    var radios = P.site_types.map(function (t) {
      var id = "site-type-" + t;
      return el("div", { class: "choice" }, [
        el("input", { type: "radio", class: "vh", name: "site-type", id: id, value: t, checked: S.site_type === t,
                      onchange: function () {
                        S.site_type = t;
                        S.queriesKey = "";
                        S.anchors.forEach(function (a, k) { if (!a.text.trim() && DEFAULT_KINDS[t][k]) { a.kind = DEFAULT_KINDS[t][k]; } });
                        save();
                        render();
                        focusSoon(id);
                      } }),
        el("label", { for: id, class: "choice-label" }, [
          el("span", { class: "choice-title", text: SITE_TYPE_TEXT[t][0] }),
          el("span", { class: "choice-sub", text: SITE_TYPE_TEXT[t][1] })
        ])
      ]);
    });
    main.appendChild(el("section", { class: "block" }, [
      el("h2", { id: "site-type-title", text: "Whose site is it?" }),
      el("p", { class: "hint", text: guess ? "It looks like " + guess + ". Change it if that is wrong; the next questions depend on it."
                                           : "Pick the closest; the next questions depend on it." }),
      el("div", { class: "choices", role: "radiogroup", "aria-labelledby": "site-type-title" }, radios)
    ]));
  }

  // -------------------------------------------------------------- About

  function screenAbout(main) {
    var qs = P.about.questions[S.site_type] || P.about.questions.personal;
    var biz = isBusiness();
    var sec = el("section", { class: "screen" }, heading(biz ? "About the business" : "About you",
      (S.one_line || S.audience || S.siteAnchors.length || S.proof.length ? "Claude filled in what it could from the site. Change anything that is wrong. " : "Answer in your own words; short is fine. ") +
      "Only the two marked \u201cneeded\u201d have to be filled in."));
    main.appendChild(sec);

    sec.appendChild(field("name", (biz ? "Company or product name" : "Your name") + " (needed)",
      textInput(S.name, function (v) { S.name = v; }, { autocomplete: biz ? "organization" : "name" }),
      "The lettering samples on the next screen use it."));

    sec.appendChild(numbered(1, qs[0], [field("one-line", qs[0] + " (needed)", textArea(S.one_line, function (v) { S.one_line = v; }, 2))], true));
    sec.appendChild(numbered(2, qs[1], [proofBlock()]));
    sec.appendChild(numbered(3, qs[2], [anchorBlock()]));
    if (biz) {
      sec.appendChild(numbered(4, qs[3], [brandBlock(), keepBlock("Anything else on the current site that must stay, one per line")]));
    } else {
      sec.appendChild(numbered(4, qs[3], [keepBlock("One per line: a photo, a line of text, a logo, a colour"),
        el("details", { class: "more", open: S.lockFonts || S.lockColors || S.lockLogo ? true : null }, [
          el("summary", { text: "Brand rules, if you have any" }), brandBlock()])]));
    }
    sec.appendChild(numbered(5, qs[4], [el("div", { class: "pair" }, [
      field("look-like", "A look you like", textInput(S.lookLike, function (v) { S.lookLike = v; })),
      field("look-hate", "A look you cannot stand", textInput(S.lookHate, function (v) { S.lookHate = v; }))
    ])]));
    sec.appendChild(el("div", { class: "block" }, [field("private", "What should never appear in a web search?",
      textArea(S.private_terms, function (v) { S.private_terms = v; }, 3),
      "One per line: your full name, employer, clients, email and phone. The searches this page offers never contain them.")]));
  }

  function numbered(n, question, kids, labelIsField) {
    // when the field's own label is the question, show the number only once
    var head = labelIsField ? null : el("h2", { class: "q", text: question });
    var box = el("div", { class: "block numbered" }, [el("span", { class: "qnum", "aria-hidden": "true", text: String(n) }),
      el("div", { class: "qbody" }, [head].concat(kids))]);
    if (labelIsField) {
      var lab = box.querySelector("label");
      if (lab) { lab.className = "q"; }
    }
    return box;
  }

  function proofBlock() {
    var list = el("ul", { class: "proof-list" }, S.proof.map(function (p, i) {
      return el("li", { class: "proof-item" }, [
        el("span", { class: "proof-claim", text: p.claim }),
        el("span", { class: "proof-source", text: "Source: " + p.source }),
        el("button", { type: "button", class: "btn btn-small", id: "proof-remove-" + i, "aria-label": "Remove: " + p.claim, text: "Remove",
                       onclick: function () { S.proof.splice(i, 1); save(); render(); focusSoon("proof-claim"); } })
      ]);
    }));
    var msg = el("p", { class: "msg", id: "proof-msg", role: "status", "aria-live": "polite" });
    function add() {
      var claim = S.proofClaim.trim();
      var source = S.proofSource.trim();
      if (!claim) { tell(msg, "Write what happened first.", true); focusSoon("proof-claim"); return; }
      if (!source) {
        tell(msg, /\d/.test(claim) ? "A number needs a source before it can be added: a report, a review, a client email."
                                   : "Say where this comes from, so it can be checked.", true);
        focusSoon("proof-source");
        return;
      }
      S.proof.push({ claim: claim, source: source });
      S.proofClaim = "";
      S.proofSource = "";
      save();
      render();
      focusSoon("proof-claim");
    }
    var enter = function (e) { if (e.key === "Enter") { e.preventDefault(); add(); } };
    return el("div", { class: "proof" }, [
      S.proof.length ? list : null,
      el("div", { class: "pair" }, [
        field("proof-claim", "What happened", textInput(S.proofClaim, function (v) { S.proofClaim = v; }, { onkeydown: enter })),
        field("proof-source", "Where this comes from", textInput(S.proofSource, function (v) { S.proofSource = v; }, { onkeydown: enter }))
      ]),
      el("div", { class: "row" }, [el("button", { type: "button", class: "btn", onclick: add, text: "Add this result" }), msg]),
      el("p", { class: "hint", text: "A number with no source does not go on the site." })
    ]);
  }

  function kindSelect(id, value, onChange) {
    var sel = el("select", { class: "input", id: id, onchange: function (e) { onChange(e.target.value); save(); } },
      P.about.anchor_kinds.map(function (k) {
        return el("option", { value: k, text: KIND_TEXT[k] || k });
      }));
    sel.value = value;
    return sel;
  }

  function anchorBlock() {
    var rows = S.anchors.map(function (a, i) {
      return el("div", { class: "anchor-row" }, [
        el("label", { class: "vh", for: "anchor-" + i, text: "Thing " + (i + 1) }),
        textInput(a.text, function (v) { a.text = v; }, { id: "anchor-" + i, placeholder: "Thing " + (i + 1) }),
        el("label", { class: "vh", for: "anchor-kind-" + i, text: "What kind of thing " + (i + 1) + " is" }),
        kindSelect("anchor-kind-" + i, a.kind, function (v) { a.kind = v; })
      ]);
    });
    var found = S.siteAnchors.length ? el("div", { class: "site-anchors" }, [
      el("p", { class: "hint", text: "Also taken from the current site. Remove any that are not really yours." }),
      el("ul", { class: "chips" }, S.siteAnchors.map(function (a, i) {
        return el("li", { class: "chip" }, [el("span", { text: a.text }),
          el("button", { type: "button", class: "chip-x", id: "site-anchor-" + i, "aria-label": "Remove " + a.text, text: "Remove",
                         onclick: function () { S.siteAnchors.splice(i, 1); save(); render(); focusSoon("anchor-0"); } })]);
      }))
    ]) : null;
    return el("div", { class: "anchors" }, [
      el("div", { class: "anchor-rows" }, rows),
      el("p", { class: "hint", text: "These turn into searches for examples later on, so the more particular the better." }),
      found
    ]);
  }

  function keepBlock(hint) {
    var axes = el("fieldset", { class: "ticks" }, [el("legend", { class: "label", text: "Is any of the current look worth keeping?" })]
      .concat(PARTS.map(function (p) { return tick("keep-" + p[0], p[1], S.keep_axes, p[0]); })));
    return el("div", { class: "keep" }, [
      field("must-keep", "What must stay", textArea(S.must_keep, function (v) { S.must_keep = v; }, 3), hint),
      axes
    ]);
  }

  function tick(id, text, list, value, onToggle) {
    return el("span", { class: "tick" }, [
      el("input", { type: "checkbox", id: id, checked: list.indexOf(value) >= 0, onchange: function (e) {
        var at = list.indexOf(value);
        if (e.target.checked && at < 0) { list.push(value); }
        if (!e.target.checked && at >= 0) { list.splice(at, 1); }
        if (onToggle) { onToggle(e.target.checked); }
        save();
      } }),
      el("label", { for: id, text: text })
    ]);
  }

  function brandBlock() {
    var colorMsg = el("p", { class: "msg", id: "lock-colors-msg", role: "status", "aria-live": "polite" });
    var swatches = el("span", { class: "chips" });
    function showColours() {
      var codes = colourCodes();
      swatches.textContent = "";
      codes.good.forEach(function (c) {
        var dot = el("span", { class: "dot" });
        dot.style.backgroundColor = c;
        swatches.appendChild(el("span", { class: "chip" }, [dot, el("span", { text: c })]));
      });
      tell(colorMsg, codes.bad.length ? "Not a colour code: " + codes.bad.join(", ") + ". Pick from the colours below, or take it out." : "", true);
    }
    showColours();
    function suggest(list, current, onAdd, label, focusId) {
      var have = current().toLowerCase();
      var left = list.filter(function (x) { return have.indexOf(x.toLowerCase()) < 0; });
      if (!left.length) { return null; }
      return el("p", { class: "suggest" }, [el("span", { class: "hint", text: label })].concat(left.map(function (x) {
        var dot = null;
        if (HEX.test(x)) {
          dot = el("span", { class: "dot", "aria-hidden": "true" });
          dot.style.backgroundColor = x;
        }
        return el("button", { type: "button", class: "btn btn-small", "aria-label": "Add " + x,
                               onclick: function () { onAdd(x); save(); render(); focusSoon(focusId); } }, [dot, x]);
      })));
    }
    return el("div", { class: "brand" }, [
      el("span", { class: "tick" }, [
        el("input", { type: "checkbox", id: "lock-logo", checked: S.lockLogo, onchange: function (e) { S.lockLogo = e.target.checked; save(); } }),
        el("label", { for: "lock-logo", text: "Keep the logo exactly as it is" })
      ]),
      field("lock-fonts", "Brand fonts", textInput(S.lockFonts, function (v) { S.lockFonts = v; }), "Names, separated by commas"),
      suggest(P.inventory.fonts, function () { return S.lockFonts; }, function (x) {
        S.lockFonts = S.lockFonts.trim() ? S.lockFonts.trim().replace(/,$/, "") + ", " + x : x;
      }, "On the site now:", "lock-fonts"),
      field("lock-colors", "Brand colours", textInput(S.lockColors, function (v) { S.lockColors = v; showColours(); }),
        P.inventory.colors.length ? "Pick your colours below, or paste the codes if you know them" : "Paste the codes if you know them, with commas between them"),
      swatches, colorMsg,
      suggest(P.inventory.colors, function () { return S.lockColors; }, function (x) {
        S.lockColors = S.lockColors.trim() ? S.lockColors.trim().replace(/,$/, "") + ", " + x : x;
      }, "On the site now:", "lock-colors")
    ]);
  }

  // -------------------------------------------------------------- Taste

  function screenTaste(main) {
    var qs = P.quiz.questions;
    var q = qs[S.q];
    var prompt = (q.prompts && q.prompts[S.site_type]) || q.prompt;
    var moves = q.kind === "motion" && q.options.some(function (o) { return !!o.render.motion; });
    var sec = el("section", { class: "screen taste" }, [
      el("p", { class: "counter", text: "Question " + (S.q + 1) + " of " + qs.length }),
      el("h1", { id: "screen-title", tabindex: "-1", text: prompt }),
      el("p", { class: "lede", text: q.dislike ? "Each box shows one of them moving. Pick the one you would switch off."
                                    : moves ? "Each box shows one way things could move. Pick the one that feels right."
                                    : "No right answer. Pick the one you would really choose." }),
      noteFor("taste")
    ]);
    if (moves) { sec.appendChild(playBar()); }
    var group = el("fieldset", { class: "options options-" + q.kind, "aria-labelledby": "screen-title" },
      q.options.map(function (o) { return optionCard(q, o); }));
    sec.appendChild(group);
    main.appendChild(sec);
    if (moves && !reduced()) {
      window.requestAnimationFrame(function () { playDemos(group); });
    }
  }

  function playBar() {
    var note = reduced() ? "Your computer asks for less motion, so these wait until you press Play." : "";
    return el("div", { class: "row play-row" }, [
      el("button", { type: "button", class: "btn", id: "play", text: reduced() ? "Play" : "Play again",
                     onclick: function () { playDemos(document.querySelector(".options")); say(""); } }),
      note ? el("p", { class: "hint", text: note }) : null
    ]);
  }

  function optionCard(q, o) {
    var group = Object.keys(o.render || {})[0] || "words";
    var value = (o.render || {})[group] || "line";
    var id = "opt-" + q.id + "-" + o.id;
    var chosen = S.answers[q.id] === o.id;
    var drawing = Samples.draw(group, value, o, { name: displayName(), line: S.one_line });
    var labelKids = group === "words" ? [drawing] : [drawing, el("span", { class: "opt-text", text: o.label })];
    return el("div", { class: "opt" + (chosen ? " is-chosen" : "") }, [
      el("input", { type: "radio", class: "vh", name: "q-" + q.id, id: id, value: o.id, checked: chosen,
                    onchange: function () {
                      S.answers[q.id] = o.id;
                      S.queriesKey = "";
                      save();
                      Array.prototype.forEach.call(document.querySelectorAll(".opt"), function (n) { n.classList.remove("is-chosen"); });
                      document.getElementById(id).parentNode.classList.add("is-chosen");
                      say("");
                    } }),
      el("label", { for: id, class: "opt-label" }, labelKids)
    ]);
  }

  // --------------------------------------------------------- References

  function partialIntake() {
    var out = { site_type: S.site_type, subject: { name: S.name.trim(), one_line: S.one_line.trim() },
                anchors: anchorsList(), private_terms: privateList(), quiz_answers: S.answers, round: S.round };
    if (S.words !== null) { out.search_words = boxWords(); }
    return out;
  }

  function boxWords() {
    return String(S.words || "").split(/[,\n]/).map(function (w) { return w.trim(); }).filter(Boolean);
  }

  var searchTimer = 0;

  function loadQueries(force) {
    var body = partialIntake();
    var key = JSON.stringify(body);
    window.clearTimeout(searchTimer);
    if (!force && key === S.queriesKey && S.queries) { return; }
    S.queriesKey = key;
    post("/queries", body).then(function (r) {
      if (S.queriesKey !== key) { return; }
      S.queries = r.ok ? r.data.queries || [] : [];
      S.leftOut = r.ok ? r.data.left_out || [] : [];
      if (r.ok && S.words === null) { S.autoWords = r.data.words || []; }
      save();
      showSearches();
    }).catch(function () {
      S.queries = [];
      showSearches();
    });
  }

  function showSearches() {
    var links = document.getElementById("links");
    if (!links) { return; }
    links.parentNode.replaceChild(linksBlock(), links);
    var box = document.getElementById("search-words");
    if (S.words === null) { box.value = (S.autoWords || []).join(", "); }
    tell(document.getElementById("words-note"), leftOutText(), false);
  }

  function leftOutText() {
    function named(why) {
      return arr(S.leftOut).filter(function (x) { return x.why === why; }).map(function (x) { return "\u201c" + x.text + "\u201d"; }).join(", ");
    }
    var shy = named("private");
    var long = named("long");
    return [shy ? "Left out because it is on your private list: " + shy + "." : "",
            long ? "Left out because a search needs one to three words: " + long + "." : ""].filter(Boolean).join(" ");
  }

  function linksBlock() {
    var box = el("div", { id: "links", class: "links", "aria-live": "polite" });
    if (S.queries === null) {
      box.appendChild(el("p", { class: "hint", text: "Building the links." }));
      return box;
    }
    if (!S.queries.length) {
      box.appendChild(el("p", { class: "hint" }, ["Type a word or two above and the links appear here. ",
        S.words !== null ? el("button", { type: "button", class: "link", text: "Fill it from my answers again", onclick: function () {
          S.words = null;
          save();
          loadQueries(true);
          focusSoon("search-words");
        } }) : null]));
      return box;
    }
    var by = {};
    P.sources.forEach(function (s) { by[s.id] = s; });
    var order = P.sources.map(function (s) { return s.id; });
    var groups = {};
    S.queries.forEach(function (q) { (groups[q.source] = groups[q.source] || []).push(q); });
    Object.keys(groups).sort(function (a, b) { return order.indexOf(a) - order.indexOf(b); }).forEach(function (id) {
      var source = by[id] || { name: id };
      box.appendChild(el("div", { class: "group" }, [
        el("h3", {}, [source.name, source.signs_in ? el("span", { class: "aside", text: " asks you to sign in" }) : null]),
        el("ul", {}, groups[id].map(function (q) { return el("li", {}, [outside(q.url, q.text, source.name)]); }))
      ]));
    });
    return box;
  }

  // A link to another site: always in a new tab, and that site is not told where the owner came from.
  function outside(href, text, name) {
    return el("a", { href: href, target: "_blank", rel: "noopener noreferrer", text: text },
      [el("span", { class: "vh", text: " (opens " + name + " in a new tab)" })]);
  }

  function searchBlock() {
    return el("section", { class: "block", id: "references-search", "aria-labelledby": "search-title" }, [
      el("h2", { id: "search-title", text: "Searches to get you going" }),
      field("search-words", "Words to search for", textArea(S.words !== null ? S.words : (S.autoWords || []).join(", "), function (v) {
        S.words = v;
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(function () { loadQueries(false); }, 500);
      }, 2), "From your answers, one to three words each, with commas between them. Change them and the links change too."),
      el("p", { class: "msg", id: "words-note", role: "status", "aria-live": "polite", text: leftOutText() }),
      linksBlock(),
      el("button", { type: "button", class: "btn btn-small", text: "Other searches",
                     onclick: function () { S.round += 1; loadQueries(true); } }),
      el("div", { class: "browse" }, [el("h3", { text: "Or look around a gallery" }), el("ul", {}, P.browse.map(function (b) {
        return el("li", {}, [outside(b.url, "Browse " + b.name, b.name), el("span", { class: "aside", text: ", " + b.what })]);
      }))]),
      el("p", { class: "hint", text: "Every link opens in a new tab; this page stays here." })
    ]);
  }

  function screenReferences(main) {
    loadQueries(false);
    var sec = el("section", { class: "screen" }, heading("References",
      "Find a few things that look the way you have in mind. Anywhere is fine."));
    sec.appendChild(el("p", { class: "skip-refs" }, [el("button", { type: "button", class: "btn", id: "skip-refs",
      text: "I'd rather Claude looked for me", onclick: function () { go("structure"); } }),
      el("span", { class: "aside", text: " Skips this screen. Claude then searches by itself, which takes longer." })]));
    var brief = el("div", { class: "block" }, [field("brief", "In your own words: how should it look, and how should things be presented?",
      textArea(S.brief, function (v) { S.brief = v; }, 4))]);
    sec.appendChild(el("div", { class: "halves" }, [searchBlock(), el("div", {}, [handOver(), brief])]));
    sec.appendChild(el("div", { class: "cards", id: "cards" }, S.refs.map(refCard)));
    main.appendChild(sec);
  }

  function handOver() {
    var status = el("p", { class: "msg", id: "ref-msg", role: "status", "aria-live": "polite" });
    var file = el("input", { type: "file", id: "ref-file", class: "vh", tabindex: "-1", "aria-hidden": "true", multiple: true,
                             accept: "image/png,image/jpeg,image/webp,image/gif",
                             onchange: function (e) { addFiles(e.target.files); e.target.value = ""; } });
    function addLink() {
      if (!S.linkDraft.trim()) { tell(status, "Paste a link first.", true); return; }
      var address = webAddress(S.linkDraft);
      if (!address) { tell(status, "That does not look like a web address.", true); return; }
      var id = addReference({ kind: "link", url: address });
      S.linkDraft = "";
      save();
      render();
      focusSoon(id + "-like-type");
    }
    var drop = el("div", { class: "drop", id: "drop" }, [
      el("p", { text: "Drop or paste a screenshot here" }),
      el("button", { type: "button", class: "btn btn-small", text: "Choose a screenshot", onclick: function () { file.click(); } }),
      file
    ]);
    drop.addEventListener("dragover", function (e) { e.preventDefault(); drop.classList.add("is-over"); });
    drop.addEventListener("dragleave", function () { drop.classList.remove("is-over"); });
    drop.addEventListener("drop", function (e) {
      e.preventDefault();
      drop.classList.remove("is-over");
      addFiles(e.dataTransfer.files);
    });
    return el("div", { class: "block" }, [
      el("h2", { text: "Add what you found" }),
      el("p", { class: "hint", text: "Three to eight is plenty, and none is fine too. Tick what you like in each one." }),
      el("div", { class: "handover" }, [
        el("div", { class: "field" }, [
          el("label", { for: "ref-link", class: "label", text: "Paste a link" }),
          el("div", { class: "row" }, [
            textInput(S.linkDraft, function (v) { S.linkDraft = v; }, { id: "ref-link", type: "url", inputmode: "url", placeholder: "https://",
              onkeydown: function (e) { if (e.key === "Enter") { e.preventDefault(); addLink(); } } }),
            el("button", { type: "button", class: "btn", text: "Add link", onclick: addLink })
          ])
        ]),
        drop
      ]),
      status
    ]);
  }

  function addFiles(list) {
    var status = document.getElementById("ref-msg");
    Array.prototype.forEach.call(list || [], function (f) {
      if (!/^image\/(png|jpeg|webp|gif)$/.test(f.type)) { tell(status, (f.name || "That file") + " is not a picture. PNG, JPEG, WebP or GIF only.", true); return; }
      if (f.size > P.limits.ref_bytes) { tell(status, (f.name || "That picture") + " is larger than 10 MB.", true); return; }
      tell(status, "Adding " + (f.name || "the screenshot") + ".");
      var reader = new FileReader();
      reader.onload = function () {
        var data = String(reader.result).split(",")[1] || "";
        post("/ref", { name: f.name || "pasted-screenshot.png", data_base64: data }).then(function (r) {
          if (!r.ok) { tell(status, r.data.error || "That picture could not be added.", true); return; }
          return thumbnail(f).then(function (thumb) {
            addReference({ kind: "image", file: r.data.file, name: f.name || "screenshot", thumb: thumb });
            save();
            if (S.step === "references") { render(); status = document.getElementById("ref-msg"); focusSoon("ref-" + S.refSeq + "-like-type"); }
            tell(status, "Added. Tick what you like in it.");
          });
        }).catch(function () { tell(status, "That picture could not be added. Try again; if it fails again, tell Claude in the chat.", true); });
      };
      reader.readAsDataURL(f);
    });
  }

  function thumbnail(file) {
    return new Promise(function (resolve) {
      var src = URL.createObjectURL(file);
      var pic = document.createElement("img");
      pic.onload = function () {
        var w = Math.min(360, pic.naturalWidth || 360);
        var h = Math.max(1, Math.round((pic.naturalHeight || 240) * w / (pic.naturalWidth || 360)));
        var c = document.createElement("canvas");
        c.width = w;
        c.height = h;
        c.getContext("2d").drawImage(pic, 0, 0, w, h);
        URL.revokeObjectURL(src);
        try { resolve(c.toDataURL("image/jpeg", 0.75)); } catch (e) { resolve(""); }
      };
      pic.onerror = function () { URL.revokeObjectURL(src); resolve(""); };
      pic.src = src;
    });
  }

  function refCard(r, i) {
    var title = r.kind === "image" ? (r.name || r.file.replace(/^refs\//, "")) : r.url.replace(/^https?:\/\//, "");
    var preview = null;
    if (r.kind === "image" && r.thumb) {
      preview = document.createElement("img");
      preview.src = r.thumb;
      preview.alt = "Your screenshot " + title;
      preview.className = "thumb";
    } else if (r.kind === "image") {
      preview = el("span", { class: "thumb thumb-text", text: "Screenshot" });
    }
    var other = function (list, value, checked) {
      // ticking "like" clears "not this part" for the same part, and the other way round
      var opposite = list === r.likes ? r.dislikes : r.likes;
      var at = opposite.indexOf(value);
      if (checked && at >= 0) {
        opposite.splice(at, 1);
        var box = document.getElementById("ref-" + r.id.slice(1) + (list === r.likes ? "-not-" : "-like-") + value);
        if (box) { box.checked = false; }
      }
    };
    return el("article", { class: "card-ref", "aria-label": "Reference " + (i + 1) }, [
      el("div", { class: "card-head" }, [preview,
        el("p", { class: "card-title" }, [el("span", { class: "hint", text: "Reference " + (i + 1) + (r.kind === "link" ? ", a link" : ", a screenshot") }), el("br"),
          r.kind === "link" ? el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer", text: title }) : el("span", { text: title })])]),
      el("fieldset", { class: "ticks" }, [el("legend", { class: "label", text: "What you like in it" })].concat(PARTS.map(function (p) {
        return tick("ref-" + r.id.slice(1) + "-like-" + p[0], p[1], r.likes, p[0], function (c) { other(r.likes, p[0], c); });
      }))),
      el("fieldset", { class: "ticks" }, [el("legend", { class: "label", text: "What you do not like in it" })].concat(PARTS.map(function (p) {
        return tick("ref-" + r.id.slice(1) + "-not-" + p[0], p[1], r.dislikes, p[0], function (c) { other(r.dislikes, p[0], c); });
      }))),
      field("ref-" + r.id.slice(1) + "-note", "A note", textInput(r.note, function (v) { r.note = v; })),
      el("button", { type: "button", class: "btn btn-small", text: "Remove", "aria-label": "Remove reference " + (i + 1),
                     onclick: function () {
                       S.refs.splice(i, 1);
                       if (r.kind === "image") { post("/unref", { file: r.file }).catch(function () {}); }  // its file goes too
                       save();
                       render();
                       focusSoon("ref-link");
                     } })
    ]);
  }

  // --------------------------------------------------------- Structure

  function screenStructure(main) {
    var st = S.structure;
    var sec = el("section", { class: "screen" }, heading("Structure",
      "The new site follows this exactly: the sections you keep, in the order you set.").concat([noteFor("structure")]));
    sec.appendChild(el("div", { class: "block" }, [
      field("goal", "What is this site for?", textInput(st.goal, function (v) { st.goal = v; })),
      field("action", "What is the one thing a visitor should do?", textInput(st.primary_action, function (v) { st.primary_action = v; })),
      field("visitors", "Who visits?", textInput(st.visitors, function (v) { st.visitors = v; }))
    ]));
    var rows = st.sections.map(function (s, i) { return sectionRow(s, i); });
    sec.appendChild(el("div", { class: "block" }, [
      el("h2", { text: "Sections, top to bottom" }),
      el("p", { class: "hint", text: "These are the sections on the site now. Move them, rename them, cut them, and add any that are missing." }),
      el("ol", { class: "sections" }, rows),
      el("button", { type: "button", class: "btn", id: "add-section", text: "Add a section", onclick: function () {
        st.sections.push({ name: "", purpose: "", status: "new", was: "" });
        save();
        render();
        focusSoon("sec-name-" + (st.sections.length - 1));
      } })
    ]));
    sec.appendChild(el("div", { class: "block" }, [field("first-screen", "What should people see first, before they scroll?",
      textArea(st.first_screen, function (v) { st.first_screen = v; }, 2))]));
    main.appendChild(sec);
  }

  function sectionRow(s, i) {
    var st = S.structure;
    var n = st.sections.length;
    function move(by) {
      var j = i + by;
      if (j < 0 || j >= n) { return; }
      var tmp = st.sections[j];
      st.sections[j] = s;
      st.sections[i] = tmp;
      save();
      render();
      focusSoon("sec-" + (by < 0 ? "up-" : "down-") + j);
    }
    var cut = s.status === "cut";
    var label = s.name.trim() || "the new section";
    var was = s.was && s.was !== s.name.trim() && s.status !== "new" ? "Was: " + s.was : s.status === "new" ? "New" : "";
    return el("li", { class: "sec" + (cut ? " is-cut" : "") }, [
      el("span", { class: "sec-num", "aria-hidden": "true", text: String(i + 1) }),
      el("div", { class: "sec-fields" }, [
        el("label", { class: "vh", for: "sec-name-" + i, text: "Name of section " + (i + 1) }),
        textInput(s.name, function (v) { s.name = v; }, { id: "sec-name-" + i, class: "input sec-name", placeholder: "Section name", disabled: cut }),
        el("label", { class: "vh", for: "sec-purpose-" + i, text: "What section " + (i + 1) + " is for" }),
        textInput(s.purpose, function (v) { s.purpose = v; }, { id: "sec-purpose-" + i, placeholder: "What it is for, in one line", disabled: cut }),
        was || cut ? el("p", { class: "hint", text: cut ? "Cut. It will not be on the new site." : was }) : null
      ]),
      el("div", { class: "sec-tools" }, [
        el("button", { type: "button", class: "btn btn-small", id: "sec-up-" + i, text: "Up", "aria-label": "Move " + label + " up",
                       disabled: i === 0, onclick: function () { move(-1); } }),
        el("button", { type: "button", class: "btn btn-small", id: "sec-down-" + i, text: "Down", "aria-label": "Move " + label + " down",
                       disabled: i === n - 1, onclick: function () { move(1); } }),
        s.status === "new"
          ? el("button", { type: "button", class: "btn btn-small", id: "sec-cut-" + i, text: "Remove", "aria-label": "Remove " + label,
                           onclick: function () { st.sections.splice(i, 1); save(); render(); focusSoon("add-section"); } })
          : el("button", { type: "button", class: "btn btn-small", id: "sec-cut-" + i, text: cut ? "Keep" : "Cut",
                           "aria-label": (cut ? "Keep " : "Cut ") + label, "aria-pressed": cut ? "true" : "false",
                           onclick: function () { s.status = cut ? "keep" : "cut"; save(); render(); focusSoon("sec-cut-" + i); } })
      ])
    ]);
  }

  // ------------------------------------------------------------ submit

  var FIELD_STEP = [[/^(site_type)/, "found"], [/^(subject|anchors|proof|must_keep|keep_axes|locks|private_terms|brief)/, "about"],
                    [/^quiz_answers/, "taste"], [/^references/, "references"], [/^structure/, "structure"]];

  function showProblems(list) {
    var box = document.getElementById("problems");
    if (!box) { return; }
    box.textContent = "";
    box.appendChild(el("div", { class: "problems", role: "alert" }, [
      el("h2", { text: "Not sent yet. A few things to fix first:" }),
      el("ul", {}, list.map(function (p) {
        var step = null;
        FIELD_STEP.forEach(function (m) { if (!step && m[0].test(p)) { step = m[1]; } });
        // the page checks first, so this is rare: the part after the first colon says it in words
        var text = p.indexOf(": ") > 0 ? p.slice(p.indexOf(": ") + 2) : p;
        return el("li", {}, [text.charAt(0).toUpperCase() + text.slice(1) + ". ", step && step !== "structure"
          ? el("button", { type: "button", class: "link", text: "Go to " + step.charAt(0).toUpperCase() + step.slice(1), onclick: function () { go(step); } })
          : null]);
      }))
    ]));
  }

  // What stops Send, in the order of the screens: where it is, the field, and what to do about it.
  function unfinished() {
    var out = [];
    function need(step, id, text) { out.push({ step: step, id: id, text: text }); }
    if (!S.name.trim()) { need("about", "name", "Claude needs a name here: " + (isBusiness() ? "the company's or the product's." : "yours.")); }
    if (!S.one_line.trim()) { need("about", "one-line", "Claude needs an answer to this one. A few words are enough."); }
    if (S.proofClaim.trim()) { need("about", "proof-source", "Say where this result comes from, or empty the box next to it."); }
    if (S.proofSource.trim()) { need("about", "proof-claim", "Say what happened, or empty the box next to it."); }
    var bad = colourCodes().bad;
    if (bad.length) { need("about", "lock-colors", (bad.length === 1 ? bad[0] + " is not a colour code" : bad.join(", ") + " are not colour codes") + ". Pick from the colours below, or take it out."); }
    if (S.linkDraft.trim()) { need("references", "ref-link", "This is not a web address yet, so it was not added. Put it right, or empty the box."); }
    S.structure.sections.forEach(function (s, i) {
      if (s.name.trim() || s.status === "cut") { return; }
      if (s.was) { need("structure", "sec-name-" + i, "This section needs a name. It was called " + s.was + "."); }
      else if (s.purpose.trim()) { need("structure", "sec-name-" + i, "This section has a description and no name. Give it a name, or remove it."); }
    });
    return out;
  }

  // Says what is missing under its own field, and stops saying it as soon as the owner types there.
  function flag(id, text) {
    var input = document.getElementById(id);
    if (!input) { return; }
    var shut = input.closest("details");
    if (shut) { shut.open = true; }
    var note = el("p", { class: "field-error", id: id + "-error", text: text });
    var described = input.getAttribute("aria-describedby");
    (input.closest(".field, .sec-fields") || input.parentNode).appendChild(note);
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", described ? described + " " + note.id : note.id);
    input.addEventListener("input", function clear() {
      input.removeEventListener("input", clear);
      input.removeAttribute("aria-invalid");
      if (described) { input.setAttribute("aria-describedby", described); } else { input.removeAttribute("aria-describedby"); }
      if (note.parentNode) { note.parentNode.removeChild(note); }
    });
  }

  function stopOn(list) {
    var first = list[0];
    fixing = first.step;
    if (S.step === first.step) { render(); } else { go(first.step); }
    var more = list.filter(function (p) { return p.step !== first.step; }).length;
    window.requestAnimationFrame(function () {  // after the screen has changed and taken its own focus
      window.setTimeout(function () {
        list.forEach(function (p) { if (p.step === first.step) { flag(p.id, p.text); } });
        say("Not sent yet. Put this right, then press Send to Claude." + (more ? " There is more to fix on another screen." : ""));
        var field = document.getElementById(first.id);
        if (field) { field.focus(); }
      }, 30);
    });
  }

  function send() {
    leave();
    var missing = unfinished();
    if (missing.length) { stopOn(missing); return; }
    var btn = document.getElementById("next");
    if (btn) { btn.disabled = true; }
    say("Sending.");
    post("/submit", saver.signed(buildIntake())).then(function (r) {
      if (saver.answered(r)) { return; }
      if (r.ok) {
        submitted = true;
        saver.stop();
        dropFromTab();
        render();
        focusSoon("screen-title");
        return;
      }
      if (btn) { btn.disabled = false; }
      say("");
      showProblems(r.data.problems || [r.data.error || "Something went wrong and the answers were not sent. Try once more, then tell Claude in the chat."]);
    }).catch(function () {
      if (btn) { btn.disabled = false; }
      say("This page has lost touch with Claude. Go back to the chat and say so; your answers are kept.");
    });
  }

  function changedElsewhere(text) {
    replaced = text;
    dropFromTab();  // so the reload shows the newer answers
    render();
    focusSoon("screen-title");
  }

  function screenReplaced(main) {
    main.appendChild(el("section", { class: "screen", role: "alert" }, heading("This page is open twice", replaced).concat([
      el("button", { type: "button", class: "btn btn-main", text: "Reload this page", onclick: function () { location.reload(); } })
    ])));
  }

  function screenSent(main) {
    main.appendChild(el("section", { class: "screen" }, heading("Sent to Claude", "Go back to the chat now: Claude carries on there. Your answers are saved, and you can close this tab.").concat([
      el("p", { text: "Next come three boards with ideas for the look, in a new page. Expect a wait of some minutes, and longer if Claude looks for examples itself." })
    ])));
  }

  var SCREENS = { found: screenFound, about: screenAbout, taste: screenTaste, references: screenReferences, structure: screenStructure };

  // -------------------------------------------------------------- start

  Page.stage("intake", function (payload) {
    P = payload;
    var saved = null;
    try { saved = JSON.parse(sessionStorage.getItem("deslop-" + Page.token) || "null"); } catch (e) { saved = null; }
    var mine = !!saved && saved.seed === P.quiz.seed && upToDate(saved.at);
    var resumed = !mine && !!P.progress;
    S = mine ? saved : resumed ? initState(P.progress, true) : initState(P.draft, false);
    var from = mine ? { page: saved.at.page, n: saved.at.n, revision: saved.at.revision } : null;
    S.at = mine ? saved.at : { revision: P.revision };
    var h = parseHash();
    if (h.step) { S.step = h.step; S.q = h.q; }
    show(S.step, S.q, false);
    saver = Page.autosave(draftBody, { revision: P.revision, after: from, kept: keepInTab, changed: changedElsewhere });
    saver.settle();  // what the page opened with needs no saving; autosave starts with the first answer
    if (resumed) { say("Your earlier answers are back. Carry on where you stopped."); }
    window.addEventListener("hashchange", onHash);
    Samples.onMotionChange(function () {
      if (submitted || S.step !== "taste" || P.quiz.questions[S.q].kind !== "motion") { return; }
      var at = document.activeElement && document.activeElement.id;
      render();  // the Play button and its note follow the setting; nothing moves by itself once motion is reduced
      if (at) { focusSoon(at); }
    });
    document.addEventListener("paste", function (e) {
      if (S.step !== "references" || !e.clipboardData) { return; }
      var files = [];
      Array.prototype.forEach.call(e.clipboardData.items || [], function (it) {
        if (it.kind === "file" && /^image\//.test(it.type)) { files.push(it.getAsFile()); }
      });
      if (files.length) { e.preventDefault(); addFiles(files); }
    });
    var resizeTimer = 0;
    window.addEventListener("resize", function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(fitSpecimens, 150);
    });
  });
}());
