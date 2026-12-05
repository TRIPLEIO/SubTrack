(function () {
  'use strict';

  var THEME_KEY = 'subtrack-theme';
  var ACCENT_KEY = 'subtrack-accent';
  var LANG = document.documentElement.lang === 'en' ? 'en' : 'id';
  var DISPLAY_CURRENCY = (document.documentElement.getAttribute('data-currency') || 'IDR').toUpperCase();

  function $(id) { return document.getElementById(id); }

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

  /* ---------- 1. Drawers (Auth, Notifications, Preferences) ---------- */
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

  /* ---------- 2b. Popover Menus (Header Overflow & Row Actions) ---------- */
  var activeMenu = null;
  var activeMenuBtn = null;

  function closeMenus(restoreFocus) {
    if (!activeMenu) return;
    activeMenu.hidden = true;
    activeMenu.classList.remove('popover-menu--up');
    if (activeMenuBtn) {
      activeMenuBtn.setAttribute('aria-expanded', 'false');
      if (restoreFocus && activeMenuBtn.focus) activeMenuBtn.focus();
    }
    activeMenu = null;
    activeMenuBtn = null;
  }

  function openMenu(btn, menu) {
    if (!btn || !menu) return;
    if (activeMenu === menu) { closeMenus(false); return; }
    closeMenus(false);
    menu.hidden = false;
    var rect = btn.getBoundingClientRect();
    var need = menu.offsetHeight + 16;
    if (window.innerHeight - rect.bottom < need && rect.top > need) {
      menu.classList.add('popover-menu--up');
    } else {
      menu.classList.remove('popover-menu--up');
    }
    btn.setAttribute('aria-expanded', 'true');
    activeMenu = menu;
    activeMenuBtn = btn;
  }

  var moreMenuBtn = $('open-more-menu-btn');
  var moreMenu = $('header-more-menu');
  if (moreMenuBtn && moreMenu) {
    moreMenuBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      openMenu(moreMenuBtn, moreMenu);
    });
  }

  document.addEventListener('click', function (e) {
    if (activeMenu && activeMenu.contains(e.target)) {
      var menuItem = e.target.closest ? e.target.closest('.popover-menu__item') : null;
      if (menuItem && menuItem.tagName === 'BUTTON' && menuItem.type === 'button') {
        closeMenus(false);
      }
      return;
    }
    if (activeMenu) closeMenus(false);
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && activeMenu) {
      e.stopPropagation();
      closeMenus(true);
    }
  });

  var prefsBtn = $('open-prefs-btn');
  var prefsPanel = $('prefs-panel');
  if (prefsBtn && prefsPanel) {
    prefsBtn.addEventListener('click', function () { closeMenus(false); openDrawer(prefsPanel); });
  }

  var authBtn = $('open-auth-btn');
  var authPanel = $('auth-panel');
  if (authBtn && authPanel) {
    authBtn.addEventListener('click', function () { closeMenus(false); openDrawer(authPanel); });
  }

  var notifBtn = $('open-notif-btn');
  var notifPanel = $('notif-panel');
  if (notifBtn && notifPanel) {
    notifBtn.addEventListener('click', function () {
      closeMenus(false);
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
    if (metaTheme) metaTheme.setAttribute('content', isDark ? '#141517' : '#F1F2EF');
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
          ? (due + (due === 1 ? ' subscription due in 3 days' : ' subscriptions due in 3 days'))
          : ('Ada ' + due + ' langganan jatuh tempo dalam 3 hari');
      } else {
        msg = LANG === 'en'
          ? 'No urgent bills due in the next 3 days.'
          : 'Tidak ada tagihan mendesak dalam 3 hari ke depan.';
      }
      uiToast(msg);
    });
  }

  document.addEventListener('click', function (e) {
    var link = e.target && e.target.closest
      ? e.target.closest('a.icon-btn--nav, a.icon-btn--outlined, a.icon-btn--row[href], a.back-link, a.btn--cta, a.btn-header-add, a.popover-menu__item[href], a.icon-btn--small[href]')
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

  function setDisplayCurrency(code) {
    var val = (code || 'IDR').toUpperCase();
    if (val === DISPLAY_CURRENCY) return;
    showTransition(LANG === 'en'
      ? ('Switching currency to ' + val + '...')
      : ('Mengganti mata uang ke ' + val + '...'));
    var minDelay = new Promise(function (resolve) { setTimeout(resolve, 360); });
    var req = fetch('/api/display-currency', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ currency: val })
    }).then(function (r) {
      if (!r.ok) throw new Error(LANG === 'en' ? 'Failed to switch currency' : 'Gagal mengganti mata uang');
    });
    Promise.all([req, minDelay])
      .then(function () { window.location.reload(); })
      .catch(function (err) {
        hideTransition();
        uiToast(err.message || (LANG === 'en' ? 'Currency switch failed' : 'Gagal mengganti mata uang'), 'error');
      });
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-currency-set]'), function (btn) {
    var code = (btn.getAttribute('data-currency-set') || '').toUpperCase();
    var on = code === DISPLAY_CURRENCY;
    btn.classList.toggle('is-active', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.addEventListener('click', function () {
      setDisplayCurrency(code);
    });
  });

  /* ---------- 3b. Auth Mode Switching & Google Calendar Sync ---------- */
  var guestBtn = $('continue-guest-btn');
  if (guestBtn) {
    guestBtn.addEventListener('click', function () {
      var wasSignedIn = guestBtn.getAttribute('data-signed-in') === '1';
      if (!wasSignedIn) {
        closeDrawers();
        uiToast(LANG === 'en' ? 'Continuing in Guest Mode (Local-Only)' : 'Melanjutkan di Mode Guest (Lokal)');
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
        if (authPanel && (!activeDrawer || activeDrawer !== authPanel)) {
          openDrawer(authPanel);
        } else {
          uiToast(LANG === 'en'
            ? 'Configure GOOGLE_CREDENTIALS_JSON or credentials.json to enable Google OAuth'
            : 'Atur GOOGLE_CREDENTIALS_JSON atau credentials.json untuk mengaktifkan Google OAuth', 'error');
        }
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
          if (!res.ok || !res.data.ok) throw new Error(res.data.error || (LANG === 'en' ? 'Sync failed' : 'Sinkronisasi gagal'));
          uiQueueToast(LANG === 'en'
            ? ('Synced ' + res.data.synced + '/' + res.data.total + ' subscriptions')
            : ('Berhasil sinkronisasi ' + res.data.synced + '/' + res.data.total + ' langganan'));
          window.location.reload();
        })
        .catch(function (err) {
          syncNowBtn.disabled = false;
          uiToast(err.message || (LANG === 'en' ? 'Calendar sync failed' : 'Sinkronisasi kalender gagal'), 'error');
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
        title: LANG === 'en' ? 'Restore local backup?' : 'Pulihkan backup lokal?',
        text: LANG === 'en'
          ? ('Current local subscriptions will be replaced by "' + file.name + '".')
          : ('Seluruh langganan lokal saat ini akan diganti dengan "' + file.name + '".'),
        ok: LANG === 'en' ? 'Restore' : 'Pulihkan',
        variant: 'primary'
      }).then(function (yes) {
        if (!yes) { restoreInput.value = ''; return; }
        var fd = new FormData();
        fd.append('file', file);
        fetch('/api/restore', { method: 'POST', body: fd })
          .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
          .then(function (r) {
            if (!r.ok || !r.data.ok) throw new Error(r.data.error || (LANG === 'en' ? 'Restore failed' : 'Gagal memulihkan backup'));
            uiQueueToast(LANG === 'en'
              ? ('Restored ' + r.data.count + ' subscriptions')
              : ('Berhasil memulihkan ' + r.data.count + ' langganan'));
            window.location.reload();
          })
          .catch(function (err) {
            uiToast(err.message || (LANG === 'en' ? 'Invalid backup file' : 'File backup tidak valid'), 'error');
            restoreInput.value = '';
          });
      });
    });
  }

  /* ---------- 5. Selection & Reset Controls (Dashboard) ---------- */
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
    if (window.stSyncFilterReset) window.stSyncFilterReset();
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
      setMultiMode(false);
      var searchEl = $('search');
      if (searchEl && searchEl.value) { searchEl.value = ''; searchEl.dispatchEvent(new Event('input')); }
      var allChip = document.querySelector('.chip[data-filter="all"]');
      if (allChip && !allChip.classList.contains('is-active')) allChip.click();
      var dueChip = $('due-chip');
      if (dueChip && dueChip.classList.contains('is-active')) dueChip.click();
      var catSel = $('category-filter');
      if (catSel && catSel.value !== 'all') { catSel.value = 'all'; catSel.dispatchEvent(new Event('change')); }
      var sortSel = $('sort-filter');
      if (sortSel && sortSel.value !== 'date') { sortSel.value = 'date'; sortSel.dispatchEvent(new Event('change')); }
      if (window.stSyncFilterReset) window.stSyncFilterReset();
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

  wireBatchForm(
    'batch-archive-form',
    LANG === 'en' ? 'Archive selected?' : 'Arsipkan item terpilih?',
    LANG === 'en' ? '{n} subscriptions will be moved to History.' : '{n} langganan akan dipindahkan ke Riwayat.',
    LANG === 'en' ? 'Archive' : 'Ya, arsipkan',
    'primary',
    LANG === 'en' ? 'Moved to History' : 'Dipindahkan ke Riwayat'
  );
  wireBatchForm(
    'batch-delete-form',
    LANG === 'en' ? 'Move selected to Trash?' : 'Pindahkan terpilih ke Sampah?',
    LANG === 'en' ? '{n} subscriptions will be moved to Trash for 30 days.' : '{n} langganan akan dipindahkan ke Sampah selama 30 hari.',
    LANG === 'en' ? 'Move to Trash' : 'Ya, pindahkan',
    'danger',
    LANG === 'en' ? 'Moved to Trash' : 'Dipindahkan ke Sampah'
  );
  wireBatchForm(
    'batch-trash-restore-form',
    LANG === 'en' ? 'Restore selected?' : 'Pulihkan item terpilih?',
    LANG === 'en' ? '{n} subscriptions will be restored from Trash.' : '{n} langganan akan dipulihkan dari Sampah.',
    LANG === 'en' ? 'Restore' : 'Ya, pulihkan',
    'primary',
    LANG === 'en' ? 'Subscriptions restored' : 'Langganan dipulihkan'
  );
  wireBatchForm(
    'batch-history-restore-form',
    LANG === 'en' ? 'Reactivate selected?' : 'Aktifkan kembali terpilih?',
    LANG === 'en' ? '{n} subscriptions will be restored to your active list.' : '{n} langganan akan dikembalikan ke daftar aktif.',
    LANG === 'en' ? 'Reactivate' : 'Ya, aktifkan',
    'primary',
    LANG === 'en' ? 'Subscriptions reactivated' : 'Langganan diaktifkan kembali'
  );
})();
