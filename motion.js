/* Soie Clinics motion layer: quiet, slow, never bouncy.
   Extends the existing script.js contract ([data-reveal] -> .is-in, threads,
   films) rather than adding a second system. Loaded after script.js; its top
   level runs before script.js boots (DOMContentLoaded), so the reveal markers
   set here are picked up by initReveals.
   Rules: transform/opacity only, hidden start states only under html.js,
   loops run only on screen in a visible tab, reduced motion = no loops,
   no auto-advance, no intro. RTL mirrors every horizontal movement. */
(function () {
  'use strict';
  var root = document.documentElement;
  var $ = function (s, c) { return (c || document).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || document).querySelectorAll(s)); };
  var mq = function (q) { try { return window.matchMedia(q).matches; } catch (e) { return false; } };
  var reduce = mq('(prefers-reduced-motion: reduce)');
  var rtl = root.dir === 'rtl';
  var IO = 'IntersectionObserver' in window;
  var t = function (s) { return window.SoieI18n ? window.SoieI18n.t(s) : s; };
  var STAGGER = 70;

  /* Run fn(true/false) as an element becomes live: on screen AND tab visible. */
  function whenLive(el, threshold, fn) {
    var inView = false;
    function sync() { fn(inView && !document.hidden); }
    if (!IO) { inView = true; sync(); return; }
    new IntersectionObserver(function (es) { inView = es[es.length - 1].intersectionRatio >= threshold && es[es.length - 1].isIntersecting; sync(); },
      { threshold: [0, threshold] }).observe(el);
    document.addEventListener('visibilitychange', sync);
  }
  function once(el, threshold, fn) {
    if (!IO || reduce) { fn(); return; }
    var io = new IntersectionObserver(function (es) {
      if (es[0].isIntersecting) { io.disconnect(); fn(); }
    }, { threshold: threshold });
    io.observe(el);
  }
  function onHold(el, pause, resume) {
    ['mouseenter', 'focusin', 'touchstart', 'pointerdown'].forEach(function (e) { el.addEventListener(e, pause, { passive: true }); });
    ['mouseleave', 'focusout'].forEach(function (e) { el.addEventListener(e, resume); });
  }

  /* ---------------------------------------------------------------- 1a intro */
  function intro() {
    if (!root.classList.contains('m-intro')) return;
    var done = false;
    function finish() {
      if (done) return;
      done = true;
      try { sessionStorage.setItem('soie-intro', '1'); } catch (e) { /* private mode */ }
      root.classList.add('m-intro-out');
      setTimeout(function () { root.classList.remove('m-intro', 'm-intro-out'); }, 500);
    }
    setTimeout(finish, 1300);
    ['click', 'keydown', 'touchstart', 'wheel'].forEach(function (e) {
      window.addEventListener(e, finish, { once: true, passive: true });
    });
  }

  /* ---------------------------------------------------------------- 1c groups + images */
  var GROUPS = '.ticks, .device-grid, .blog-list, .feat-grid, .cat-grid, .services__grid, .mini-steps, .branches, .svc__aside';
  function groups() {
    $$(GROUPS).forEach(function (g) {
      var kids = Array.prototype.filter.call(g.children, function (c) { return c.nodeType === 1; });
      kids.forEach(function (c, i) {
        if (!c.hasAttribute('data-reveal')) c.setAttribute('data-reveal', '');
        c.setAttribute('data-reveal-delay', String(Math.min(i, 8)));
      });
      g.classList.add('m-group');
    });
    $$('.feat, .cat-card').forEach(function (c, i, all) {
      if (!c.hasAttribute('data-reveal-delay')) c.setAttribute('data-reveal-delay', String(Array.prototype.indexOf.call(c.parentNode.children, c) % 8));
    });
    $$('.device-card__image, .about__media, .branch-map, .m-care-media').forEach(function (el) {
      el.classList.add('m-img');
      if (!el.hasAttribute('data-reveal') && !el.closest('[data-reveal]')) el.setAttribute('data-reveal', '');
    });
  }

  /* ---------------------------------------------------------------- hero silk (redesign 4.1)
     The poster is a CSS background (preloaded, LCP). The video is attached
     only when motion is allowed and Save-Data is off, and plays only while
     the hero is on screen. The header sits over the hero until it passes. */
  function heroSilk() {
    var hero = $('.hero-silk-section');
    if (!hero) return;
    root.classList.add('has-silk-hero');
    if (IO) {
      new IntersectionObserver(function (es) {
        root.classList.toggle('past-hero', !es[0].isIntersecting);
      }, { rootMargin: '-72px 0px 0px 0px' }).observe(hero);
    }
    var v = $('video.hero-silk', hero);
    var conn = navigator.connection || {};
    if (!v || reduce || conn.saveData) return;
    var wide = mq('(min-width: 781px)');
    v.poster = v.getAttribute(wide ? 'data-poster-desktop' : 'data-poster-mobile');
    v.muted = true;
    v.src = v.getAttribute(wide ? 'data-src-desktop' : 'data-src-mobile');
    v.addEventListener('playing', function () { hero.classList.add('is-playing'); });
    function play() { var p = v.play(); if (p && p.catch) p.catch(function () { /* autoplay refused: poster stays */ }); }
    if (!IO) { play(); return; }
    whenLive(hero, 0.05, function (on) { if (on) play(); else v.pause(); });
  }

  /* ---------------------------------------------------------------- 2b treatments strip */
  function marquee() {
    $$('.m-marquee').forEach(function (box) {
      if (reduce) { box.classList.add('is-static'); return; }
      $$('.m-track', box).forEach(function (track) {
        var clone = track.cloneNode(true);
        clone.setAttribute('aria-hidden', 'true');
        $$('a', clone).forEach(function (a) { a.tabIndex = -1; });
        track.parentNode.appendChild(clone);
      });
      whenLive(box, 0, function (live) { box.classList.toggle('is-running', live); });
    });
  }

  /* ---------------------------------------------------------------- 2c care: entrance, chips, cycle
     Markup comes from tools/build.py care_section (EN and AR). Static unless
     motion is allowed: .care-anim switches on the hidden start states. */
  function careMotion() {
    var sec = $('.sig-care');
    var rows = sec ? $$('.care-row', sec) : [];
    if (!rows.length || reduce || !IO) return;
    sec.classList.add('care-anim');

    // heading: one overflow mask per word (text stays one readable heading)
    var h = $('.care-title', sec);
    if (h && !h.querySelector('.cw')) {
      var words = h.textContent.trim().split(/\s+/);
      h.setAttribute('aria-label', h.textContent.trim());
      h.textContent = '';
      words.forEach(function (w, i) {
        var mask = document.createElement('span'), inner = document.createElement('span');
        mask.className = 'cw'; mask.setAttribute('aria-hidden', 'true');
        inner.textContent = w; inner.style.setProperty('--i', i);
        mask.appendChild(inner); h.appendChild(mask);
        if (i < words.length - 1) h.appendChild(document.createTextNode(' '));
      });
    }

    // the same chip height for every row, and the full-bleed sheen geometry
    function measure() {
      var max = 0;
      rows.forEach(function (r) { var ul = $('.care-chips ul', r); if (ul) max = Math.max(max, ul.scrollHeight); });
      if (max) sec.style.setProperty('--chips-h', max + 'px');
      var vw = document.documentElement.clientWidth;
      rows.forEach(function (r) {
        var left = r.getBoundingClientRect().left;
        r.style.setProperty('--bleed-l', (-left) + 'px');
        r.style.setProperty('--bleed-w', vw + 'px');
      });
    }
    measure();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
    window.addEventListener('load', measure);
    window.addEventListener('resize', measure);
    rows[0].classList.add('is-open');   // reserve one chip row from the start: no height change later

    var current = 0, timer = null, resumeTimer = null, started = false, live = false, held = false;
    function activate(n, timed) {
      current = n;
      rows.forEach(function (r, k) {
        r.classList.toggle('is-active', k === n);
        r.classList.toggle('is-open', k === n);
        r.classList.remove('is-timing');
      });
      if (timed) { void rows[n].offsetWidth; rows[n].classList.add('is-timing'); }
    }
    function run() {
      clearTimeout(timer);
      if (!started || held || !live) {
        rows.forEach(function (r) { r.classList.remove('is-timing'); });
        return;
      }
      activate(current, true);
      timer = setTimeout(function () { current = (current + 1) % rows.length; run(); }, 3600);
    }
    function hold(k) {
      held = true;
      clearTimeout(timer); clearTimeout(resumeTimer);
      if (started) activate(k, false);
    }
    function release() {
      clearTimeout(resumeTimer);
      resumeTimer = setTimeout(function () { held = false; run(); }, 6000);
    }
    rows.forEach(function (r, k) {
      r.addEventListener('mouseenter', function () { hold(k); });
      r.addEventListener('focusin', function () { hold(k); });
      r.addEventListener('touchstart', function () { hold(k); }, { passive: true });
      r.addEventListener('mouseleave', release);
      r.addEventListener('focusout', function (e) { if (!r.contains(e.relatedTarget)) release(); });
      r.addEventListener('touchend', release, { passive: true });
    });

    once(sec, 0.3, function () {
      sec.classList.add('is-in');
      setTimeout(function () {
        sec.classList.add('care-ready');
        started = true;
        if (held) { activate(current, false); return; }
        run();
      }, 2300);
    });
    whenLive(sec, 0, function (v) { live = v; run(); });
  }

  /* ---------------------------------------------------------------- 2d results: silk unveil + segment-driven advance
     Markup: tools/build.py results_cards (data in content/results.json).
     The fill animation's animationend drives every advance, so the line and
     the row cannot drift apart. */
  function resultsMotion() {
    var sec = $('#results');
    var row = sec ? $('.results__row', sec) : null;
    if (!row) return;
    var cards = $$('.result-card', row);
    var segsBox = $('.results__segs', sec);
    var toggle = $('.results__toggle', sec);
    if (!cards.length || !segsBox) return;

    var wide = window.matchMedia ? window.matchMedia('(min-width: 781px)') : { matches: false };
    var segs = [], stop = 0, programmatic = 0;
    function stopsCount() { return Math.max(1, cards.length - (wide.matches ? 4 : 1) + 1); }
    function buildSegs() {
      var n = stopsCount();
      if (segs.length === n) return;
      segsBox.innerHTML = '';
      segs = [];
      for (var i = 0; i < n; i++) {
        var s = document.createElement('span');
        s.appendChild(document.createElement('i'));
        segsBox.appendChild(s); segs.push(s);
      }
      stop = Math.min(stop, n - 1);
    }
    function edge(el, end) { var r = el.getBoundingClientRect(); return rtl ? (end ? r.left : r.right) : (end ? r.right : r.left); }
    function padStart() { var cs = getComputedStyle(row); return parseFloat(rtl ? cs.paddingRight : cs.paddingLeft) || 0; }
    function scrollToStop(k, instant) {
      var target = edge(cards[k]) - (edge(row) + (rtl ? -padStart() : padStart()));
      programmatic = Date.now();
      row.scrollBy({ left: target, behavior: instant || reduce ? 'auto' : 'smooth' });
    }
    function nearestStop() {
      var origin = edge(row) + (rtl ? -padStart() : padStart()), best = 0, dist = Infinity;
      cards.forEach(function (c, k) { var d = Math.abs(edge(c) - origin); if (d < dist) { dist = d; best = k; } });
      var atEnd = Math.abs(row.scrollWidth - row.clientWidth - Math.abs(row.scrollLeft)) < 4;
      return atEnd ? segs.length - 1 : Math.min(best, segs.length - 1);
    }
    function mark(k, animate) {
      stop = k;
      segs.forEach(function (s, j) {
        s.classList.toggle('is-done', !reduce && j < k);
        s.classList.toggle('is-current', reduce && j === k);
        s.classList.remove('is-active');
      });
      if (animate && !reduce) { void segs[k].offsetWidth; segs[k].classList.add('is-active'); }
    }
    buildSegs();
    mark(0, false);

    // reduced motion (or no observer): no entrance, no advance; segments only mark the position
    if (reduce || !IO) {
      if (toggle) toggle.hidden = true;
      row.addEventListener('scroll', function () { mark(nearestStop(), false); }, { passive: true });
      if (wide.addEventListener) wide.addEventListener('change', function () { buildSegs(); mark(nearestStop(), false); });
      return;
    }

    // entrance timing (ms from the trigger)
    sec.classList.add('r-anim');
    var set = function (el, ms) { if (el) el.style.setProperty('--d', ms + 'ms'); };
    set($('.results__title', sec), 0);
    set($('.results__lead', sec), 100);
    cards.forEach(function (c, k) {
      var start = 200 + 140 * Math.min(k, 2);
      set($('.result-card__cover', c), start);
      set($('.result-card__photo img', c), start);
      set($('.result-card__cap', c), start + 400);
    });
    var btns = $$('.results__actions .btn', sec);
    set(btns[0], 700); set(btns[1], 800);

    var started = false, live = false, held = false, hovering = false, focused = false, userPaused = false, resumeTimer = null;
    function running() { return started && live && !held && !hovering && !focused && !userPaused; }
    function sync() {
      segsBox.classList.toggle('is-paused', !running());
      if (toggle) {
        toggle.setAttribute('aria-pressed', String(userPaused));
        toggle.setAttribute('aria-label', t(userPaused ? 'Play results' : 'Pause results'));
      }
    }
    segsBox.addEventListener('animationend', function (e) {
      if (!running() || !e.target.parentNode.classList.contains('is-active')) return;
      var next = stop + 1;
      if (next >= segs.length) { scrollToStop(0); mark(0, true); }
      else { scrollToStop(next); mark(next, true); }
      sync();
    });
    function interacted() {
      held = true; sync();
      clearTimeout(resumeTimer);
      resumeTimer = setTimeout(function () { held = false; mark(nearestStop(), true); sync(); }, 6000);
    }
    row.addEventListener('touchstart', interacted, { passive: true });
    row.addEventListener('pointerdown', interacted, { passive: true });
    row.addEventListener('wheel', interacted, { passive: true });
    row.addEventListener('scroll', function () {
      if (Date.now() - programmatic < 900) return;
      var k = nearestStop();
      if (k !== stop) mark(k, true);
      interacted();
    }, { passive: true });
    row.addEventListener('mouseenter', function () { hovering = true; sync(); });
    row.addEventListener('mouseleave', function () { hovering = false; sync(); });
    row.addEventListener('focusin', function () { focused = true; sync(); });
    row.addEventListener('focusout', function (e) { if (!row.contains(e.relatedTarget)) { focused = false; sync(); } });
    if (toggle) toggle.addEventListener('click', function () { userPaused = !userPaused; sync(); });
    if (wide.addEventListener) wide.addEventListener('change', function () { buildSegs(); mark(nearestStop(), started); sync(); });

    var io = new IntersectionObserver(function (es) {
      if (!es[0].isIntersecting) return;
      io.disconnect();
      var img = $('.result-card__photo img', cards[0]);
      var go = function () {
        if (sec.classList.contains('is-in')) return;
        sec.classList.add('is-in');
        setTimeout(function () { started = true; mark(stop, true); sync(); }, 1600);
      };
      if (img && img.decode) { img.loading = 'eager'; img.decode().then(go, go); }
      setTimeout(go, 600);
    }, { threshold: 0.2 });
    io.observe(sec);
    whenLive(sec, 0.5, function (v) { live = v; sync(); });
    sync();
  }

  /* ---------------------------------------------------------------- 2e reviews */
  function reviews() {
    var strip = $('#rvStrip');
    if (!strip) return;
    var cards = $$('.rv-card', strip);
    var bar = $('.rv-progress');
    var toggle = $('.rv-toggle');
    if (!cards.length) return;
    var timer = null, resumeTimer = null, live = false, userPaused = false, held = false, started = false, programmatic = 0;

    function startEdge(el) { var r = el.getBoundingClientRect(); return rtl ? r.right : r.left; }
    function current() {
      var edge = startEdge(strip), best = 0, dist = Infinity;
      cards.forEach(function (c, k) { var d = Math.abs(startEdge(c) - edge); if (d < dist) { dist = d; best = k; } });
      return best;
    }
    function go(k, instant) {
      var delta = startEdge(cards[k]) - startEdge(strip);
      programmatic = Date.now();
      strip.scrollBy({ left: delta, behavior: instant || reduce ? 'auto' : 'smooth' });
    }
    function restartBar() {
      if (!bar) return;
      bar.classList.remove('is-running');
      void bar.offsetWidth;
      if (running()) bar.classList.add('is-running');
    }
    function running() { return !!toggle && live && !userPaused && !held && !reduce; }  // no toggle in the markup = browse by hand only
    function schedule() {
      clearTimeout(timer);
      restartBar();
      if (!running()) return;
      timer = setTimeout(function () {
        var k = current();
        var atEnd = Math.abs(strip.scrollWidth - strip.clientWidth - Math.abs(strip.scrollLeft)) < 4;
        go(atEnd || k >= cards.length - 1 ? 0 : k + 1);
        schedule();
      }, 5000);
    }
    function interact() {
      held = true;
      clearTimeout(resumeTimer);
      schedule();
      resumeTimer = setTimeout(function () { if (!hovering && !focused) { held = false; schedule(); } }, 6000);
    }
    function sync() {
      if (toggle) {
        toggle.setAttribute('aria-pressed', String(userPaused));
        toggle.setAttribute('aria-label', t(userPaused ? 'Play reviews' : 'Pause reviews'));
      }
      schedule();
    }

    var rv = strip.closest('.rv') || strip;
    ['pointerdown', 'touchstart', 'wheel'].forEach(function (e) {
      rv.addEventListener(e, interact, { passive: true });
    });
    var hovering = false, focused = false;
    rv.addEventListener('mouseenter', function () { hovering = true; held = true; clearTimeout(resumeTimer); schedule(); });
    rv.addEventListener('focusin', function () { focused = true; held = true; clearTimeout(resumeTimer); schedule(); });
    rv.addEventListener('focusout', function (e) {
      if (rv.contains(e.relatedTarget)) return;
      focused = false; clearTimeout(resumeTimer);
      resumeTimer = setTimeout(function () { if (!hovering) { held = false; schedule(); } }, 6000);
    });
    strip.addEventListener('scroll', function () { if (Date.now() - programmatic > 900) interact(); }, { passive: true });
    rv.addEventListener('mouseleave', function () {
      hovering = false; clearTimeout(resumeTimer);
      resumeTimer = setTimeout(function () { if (!focused) { held = false; schedule(); } }, 6000);
    });

    var countN = $('.rv-count__n');
    var countTick = false;
    strip.addEventListener('scroll', function () {
      if (!countN || countTick) return;
      countTick = true;
      requestAnimationFrame(function () { countTick = false; countN.textContent = String(current() + 1); });
    }, { passive: true });
    function step(dir) { interact(); var k = current() + dir; go(Math.max(0, Math.min(cards.length - 1, k))); }
    var prev = $('#rvPrev'), next = $('#rvNext');
    if (prev) prev.addEventListener('click', function () { step(-1); });
    if (next) next.addEventListener('click', function () { step(1); });
    if (toggle) {
      if (reduce) toggle.hidden = true;
      toggle.addEventListener('click', function () { userPaused = !userPaused; sync(); });
    }

    /* the screenshot lives only in the lightbox */
    var dlg = null, img = null;
    function lightbox(src, alt) {
      if (!dlg) {
        dlg = document.createElement('dialog');
        dlg.className = 'rv-lightbox';
        dlg.innerHTML = '<button type="button" class="rv-lightbox__close"></button><img alt="" />';
        img = $('img', dlg);
        var close = $('button', dlg);
        close.textContent = '×';
        close.setAttribute('aria-label', t('Close'));
        close.addEventListener('click', function () { dlg.close(); });
        dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
        dlg.addEventListener('close', function () { held = false; schedule(); });
        document.body.appendChild(dlg);
      }
      img.src = src; img.alt = alt;
      held = true; clearTimeout(resumeTimer); schedule();
      if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', '');
    }
    $$('.rv-card__shot', strip).forEach(function (b) {
      b.addEventListener('click', function () { lightbox(b.getAttribute('data-shot'), b.getAttribute('data-alt') || ''); });
    });

    if (!IO) return;
    var io = new IntersectionObserver(function (es) {
      var e = es[es.length - 1];
      live = e.isIntersecting && e.intersectionRatio >= 0.4 && !document.hidden;
      if (live && !started) { started = true; go(0, true); }
      schedule();
    }, { threshold: [0, 0.4] });
    io.observe(strip);
    document.addEventListener('visibilitychange', function () { if (document.hidden) { live = false; schedule(); } });
    sync();
  }

  /* ---------------------------------------------------------------- 4 service pages */
  function steps() {
    $$('.mini-steps').forEach(function (ol) {
      once(ol, 0.35, function () { ol.classList.add('is-lit'); });
    });
  }
  function infoCounts() {
    $$('.info-card__value').forEach(function (el) {
      var m = /^(\d+)(\D*)$/.exec(el.textContent.trim());
      if (!m || /\bto\b|-|–|إلى/.test(el.textContent)) return;
      var n = parseInt(m[1], 10), suffix = m[2];
      if (reduce || n < 2) return;
      once(el, 0.6, function () {
        var t0 = null;
        function f(ts) {
          if (t0 === null) t0 = ts;
          var p = Math.min(1, (ts - t0) / 900);
          el.textContent = Math.round(n * (1 - Math.pow(1 - p, 3))) + suffix;
          if (p < 1) requestAnimationFrame(f);
        }
        requestAnimationFrame(f);
      });
    });
  }
  function accordion() {
    if (reduce || !Element.prototype.animate) return;
    $$('.acc details').forEach(function (d) {
      var sum = $('summary', d), body = $('.acc__a', d);
      if (!sum || !body) return;
      sum.addEventListener('click', function (e) {
        e.preventDefault();
        if (d.dataset.anim) return;
        d.dataset.anim = '1';
        if (!d.open) {
          d.open = true;
          var h = body.offsetHeight;
          body.animate([{ height: '0px', opacity: 0 }, { height: h + 'px', opacity: 1 }], { duration: 450, easing: 'cubic-bezier(.2,.8,.2,1)' })
            .onfinish = function () { delete d.dataset.anim; };
          d.dispatchEvent(new Event('toggle'));
        } else {
          var h2 = body.offsetHeight;
          body.animate([{ height: h2 + 'px', opacity: 1 }, { height: '0px', opacity: 0 }], { duration: 380, easing: 'cubic-bezier(.2,.8,.2,1)' })
            .onfinish = function () { d.open = false; delete d.dataset.anim; };
        }
      });
    });
  }

  /* ---------------------------------------------------------------- 6 before/after */
  function compareHint() {
    var cmp = $('.cmp');
    if (!cmp || reduce) return;
    once(cmp, 0.5, function () { cmp.classList.add('is-hint'); setTimeout(function () { cmp.classList.remove('is-hint'); }, 1600); });
  }
  function filterFade() {
    var grid = $('#galleryGrid');
    if (!grid || reduce) return;
    $$('.filter').forEach(function (b) {
      b.addEventListener('click', function () {
        grid.classList.remove('is-fading');
        void grid.offsetWidth;
        grid.classList.add('is-fading');
      });
    });
  }

  /* ---------------------------------------------------------------- 8 contact + branch */
  function live() {
    $$('.hours__status, .m-marquee').forEach(function (el) {
      if (reduce) return;
      whenLive(el, 0, function (v) { el.classList.toggle('m-live', v); });
    });
    $$('.branch-map iframe').forEach(function (f) {
      f.addEventListener('load', function () { f.classList.add('is-loaded'); });
      setTimeout(function () { f.classList.add('is-loaded'); }, 4000);
    });
  }

  /* ---------------------------------------------------------------- 9 booking progress */
  function booking() {
    var form = $('#bkForm');
    if (!form) return;
    var line = document.createElement('div');
    line.className = 'bk-progress';
    line.setAttribute('aria-hidden', 'true');
    line.innerHTML = '<span></span>';
    form.insertBefore(line, form.firstChild);
    function update() {
      var done = 0;
      if ($('input[name="bkBranch"]:checked', form)) done++;
      if (($('#bkName') || {}).value) done++;
      if (($('#bkPhone') || {}).value) done++;
      if (($('#bkDate') || {}).value) done++;
      if ($('.slot.is-selected, .slot[aria-pressed="true"]', form)) done++;
      line.style.setProperty('--p', (done / 5).toFixed(2));
    }
    ['input', 'change', 'click'].forEach(function (e) { form.addEventListener(e, function () { setTimeout(update, 0); }); });
    update();
  }

  /* ---------------------------------------------------------------- 10 reading progress */
  function reading() {
    var art = $('.article');
    if (!art) return;
    var line = document.createElement('div');
    line.className = 'read-progress';
    line.setAttribute('aria-hidden', 'true');
    document.body.appendChild(line);
    var pending = false;
    function update() {
      pending = false;
      var r = art.getBoundingClientRect(), h = window.innerHeight;
      var p = Math.min(1, Math.max(0, (h - r.top) / (r.height + h * 0.2)));
      line.style.transform = 'scaleX(' + p.toFixed(3) + ')';
    }
    window.addEventListener('scroll', function () { if (!pending) { pending = true; requestAnimationFrame(update); } }, { passive: true });
    update();
  }

  /* ---------------------------------------------------------------- boot */
  intro();
  groups();
  function boot() {
    [heroSilk, marquee, careMotion, resultsMotion, reviews, steps, infoCounts, accordion, compareHint, filterFade, live, booking, reading].forEach(function (fn) {
      try { fn(); } catch (e) { if (window.console) console.warn('Soie motion:', e); }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
}());
