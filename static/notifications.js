(function () {
  'use strict';

  var DESKTOP_KEY = 'subtrack-desktop-notif';
  var DESKTOP_SHOWN_KEY = 'subtrack-desktop-shown';
  var IS_EN = document.documentElement.lang === 'en';
  var MILESTONES = IS_EN ? [
    { id: 'overdue', title: 'Overdue', label: 'Payment is overdue!' },
    { id: 'due_today', title: 'Due Today (0 days)', label: 'Payment is due today!' },
    { id: 'day_1', title: '1 Day Away', label: 'Payment is due tomorrow (1 day away).' },
    { id: 'day_2', title: '2 Days Away', label: 'Payment is due in 2 days.' },
    { id: 'day_3', title: '3 Days Away', label: 'Payment is due in 3 days.' },
    { id: 'day_7', title: '7 Days Away', label: 'Payment is due in 7 days.' }
  ] : [
    { id: 'overdue', title: 'Terlewat', label: 'Tagihan sudah melewati jatuh tempo!' },
    { id: 'due_today', title: 'Jatuh Tempo Hari Ini', label: 'Tagihan jatuh tempo hari ini!' },
    { id: 'day_1', title: 'H-1 (Besok)', label: 'Tagihan jatuh tempo besok.' },
    { id: 'day_2', title: 'H-2 (2 Hari Lagi)', label: 'Tagihan jatuh tempo dalam 2 hari.' },
    { id: 'day_3', title: 'H-3 (3 Hari Lagi)', label: 'Tagihan jatuh tempo dalam 3 hari.' },
    { id: 'day_7', title: 'H-7 (7 Hari Lagi)', label: 'Tagihan jatuh tempo dalam 7 hari.' }
  ];

  function $(id) { return document.getElementById(id); }

  var serverAlerts = [];

  function formatAlertMessage(a, milestoneObj) {
    if (a && a.name != null && a.price != null && window.stFormatMoney) {
      var fmtPrice = window.stFormatMoney(parseFloat(a.price) || 0, a.currency || 'IDR');
      var m = milestoneObj || MILESTONES.find(function (x) { return x.id === a.milestone; });
      if (m) return a.name + ' (' + fmtPrice + ') — ' + m.label;
    }
    return (a && a.message) || '';
  }

  function loadShownDesktopKeys() {
    try {
      var parsed = JSON.parse(localStorage.getItem(DESKTOP_SHOWN_KEY) || '[]');
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) { return []; }
  }

  function saveShownDesktopKeys(keys) {
    try { localStorage.setItem(DESKTOP_SHOWN_KEY, JSON.stringify(keys.slice(-100))); } catch (e) {}
  }

  function maybeShowDesktopNotifications(items) {
    try {
      if (!items || !items.length) return;
      if (localStorage.getItem(DESKTOP_KEY) !== '1') return;
      if (!('Notification' in window) || Notification.permission !== 'granted') return;
      var shown = loadShownDesktopKeys();
      var shownSet = {};
      shown.forEach(function (k) { shownSet[k] = true; });
      var added = false;
      items.forEach(function (item) {
        var key = item.notif_key || String(item.id);
        if (shownSet[key]) return;
        shownSet[key] = true;
        shown.push(key);
        added = true;
        var m = MILESTONES.find(function (x) { return x.id === item.milestone; });
        var title = m ? m.title : item.title;
        new Notification('SubTrack • ' + title, { body: formatAlertMessage(item, m) });
      });
      if (added) saveShownDesktopKeys(shown);
    } catch (e) {}
  }

  function render() {
    var alerts = serverAlerts.filter(function (a) { return !a.is_dismissed; });
    var unreadCount = alerts.filter(function (a) { return !a.is_read; }).length;
    var badge = $('notif-badge');
    if (badge) {
      badge.textContent = String(unreadCount);
      badge.hidden = unreadCount === 0;
    }

    var listEl = $('notif-list');
    var emptyEl = $('notif-empty');
    if (!listEl) return;

    listEl.innerHTML = '';
    if (emptyEl) emptyEl.hidden = alerts.length > 0;
    if (!alerts.length) {
      if (window.stNotifBulk) window.stNotifBulk.sync();
      return;
    }

    MILESTONES.forEach(function (m) {
      var groupAlerts = alerts.filter(function (a) { return a.milestone === m.id; });
      if (!groupAlerts.length) return;

      var group = document.createElement('details');
      group.className = 'notif-group';
      group.setAttribute('data-milestone-group', m.id);
      if (groupAlerts.some(function (a) { return !a.is_read; }) || m.id === 'overdue' || m.id === 'due_today') {
        group.open = true;
      }

      var summary = document.createElement('summary');
      summary.className = 'notif-group__head';
      summary.innerHTML = '<span></span><span class="notif-group__count"></span>';
      summary.firstChild.textContent = m.title;
      summary.lastChild.textContent = String(groupAlerts.length);
      group.appendChild(summary);

      var body = document.createElement('div');
      body.className = 'notif-group__body';

      groupAlerts.forEach(function (a) {
        var card = document.createElement('div');
        card.className = 'notif-item' + (a.is_read ? '' : ' is-unread');
        card.innerHTML =
          '<div class="notif-item__top">' +
          '<label class="notif-item__check-wrap">' +
          '<input type="checkbox" class="notification-checkbox" data-notification-id="' + a.id + '" aria-label="Select notification">' +
          '<strong></strong>' +
          '</label>' +
          '<span class="badge"></span>' +
          '</div>' +
          '<p class="notif-item__msg"></p>' +
          '<div class="notif-item__actions">' +
          (a.is_read ? '' : '<button type="button" class="notif-link" data-notif-read>' + (IS_EN ? 'Mark as read' : 'Tandai dibaca') + '</button>') +
          '<button type="button" class="notif-link notif-link--muted" data-notif-dismiss>' + (IS_EN ? 'Dismiss' : 'Tutup') + '</button>' +
          '</div>';
        card.querySelector('strong').textContent = a.name;
        card.querySelector('.badge').textContent = a.due_date;
        card.querySelector('.notif-item__msg').textContent = formatAlertMessage(a, m);

        var readBtn = card.querySelector('[data-notif-read]');
        if (readBtn) {
          readBtn.addEventListener('click', function () {
            readBtn.disabled = true;
            fetch('/api/notifications/' + a.id + '/read', { method: 'POST' })
              .then(function (r) {
                if (!r.ok) throw new Error('Failed to mark read');
                a.is_read = 1;
                render();
              })
              .catch(function () {
                readBtn.disabled = false;
                if (window.stUI && window.stUI.toast) {
                  window.stUI.toast(IS_EN ? 'Failed to mark notification as read' : 'Gagal menandai notifikasi dibaca', 'error');
                }
              });
          });
        }
        var dismissBtn = card.querySelector('[data-notif-dismiss]');
        if (dismissBtn) {
          dismissBtn.addEventListener('click', function () {
            dismissBtn.disabled = true;
            fetch('/api/notifications/bulk-dismiss', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ ids: [a.id] })
            })
              .then(function (r) {
                if (!r.ok) throw new Error('Failed to dismiss');
                serverAlerts = serverAlerts.filter(function (x) { return x.id !== a.id; });
                render();
              })
              .catch(function () {
                dismissBtn.disabled = false;
                if (window.stUI && window.stUI.toast) {
                  window.stUI.toast(IS_EN ? 'Failed to dismiss notification' : 'Gagal menutup notifikasi', 'error');
                }
              });
          });
        }
        body.appendChild(card);
      });

      group.appendChild(body);
      listEl.appendChild(group);
    });

    if (window.stNotifBulk) window.stNotifBulk.sync();
  }

  var markAllBtn = $('notif-mark-all');
  if (markAllBtn) {
    markAllBtn.addEventListener('click', function () {
      markAllBtn.disabled = true;
      fetch('/api/notifications/read-all', { method: 'POST' })
        .then(function (r) {
          if (!r.ok) throw new Error('Failed to mark all read');
          serverAlerts.forEach(function (x) { x.is_read = 1; });
          render();
        })
        .catch(function () {
          if (window.stUI && window.stUI.toast) {
            window.stUI.toast(IS_EN ? 'Failed to mark all notifications as read' : 'Gagal menandai semua dibaca', 'error');
          }
        })
        .finally(function () {
          markAllBtn.disabled = false;
        });
    });
  }

  var desktopToggle = $('desktop-notif-toggle');
  if (desktopToggle) {
    var hasSupport = 'Notification' in window;
    desktopToggle.checked = (function () {
      try {
        return hasSupport && Notification.permission === 'granted' && localStorage.getItem(DESKTOP_KEY) === '1';
      } catch (e) { return false; }
    })();

    desktopToggle.addEventListener('change', function () {
      if (!desktopToggle.checked) {
        try { localStorage.setItem(DESKTOP_KEY, '0'); } catch (e) {}
        return;
      }
      if (!hasSupport) {
        desktopToggle.checked = false;
        if (window.stUI && window.stUI.toast) {
          window.stUI.toast(IS_EN ? 'Desktop notifications are not supported in this browser.' : 'Notifikasi desktop tidak didukung di browser ini.', 'error');
        }
        return;
      }
      if (Notification.permission === 'denied') {
        desktopToggle.checked = false;
        try { localStorage.setItem(DESKTOP_KEY, '0'); } catch (e) {}
        if (window.stUI && window.stUI.toast) {
          window.stUI.toast(IS_EN ? 'Browser notifications are blocked in site settings.' : 'Notifikasi browser diblokir di pengaturan situs.', 'error');
        }
        return;
      }
      if (Notification.permission === 'granted') {
        try { localStorage.setItem(DESKTOP_KEY, '1'); } catch (e) {}
        if (window.stUI && window.stUI.toast) {
          window.stUI.toast(IS_EN ? 'Desktop notifications enabled' : 'Notifikasi desktop diaktifkan');
        }
        return;
      }
      Notification.requestPermission().then(function (perm) {
        var granted = perm === 'granted';
        desktopToggle.checked = granted;
        try { localStorage.setItem(DESKTOP_KEY, granted ? '1' : '0'); } catch (e) {}
        if (window.stUI && window.stUI.toast) {
          if (granted) window.stUI.toast(IS_EN ? 'Desktop notifications enabled' : 'Notifikasi desktop diaktifkan');
          else if (perm === 'denied') window.stUI.toast(IS_EN ? 'Permission denied in browser settings.' : 'Izin notifikasi ditolak di browser.', 'error');
        }
      });
    });
  }

  window.stNotifications = {
    render: render,
    syncLocal: function (removedIds) {
      var removeSet = {};
      (removedIds || []).forEach(function (id) { removeSet[String(id)] = true; });
      serverAlerts = serverAlerts.filter(function (a) { return !removeSet[String(a.id)]; });
    }
  };

  if ($('notif-list') && window.location.pathname !== '/login') {
    fetch('/api/notifications')
      .then(function (r) { return r.ok ? r.json() : { notifications: [] }; })
      .then(function (data) {
        serverAlerts = (data && data.notifications) ? data.notifications : [];
        var unread = serverAlerts.filter(function (a) { return !a.is_read && !a.is_dismissed; });
        maybeShowDesktopNotifications(unread);
        render();
      })
      .catch(function () { render(); });
  }
})();
