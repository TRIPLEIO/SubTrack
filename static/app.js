(function () {
  'use strict';

  var IS_EN = document.documentElement.lang === 'en';
  var MONTHS = IS_EN
    ? ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    : ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
  var FULL_MONTHS = IS_EN
    ? ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    : ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];
  var DUE_LIMIT = 3; // hari (pengingat H-3)


  // Kurs PERKIRAAN ke rupiah, hanya untuk menghitung total di dashboard. Ubah manual bila perlu.
  // (USD mengacu ke kurs akhir Okt 2026 ~Rp18.141; lainnya perkiraan dari kurs BI Juni 2026.)
  var CURRENCIES = {
    IDR: { sym: 'Rp',  dispSym: 'Rp', space: ' ', dec: 2, dispDec: 0, sep: '.', rate: 1 },
    USD: { sym: 'US$', dispSym: '$',  space: '',  dec: 2, dispDec: 2, sep: ',', rate: 18100 },
    EUR: { sym: '€',   dispSym: '€',  space: '',  dec: 2, dispDec: 2, sep: ',', rate: 21000 },
    GBP: { sym: '£',   dispSym: '£',  space: '',  dec: 2, dispDec: 2, sep: ',', rate: 24300 },
    CNY: { sym: 'CN¥', dispSym: '¥',  space: '',  dec: 2, dispDec: 2, sep: ',', rate: 2650 },
    JPY: { sym: 'JP¥', dispSym: '¥',  space: '',  dec: 0, dispDec: 0, sep: ',', rate: 116 }
  };
  try {
    var serverRates = JSON.parse(document.documentElement.getAttribute('data-rates') || '{}');
    Object.keys(serverRates || {}).forEach(function (k) {
      var code = String(k).toUpperCase();
      var r = parseFloat(serverRates[k]);
      if (CURRENCIES[code] && isFinite(r) && r > 0) CURRENCIES[code].rate = r;
    });
  } catch (e) {}
  var RAW_DISPLAY_CURRENCY = (document.documentElement.getAttribute('data-currency') || 'IDR').toUpperCase();
  var DISPLAY_CURRENCY = CURRENCIES[RAW_DISPLAY_CURRENCY] ? RAW_DISPLAY_CURRENCY : 'IDR';

  function $(id) { return document.getElementById(id); }
  function pad(n) { return n < 10 ? '0' + n : String(n); }
  function groupSep(intStr, sep) { return intStr.replace(/\B(?=(\d{3})+(?!\d))/g, sep); }
  function group(intStr) { return groupSep(intStr, '.'); }
  function convertAmount(amount, fromCode, toCode) {
    var val = parseFloat(amount);
    if (!isFinite(val)) return 0;
    var src = (fromCode || 'IDR').toUpperCase();
    var dst = (toCode || DISPLAY_CURRENCY).toUpperCase();
    if (src === dst) return val;
    var srcRate = (CURRENCIES[src] || CURRENCIES.IDR).rate;
    var dstRate = (CURRENCIES[dst] || CURRENCIES.IDR).rate;
    return val * (srcRate / dstRate);
  }
  function formatDisplayDigits(val, code) {
    var cur = (code || DISPLAY_CURRENCY).toUpperCase();
    var c = CURRENCIES[cur] || CURRENCIES.IDR;
    var absVal = Math.abs(isFinite(val) ? val : 0);
    if (c.dispDec === 0) {
      return groupSep(String(Math.round(absVal)), c.sep);
    }
    var fixed = absVal.toFixed(c.dispDec).split('.');
    return groupSep(fixed[0], c.sep) + '.' + fixed[1];
  }
  function formatDisplayMoney(val, code) {
    var cur = (code || DISPLAY_CURRENCY).toUpperCase();
    var c = CURRENCIES[cur] || CURRENCIES.IDR;
    var num = isFinite(val) ? val : 0;
    var sign = num < 0 ? '-' : '';
    return sign + c.dispSym + c.space + formatDisplayDigits(num, cur);
  }
  function formatMoney(n, code) {
    return formatDisplayMoney(convertAmount(n, code, DISPLAY_CURRENCY), DISPLAY_CURRENCY);
  }
  window.stFormatMoney = formatMoney;
  window.stFormatDisplayDigits = formatDisplayDigits;

  /* ---------- Form: input harga berformat 1.000.000,00 + pilihan mata uang ---------- */
  function initMoney() {
    var disp = $('price_display'), raw = $('price'), curSel = $('currency'), sym = $('money-sym');
    if (!disp || !raw || !curSel) return;
    function cfg() { return CURRENCIES[curSel.value] || CURRENCIES.IDR; }

    function build(i, d) { return group(i) + (d === null ? '' : ',' + d); }
    function sanitize(text) {
      var c = text.indexOf(',');
      var i = (c === -1 ? text : text.slice(0, c)).replace(/\D/g, '').replace(/^0+(?=\d)/, '').slice(0, 15);
      var d = null;
      if (c !== -1 && cfg().dec > 0) d = text.slice(c + 1).replace(/\D/g, '').slice(0, cfg().dec);
      return { i: i, d: d };
    }
    function syncRaw() {
      var p = sanitize(disp.value);
      raw.value = (p.i === '' && !p.d) ? '' : (p.i || '0') + (p.d ? '.' + p.d : '');
    }
    function normalize() {            // rapikan: 1.000,5 -> 1.000,50
      var p = sanitize(disp.value);
      if (p.i === '' && !p.d) { disp.value = ''; syncRaw(); return; }
      var dec = cfg().dec;
      disp.value = build(p.i || '0', dec > 0 ? (p.d || '').padEnd(dec, '0') : null);
      syncRaw();
    }

    // Nilai awal (halaman edit): "186000" atau "99.99" dari server
    sym.textContent = cfg().sym;
    if (raw.value !== '') {
      var bits = String(raw.value).split('.');
      disp.value = bits[0];
      if (bits[1]) disp.value += ',' + bits[1];
      normalize();
    }

    disp.addEventListener('input', function (e) {
      var pos = disp.selectionStart;
      if (e && e.data === '.') {      // titik yang diketik = pemisah desimal (jadi koma)
        disp.value = disp.value.slice(0, pos - 1) + ',' + disp.value.slice(pos);
      }
      var sig = disp.value.slice(0, pos).replace(/[^\d,]/g, '').length;
      var p = sanitize(disp.value);
      disp.value = build(p.i, p.d);
      var n = 0, np = 0;              // kembalikan posisi kursor
      while (np < disp.value.length && n < sig) { if (/[\d,]/.test(disp.value.charAt(np))) n++; np++; }
      disp.setSelectionRange(np, np);
      syncRaw();
    });
    disp.addEventListener('paste', function (e) {
      e.preventDefault();
      var t = ((e.clipboardData || window.clipboardData).getData('text') || '').replace(/[^\d.,]/g, '');
      if (t.indexOf(',') !== -1 && t.lastIndexOf('.') > t.lastIndexOf(',')) t = t.replace(/,/g, '').replace('.', ',');   // 1,000.50
      else if (/^\d{1,3}(,\d{3})+$/.test(t)) t = t.replace(/,/g, '');                                                      // 1,500 or 1,000,000
      else if (t.indexOf(',') === -1 && /^\d+\.\d{1,2}$/.test(t)) t = t.replace('.', ',');                                 // 12.5
      disp.setRangeText(t, disp.selectionStart, disp.selectionEnd, 'end');
      disp.dispatchEvent(new Event('input'));
    });
    disp.addEventListener('blur', normalize);
    curSel.addEventListener('change', function () { sym.textContent = cfg().sym; normalize(); });
    disp.form.addEventListener('submit', function (e) {
      syncRaw();
      if (raw.value === '') { e.preventDefault(); disp.focus(); }
    });
  }

  function isYearly(cycle) { return /tahun|year|annual/i.test(cycle || ''); }
  function parseDate(str) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(str || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }

  var now = new Date();
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());

  /* ---------- Konfirmasi hapus ---------- */
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (window.stConfirmReady) return; // jendela konfirmasi kustom di fx.js yang menangani
    if (form.hasAttribute && form.hasAttribute('data-confirm')) {
      if (!window.confirm(form.getAttribute('data-confirm'))) e.preventDefault();
    }
  });

  /* ---------- Form: tanggal default = hari ini & bantuan tanggal lewat ---------- */
  var dateInput = $('next_billing_date');
  if (dateInput && !dateInput.value) {
    dateInput.value = today.getFullYear() + '-' + pad(today.getMonth() + 1) + '-' + pad(today.getDate());
  }

  function computeNextCycleDate(baseDate, yearly) {
    if (!baseDate) return null;
    var step = yearly
      ? Math.max(1, today.getFullYear() - baseDate.getFullYear())
      : Math.max(1, (today.getFullYear() - baseDate.getFullYear()) * 12 + (today.getMonth() - baseDate.getMonth()));
    while (true) {
      var year, month;
      if (yearly) {
        year = baseDate.getFullYear() + step;
        month = baseDate.getMonth();
      } else {
        var totalMonths = baseDate.getFullYear() * 12 + baseDate.getMonth() + step;
        year = Math.floor(totalMonths / 12);
        month = totalMonths % 12;
      }
      var maxDay = new Date(year, month + 1, 0).getDate();
      var cand = new Date(year, month, Math.min(baseDate.getDate(), maxDay));
      if (cand > today) return cand;
      step++;
    }
  }

  function initPastDateHint() {
    var hint = $('past-date-hint');
    var hintText = $('past-date-hint-text');
    var advBtn = $('past-date-advance-btn');
    if (!dateInput || !hint || !hintText || !advBtn) return;

    var suggestedIso = null;
    function selectedYearly() {
      var checked = document.querySelector('input[name="billing_cycle"]:checked');
      return checked ? isYearly(checked.value) : false;
    }

    function updateHint() {
      var d = parseDate(dateInput.value);
      if (!d || d >= today) {
        hint.hidden = true;
        suggestedIso = null;
        return;
      }
      var nextD = computeNextCycleDate(d, selectedYearly());
      if (!nextD) {
        hint.hidden = true;
        suggestedIso = null;
        return;
      }
      suggestedIso = nextD.getFullYear() + '-' + pad(nextD.getMonth() + 1) + '-' + pad(nextD.getDate());
      var label = nextD.getDate() + ' ' + MONTHS[nextD.getMonth()] + ' ' + nextD.getFullYear();
      hintText.textContent = IS_EN
        ? 'This date already passed — keep as overdue, or '
        : 'Tanggal ini sudah lewat — biarkan terlambat, atau ';
      advBtn.textContent = IS_EN
        ? ('Advance to ' + label)
        : ('Majukan ke ' + label);
      hint.hidden = false;
    }

    advBtn.addEventListener('click', function () {
      if (!suggestedIso) return;
      dateInput.value = suggestedIso;
      dateInput.dispatchEvent(new Event('input', { bubbles: true }));
      dateInput.dispatchEvent(new Event('change', { bubbles: true }));
      updateHint();
    });

    dateInput.addEventListener('input', updateHint);
    dateInput.addEventListener('change', updateHint);
    Array.prototype.forEach.call(document.querySelectorAll('input[name="billing_cycle"]'), function (r) {
      r.addEventListener('change', updateHint);
    });
    updateHint();
  }

  initMoney();
  initPastDateHint();
  initNotificationBulkActions();

  function initNotificationBulkActions() {
    var listEl = $('notif-list');
    var toolbar = $('notif-bulk-toolbar');
    var selectAll = $('select-all-notifications');
    var countBadge = $('notif-selected-count');
    var dismissBtn = $('notif-dismiss-selected');
    var emptyEl = $('notif-empty');
    if (!listEl || !toolbar || !selectAll) return;

    function getCheckboxes() {
      return Array.prototype.slice.call(listEl.querySelectorAll('.notification-checkbox'));
    }

    function getSelectedIds() {
      return getCheckboxes()
        .filter(function (cb) { return cb.checked; })
        .map(function (cb) { return parseInt(cb.getAttribute('data-notification-id'), 10); })
        .filter(function (id) { return !isNaN(id) && id > 0; });
    }

    function syncBulkState() {
      var boxes = getCheckboxes();
      var total = boxes.length;
      var checked = boxes.filter(function (cb) { return cb.checked; }).length;

      toolbar.hidden = total === 0;
      if (emptyEl) emptyEl.hidden = total > 0;

      selectAll.disabled = total === 0;
      selectAll.checked = total > 0 && checked === total;
      selectAll.indeterminate = checked > 0 && checked < total;

      if (countBadge) countBadge.textContent = checked + (IS_EN ? ' selected' : ' dipilih');
      if (dismissBtn) dismissBtn.disabled = checked === 0;
    }

    function removeItemsSmoothly(ids) {
      var idSet = {};
      ids.forEach(function (id) { idSet[String(id)] = true; });
      var targets = [];
      getCheckboxes().forEach(function (cb) {
        var id = cb.getAttribute('data-notification-id');
        if (idSet[id]) {
          var item = cb.closest('.notif-item');
          if (item) {
            item.classList.add('is-removing');
            targets.push(item);
          }
        }
      });

      setTimeout(function () {
        targets.forEach(function (item) {
          var groupBody = item.parentNode;
          if (groupBody) groupBody.removeChild(item);
          if (groupBody && !groupBody.querySelector('.notif-item')) {
            var group = groupBody.closest('.notif-group');
            if (group && group.parentNode) group.parentNode.removeChild(group);
          }
        });

        // Update remaining group counts & unread badge
        Array.prototype.forEach.call(listEl.querySelectorAll('.notif-group'), function (group) {
          var countEl = group.querySelector('.notif-group__count');
          if (countEl) countEl.textContent = String(group.querySelectorAll('.notif-item').length);
        });
        var badge = $('notif-badge');
        if (badge) {
          var unread = listEl.querySelectorAll('.notif-item.is-unread').length;
          badge.textContent = String(unread);
          badge.hidden = unread === 0;
        }
        syncBulkState();
      }, 180);
    }

    function dismissSelected() {
      var ids = getSelectedIds();
      if (!ids.length) return;
      if (dismissBtn) dismissBtn.disabled = true;

      fetch('/api/notifications/bulk-dismiss', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids: ids })
      })
        .then(function (r) {
          return r.json().then(function (data) { return { ok: r.ok, data: data }; });
        })
        .then(function (res) {
          if (!res.ok || !res.data || !res.data.success) {
            throw new Error((res.data && res.data.error) || 'Request failed');
          }
          removeItemsSmoothly(ids);
          if (window.stNotifications && window.stNotifications.syncLocal) {
            window.stNotifications.syncLocal(ids);
          }
          if (window.stUI && window.stUI.toast) {
            var count = res.data.updated_count;
            window.stUI.toast(IS_EN
              ? ('Dismissed ' + count + ' notification(s)')
              : ('Menutup ' + count + ' notifikasi'));
          }
        })
        .catch(function (err) {
          syncBulkState();
          if (window.stUI && window.stUI.toast) {
            window.stUI.toast(err.message || (IS_EN ? 'Bulk dismiss failed' : 'Gagal menutup notifikasi'), 'error');
          }
        });
    }

    selectAll.addEventListener('change', function () {
      var checked = selectAll.checked;
      getCheckboxes().forEach(function (cb) { cb.checked = checked; });
      syncBulkState();
    });

    listEl.addEventListener('change', function (e) {
      if (e.target && e.target.classList && e.target.classList.contains('notification-checkbox')) {
        syncBulkState();
      }
    });

    if (dismissBtn) {
      dismissBtn.addEventListener('click', dismissSelected);
    }

    window.stNotifBulk = { sync: syncBulkState };
    syncBulkState();
  }

  Array.prototype.forEach.call(document.querySelectorAll('.card__price[data-price]'), function (el) {
    var price = parseFloat(el.getAttribute('data-price')) || 0;
    var code = el.getAttribute('data-currency') || 'IDR';
    el.textContent = formatMoney(price, code);
  });

  function renderMoneyParts(el, val, code) {
    if (!el) return;
    var cur = (code || DISPLAY_CURRENCY).toUpperCase();
    var c = CURRENCIES[cur] || CURRENCIES.IDR;
    var num = isFinite(val) ? val : 0;
    var sign = num < 0 ? '-' : '';
    var absVal = Math.abs(num);
    var raw = c.dispDec === 0 ? Math.round(absVal) : Number(absVal.toFixed(c.dispDec));
    var digits = formatDisplayDigits(absVal, cur);
    el.setAttribute('data-raw-amount', String(raw));
    el.setAttribute('data-decimals', String(c.dispDec));
    el.setAttribute('data-currency', cur);
    el.textContent = '';
    var p = document.createElement('span');
    p.className = 'cur-prefix';
    p.textContent = sign + c.dispSym;
    var d = document.createElement('span');
    d.className = 'cur-digits';
    d.textContent = digits;
    el.appendChild(p);
    el.appendChild(d);
  }

  /* ---------- Dashboard ---------- */
  var totalMonthlyEl = $('total-monthly');
  if (!totalMonthlyEl) return;

  var list = $('sub-list');
  if (!list) {
    renderMoneyParts(totalMonthlyEl, 0, DISPLAY_CURRENCY);
    renderMoneyParts($('total-yearly'), 0, DISPLAY_CURRENCY);
    return; // empty state
  }

  var cards = Array.prototype.slice.call(list.querySelectorAll('.card'));
  var totalMonthly = 0, dueCount = 0, cats = {}, hasForeign = false;

  cards.forEach(function (card) {
    var price = parseFloat(card.getAttribute('data-price')) || 0;
    var code = (card.getAttribute('data-currency') || 'IDR').toUpperCase();
    var displayPrice = convertAmount(price, code, DISPLAY_CURRENCY);
    var date = parseDate(card.getAttribute('data-date'));
    card._id = card.getAttribute('data-id') || '';
    card._price = displayPrice;
    card._yearly = isYearly(card.getAttribute('data-cycle'));
    card._name = card.getAttribute('data-name') || '';
    card._displayName = card.getAttribute('data-display-name') || card._name;
    card._cat = card.getAttribute('data-category') || '';
    card._catLabel = card.getAttribute('data-category-label') || card._cat;
    card._date = card.getAttribute('data-date') || '9999-99-99';
    card._parsedDate = date;
    card._brandBg = card.getAttribute('data-brand-bg') || '#495361';
    card._brandFg = card.getAttribute('data-brand-fg') || '#FFFFFF';
    card._due = false;
    card._days = null;
    totalMonthly += card._yearly ? (displayPrice / 12) : displayPrice;
    if (code !== DISPLAY_CURRENCY) hasForeign = true;

    var priceEl = card.querySelector('.card__price');
    if (priceEl && !priceEl.hasAttribute('data-raw-amount')) {
      renderMoneyParts(priceEl, card._price, DISPLAY_CURRENCY);
    }
    if (card._cat) cats[card._cat] = card._catLabel;

    var dateTile = card.querySelector('.js-date-tile');
    var dayEl = card.querySelector('.js-date-day');
    var monEl = card.querySelector('.js-date-mon');
    if (!date) {
      if (dayEl) dayEl.textContent = '–';
      if (monEl) monEl.textContent = '';
      if (dateTile) {
        var inv = IS_EN ? 'Invalid date' : 'Tanggal tidak valid';
        dateTile.setAttribute('aria-label', inv);
        dateTile.setAttribute('title', inv);
      }
      return;
    }

    var days = Math.round((date - today) / 86400000);
    card._days = days;
    var dateLabel = date.getDate() + ' ' + MONTHS[date.getMonth()];
    if (date.getFullYear() !== today.getFullYear()) dateLabel += ' ' + date.getFullYear();

    if (dayEl) dayEl.textContent = String(date.getDate());
    if (monEl) monEl.textContent = MONTHS[date.getMonth()];

    var statusText = '';
    if (days < 0) {
      statusText = IS_EN
        ? ('overdue ' + (-days) + (-days === 1 ? ' day' : ' days'))
        : ('terlewat ' + (-days) + ' hari');
    } else if (days === 0) {
      statusText = IS_EN ? 'due today' : 'jatuh tempo hari ini';
    } else if (days <= DUE_LIMIT) {
      statusText = IS_EN
        ? ('due in ' + days + (days === 1 ? ' day' : ' days'))
        : ('jatuh tempo ' + days + ' hari lagi');
    }

    if (dateTile) {
      var fullTip = statusText ? (dateLabel + ' — ' + statusText) : dateLabel;
      dateTile.setAttribute('aria-label', fullTip);
      dateTile.setAttribute('title', fullTip);
      if (days <= DUE_LIMIT) {
        dateTile.classList.add('date-tile--urgent');
      }
    }

    if (days <= DUE_LIMIT) {
      card._due = true;
      dueCount++;
    }
  });

  renderMoneyParts(totalMonthlyEl, totalMonthly, DISPLAY_CURRENCY);
  renderMoneyParts($('total-yearly'), totalMonthly * 12, DISPLAY_CURRENCY);
  if ($('fx-note')) $('fx-note').hidden = !hasForeign;
  if ($('mascot-btn')) $('mascot-btn').setAttribute('data-due-count', String(dueCount));

  /* ---------- Thin 30-Day Horizontal Timeline ---------- */
  (function initTimeline() {
    var track = $('tl-track');
    var monthLabel = $('tl-month-label');
    var summaryEl = $('tl-summary');
    var detailEl = $('tl-detail');
    var prevBtn = $('tl-prev');
    var nextBtn = $('tl-next');
    var todayBtn = $('tl-today-btn');
    if (!track || !monthLabel) return;

    var viewYear = today.getFullYear();
    var viewMonth = today.getMonth();
    var activeCardId = null;

    var allPrices = cards.map(function (c) { return c._price; });
    var minPrice = allPrices.length ? Math.min.apply(null, allPrices) : 0;
    var maxPrice = allPrices.length ? Math.max.apply(null, allPrices) : 1;

    function dotSize(price) {
      if (maxPrice <= minPrice) return 13;
      var norm = Math.sqrt((price - minPrice) / (maxPrice - minPrice));
      return Math.round(10 + norm * 9); // 10px..19px
    }

    function formatRelative(d) {
      var diff = Math.round((d - today) / 86400000);
      if (diff === 0) return { text: IS_EN ? 'today' : 'hari ini', urgent: true };
      if (diff < 0) {
        var abs = -diff;
        return {
          text: IS_EN ? ('overdue ' + abs + (abs === 1 ? ' day' : ' days')) : ('terlewat ' + abs + ' hari'),
          urgent: true
        };
      }
      if (diff <= DUE_LIMIT) {
        return {
          text: IS_EN ? ('in ' + diff + (diff === 1 ? ' day' : ' days')) : (diff + ' hari lagi'),
          urgent: true
        };
      }
      return {
        text: IS_EN ? ('in ' + diff + ' days') : (diff + ' hari lagi'),
        urgent: false
      };
    }

    function findNextChargeMonth() {
      var curIdx = viewYear * 12 + viewMonth;
      var bestIdx = null;
      cards.forEach(function (card) {
        var d = card._parsedDate;
        if (!d) return;
        var subIdx = d.getFullYear() * 12 + d.getMonth();
        var cand = subIdx;
        if (cand <= curIdx) {
          if (card._yearly) {
            var y = viewYear;
            if (d.getMonth() <= viewMonth) y++;
            cand = y * 12 + d.getMonth();
          } else {
            cand = curIdx + 1;
          }
        }
        if (bestIdx === null || cand < bestIdx) bestIdx = cand;
      });
      if (bestIdx === null) return null;
      return { year: Math.floor(bestIdx / 12), month: bestIdx % 12 };
    }

    function renderDetail(item, isDefault, dayGroup, onPickFromGroup) {
      if (!detailEl) return;
      detailEl.textContent = '';
      if (!item) {
        var emptyRow = document.createElement('div');
        emptyRow.className = 'tl-detail__row';
        var emptySpan = document.createElement('span');
        emptySpan.className = 'tl-detail__hint';
        emptySpan.textContent = IS_EN ? 'No charges scheduled for this month.' : 'Tidak ada tagihan dijadwalkan di bulan ini.';
        emptyRow.appendChild(emptySpan);

        var nextTarget = findNextChargeMonth();
        if (nextTarget) {
          var jumpBtn = document.createElement('button');
          jumpBtn.type = 'button';
          jumpBtn.className = 'tl-detail__jump';
          var mName = FULL_MONTHS[nextTarget.month] + (nextTarget.year !== today.getFullYear() ? (' ' + nextTarget.year) : '');
          jumpBtn.textContent = (IS_EN ? 'Jump to ' : 'Ke ') + mName + ' →';
          jumpBtn.addEventListener('click', function () {
            viewYear = nextTarget.year;
            viewMonth = nextTarget.month;
            render();
          });
          emptyRow.appendChild(jumpBtn);
        }
        detailEl.appendChild(emptyRow);
        return;
      }

      var row = document.createElement('div');
      row.className = 'tl-detail__row';

      var left = document.createElement('span');
      left.className = 'tl-detail__left';

      if (isDefault) {
        var nextLbl = document.createElement('span');
        nextLbl.className = 'tl-detail__hint';
        nextLbl.textContent = IS_EN ? 'Next charge:' : 'Tagihan berikutnya:';
        left.appendChild(nextLbl);
      }

      var sw = document.createElement('span');
      sw.className = 'tl-detail__swatch';
      sw.style.background = item.card._brandBg;
      left.appendChild(sw);

      var nameEl = document.createElement('span');
      nameEl.className = 'tl-detail__name';
      nameEl.textContent = item.card._displayName;
      nameEl.setAttribute('title', item.card._displayName);
      left.appendChild(nameEl);

      var rel = formatRelative(item.occDate);
      var dateEl = document.createElement('span');
      dateEl.className = 'tl-detail__date' + (rel.urgent ? ' tl-detail__date--urgent' : '');
      dateEl.textContent = item.day + ' ' + MONTHS[item.month] + ' · ' + rel.text;
      left.appendChild(dateEl);

      var right = document.createElement('span');
      right.className = 'tl-detail__right';
      var amt = document.createElement('span');
      amt.className = 'tl-detail__amount';
      renderMoneyParts(amt, item.card._price, DISPLAY_CURRENCY);
      right.appendChild(amt);

      row.appendChild(left);
      row.appendChild(right);
      detailEl.appendChild(row);

      if (dayGroup && dayGroup.length > 1 && !isDefault) {
        var clusterWrap = document.createElement('div');
        clusterWrap.className = 'tl-detail__cluster';
        clusterWrap.setAttribute('role', 'group');
        clusterWrap.setAttribute(
          'aria-label',
          (IS_EN ? 'Charges on ' : 'Tagihan tanggal ') + item.day + ' ' + MONTHS[item.month]
        );
        dayGroup.forEach(function (ev) {
          var pill = document.createElement('button');
          pill.type = 'button';
          pill.className = 'tl-detail__cluster-pill' + (ev.card._id === item.card._id ? ' is-active' : '');
          pill.setAttribute('title', ev.card._displayName + ' — ' + formatDisplayMoney(ev.card._price, DISPLAY_CURRENCY));
          var dot = document.createElement('span');
          dot.className = 'tl-detail__swatch';
          dot.style.background = ev.card._brandBg;
          var txt = document.createElement('span');
          txt.textContent = ev.card._displayName;
          pill.appendChild(dot);
          pill.appendChild(txt);
          pill.addEventListener('click', function (e) {
            e.stopPropagation();
            if (onPickFromGroup) onPickFromGroup(ev);
          });
          clusterWrap.appendChild(pill);
        });
        detailEl.appendChild(clusterWrap);
      }
    }

    function highlightRow(card) {
      if (!card) return;
      if (card.hidden && $('reset-all-btn') && !$('reset-all-btn').hidden) {
        $('reset-all-btn').click();
      }
      card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      card.classList.remove('is-highlighted');
      void card.offsetWidth;
      card.classList.add('is-highlighted');
      setTimeout(function () { card.classList.remove('is-highlighted'); }, 1500);
    }

    function render() {
      var daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
      var isCurrentMonth = (viewYear === today.getFullYear() && viewMonth === today.getMonth());
      monthLabel.textContent = viewYear === today.getFullYear()
        ? FULL_MONTHS[viewMonth]
        : (FULL_MONTHS[viewMonth] + ' ' + viewYear);
      if (todayBtn) todayBtn.hidden = isCurrentMonth;

      var events = [];
      var eventsByDay = {};
      var monthTotal = 0;
      var viewMonthIdx = viewYear * 12 + viewMonth;
      cards.forEach(function (card) {
        var d = card._parsedDate;
        if (!d) return;
        var subMonthIdx = d.getFullYear() * 12 + d.getMonth();
        if (viewMonthIdx < subMonthIdx) return;
        if (card._yearly && d.getMonth() !== viewMonth) return;
        if (isCurrentMonth && viewMonthIdx > subMonthIdx && card._days !== null && card._days < 0) return;
        var day = Math.min(d.getDate(), daysInMonth);
        var occDate = new Date(viewYear, viewMonth, day);
        var occDiff = Math.round((occDate - today) / 86400000);
        monthTotal += card._price;
        var evObj = {
          card: card,
          day: day,
          month: viewMonth,
          occDate: occDate,
          urgent: occDiff <= DUE_LIMIT,
          size: dotSize(card._price)
        };
        events.push(evObj);
        if (!eventsByDay[day]) eventsByDay[day] = [];
        eventsByDay[day].push(evObj);
      });

      events.sort(function (a, b) {
        return a.day - b.day || b.card._price - a.card._price;
      });
      Object.keys(eventsByDay).forEach(function (dk) {
        eventsByDay[dk].sort(function (a, b) { return b.card._price - a.card._price; });
      });

      if (summaryEl) {
        if (!events.length) {
          summaryEl.textContent = IS_EN ? '0 charges' : '0 tagihan';
        } else {
          var word = IS_EN
            ? (events.length === 1 ? 'charge' : 'charges')
            : 'tagihan';
          summaryEl.textContent = events.length + ' ' + word + ' · ' + formatDisplayMoney(monthTotal, DISPLAY_CURRENCY);
        }
      }

      // Collision-aware vertical lane assignment capped at 3 visible lanes (+N pill for dense same-day clusters)
      var MAX_VISIBLE_LANES = 3;
      var laneEnds = [];
      var visibleEvents = [];
      var overflowByDay = {};
      events.forEach(function (ev) {
        var lane = 0;
        while (lane < laneEnds.length && Math.abs(ev.day - laneEnds[lane]) < 1.25) {
          lane++;
        }
        ev.lane = lane;
        if (lane < MAX_VISIBLE_LANES) {
          laneEnds[lane] = ev.day;
          visibleEvents.push(ev);
        } else {
          if (!overflowByDay[ev.day]) overflowByDay[ev.day] = [];
          overflowByDay[ev.day].push(ev);
        }
      });

      var hasOverflow = Object.keys(overflowByDay).length > 0;
      var maxLane = hasOverflow ? MAX_VISIBLE_LANES : (laneEnds.length ? laneEnds.length - 1 : 0);
      var stageHeight = Math.max(66, 48 + (maxLane + 1) * 22);

      track.textContent = '';
      var canvas = document.createElement('div');
      canvas.className = 'tl-canvas';
      canvas.style.setProperty('--tl-height', stageHeight + 'px');

      var axis = document.createElement('div');
      axis.className = 'tl-axis';
      canvas.appendChild(axis);

      if (isCurrentMonth) {
        var todayPct = ((today.getDate() - 1) / Math.max(1, daysInMonth - 1)) * 100;
        var todayPin = document.createElement('div');
        todayPin.className = 'tl-today';
        todayPin.style.left = todayPct.toFixed(3) + '%';
        var tdDot = document.createElement('span');
        tdDot.className = 'tl-today__dot';
        todayPin.appendChild(tdDot);
        canvas.appendChild(todayPin);
      }

      // Clean day ticks (1, 5, 10, 15, 20, 25, end of month)
      var ticksWrap = document.createElement('div');
      ticksWrap.className = 'tl-ticks';
      var tickDays = [1, 5, 10, 15, 20, 25, daysInMonth];
      tickDays.forEach(function (td, idx) {
        var sp = document.createElement('span');
        sp.className = 'tl-tick';
        if (idx === 0) sp.className += ' tl-tick--first';
        if (idx === tickDays.length - 1) sp.className += ' tl-tick--last';
        if (isCurrentMonth && td === today.getDate()) sp.className += ' tl-tick--today';
        var pct = ((td - 1) / Math.max(1, daysInMonth - 1)) * 100;
        sp.style.left = pct.toFixed(3) + '%';
        sp.textContent = String(td);
        ticksWrap.appendChild(sp);
      });
      canvas.appendChild(ticksWrap);

      // Default item to display in the detail bar
      var defaultItem = null;
      if (events.length) {
        if (isCurrentMonth) {
          defaultItem = events.find(function (ev) { return ev.day >= today.getDate(); }) || events[0];
        } else {
          defaultItem = events[0];
        }
      }

      var markBtns = [];
      var clusterBtns = [];

      function syncActiveVisuals() {
        markBtns.forEach(function (item) {
          var on = !!(activeCardId && item.ev.card._id === activeCardId);
          item.btn.classList.toggle('is-active', on);
          item.btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        clusterBtns.forEach(function (item) {
          var on = !!(activeCardId && item.group.some(function (ev) { return ev.card._id === activeCardId; }));
          item.btn.classList.toggle('is-active', on);
          item.btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
      }

      function selectEvent(ev) {
        activeCardId = ev.card._id;
        syncActiveVisuals();
        renderDetail(ev, false, eventsByDay[ev.day], selectEvent);
        highlightRow(ev.card);
      }

      function restoreDetail() {
        var pinned = activeCardId ? events.find(function (ev) { return ev.card._id === activeCardId; }) : null;
        renderDetail(pinned || defaultItem, !pinned, pinned ? eventsByDay[pinned.day] : null, selectEvent);
      }

      function clearActiveMark() {
        if (!activeCardId) return;
        activeCardId = null;
        syncActiveVisuals();
        restoreDetail();
      }
      currentClearActiveMark = clearActiveMark;

      visibleEvents.forEach(function (ev, idx) {
        var pct = ((ev.day - 1) / Math.max(1, daysInMonth - 1)) * 100;
        var stem = document.createElement('span');
        stem.className = 'tl-mark-stem';
        stem.style.setProperty('--x', pct.toFixed(3) + '%');
        stem.style.setProperty('--stem-h', (ev.lane * 21 + 10) + 'px');
        canvas.appendChild(stem);

        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'tl-mark';
        if (ev.urgent) btn.classList.add('tl-mark--urgent');
        var isSelected = !!(activeCardId && activeCardId === ev.card._id);
        if (isSelected) btn.classList.add('is-active');
        btn.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
        btn.style.setProperty('--x', pct.toFixed(3) + '%');
        btn.style.setProperty('--lane', String(ev.lane));
        btn.style.setProperty('--size', ev.size + 'px');
        btn.style.setProperty('--mark-color', ev.card._brandBg);
        btn.style.setProperty('--delay', Math.min(idx * 26, 300) + 'ms');

        var label = ev.card._displayName + ' — ' + ev.day + ' ' + MONTHS[ev.month] + ' — ' + formatDisplayMoney(ev.card._price, DISPLAY_CURRENCY);
        btn.setAttribute('aria-label', label);
        btn.setAttribute('title', label);

        btn.addEventListener('mouseenter', function () {
          renderDetail(ev, false, eventsByDay[ev.day], selectEvent);
        });
        btn.addEventListener('focus', function () {
          renderDetail(ev, false, eventsByDay[ev.day], selectEvent);
        });
        btn.addEventListener('blur', function () {
          setTimeout(function () {
            if (!canvas.contains(document.activeElement) && !detailEl.contains(document.activeElement)) {
              restoreDetail();
            }
          }, 0);
        });
        btn.addEventListener('click', function (e) {
          e.stopPropagation();
          if (activeCardId === ev.card._id) {
            clearActiveMark();
            btn.blur();
            return;
          }
          selectEvent(ev);
        });

        markBtns.push({ btn: btn, ev: ev });
        canvas.appendChild(btn);
      });

      // Render +N cluster pills for crowded same-day stacks (4+ charges on the same day)
      Object.keys(overflowByDay).forEach(function (dk) {
        var dayNum = parseInt(dk, 10);
        var extra = overflowByDay[dk];
        var fullGroup = eventsByDay[dayNum] || extra;
        var pct = ((dayNum - 1) / Math.max(1, daysInMonth - 1)) * 100;

        var stem = document.createElement('span');
        stem.className = 'tl-mark-stem';
        stem.style.setProperty('--x', pct.toFixed(3) + '%');
        stem.style.setProperty('--stem-h', (MAX_VISIBLE_LANES * 21 + 10) + 'px');
        canvas.appendChild(stem);

        var pill = document.createElement('button');
        pill.type = 'button';
        pill.className = 'tl-cluster-more';
        pill.style.setProperty('--x', pct.toFixed(3) + '%');
        pill.style.setProperty('--lane', String(MAX_VISIBLE_LANES));
        pill.textContent = '+' + extra.length;
        var tip = extra.length + (IS_EN ? ' more charges on ' : ' tagihan lagi pada ') + dayNum + ' ' + MONTHS[viewMonth];
        pill.setAttribute('aria-label', tip);
        pill.setAttribute('title', tip);
        pill.setAttribute('aria-pressed', 'false');

        pill.addEventListener('click', function (e) {
          e.stopPropagation();
          var firstOverflow = extra[0];
          if (activeCardId && fullGroup.some(function (ev) { return ev.card._id === activeCardId; })) {
            clearActiveMark();
            pill.blur();
            return;
          }
          selectEvent(firstOverflow);
        });

        clusterBtns.push({ btn: pill, group: fullGroup });
        canvas.appendChild(pill);
      });

      syncActiveVisuals();
      canvas.addEventListener('mouseleave', restoreDetail);
      canvas.addEventListener('click', function (e) {
        if (!e.target.closest || !e.target.closest('.tl-mark, .tl-cluster-more')) clearActiveMark();
      });
      track.appendChild(canvas);
      restoreDetail();
    }

    var currentClearActiveMark = function () {};
    document.addEventListener('click', function (e) {
      if (!activeCardId) return;
      if (e.target && e.target.closest && e.target.closest('.tl-mark, .tl-cluster-more, .tl-detail__cluster-pill')) return;
      currentClearActiveMark();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && activeCardId) {
        currentClearActiveMark();
      }
    });

    if (prevBtn) prevBtn.addEventListener('click', function () {
      viewMonth--;
      if (viewMonth < 0) { viewMonth = 11; viewYear--; }
      render();
    });
    if (nextBtn) nextBtn.addEventListener('click', function () {
      viewMonth++;
      if (viewMonth > 11) { viewMonth = 0; viewYear++; }
      render();
    });
    if (todayBtn) todayBtn.addEventListener('click', function () {
      viewYear = today.getFullYear();
      viewMonth = today.getMonth();
      render();
    });

    render();
  })();

  /* ---------- Filter, pencarian, urutan ---------- */
  var state = { cycle: 'all', due: false, q: '', cat: 'all', sort: 'date' };
  var searchEl = $('search'), dueChip = $('due-chip'), catSel = $('category-filter'), sortSel = $('sort-filter');
  var noResults = $('no-results'), activeCountEl = $('active-count'), resetBtn = $('reset-all-btn');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.chip[data-filter]'));

  if (dueChip) { $('due-count').textContent = dueCount; dueChip.hidden = dueCount === 0; }

  if (catSel) {
    Object.keys(cats).sort(function (a, b) {
      return cats[a].localeCompare(cats[b], IS_EN ? 'en' : 'id');
    }).forEach(function (k) {
      var o = document.createElement('option');
      o.value = k;
      o.textContent = cats[k];
      catSel.appendChild(o);
    });
  }

  function hasActiveFilter() {
    var selecting = list.classList.contains('is-selecting');
    return selecting || state.cycle !== 'all' || state.due || state.cat !== 'all' || state.sort !== 'date' || !!state.q;
  }

  function syncResetVisibility() {
    if (resetBtn) resetBtn.hidden = !hasActiveFilter();
  }
  window.stSyncFilterReset = syncResetVisibility;

  function byName(a, b) { return a._name.localeCompare(b._name, IS_EN ? 'en' : 'id'); }
  var comparators = {
    'date': function (a, b) { return a._date < b._date ? -1 : a._date > b._date ? 1 : byName(a, b); },
    'price-desc': function (a, b) { return b._price - a._price || byName(a, b); },
    'price-asc': function (a, b) { return a._price - b._price || byName(a, b); },
    'name': byName
  };

  function apply() {
    var visible = 0;
    cards.forEach(function (card) {
      var ok = !(state.cycle === 'monthly' && card._yearly) &&
               !(state.cycle === 'yearly' && !card._yearly) &&
               !(state.due && !card._due) &&
               (state.cat === 'all' || card._cat === state.cat) &&
               (!state.q || (card._name + ' ' + card._cat + ' ' + card._catLabel.toLowerCase()).indexOf(state.q) !== -1);
      card.hidden = !ok;
      if (ok) visible++;
    });
    cards.slice().sort(comparators[state.sort]).forEach(function (c) { list.appendChild(c); });
    list.hidden = visible === 0;
    if (noResults) noResults.hidden = visible !== 0;
    if (activeCountEl) {
      var activeWord = IS_EN ? 'active' : 'aktif';
      activeCountEl.textContent = (visible === cards.length)
        ? (cards.length + ' ' + activeWord)
        : (visible + ' / ' + cards.length + ' ' + activeWord);
    }
    syncResetVisibility();
    if (window.stBatchSync) window.stBatchSync();
  }

  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      state.cycle = chip.getAttribute('data-filter');
      chips.forEach(function (c) {
        var on = c === chip;
        c.classList.toggle('is-active', on);
        c.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      apply();
    });
  });

  if (dueChip) {
    dueChip.addEventListener('click', function () {
      state.due = !state.due;
      dueChip.classList.toggle('is-active', state.due);
      dueChip.setAttribute('aria-pressed', state.due ? 'true' : 'false');
      apply();
    });
  }

  function onSearch() { state.q = searchEl.value.trim().toLowerCase(); apply(); }
  if (searchEl) { searchEl.addEventListener('input', onSearch); searchEl.addEventListener('search', onSearch); }
  if (catSel) catSel.addEventListener('change', function () { state.cat = catSel.value; apply(); });
  if (sortSel) sortSel.addEventListener('change', function () { state.sort = sortSel.value; apply(); });
  var noResultsClear = $('no-results-clear');
  if (noResultsClear && resetBtn) {
    noResultsClear.addEventListener('click', function () { resetBtn.click(); });
  }

  apply();
})();
