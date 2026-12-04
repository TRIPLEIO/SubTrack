(function () {
  'use strict';

  var THEME_KEY = 'subtrack-theme';
  var ACCENT_KEY = 'subtrack-accent';
  var ACTIVITY_KEY = 'subtrack-activity-log';
  var SESSION_KEY = 'subtrack-session-logged';
  var LANG = document.documentElement.lang === 'en' ? 'en' : 'id';
  var FULL_MONTHS = LANG === 'en'
    ? ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    : ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];

  function $(id) { return document.getElementById(id); }
  function pad(n) { return n < 10 ? '0' + n : String(n); }
  function isoDate(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }

  function uiConfirm(opts) {
    if (window.stUI && window.stUI.confirm) return window.stUI.confirm(opts);
    return Promise.resolve(window.confirm(opts.text || opts.title || 'Are you sure?'));
  }
  function uiToast(msg, type) {
    if (window.stUI && window.stUI.toast) window.stUI.toast(msg, type);
  }
  function uiQueueToast(msg, type) {
    if (window.stUI && window.stUI.queueToast) window.stUI.queueToast(msg, type);
  }

  /* ---------- 1. Local Activity / Session Log ---------- */
  function readActivityLog() {
    try { return JSON.parse(localStorage.getItem(ACTIVITY_KEY) || '{}') || {}; }
    catch (e) { return {}; }
  }
  function recordTodayActivity() {
    try {
      if (sessionStorage.getItem(SESSION_KEY)) return;
      sessionStorage.setItem(SESSION_KEY, '1');
      var log = readActivityLog();
      var key = isoDate(new Date());
      log[key] = (log[key] || 0) + 1;
      localStorage.setItem(ACTIVITY_KEY, JSON.stringify(log));
    } catch (e) { /* ignore storage errors */ }
  }
  recordTodayActivity();

  /* ---------- 2. Drawers (Preferences & Monthly Calendar) ---------- */
  var backdrop = $('drawer-backdrop');
  var activeDrawer = null;
  var closeTimer = null;
  var lastDrawerTrigger = null;

  function closeDrawers() {
    if (!activeDrawer) return;
    if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
    activeDrawer.classList.remove('is-open');
    var closing = activeDrawer;
    var restoreFocus = lastDrawerTrigger;
    activeDrawer = null;
    lastDrawerTrigger = null;
    document.body.classList.remove('drawer-open');
    if (backdrop) backdrop.classList.remove('is-open');
    closeTimer = setTimeout(function () {
      if (closing !== activeDrawer) closing.hidden = true;
      if (backdrop && !activeDrawer) backdrop.hidden = true;
      closeTimer = null;
    }, 220);
    if (restoreFocus && restoreFocus.focus) restoreFocus.focus();
  }

  function openDrawer(panel) {
    if (!panel) return;
    if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
    if (!activeDrawer && document.activeElement && document.activeElement !== document.body) {
      lastDrawerTrigger = document.activeElement;
    }
    if (activeDrawer && activeDrawer !== panel) {
      activeDrawer.classList.remove('is-open');
      activeDrawer.hidden = true;
    }
    activeDrawer = panel;
    document.body.classList.add('drawer-open');
    if (backdrop) {
      backdrop.hidden = false;
      requestAnimationFrame(function () { backdrop.classList.add('is-open'); });
    }
    panel.hidden = false;
    requestAnimationFrame(function () {
      panel.classList.add('is-open');
      var closeBtn = panel.querySelector('[data-drawer-close]');
      if (closeBtn && closeBtn.focus) closeBtn.focus();
    });
  }

  if (backdrop) backdrop.addEventListener('click', closeDrawers);
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('[data-drawer-close]')) closeDrawers();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && activeDrawer) closeDrawers();
  });

  var prefsBtn = $('open-prefs-btn');
  var prefsPanel = $('prefs-panel');
  if (prefsBtn && prefsPanel) {
    prefsBtn.addEventListener('click', function () { openDrawer(prefsPanel); });
  }

  var authBtn = $('open-auth-btn');
  var authPanel = $('auth-panel');
  if (authBtn && authPanel) {
    authBtn.addEventListener('click', function () { openDrawer(authPanel); });
  }

  var notifBtn = $('open-notif-btn');
  var notifPanel = $('notif-panel');
  if (notifBtn && notifPanel) {
    notifBtn.addEventListener('click', function () {
      if (window.stNotifications) window.stNotifications.render();
      openDrawer(notifPanel);
    });
  }

  /* ---------- 3. Theme Toggle & Accent Color Themes ---------- */
  var themeBtns = Array.prototype.slice.call(document.querySelectorAll('[data-theme-set]'));
  function applyTheme(mode) {
    var isDark = mode === 'dark';
    if (isDark) document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    var metaTheme = $('meta-theme-color');
    if (metaTheme) metaTheme.setAttribute('content', isDark ? '#12151B' : '#F4F6F8');
    try { localStorage.setItem(THEME_KEY, isDark ? 'dark' : 'light'); } catch (e) {}
    themeBtns.forEach(function (btn) {
      var on = btn.getAttribute('data-theme-set') === (isDark ? 'dark' : 'light');
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  themeBtns.forEach(function (btn) {
    btn.addEventListener('click', function () { applyTheme(btn.getAttribute('data-theme-set')); });
  });
  applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light');

  var accentBtns = Array.prototype.slice.call(document.querySelectorAll('[data-accent-set]'));
  function applyAccent(accent) {
    var val = /^(blue|pink|yellow)$/.test(accent || '') ? accent : 'blue';
    document.documentElement.setAttribute('data-accent', val);
    try { localStorage.setItem(ACCENT_KEY, val); } catch (e) {}
    accentBtns.forEach(function (btn) {
      var on = btn.getAttribute('data-accent-set') === val;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  accentBtns.forEach(function (btn) {
    btn.addEventListener('click', function () { applyAccent(btn.getAttribute('data-accent-set')); });
  });
  applyAccent(document.documentElement.getAttribute('data-accent') || 'blue');

  /* ---------- 3c. Language Toggle, Mascot & Transition Screen ---------- */
  function showTransition(text) {
    var loader = $('lang-loader');
    var loaderText = $('lang-loader-text');
    if (!loader) return;
    if (document.activeElement && document.activeElement.blur) {
      document.activeElement.blur();
    }
    if (loaderText && text) loaderText.textContent = text;
    loader.hidden = false;
    requestAnimationFrame(function () { loader.classList.add('is-visible'); });
  }

  function hideTransition() {
    var loader = $('lang-loader');
    if (!loader) return;
    loader.classList.remove('is-visible');
    loader.hidden = true;
  }

  window.addEventListener('pageshow', hideTransition);

  function setLanguage(lang) {
    var val = lang === 'en' ? 'en' : 'id';
    showTransition(val === 'en' ? 'Switching to English...' : 'Mengganti ke Bahasa Indonesia...');
    var minDelay = new Promise(function (resolve) { setTimeout(resolve, 420); });
    var req = fetch('/api/language', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lang: val })
    }).then(function (r) {
      if (!r.ok) throw new Error('Failed to switch language');
    });
    Promise.all([req, minDelay])
      .then(function () { window.location.reload(); })
      .catch(function (err) {
        hideTransition();
        uiToast(err.message || 'Language switch failed', 'error');
      });
  }

  var mascotBtn = $('mascot-btn');
  if (mascotBtn) {
    var mascotTimer = null;
    var mascotSvg = mascotBtn.querySelector('.mascot-svg');
    function clearBounce() {
      mascotBtn.classList.remove('is-bouncing');
      if (mascotTimer) { clearTimeout(mascotTimer); mascotTimer = null; }
    }
    if (mascotSvg) {
      mascotSvg.addEventListener('animationend', clearBounce);
    }
    mascotBtn.addEventListener('click', function () {
      clearBounce();
      void mascotBtn.offsetWidth;
      mascotBtn.classList.add('is-bouncing');
      mascotTimer = setTimeout(clearBounce, 460);
      var due = parseInt(mascotBtn.getAttribute('data-due-count') || '0', 10);
      var msg;
      if (due > 0) {
        msg = LANG === 'en'
          ? (due + ' subscription(s) due within 3 days!')
          : ('Ada ' + due + ' langganan jatuh tempo ≤ 3 hari!');
      } else {
        msg = LANG === 'en'
          ? 'All bills look tidy and under control!'
          : 'Semua tagihan rapi dan terkendali!';
      }
      uiToast(msg);
    });
  }

  document.addEventListener('click', function (e) {
    var link = e.target && e.target.closest
      ? e.target.closest('a.icon-btn--nav, a.icon-btn--outlined, a.back-link, a.btn--cta, a.btn-add-primary, a.utility-link, a.icon-btn--small[href]')
      : null;
    if (!link || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (link.target === '_blank' || link.hasAttribute('download')) return;
    var href = link.getAttribute('href') || '';
    if (!href || href.charAt(0) === '#' || href.indexOf('/api/') !== -1) return;
    e.preventDefault();
    showTransition(LANG === 'en' ? 'Opening...' : 'Membuka...');
    setTimeout(function () { window.location.assign(link.href); }, 180);
  });

  Array.prototype.forEach.call(document.querySelectorAll('[data-lang-set]'), function (btn) {
    var on = btn.getAttribute('data-lang-set') === LANG;
    btn.classList.toggle('is-active', on);
    btn.addEventListener('click', function () {
      setLanguage(btn.getAttribute('data-lang-set'));
    });
  });

  var langToggleBtn = $('lang-toggle-btn');
  if (langToggleBtn) {
    langToggleBtn.addEventListener('click', function () {
      setLanguage(langToggleBtn.getAttribute('data-next-lang') || (LANG === 'id' ? 'en' : 'id'));
    });
  }

  /* ---------- 3b. Auth Mode Switching & Google Calendar Sync ---------- */
  var guestBtn = $('continue-guest-btn');
  if (guestBtn) {
    guestBtn.addEventListener('click', function () {
      var wasSignedIn = guestBtn.getAttribute('data-signed-in') === '1';
      if (!wasSignedIn) {
        closeDrawers();
        uiToast('Continuing in Guest Mode (Local-Only)');
        return;
      }
      uiConfirm({
        title: LANG === 'en' ? 'Switch to Guest Mode?' : 'Pindah ke Mode Guest?',
        text: LANG === 'en'
          ? 'You will switch to local Guest Mode and Google Calendar sync will pause. Your Google account data stays safe when you sign back in.'
          : 'Kamu akan beralih ke Mode Guest lokal dan sinkronisasi Google Calendar berhenti. Data akun Google tetap aman saat kamu masuk kembali.',
        ok: LANG === 'en' ? 'Switch to Guest' : 'Pindah ke Guest',
        variant: 'primary'
      }).then(function (yes) {
        if (!yes) return;
        fetch('/auth/guest', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ clear_data: false })
        }).then(function () {
          uiQueueToast(LANG === 'en' ? 'Switched to Guest Mode' : 'Beralih ke Mode Guest');
          window.location.reload();
        });
      });
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-google-signin]'), function (btn) {
    btn.addEventListener('click', function (e) {
      if (btn.getAttribute('data-oauth-configured') !== '1') {
        e.preventDefault();
        uiToast(LANG === 'en'
          ? 'Configure GOOGLE_CREDENTIALS_JSON or credentials.json to enable Google OAuth'
          : 'Atur GOOGLE_CREDENTIALS_JSON atau credentials.json untuk mengaktifkan Google OAuth', 'error');
      }
    });
  });

  var syncNowBtn = $('sync-now-btn');
  if (syncNowBtn) {
    syncNowBtn.addEventListener('click', function () {
      syncNowBtn.disabled = true;
      fetch('/api/calendar/sync', { method: 'POST' })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
        .then(function (res) {
          if (!res.ok || !res.data.ok) throw new Error(res.data.error || 'Sync failed');
          uiQueueToast('Synced ' + res.data.synced + '/' + res.data.total + ' subscriptions');
          window.location.reload();
        })
        .catch(function (err) {
          syncNowBtn.disabled = false;
          uiToast(err.message || 'Calendar sync failed', 'error');
        });
    });
  }

  /* ---------- 4. Offline JSON Backup Restore ---------- */
  var restoreInput = $('restore-file-input');
  if (restoreInput) {
    restoreInput.addEventListener('change', function () {
      var file = restoreInput.files && restoreInput.files[0];
      if (!file) return;
      uiConfirm({
        title: 'Restore local backup?',
        text: 'Current local subscriptions will be replaced by "' + file.name + '".',
        ok: 'Restore',
        variant: 'primary'
      }).then(function (yes) {
        if (!yes) { restoreInput.value = ''; return; }
        var fd = new FormData();
        fd.append('file', file);
        fetch('/api/restore', { method: 'POST', body: fd })
          .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
          .then(function (r) {
            if (!r.ok || !r.data.ok) throw new Error(r.data.error || 'Restore failed');
            uiQueueToast('Restored ' + r.data.count + ' subscriptions');
            window.location.reload();
          })
          .catch(function (err) {
            uiToast(err.message || 'Invalid backup file', 'error');
            restoreInput.value = '';
          });
      });
    });
  }

  /* ---------- 5. Monthly Calendar Tracking Widget ---------- */
  var calBtn = $('open-calendar-btn');
  var calPanel = $('calendar-panel');
  var calGrid = $('cal-grid');
  var calMonthLabel = $('cal-month-label');
  var calSessionsEl = $('cal-month-sessions');
  var calDueEl = $('cal-month-due');
  var calDetailEl = $('cal-day-detail');
  var calView = new Date();
  calView.setDate(1);
  var calSubs = null;

  function renderCalendar() {
    if (!calGrid || !calMonthLabel) return;
    var year = calView.getFullYear();
    var month = calView.getMonth();
    var prefix = year + '-' + pad(month + 1) + '-';
    calMonthLabel.textContent = FULL_MONTHS[month] + ' ' + year;

    var log = readActivityLog();
    var monthSessions = 0;
    Object.keys(log).forEach(function (k) {
      if (k.indexOf(prefix) === 0) monthSessions += log[k];
    });
    if (calSessionsEl) calSessionsEl.textContent = String(monthSessions);

    var dueByDay = {};
    var monthDueCount = 0;
    (calSubs || []).forEach(function (s) {
      var d = String(s.next_billing_date || '');
      if (d.indexOf(prefix) === 0) {
        monthDueCount++;
        if (!dueByDay[d]) dueByDay[d] = [];
        dueByDay[d].push(s);
      }
    });
    if (calDueEl) calDueEl.textContent = String(monthDueCount);

    calGrid.innerHTML = '';
    var firstDow = (new Date(year, month, 1).getDay() + 6) % 7; // Mon=0
    var daysInMonth = new Date(year, month + 1, 0).getDate();
    var todayIso = isoDate(new Date());

    for (var i = 0; i < firstDow; i++) {
      var blank = document.createElement('span');
      blank.className = 'cal-cell cal-cell--empty';
      calGrid.appendChild(blank);
    }

    for (var day = 1; day <= daysInMonth; day++) {
      var key = prefix + pad(day);
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cal-cell';
      if (key === todayIso) btn.classList.add('is-today');
      var hasDue = !!(dueByDay[key] && dueByDay[key].length);
      var hasAct = !!(log[key] && log[key] > 0);
      btn.innerHTML = '<span>' + day + '</span>' +
        '<span class="cal-dots">' +
        (hasDue ? '<i class="cal-dot cal-dot--due"></i>' : '') +
        (hasAct ? '<i class="cal-dot cal-dot--act"></i>' : '') +
        '</span>';
      (function (b, k, dues, acts) {
        b.addEventListener('click', function () {
          Array.prototype.forEach.call(calGrid.querySelectorAll('.cal-cell.is-sel'), function (c) {
            c.classList.remove('is-sel');
          });
          b.classList.add('is-sel');
          if (!calDetailEl) return;
          calDetailEl.innerHTML = '';
          var heading = document.createElement('strong');
          heading.textContent = k;
          calDetailEl.appendChild(heading);
          var sessP = document.createElement('p');
          sessP.className = 'pref-section__desc';
          sessP.textContent = (LANG === 'en' ? 'Local sessions: ' : 'Sesi lokal: ') + acts;
          calDetailEl.appendChild(sessP);
          if (dues.length) {
            var ul = document.createElement('ul');
            ul.className = 'cal-due-list';
            dues.forEach(function (item) {
              var fmt = window.stFormatMoney
                ? window.stFormatMoney(parseFloat(item.price) || 0, item.currency || 'IDR')
                : ('Rp ' + String(Math.round(parseFloat(item.price) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.'));
              var li = document.createElement('li');
              li.className = 'cal-due-item';
              var nameSpan = document.createElement('span');
              nameSpan.textContent = item.name || '';
              var priceStrong = document.createElement('strong');
              priceStrong.className = 'cal-due-item__price';
              priceStrong.textContent = fmt;
              li.appendChild(nameSpan);
              li.appendChild(priceStrong);
              ul.appendChild(li);
            });
            calDetailEl.appendChild(ul);
          } else {
            var emptyP = document.createElement('p');
            emptyP.className = 'pref-section__desc';
            emptyP.textContent = LANG === 'en'
              ? 'No subscriptions due on this day.'
              : 'Tidak ada langganan jatuh tempo di hari ini.';
            calDetailEl.appendChild(emptyP);
          }
        });
      })(btn, key, dueByDay[key] || [], log[key] || 0);
      calGrid.appendChild(btn);
    }
  }

  if (calBtn && calPanel) {
    calBtn.addEventListener('click', function () {
      openDrawer(calPanel);
      if (calSubs === null) {
        fetch('/api/subscriptions')
          .then(function (r) { return r.json(); })
          .then(function (data) { calSubs = Array.isArray(data) ? data : []; renderCalendar(); })
          .catch(function () { calSubs = []; renderCalendar(); });
      } else {
        renderCalendar();
      }
    });
  }
  if ($('cal-prev')) $('cal-prev').addEventListener('click', function () { calView.setMonth(calView.getMonth() - 1); renderCalendar(); });
  if ($('cal-next')) $('cal-next').addEventListener('click', function () { calView.setMonth(calView.getMonth() + 1); renderCalendar(); });

  /* ---------- 6. Selection & Reset Controls (Dashboard) ---------- */
  var list = $('sub-list');
  var multiToggle = $('multi-select-toggle');
  var selectAllBtn = $('select-all-btn');
  var resetAllBtn = $('reset-all-btn');
  var batchActions = $('batch-actions');
  var selectedCountEl = $('selected-count');

  if (!list || !multiToggle) return;

  var multiMode = false;

  function getChecks() {
    return Array.prototype.slice.call(list.querySelectorAll('.card__check'));
  }

  function updateBatchUI() {
    var checked = getChecks().filter(function (c) { return c.checked; });
    if (selectedCountEl) selectedCountEl.textContent = String(checked.length);
    if (batchActions) batchActions.hidden = !multiMode || checked.length === 0;
    if (selectAllBtn) {
      selectAllBtn.hidden = !multiMode;
      var visibleChecks = getChecks().filter(function (c) {
        var card = c.closest('.card');
        return card && !card.hidden;
      });
      var allSelected = visibleChecks.length > 0 && visibleChecks.every(function (c) { return c.checked; });
      selectAllBtn.textContent = allSelected
        ? (LANG === 'en' ? 'Deselect All' : 'Batal Pilih')
        : (LANG === 'en' ? 'Select All' : 'Pilih Semua');
    }
  }
  window.stBatchSync = updateBatchUI;

  function setMultiMode(on) {
    multiMode = on;
    list.classList.toggle('is-selecting', on);
    multiToggle.classList.toggle('is-active', on);
    multiToggle.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (!on) {
      getChecks().forEach(function (c) { c.checked = false; });
    }
    updateBatchUI();
  }

  multiToggle.addEventListener('click', function () { setMultiMode(!multiMode); });

  if (selectAllBtn) {
    selectAllBtn.addEventListener('click', function () {
      var visibleChecks = getChecks().filter(function (c) {
        var card = c.closest('.card');
        return card && !card.hidden;
      });
      var allSelected = visibleChecks.length > 0 && visibleChecks.every(function (c) { return c.checked; });
      visibleChecks.forEach(function (c) { c.checked = !allSelected; });
      updateBatchUI();
    });
  }

  list.addEventListener('change', function (e) {
    if (e.target && e.target.classList.contains('card__check')) updateBatchUI();
  });

  if (resetAllBtn) {
    resetAllBtn.addEventListener('click', function () {
      uiConfirm({
        title: 'Are you sure?',
        text: 'Reset all selections, search, and active filters?',
        ok: 'Yes, reset',
        variant: 'primary'
      }).then(function (yes) {
        if (!yes) return;
        setMultiMode(false);
        var searchEl = $('search');
        if (searchEl) { searchEl.value = ''; searchEl.dispatchEvent(new Event('input')); }
        var allChip = document.querySelector('.chip[data-filter="all"]');
        if (allChip) allChip.click();
        var dueChip = $('due-chip');
        if (dueChip && dueChip.classList.contains('is-active')) dueChip.click();
        var catSel = $('category-filter');
        if (catSel && catSel.value !== 'all') { catSel.value = 'all'; catSel.dispatchEvent(new Event('change')); }
        var sortSel = $('sort-filter');
        if (sortSel && sortSel.value !== 'date') { sortSel.value = 'date'; sortSel.dispatchEvent(new Event('change')); }
        uiToast('All selections and filters reset');
      });
    });
  }

  function wireBatchForm(formId, title, text, okLabel, variant, toastMsg) {
    var form = $(formId);
    if (!form) return;
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var checked = getChecks().filter(function (c) { return c.checked; });
      if (!checked.length) return;
      uiConfirm({
        title: title,
        text: text.replace('{n}', String(checked.length)),
        ok: okLabel,
        variant: variant
      }).then(function (yes) {
        if (!yes) return;
        Array.prototype.forEach.call(form.querySelectorAll('input[name="ids"]'), function (n) { n.remove(); });
        checked.forEach(function (c) {
          var inp = document.createElement('input');
          inp.type = 'hidden';
          inp.name = 'ids';
          inp.value = c.value;
          form.appendChild(inp);
        });
        uiQueueToast(toastMsg);
        form.submit();
      });
    });
  }

  wireBatchForm('batch-archive-form', 'Archive selected?', '{n} subscriptions will be moved to History.', 'Archive', 'primary', 'Moved to History');
  wireBatchForm('batch-delete-form', 'Move selected to Trash?', '{n} subscriptions will be moved to Trash for 30 days.', 'Move to Trash', 'danger', 'Moved to Trash');
  wireBatchForm('batch-trash-restore-form', 'Pulihkan item terpilih?', '{n} langganan akan dipulihkan dari Sampah.', 'Ya, pulihkan', 'primary', 'Langganan dipulihkan');
  wireBatchForm('batch-history-restore-form', 'Aktifkan kembali terpilih?', '{n} langganan akan dikembalikan ke daftar aktif.', 'Ya, aktifkan', 'primary', 'Langganan diaktifkan kembali');
})();
