(function () {
  'use strict';

  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];

  function pad(n) { return n < 10 ? '0' + n : String(n); }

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

  /* ---------- Dashboard ----------
   * Sisa hari, badge H-3 & total biaya dihitung di Python (reminder.py).
   * Search, filter & sort ada di script.js.
   */
  var periodEl = document.getElementById('period');
  if (periodEl) periodEl.textContent = (MONTHS[today.getMonth()] + ' ' + today.getFullYear()).toUpperCase();
})();
