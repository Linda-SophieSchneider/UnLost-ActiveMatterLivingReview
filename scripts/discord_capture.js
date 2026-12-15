// Capture new messages of the Vesuvius Challenge Discord from the author's logged-in browser.
// Paste into the page console (or run with the browser tool) on any discord.com/channels/... page.
// Set SINCE first. It reads only what the page shows (no token, no API calls) and starts a job:
// poll `window.__status` until it is "DONE", then call `__download()` for discord-capture-<date>.json,
// which `amlr discord-merge` folds into the Markdown export.
(() => {
  const G = '1079907749569237093';
  const FORUMS = { 'show-and-tell': '1162822163171119194', 'ink-detection': '1162822236521115720' };
  const VC3D = '1243576621722767412';
  const SINCE = window.__SINCE || '2026-11-24T00:00:00Z';
  const MIN = (BigInt(Date.parse(SINCE)) - 1420070400000n) << 22n;
  const ts = id => new Date(Number((BigInt(id) >> 22n) + 1420070400000n)).toISOString();
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const go = async p => { history.pushState({}, '', '/channels/' + G + '/' + p); dispatchEvent(new PopStateEvent('popstate', { state: {} })); await sleep(2500); };
  const SKIP = /discord(app)?\.(com|net)\/(attachments|emojis)|cdn\.discordapp|media\.discordapp/;

  function grabInto(msgs) {
    for (const li of document.querySelectorAll('li[id^="chat-messages-"]')) {
      const id = li.id.split('-').pop(); if (msgs.has(id)) continue;
      const u = li.querySelector('[id^="message-username-"]'), time = li.querySelector('time[datetime]');
      const c = li.querySelector('[id^="message-content-"]'), acc = li.querySelector('[id^="message-accessories-"]');
      const text = c ? c.innerText.trim() : '';
      const links = [...li.querySelectorAll('a[href^="http"]')].map(a => a.href).filter(h => !text.includes(h) && !SKIP.test(h));
      const emb = acc ? [...acc.querySelectorAll('[class*="embedTitle"],[class*="embedDescription"]')].map(e => e.innerText.trim()).join(' — ') : '';
      msgs.set(id, { id, author: u ? u.innerText.trim().split('\n')[0] : null, time: time ? time.getAttribute('datetime') : '', text: [text, emb, ...new Set(links)].filter(Boolean).join('\n') });
    }
  }
  const fillAuthors = arr => { let last = ''; for (const m of arr) { if (m.author) last = m.author; else m.author = last; } return arr; };
  const byId = (a, b) => (BigInt(a.id) < BigInt(b.id) ? -1 : 1);
  const scroller = () => { let e = document.querySelector('[data-list-id="chat-messages"]'); while (e && !(e.scrollHeight > e.clientHeight + 5 && /auto|scroll/.test(getComputedStyle(e).overflowY))) e = e.parentElement; return e; };
  async function down(sc, msgs) { for (let i = 0; i < 2000; i++) { grabInto(msgs); const b = sc.scrollTop; sc.scrollTop += sc.clientHeight * 0.8; await sleep(500); if (sc.scrollTop === b) { await sleep(1500); grabInto(msgs); sc.scrollTop += sc.clientHeight * 0.8; await sleep(300); if (sc.scrollTop === b) break; } } grabInto(msgs); }

  async function thread(id) {
    await go(id); const msgs = new Map(); const sc = scroller(); if (!sc) { await sleep(1500); grabInto(msgs); return fillAuthors([...msgs.values()].sort(byId)); }
    let prev = -1, stable = 0;
    for (let i = 0; i < 300 && stable < 3; i++) { grabInto(msgs); sc.scrollTop = 0; await sleep(900); grabInto(msgs); if (msgs.size === prev) stable++; else { stable = 0; prev = msgs.size; } }
    await down(sc, msgs); return fillAuthors([...msgs.values()].sort(byId));
  }
  async function forum(fid) {
    await go(fid); await sleep(1500); const found = new Map();
    const sc = [...document.querySelectorAll('[class*="scroller"]')].filter(e => e.scrollHeight > e.clientHeight + 50).sort((a, b) => b.clientWidth - a.clientWidth)[0];
    for (let i = 0; i < 60; i++) {
      for (const c of document.querySelectorAll('[data-item-id]')) { const id = c.getAttribute('data-item-id'); if (/^\d+$/.test(id)) found.set(id, { id, title: (c.querySelector('h3,[class*="title"]') || c).innerText.split('\n')[0], created: ts(id) }); }
      if (!sc) break; const b = sc.scrollTop; sc.scrollTop += sc.clientHeight * 0.9; await sleep(700); if (sc.scrollTop === b) break;
    }
    return [...found.values()].filter(t => BigInt(t.id) >= MIN);
  }
  async function channelSince(cid) {
    await go(cid); await sleep(1500); const msgs = new Map(); const sc = scroller();
    sc.scrollTop = sc.scrollHeight; await sleep(1000);
    for (let i = 0; i < 600; i++) {
      grabInto(msgs); const oldest = [...msgs.keys()].map(BigInt).reduce((a, b) => (a < b ? a : b), 1n << 62n);
      window.__status = 'unrolling-vc3d ' + msgs.size + ' back to ' + ts(oldest.toString());
      if (oldest < MIN) break; sc.scrollTop = 0; await sleep(1200);
    }
    window.__status = 'unrolling-vc3d down'; await down(sc, msgs);
    return fillAuthors([...msgs.values()].filter(m => BigInt(m.id) >= MIN).sort(byId));
  }

  window.__cap = { thread, forum, channelSince };
  if (window.__NOSTART) return 'loaded';
  window.__capture = { threads: [], channels: {} };
  window.__download = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(window.__capture)], { type: 'application/json' }));
    a.download = 'discord-capture-' + new Date().toISOString().slice(0, 10) + '.json'; a.click();
  };
  window.__job = (async () => {
    try {
      const forums = { ...FORUMS };
      const rob = [...document.querySelectorAll('a[href^="/channels/' + G + '/"]')].find(a => /robots/.test(a.getAttribute('aria-label') || ''));
      if (rob) forums.robots = rob.getAttribute('href').split('/').pop();
      for (const [name, fid] of Object.entries(forums)) {
        window.__status = name + ' list'; const list = await forum(fid);
        for (const [i, t] of list.entries()) { window.__status = name + ' ' + (i + 1) + '/' + list.length; window.__capture.threads.push({ channel: name, ...t, msgs: await thread(t.id) }); }
      }
      window.__capture.channels['unrolling-vc3d'] = await channelSince(VC3D);
      window.__status = 'DONE';
    } catch (e) { window.__status = 'ERROR ' + e.message; }
  })();
  return 'started';
})();
