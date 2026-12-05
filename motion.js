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
    // a fresh visit opens at the top, even where the browser would put back an old scroll position
    var top = !location.hash;
    var done = false;
    function toTop() { if (top && !done) window.scrollTo(0, 0); }
    toTop();
    window.addEventListener('load', function () { toTop(); setTimeout(toTop, 50); });
    function finish(e) {
      if (done) return;
      if (!e) toTop();
      done = true;
      try { sessionStorage.setItem('soie-intro', '1'); } catch (e) { /* private mode */ }
      if (top && 'scrollRestoration' in history) history.scrollRestoration = 'auto';
      root.classList.add('m-intro-out');
      document.dispatchEvent(new Event('soie:intro-done'));
      setTimeout(function () { root.classList.remove('m-intro', 'm-intro-out', 'm-logo'); }, 500);
    }
    var started = false;
    function start() {
      if (started) return;
      started = true;
      root.classList.add('m-logo');
      setTimeout(finish, 1300);
    }
    if (root.classList.contains('m-logo')) start();
    else {
      var img = new Image();
      img.onload = img.onerror = start;
      img.src = '/assets/images/logo.png';
      setTimeout(start, 2500);
    }
    ['click', 'keydown', 'touchstart', 'wheel'].forEach(function (e) {
      window.addEventListener(e, finish, { once: true, passive: true });
    });
  }

  /* ---------------------------------------------------------------- 1c groups + images */
  var GROUPS = '.ticks, .device-grid, .blog-list, .feat-grid, .cat-grid, .services__grid, .mini-steps, .branches, .svc__aside';
  function groups() {
    $$(GROUPS).forEach(function (g) {
      if (g.closest('#technology')) return; // techMotion owns the home devices strip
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
      if (el.closest('#technology')) return;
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
    if (!v) return;
    var conn = navigator.connection || {};
    if (reduce || conn.saveData) { v.pause(); v.removeAttribute('autoplay'); v.preload = 'none'; return; }
    v.muted = true;
    function playing() { hero.classList.add('is-playing'); }
    v.addEventListener('playing', playing);
    if (!v.paused && v.readyState > 2) playing();
    var held = root.classList.contains('m-intro');
    function play() { if (held) return; var p = v.play(); if (p && p.catch) p.catch(function () { /* autoplay refused: the still frame stays */ }); }
    if (held) {
      // the intro covers the hero: start the video as it lifts
      document.addEventListener('soie:intro-done', function () { held = false; v.preload = 'auto'; if (onScreen) play(); }, { once: true });
    }
    play();
    // back/forward navigation restores the page from memory with the video paused
    var onScreen = true;
    window.addEventListener('pageshow', function (e) { if (e.persisted && onScreen) play(); });
    document.addEventListener('visibilitychange', function () { if (!document.hidden && onScreen) play(); });
    if (IO) whenLive(hero, 0.05, function (on) { onScreen = on; if (on) play(); else v.pause(); });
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

    once(sec, 0.12, function () {
      sec.classList.add('is-in');
      setTimeout(function () {
        sec.classList.add('care-ready');
        started = true;
        if (held) { activate(current, false); return; }
        run();
      }, 1100);
    });
    whenLive(sec, 0, function (v) { live = v; run(); });
  }

  /* ---------------------------------------------------------------- 2c devices: entrance, focus strip, hint, auto-advance
     Up to 780px the grid is a snap strip: scroll position drives card focus,
     image drift and the dashes; it hints once and then glides on its own until
     the visitor touches it. From 781px only the entrance runs. Only the strip
     container ever scrolls. */
  function techMotion() {
    var sec = $('#technology');
    var strip = sec ? $('.device-grid', sec) : null;
    if (!strip) return;
    var cards = $$('.device-card', strip);
    var imgs = cards.map(function (c) { return $('.device-card__image img', c); });
    var dashes = $$('.device-dashes i', sec);
    var small = window.matchMedia ? window.matchMedia('(max-width: 780px)') : { matches: false };
    var dir = rtl ? -1 : 1;
    var OUT = function (x) { return 1 - Math.pow(1 - x, 4); };
    var INOUT = function (x) { return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };

    // heading words in masks (text stays one readable heading)
    var h = $('.sig-section-title', sec);
    if (h && !reduce && IO) {
      var words = h.textContent.trim().split(/\s+/);
      h.innerHTML = words.map(function (w, i) {
        return '<span class="t-words"><span style="--wi:' + i + '">' + w.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</span></span>';
      }).join(' ');
    }
    cards.forEach(function (c, i) { c.style.setProperty('--ci', i); });

    /* ---- strip geometry */
    function pos() { return Math.abs(strip.scrollLeft); }
    function maxPos() { return Math.max(0, strip.scrollWidth - strip.clientWidth); }
    function snaps() {
      var pad = parseFloat(getComputedStyle(strip).scrollPaddingInlineStart || getComputedStyle(strip).paddingLeft) || 0;
      var sr = strip.getBoundingClientRect(), m = maxPos(), p = pos();
      return cards.map(function (c) {
        var r = c.getBoundingClientRect();
        var off = rtl ? (sr.right - pad) - r.right : r.left - (sr.left + pad);
        return Math.max(0, Math.min(m, p + off));
      });
    }
    function progress(s) {
      var p = pos();
      if (p <= s[0]) return 0;
      for (var k = 0; k < s.length - 1; k++) {
        if (p <= s[k + 1]) return k + (s[k + 1] - s[k] ? (p - s[k]) / (s[k + 1] - s[k]) : 1);
      }
      return s.length - 1;
    }
    function setPos(v) { strip.scrollLeft = v * dir; }

    /* ---- scroll-linked focus (rAF-throttled) */
    var ticking = false, restTimer = null, cache = null;
    function paint() {
      ticking = false;
      if (!small.matches) { cards.forEach(function (c, i) { c.style.removeProperty('--o'); c.style.removeProperty('--s'); imgs[i] && imgs[i].style.removeProperty('--dx'); c.classList.remove('is-rest'); }); return; }
      cache = cache || snaps();
      var p = progress(cache);
      cards.forEach(function (c, i) {
        var f = 1 - Math.min(1, Math.abs(i - p));
        if (!reduce) {
          c.style.setProperty('--s', (0.94 + 0.06 * f).toFixed(4));
          c.style.setProperty('--o', (0.7 + 0.3 * f).toFixed(4));
          var dx = Math.max(-10, Math.min(10, (i - p) * 10)) * dir;
          if (imgs[i]) imgs[i].style.setProperty('--dx', dx.toFixed(2) + 'px');
          if (f < 0.98) c.classList.remove('is-rest');
        }
        if (dashes[i]) {
          dashes[i].style.setProperty('--w', (10 + 20 * f).toFixed(2) + 'px');
          dashes[i].style.setProperty('--a', (0.22 + 0.78 * f).toFixed(3));
        }
      });
      clearTimeout(restTimer);
      if (!reduce) restTimer = setTimeout(function () {
        var k = Math.round(progress(snaps()));
        cards.forEach(function (c, i) { c.classList.toggle('is-rest', i === k && sec.classList.contains('t-done')); });
      }, 180);
    }
    function schedule() { if (!ticking) { ticking = true; requestAnimationFrame(paint); } }
    strip.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', function () { cache = null; schedule(); });
    if (small.addEventListener) small.addEventListener('change', function () { cache = null; schedule(); });
    schedule();

    // a swipe must not open the card it started on
    var downX = null, downPos = 0;
    strip.addEventListener('pointerdown', function (e) { downX = e.clientX; downPos = pos(); }, { passive: true });
    strip.addEventListener('click', function (e) {
      if (downX !== null && (Math.abs(e.clientX - downX) > 8 || Math.abs(pos() - downPos) > 8)) e.preventDefault();
      downX = null;
    }, true);

    if (reduce || !IO) { sec.classList.add('t-done'); return; }

    /* ---- glides (hint and auto-advance) */
    var glideRaf = 0;
    function glide(from, to, ms, done) {
      cancelAnimationFrame(glideRaf);
      strip.style.scrollSnapType = 'none';
      var t0 = performance.now();
      (function step(now) {
        var x = Math.min(1, (now - t0) / ms);
        setPos(from + (to - from) * INOUT(x));
        if (x < 1) glideRaf = requestAnimationFrame(step);
        else { glideRaf = 0; strip.style.scrollSnapType = ''; if (done) done(); }
      })(t0);
    }
    function stopGlide() { if (glideRaf) { cancelAnimationFrame(glideRaf); glideRaf = 0; strip.style.scrollSnapType = ''; } }

    var touched = false, live = false, hover = false, focusIn = false, lastTouch = 0, autoOn = false, nextAt = 0, timer = null;
    var hinted = false;
    function tick() {
      clearTimeout(timer);
      if (!autoOn || !small.matches) return;
      var now = Date.now();
      if (!live || hover || focusIn) { nextAt = Math.max(nextAt, now + (live ? 10000 : 5000)); timer = setTimeout(tick, 1000); return; }
      if (now < nextAt) { timer = setTimeout(tick, nextAt - now); return; }
      var s = snaps(), k = Math.round(progress(s));
      glide(pos(), k >= s.length - 1 ? s[0] : s[k + 1], 900);
      nextAt = now + 5000;
      timer = setTimeout(tick, 5000);
    }
    function interact() {
      touched = true; lastTouch = Date.now(); stopGlide();
      if (hinted) autoOn = true;
      nextAt = lastTouch + 10000;
      if (autoOn) tick();
    }
    ['touchstart', 'pointerdown', 'wheel'].forEach(function (e) { strip.addEventListener(e, interact, { passive: true }); });
    strip.addEventListener('mouseenter', function () { hover = true; interact(); });
    strip.addEventListener('mouseleave', function () { hover = false; lastTouch = Date.now(); nextAt = lastTouch + 10000; if (autoOn) tick(); });
    strip.addEventListener('focusin', function () { focusIn = true; interact(); });
    strip.addEventListener('focusout', function (e) { if (!strip.contains(e.relatedTarget)) { focusIn = false; lastTouch = Date.now(); nextAt = lastTouch + 10000; if (autoOn) tick(); } });
    whenLive(sec, 0.3, function (v) { live = v; if (!v) stopGlide(); if (autoOn) tick(); });

    /* ---- entrance, then hint, then auto-advance */
    sec.classList.add('t-anim');
    // fetch the card photos well before the section arrives, so the entrance never waits on them
    if (IO) {
      var pre = new IntersectionObserver(function (es) {
        if (!es[0].isIntersecting) return;
        pre.disconnect();
        imgs.forEach(function (im) { if (im) { im.loading = 'eager'; if (im.decode) im.decode().catch(function () {}); } });
      }, { rootMargin: '900px 0px 900px 0px' });
      pre.observe(sec);
    }
    once(sec, 0.12, function () {
      sec.classList.add('is-in');
      setTimeout(function () { sec.classList.add('t-done'); schedule(); }, 1500);
      setTimeout(function () {
        hinted = true;
        var startAuto = function (delay) { autoOn = true; nextAt = Math.max(nextAt, Date.now() + delay); tick(); };
        if (touched || !small.matches || !live) { startAuto(touched ? 10000 : 4000); return; }
        var s = snaps(), base = pos(), k = Math.round(progress(s));
        var to = Math.min(maxPos(), base + 52);
        if (k >= s.length - 1) to = Math.max(0, base - 52);
        glide(base, to, 600, function () {
          if (touched) return;
          glide(to, base, 600, function () { startAuto(4000); });
        });
      }, 1600);
    });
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

    // runs on its own; a finger on the row holds it, and once a swipe settles the
    // count starts again from the card the visitor stopped on
    var started = false, live = false, held = false, touching = false, focused = false, settleT = null;
    function running() { return started && live && !held && !focused; }
    function sync() { segsBox.classList.toggle('is-paused', !running()); }
    segsBox.addEventListener('animationend', function (e) {
      if (!running() || !e.target.parentNode.classList.contains('is-active')) return;
      var next = stop + 1;
      if (next >= segs.length) { scrollToStop(0); mark(0, true); }
      else { scrollToStop(next); mark(next, true); }
      sync();
    });
    function restart() { held = false; mark(nearestStop(), started); sync(); }
    function settleSoon() { held = true; sync(); clearTimeout(settleT); if (!touching) settleT = setTimeout(restart, 220); }
    function down() { touching = true; held = true; clearTimeout(settleT); sync(); }
    function up() { if (!touching) return; touching = false; settleSoon(); }
    row.addEventListener('touchstart', down, { passive: true });
    row.addEventListener('touchend', up, { passive: true });
    row.addEventListener('touchcancel', up, { passive: true });
    row.addEventListener('pointerdown', function (e) { if (e.pointerType === 'mouse') down(); }, { passive: true });
    window.addEventListener('pointerup', function (e) { if (e.pointerType === 'mouse') up(); }, { passive: true });
    row.addEventListener('wheel', settleSoon, { passive: true });
    row.addEventListener('scroll', function () {
      if (Date.now() - programmatic < 900) return;
      settleSoon();
    }, { passive: true });
    // keyboard focus only (a tap leaves focus behind without meaning "stop")
    row.addEventListener('focusin', function (e) { if (e.target.matches && e.target.matches(':focus-visible')) { focused = true; sync(); } });
    row.addEventListener('focusout', function (e) { if (!row.contains(e.relatedTarget)) { focused = false; sync(); } });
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

  /* ---------------------------------------------------------------- 2e reviews: one at a time, line reveal, bar-driven advance
     Markup: tools/build.py reviews_block. The bar's animationend drives every
     automatic change, so the line and the review stay in step. */
  function reviews() {
    var sec = $('#testimonials');
    var stage = sec ? $('.rv2__stage', sec) : null;
    if (!stage) return;
    var items = $$('.rv-item', stage);
    var n = items.length;
    if (!n) return;
    var bar = $('.rv2__bar', sec), count = $('.rv2__count', sec), live = $('.rv2__live', sec);
    var prevB = $('.rv2__prev', sec), nextB = $('.rv2__next', sec);
    var A = 'cubic-bezier(0.16, 1, 0.3, 1)';
    var canAnim = !reduce && IO && typeof Element.prototype.animate === 'function';
    var cur = 0, busy = false;

    function play(el, frames, o) {
      if (!el || !canAnim) return null;
      return el.animate(frames, { duration: o.d, delay: o.delay || 0, easing: o.e || A, fill: 'backwards' });
    }

    /* ---- split a quote into its rendered lines (visual only) */
    function split(item) {
      var p = $('.rv-item__quote p', item);
      var old = $('.rv-lines', item);
      if (old) old.parentNode.removeChild(old);
      item.classList.remove('is-split');
      try {
        var text = p.textContent;
        var words = text.split(/\s+/).filter(Boolean);
        if (!words.length) throw new Error('empty');
        // measure on an unclamped copy so every line is counted
        var probe = p.cloneNode(false);
        probe.style.cssText = 'display:block;-webkit-line-clamp:unset;position:absolute;visibility:hidden;inset-inline:0;top:0;';
        probe.innerHTML = words.map(function (w) { return '<span>' + w.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</span>'; }).join(' ');
        var q = $('.rv-item__quote', item);
        q.style.position = 'relative';
        q.appendChild(probe);
        var lines = [], top = null;
        $$('span', probe).forEach(function (s, k) {
          var y = Math.round(s.offsetTop);
          if (top === null || Math.abs(y - top) > 4) { lines.push([]); top = y; }
          lines[lines.length - 1].push(words[k]);
        });
        q.removeChild(probe);
        q.style.position = '';
        if (!lines.length) throw new Error('no lines');
        var box = document.createElement('span');
        box.className = 'rv-lines';
        box.setAttribute('aria-hidden', 'true');
        lines.forEach(function (ws, k) {
          var l = document.createElement('span');
          l.className = 'rv-line' + (k >= 5 ? ' is-extra' : '');
          var inner = document.createElement('span');
          inner.textContent = ws.join(' ');
          l.appendChild(inner);
          box.appendChild(l);
        });
        q.appendChild(box);
        item.classList.add('is-split');
        item.classList.toggle('has-more', lines.length > 5);
        item._split = true;
      } catch (e) {
        item._split = false;
        var cs = p; // fallback: clamp the paragraph and detect overflow
        item.classList.toggle('has-more', cs.scrollHeight > cs.clientHeight + 2);
      }
      item._w = stage.clientWidth;
    }
    function ensure(item) { if (item._w !== stage.clientWidth) split(item); }

    /* ---- reveal one review (entrance or change) */
    function reveal(item, o) {
      var stars = $$('.rv-item__stars span', item);
      stars.forEach(function (s, k) {
        play(s, [{ opacity: 0, transform: 'scale(.5)' }, { opacity: 1, transform: 'none' }], { d: o.star, delay: o.at + o.starAt + k * o.starGap });
      });
      var lines = item._split ? $$('.rv-line:not(.is-extra) > span', item) : [];
      var lastStart = o.at + o.lineAt;
      if (lines.length) {
        lines.forEach(function (l, k) {
          play(l, [{ opacity: 0, transform: 'translateY(105%)' }, { opacity: 1, transform: 'none' }], { d: o.line, delay: o.at + o.lineAt + k * o.lineGap });
        });
        lastStart = o.at + o.lineAt + (lines.length - 1) * o.lineGap;
      } else {
        play($('.rv-item__quote', item), [{ opacity: 0, transform: 'translateY(14px)' }, { opacity: 1, transform: 'none' }], { d: o.line, delay: o.at + o.lineAt });
      }
      [$('.rv-item__more', item), $('.rv-item__src', item)].forEach(function (el) {
        play(el, [{ opacity: 0 }, { opacity: 1 }], { d: 500, delay: lastStart + o.tail });
      });
    }
    var ENTRANCE = { at: 0, star: 350, starAt: 350, starGap: 90, line: 800, lineAt: 600, lineGap: 90, tail: 250 };
    var CHANGE = { at: 0, star: 250, starAt: 0, starGap: 40, line: 520, lineAt: 0, lineGap: 55, tail: 0 };

    function setCount() {
      if (count) count.textContent = rtl ? (cur + 1) + ' من ' + n : (cur + 1) + ' / ' + n;
      if (reduce && bar) bar.firstChild.style.transform = 'scaleX(' + ((cur + 1) / n) + ')';
    }
    function mark() {
      items.forEach(function (it, k) {
        it.classList.toggle('is-active', k === cur);
        if (k === cur) it.removeAttribute('aria-hidden'); else it.setAttribute('aria-hidden', 'true');
        if (k !== cur) collapse(it);
      });
      setCount();
    }
    function collapse(it) {
      it.classList.remove('is-open');
      var b = $('.rv-item__more', it);
      if (b) { b.setAttribute('aria-expanded', 'false'); b.textContent = t('Read more'); }
    }

    /* ---- auto-advance state */
    var started = false, onScreen = false, held = false, focused = false;
    function anyOpen() { return items.some(function (it) { return it.classList.contains('is-open'); }); }
    function running() { return canAnim && started && onScreen && !held && !focused && !anyOpen(); }
    function restartBar() {
      if (!bar || reduce) return;
      bar.classList.remove('is-run');
      void bar.offsetWidth;
      bar.classList.add('is-run');
      sync();
    }
    function sync() {
      if (bar && !reduce) bar.classList.toggle('is-paused', !running());
    }

    function go(k, byUser) {
      k = (k + n) % n;
      if (k === cur || busy) return;
      var out = items[cur], inn = items[k];
      cur = k;
      ensure(inn);
      if (!canAnim) { mark(); finish(); return; }
      busy = true;
      out.classList.add('is-leaving');
      var a = out.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateY(-8px)' }], { duration: 220, easing: 'ease-in', fill: 'forwards' });
      a.onfinish = function () {
        out.classList.remove('is-leaving');
        mark();
        a.cancel();
        reveal(inn, Object.assign({}, CHANGE, { at: 60 }));
        busy = false;
      };
      finish();
      function finish() {
        if (byUser && live) live.textContent = $('.rv-item__quote p', inn).textContent;
        restartBar();
      }
    }
    // any manual change starts the count again from the review now shown
    function interacted() { held = false; restartBar(); sync(); }

    if (bar) bar.addEventListener('animationend', function () { if (running()) go(cur + 1, false); });
    if (prevB) prevB.addEventListener('click', function () { interacted(); go(cur - 1, true); });
    if (nextB) nextB.addEventListener('click', function () { interacted(); go(cur + 1, true); });
    $$('.rv-item__more', stage).forEach(function (b) {
      b.addEventListener('click', function () {
        var it = b.closest('.rv-item');
        var open = !it.classList.contains('is-open');
        it.classList.toggle('is-open', open);
        b.setAttribute('aria-expanded', String(open));
        b.textContent = t(open ? 'Show less' : 'Read more');
        if (!open) interacted();
        sync();
      });
    });
    // keys: on the Arabic page the next button sits on the left, so ArrowLeft moves on
    sec.addEventListener('keydown', function (e) {
      if (!e.target.closest || !e.target.closest('.rv2')) return;
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      interacted();
      go(cur + ((e.key === 'ArrowRight') !== rtl ? 1 : -1), true);
    });
    var tx = null, ty = 0;
    stage.addEventListener('touchstart', function (e) { tx = e.touches[0].clientX; ty = e.touches[0].clientY; held = true; sync(); }, { passive: true });
    stage.addEventListener('touchend', function (e) {
      if (tx === null) return;
      var dx = e.changedTouches[0].clientX - tx, dy = e.changedTouches[0].clientY - ty;
      tx = null;
      held = false;
      if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) go(cur + ((dx < 0) !== rtl ? 1 : -1), true);
      else interacted();
    }, { passive: true });
    stage.addEventListener('touchcancel', function () { tx = null; interacted(); }, { passive: true });
    stage.addEventListener('focusin', function (e) { if (e.target.matches && e.target.matches(':focus-visible')) { focused = true; sync(); } });
    stage.addEventListener('focusout', function (e) { if (!stage.contains(e.relatedTarget)) { focused = false; sync(); } });

    // lines are measured now, again once fonts are in, and on width changes
    split(items[cur]);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { items.forEach(function (it) { it._w = -1; }); split(items[cur]); });
    var rw = stage.clientWidth;
    window.addEventListener('resize', function () {
      if (stage.clientWidth === rw) return;
      rw = stage.clientWidth;
      items.forEach(function (it) { it._w = -1; });
      split(items[cur]);
    });
    mark();

    if (!canAnim) return;

    /* ---- entrance, once at 20% */
    sec.classList.add('rv2-anim');
    once(sec, 0.2, function () {
      sec.classList.add('is-in');
      var rise = [{ opacity: 0, transform: 'translateY(18px)' }, { opacity: 1, transform: 'none' }];
      play($('.rv2__title', sec), rise, { d: 800 });
      play($('.rv2__sub', sec), rise, { d: 800, delay: 100 });
      reveal(items[cur], ENTRANCE);
      play($('.rv2__ctrl', sec), [{ opacity: 0 }, { opacity: 1 }], { d: 600, delay: 1200 });
      play($('.rv2__more-link', sec), [{ opacity: 0 }, { opacity: 1 }], { d: 600, delay: 1350 });
      setTimeout(function () { started = true; restartBar(); }, 1600);
    });
    whenLive(sec, 0.5, function (v) { onScreen = v; sync(); });
    sync();
  }

  /* ---------------------------------------------------------------- 3 about page
     Markup: tools/build.py about_page. Each [data-a] element runs once when its
     top passes 84% of the viewport; what is on the first screen cascades in
     document order. Spotlight rows, collage drift and the hero silk follow the
     scroll (rAF-throttled). Reduced motion or no observer: nothing is hidden. */
  function aboutMotion() {
    if (!$('.ab-who')) return;
    if (reduce || !IO) return;
    root.classList.add('ab-m');
    var OUT = function (x) { return 1 - Math.pow(1 - x, 4); };

    // heading words in masks (text nodes only, so <em> and <br> stay)
    $$('[data-a="words"]').forEach(function (h) {
      var wi = 0;
      (function walk(node) {
        Array.prototype.slice.call(node.childNodes).forEach(function (c) {
          if (c.nodeType === 3) {
            var frag = document.createDocumentFragment();
            c.textContent.split(/(\s+)/).forEach(function (part) {
              if (!part) return;
              if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
              var outer = document.createElement('span');
              outer.className = 'ab-w';
              var inner = document.createElement('span');
              inner.style.setProperty('--wi', wi++);
              inner.textContent = part;
              outer.appendChild(inner);
              frag.appendChild(outer);
            });
            c.parentNode.replaceChild(frag, c);
          } else if (c.nodeType === 1 && c.tagName !== 'BR') walk(c);
        });
      })(h);
    });

    // group stagger: siblings of the same kind, 90ms apart; ticks 100ms apart
    var els = $$('[data-a]');
    els.forEach(function (el) {
      if (el.getAttribute('data-a') !== 'rise') return;
      var sib = Array.prototype.filter.call(el.parentNode.children, function (c) { return c.getAttribute('data-a') === 'rise' && c.className === el.className; });
      if (sib.length > 1) el.style.setProperty('--ad', (sib.indexOf(el) * 90) + 'ms');
    });
    $$('.ab-check').forEach(function (li, k) { li.style.setProperty('--td', (k * 100) + 'ms'); });

    function countUp(el) {
      var to = parseFloat(el.getAttribute('data-to')) || 0, pad = parseInt(el.getAttribute('data-pad') || '0', 10);
      var suf = el.getAttribute('data-suffix') || '', t0 = null;
      var fmt = function (v) { var s = String(Math.round(v)); while (s.length < pad) s = '0' + s; return s + suf; };
      el.textContent = fmt(0);
      requestAnimationFrame(function step(now) {
        if (t0 === null) t0 = now;
        var x = Math.min(1, (now - t0) / 1300);
        el.textContent = fmt(to * OUT(x));
        if (x < 1) requestAnimationFrame(step);
      });
    }
    function run(el) {
      el.classList.add('a-in');
      var num = el.classList.contains('ab-stat') && $('.ab-stat__num', el);
      if (num) setTimeout(function () { countUp(num); }, parseInt(el.style.getPropertyValue('--ad') || '0', 10));
      if (el.classList.contains('ab-photo--wall')) setTimeout(function () { el.classList.add('a-zoom'); }, 1800);
    }
    var first = true;
    var io = new IntersectionObserver(function (es) {
      var hits = es.filter(function (e) { return e.isIntersecting; }).map(function (e) { return e.target; });
      if (first) {
        // first screen: cascade from top to bottom
        hits.sort(function (a, b) { return a.getBoundingClientRect().top - b.getBoundingClientRect().top; });
        hits.forEach(function (el, k) { if (el.getAttribute('data-a') !== 'line') el.style.setProperty('--ad', (k * 90) + 'ms'); });
        first = false;
      }
      hits.forEach(function (el) { io.unobserve(el); run(el); });
    }, { rootMargin: '0px 0px -16% 0px', threshold: 0 });
    els.forEach(function (el) { io.observe(el); });

    // scroll-linked: spotlight rows, collage drift, hero silk
    var rows = $$('.ab-row'), par = $$('[data-par]'), hero = $('.page-hero--silk');
    if (hero) hero.classList.add('a-silk');
    var ticking = false;
    function paint() {
      ticking = false;
      var vh = window.innerHeight, focus = vh * 0.47;
      rows.forEach(function (r) {
        var b = r.getBoundingClientRect();
        if (b.bottom < -200 || b.top > vh + 200) return;
        var f = 1 - Math.min(1, Math.abs(b.top + b.height / 2 - focus) / 170);
        r.style.setProperty('--f', f.toFixed(3));
        r.classList.toggle('is-lit', f > 0.5);
      });
      par.forEach(function (fig) {
        var b = fig.getBoundingClientRect();
        if (b.bottom < -100 || b.top > vh + 100) return;
        var img = $('img', fig);
        var lim = b.height * 0.055; // the image is scaled 1.12, so it may move 6% of its height before an edge shows
        var v = Math.max(-lim, Math.min(lim, (b.top + b.height / 2 - vh / 2) * parseFloat(fig.getAttribute('data-par'))));
        if (img) img.style.setProperty('--py', v.toFixed(1) + 'px');
      });
      if (hero) {
        var y = window.scrollY || 0;
        if (y < hero.offsetHeight + 100) hero.style.setProperty('--hy', (y * 0.25).toFixed(1) + 'px');
      }
    }
    function schedule() { if (!ticking) { ticking = true; requestAnimationFrame(paint); } }
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    paint();
  }

  /* ---------------------------------------------------------------- 3b services page
     Markup: tools/build.py services_page. The hero animates on load in CSS.
     Here: once-only scroll reveals (88% of the viewport) and the category bar
     (active section, sliding underline, kept in view). Nothing moves on its own. */
  function servicesPage() {
    var bar = $('.svc-bar');
    if (!bar) return;
    var inner = $('.svc-bar__in', bar), line = $('.svc-bar__line', bar);
    var links = $$('.svc-bar__a', bar);
    var secs = links.map(function (a) { return document.getElementById(a.getAttribute('href').slice(1)); });

    /* ---- reveals */
    if (IO && !reduce) {
      root.classList.add('svc-io');
      var io = new IntersectionObserver(function (es) {
        var n = { rise: 0, row: 0, item: 0 };
        es.filter(function (e) { return e.isIntersecting; })
          .sort(function (a, b) { return a.boundingClientRect.top - b.boundingClientRect.top; })
          .forEach(function (e) {
            var el = e.target, kind = el.getAttribute('data-s');
            var step = kind === 'rise' ? 100 : kind === 'row' ? 50 : kind === 'item' ? 60 : 0;
            if (step) el.style.setProperty('--d', (n[kind]++ * step) + 'ms');
            el.classList.add('s-in');
            io.unobserve(el);
          });
      }, { rootMargin: '0px 0px -12% 0px', threshold: 0 });
      $$('[data-s]').forEach(function (el) { io.observe(el); });
    }

    /* ---- category bar */
    var current = -1;
    function place(k) {
      if (k === current) return;
      current = k;
      links.forEach(function (a, j) { if (j === k) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
      var a = links[k];
      if (!a) return;
      var ib = inner.getBoundingClientRect(), ab = a.getBoundingClientRect();
      var x = ab.left - ib.left + inner.scrollLeft;
      if (line) line.style.transform = 'translateX(' + x.toFixed(1) + 'px) scaleX(' + (ab.width / 100).toFixed(4) + ')';
      // keep the active link in view when the bar scrolls sideways
      if (inner.scrollWidth > inner.clientWidth + 2) {
        var want = x - (inner.clientWidth - ab.width) / 2;
        if (rtl) want = want - (inner.scrollWidth - inner.clientWidth); // RTL scrollLeft runs 0 to negative
        inner.scrollTo({ left: want, behavior: reduce ? 'auto' : 'smooth' });
      }
    }
    var ticking = false;
    function measure() {
      ticking = false;
      var edge = bar.getBoundingClientRect().bottom + 90, k = 0;
      secs.forEach(function (s, j) { if (s && s.getBoundingClientRect().top <= edge) k = j; });
      place(k);
    }
    function schedule() { if (!ticking) { ticking = true; requestAnimationFrame(measure); } }
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', function () { current = -1; schedule(); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { current = -1; schedule(); });
    measure();
    links.forEach(function (a, j) {
      a.addEventListener('click', function (e) {
        var s = secs[j];
        if (!s) return;
        e.preventDefault();
        s.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
        if (history.replaceState) history.replaceState(null, '', '#' + s.id);
      });
    });
  }

  /* ---------------------------------------------------------------- 3c visit us page
     Markup: tools/build.py contact_page. The header animates on load in CSS.
     Here: the maps load only as their card nears the viewport, and once-only
     scroll reveals (88% of the viewport). Nothing moves on its own. */
  function visitPage() {
    var cards = $$('.vu-card');
    if (!cards.length) return;

    /* ---- reveals */
    if (!IO || reduce) return;
    root.classList.add('vu-io');
    cards.forEach(function (c) { $$('[data-ci]', c).forEach(function (el, k) { el.style.setProperty('--i', k); }); });
    var io = new IntersectionObserver(function (es) {
      var n = { rise: 0, card: 0, row: 0 };
      es.filter(function (e) { return e.isIntersecting; })
        .sort(function (a, b) { return a.boundingClientRect.top - b.boundingClientRect.top || a.boundingClientRect.left - b.boundingClientRect.left; })
        .forEach(function (e) {
          var el = e.target, kind = el.getAttribute('data-v');
          var step = kind === 'rise' ? 90 : kind === 'card' ? 120 : kind === 'row' ? 60 : 0;
          el.style.setProperty('--d', (n[kind]++ * step) + 'ms');
          el.classList.add('v-in');
          io.unobserve(el);
        });
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0 });
    $$('[data-v]').forEach(function (el) { io.observe(el); });
  }

  /* ---------------------------------------------------------------- 3d branch map previews (Visit us, home)
     The Google Maps embed is heavy, so each one starts loading well before it
     scrolls into view (on an idle moment), then fades in once drawn. */
  function branchMaps() {
    var frames = $$('.vu-map iframe[data-src]');
    if (!frames.length) return;
    function load(f) {
      if (f.src) return;
      f.addEventListener('load', function () { f.classList.add('is-loaded'); });
      f.src = f.getAttribute('data-src');
    }
    var idle = window.requestIdleCallback || function (fn) { return setTimeout(fn, 200); };
    if (!IO) { frames.forEach(load); return; }
    var mo = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        mo.unobserve(e.target);
        idle(function () { load(e.target); }, { timeout: 600 });
      });
    }, { rootMargin: '1200px 0px 1200px 0px' });
    frames.forEach(function (f) { mo.observe(f); });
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
    [heroSilk, marquee, careMotion, techMotion, resultsMotion, aboutMotion, servicesPage, visitPage, branchMaps, reviews, steps, infoCounts, accordion, compareHint, filterFade, live, booking, reading].forEach(function (fn) {
      try { fn(); } catch (e) { if (window.console) console.warn('Soie motion:', e); }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
}());
