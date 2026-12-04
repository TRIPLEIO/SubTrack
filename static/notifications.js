(function () {
  'use strict';

  var STORAGE_KEY = 'subtrack-notifications';
  var DESKTOP_KEY = 'subtrack-desktop-notif';
  var IS_EN = document.documentElement.lang === 'en';
  var MILESTONES = IS_EN ? [
    { days: 0, id: 'due_today', title: 'Due Today (0 days)', label: 'Payment is due today!' },
    { days: 1, id: 'day_1', title: '1 Day Away', label: 'Payment is due tomorrow (1 day away).' },
    { days: 3, id: 'day_3', title: '3 Days Away', label: 'Payment is due in 3 days.' },
    { days: 7, id: 'day_7', title: '7 Days Away', label: 'Payment is due in 7 days.' }
  ] : [
    { days: 0, id: 'due_today', title: 'Jatuh Tempo Hari Ini', label: 'Tagihan jatuh tempo hari ini!' },
    { days: 1, id: 'day_1', title: 'H-1 (Besok)', label: 'Tagihan jatuh tempo besok.' },
    { days: 3, id: 'day_3', title: 'H-3 (3 Hari Lagi)', label: 'Tagihan jatuh tempo dalam 3 hari.' },
    { days: 7, id: 'day_7', title: 'H-7 (7 Hari Lagi)', label: 'Tagihan jatuh tempo dalam 7 hari.' }
  ];

  function $(id) { return document.getElementById(id); }

  function parseLocalDate(str) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(str || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }

  function loadAlerts() {
    try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]') || []; }
    catch (e) { return []; }
  }

  function saveAlerts(list) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(list)); } catch (e) {}
  }

  function evaluateAlerts(subscriptions, todayDate) {
    var now = todayDate || new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    var existing = loadAlerts();
    var byKey = {};
    existing.forEach(function (a) { byKey[a.key] = a; });

    var newlyTriggered = [];
    (subscriptions || []).forEach(function (sub) {
      var d = parseLocalDate(sub.next_billing_date);
      if (!d) return;
      var diffDays = Math.round((d - today) / 86400000);
      MILESTONES.forEach(function (m) {
        if (diffDays !== m.days) return;
        var key = sub.id + ':' + m.id + ':' + sub.next_billing_date;
        if (byKey[key]) return;
        var fmtPrice = window.stFormatMoney
          ? window.stFormatMoney(parseFloat(sub.price) || 0, sub.currency || 'IDR')
          : ('Rp ' + String(Math.round(parseFloat(sub.price) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.'));
        var alertObj = {
          key: key,
          subId: sub.id,
          name: sub.name,
          price: sub.price,
          currency: sub.currency || 'IDR',
          dueDate: sub.next_billing_date,
          milestone: m.id,
          title: m.title,
          message: sub.name + ' (' + fmtPrice + ') — ' + m.label,
          read: false,
          dismissed: false,
          createdAt: new Date().toISOString()
        };
        existing.unshift(alertObj);
        byKey[key] = alertObj;
        newlyTriggered.push(alertObj);
      });
    });

    saveAlerts(existing);
    return { alerts: existing, newlyTriggered: newlyTriggered };
  }

  var serverAlerts = [];

  function maybeShowDesktopNotifications(items) {
    try {
      if (!items || !items.length) return;
      if (localStorage.getItem(DESKTOP_KEY) !== '1') return;
      if (!('Notification' in window) || Notification.permission !== 'granted') return;
      items.forEach(function (item) {
        new Notification('SubTrack • ' + item.title, { body: item.message });
      });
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
      if (groupAlerts.some(function (a) { return !a.is_read; }) || m.id === 'due_today') {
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
        card.querySelector('.notif-item__msg').textContent = a.message;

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
        if (window.stUI && window.stUI.toast) window.stUI.toast('Desktop notifications are not supported in this browser.', 'error');
        return;
      }
      if (Notification.permission === 'denied') {
        desktopToggle.checked = false;
        try { localStorage.setItem(DESKTOP_KEY, '0'); } catch (e) {}
        if (window.stUI && window.stUI.toast) window.stUI.toast('Browser notifications are blocked in site settings.', 'error');
        return;
      }
      if (Notification.permission === 'granted') {
        try { localStorage.setItem(DESKTOP_KEY, '1'); } catch (e) {}
        if (window.stUI && window.stUI.toast) window.stUI.toast('Desktop notifications enabled');
        return;
      }
      Notification.requestPermission().then(function (perm) {
        var granted = perm === 'granted';
        desktopToggle.checked = granted;
        try { localStorage.setItem(DESKTOP_KEY, granted ? '1' : '0'); } catch (e) {}
        if (window.stUI && window.stUI.toast) {
          if (granted) window.stUI.toast('Desktop notifications enabled');
          else if (perm === 'denied') window.stUI.toast('Permission denied in browser settings.', 'error');
        }
      });
    });
  }

  window.stNotifications = {
    evaluateAlerts: evaluateAlerts,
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
