(function () {
  'use strict';

  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
  var DUE_LIMIT = 3; // hari (pengingat H-3)

  function rupiah(n) {
    return 'Rp ' + String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }

  function pad(n) { return n < 10 ? '0' + n : String(n); }

  function parseDate(str) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(str || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }

  function isYearly(cycle) {
    return /tahun|year|annual/i.test(cycle || '');
  }

  var now = new Date();
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());

  /* ---------- Konfirmasi hapus ---------- */
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (form.hasAttribute && form.hasAttribute('data-confirm')) {
      if (!window.confirm(form.getAttribute('data-confirm'))) e.preventDefault();
    }
  });

  /* ---------- Form: tanggal default = hari ini ---------- */
  var dateInput = document.getElementById('next_billing_date');
  if (dateInput && !dateInput.value) {
    dateInput.value = today.getFullYear() + '-' + pad(today.getMonth() + 1) + '-' + pad(today.getDate());
  }

  /* ---------- Dashboard ---------- */
  var list = document.getElementById('sub-list');
  var totalMonthlyEl = document.getElementById('total-monthly');
  if (!totalMonthlyEl) return;

  var periodEl = document.getElementById('period');
  if (periodEl) periodEl.textContent = (MONTHS[today.getMonth()] + ' ' + today.getFullYear()).toUpperCase();

  if (!list) return; // empty state: tidak ada daftar

  var cards = Array.prototype.slice.call(list.querySelectorAll('.card'));
  var totalMonthly = 0;
  var dueCount = 0;

  cards.forEach(function (card) {
    var price = parseFloat(card.getAttribute('data-price')) || 0;
    var yearly = isYearly(card.getAttribute('data-cycle'));
    var date = parseDate(card.getAttribute('data-date'));

    card._yearly = yearly;
    card._due = false;
    totalMonthly += yearly ? price / 12 : price;

    var dueEl = card.querySelector('.js-due');
    var badge = card.querySelector('.js-badge');
    if (!date) { if (dueEl) dueEl.textContent = 'Tanggal tidak valid'; return; }

    var days = Math.round((date - today) / 86400000);
    var label = date.getDate() + ' ' + MONTHS[date.getMonth()];
    if (date.getFullYear() !== today.getFullYear()) label += ' ' + date.getFullYear();

    var text;
    if (days < 0) text = 'terlewat ' + (-days) + ' hari';
    else if (days === 0) text = 'hari ini';
    else text = days + ' hari lagi';
    if (dueEl) dueEl.textContent = label + ' • ' + text;

    if (days <= DUE_LIMIT) {
      card._due = true;
      dueCount++;
      if (badge) {
        badge.hidden = false;
        if (days < 0) { badge.textContent = 'Terlewat'; badge.classList.add('badge--overdue'); }
        else badge.textContent = 'H-' + days;
      }
    }
  });

  totalMonthlyEl.textContent = rupiah(totalMonthly);
  var yearlyEl = document.getElementById('total-yearly');
  if (yearlyEl) yearlyEl.textContent = rupiah(totalMonthly * 12);
  var countEl = document.getElementById('total-count');
  if (countEl) countEl.textContent = cards.length + ' layanan';

  /* ---------- Filter & pencarian ---------- */
  var state = { cycle: 'all', due: false, q: '' };
  var searchEl = document.getElementById('search');
  var dueChip = document.getElementById('due-chip');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.chip[data-filter]'));
  var noResults = document.getElementById('no-results');

  if (dueChip) {
    document.getElementById('due-count').textContent = dueCount;
    dueChip.hidden = dueCount === 0;
  }

  function apply() {
    var visible = 0;
    cards.forEach(function (card) {
      var ok = true;
      if (state.cycle === 'monthly' && card._yearly) ok = false;
      if (state.cycle === 'yearly' && !card._yearly) ok = false;
      if (state.due && !card._due) ok = false;
      if (state.q) {
        var hay = (card.getAttribute('data-name') || '') + ' ' + (card.getAttribute('data-category') || '');
        if (hay.indexOf(state.q) === -1) ok = false;
      }
      card.hidden = !ok;
      if (ok) visible++;
    });
    if (noResults) noResults.hidden = visible !== 0;
  }

  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      state.cycle = chip.getAttribute('data-filter');
      chips.forEach(function (c) {
        var active = c === chip;
        c.classList.toggle('is-active', active);
        c.setAttribute('aria-pressed', active ? 'true' : 'false');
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

  if (searchEl) {
    searchEl.addEventListener('input', function () {
      state.q = searchEl.value.trim().toLowerCase();
      apply();
    });
  }
})();
