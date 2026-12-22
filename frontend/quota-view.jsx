// The main number is remaining quota. A forecast may expire before its measurement.
import React from 'react';
import { createRoot } from 'react-dom/client';
import { Popover } from '@base-ui/react/popover';
import { createElement as createIcon, Info } from 'lucide';



function el(tag, cls, text) { const node = document.createElement(tag); if (cls) node.className = cls; if (text) node.textContent = text; return node; }


// Base UI popover: real focus management, Escape and outside click, positioned by Floating UI.
function InfoTip({ label, nodes }) {
  return <Popover.Root>
    <Popover.Trigger className="ws-info" aria-label={label} ref={element => { if (element && !element.firstChild) element.append(createIcon(Info, { width: 14, height: 14, 'stroke-width': 1.8, 'aria-hidden': 'true' })); }} />
    <Popover.Portal>
      <Popover.Positioner sideOffset={8} align="start" collisionPadding={12}>
        <Popover.Popup className="ws-info-popup">
          <div ref={element => { if (element && !element.firstChild) element.append(...nodes); }} />
        </Popover.Popup>
      </Popover.Positioner>
    </Popover.Portal>
  </Popover.Root>;
}

export function mountQuota({ tr, page }) {
  const lang = tr ? 'tr-TR' : 'en-US';
  const words = tr ? {
    info: 'Açıklama', limit: 'kota', left: 'kaldı', resetAt: 'Yenilenme', sampled: 'Son ölçüm',
    unlinked: 'Bağlı değil', unlinkedTitle: 'Claude kotası', copy: 'Kopyala', copied: 'Kopyalandı',
    unlinkedWhy: shell => `Claude Code kotasını görmek için bu komutu bir ${shell} penceresinde bir kez çalıştır. Ayar değişmeden önce onayın sorulur.`,
    guideWhy: 'Claude Code kotasını görmek için terminalde durum satırını etkinleştir.', guide: 'Kurulum kılavuzunu aç',
    unlinkedDesktop: 'Masaüstü uygulamasından ölçüm gelmeyebilir.',
    lasts: 'Yeterli görünüyor', fills: 'Erken dolabilir', full: 'Dolu', stale: 'Yeni ölçüm bekleniyor',
    reset: 'Süre doldu', historical: 'Yenilenme saati bilinmiyor', ambiguous: 'Kaynaklar uyuşmuyor',
    codex: { off: 'Codex yeni bir ölçüm yazdıktan sonra “Kayıtları yenile”yi seç veya izlemeyi aç.', watching: 'İzleme açık. Codex yeni bir ölçüm yazdığında burada kendiliğinden görünür.' },
    claude: { off: 'Terminaldeki Claude Code yeni bir ölçüm yazdıktan sonra “Kayıtları yenile”yi seç veya izlemeyi aç.', watching: 'İzleme açık. Terminaldeki Claude Code yeni bir ölçüm yazdığında burada kendiliğinden görünür.' },
    paused: 'İzleme bekliyor: bir alanı düzenliyorsun veya bir pencere açık. Bitirdiğinde sürer.', retry: 'Son okuma tamamlanamadı. İzleme kendiliğinden yeniden dener.',
    account: 'Hesap geneli: ajan, dönem ve proje filtrelerinden etkilenmez.',
    plans: 'Son 30 gün, bütün projeler ve kaynaklar; ekran filtreleri uygulanmaz. Yalnız bu 30 günde tarihli yanıtlar fiyatlanır. Kullanım ekranı ise seçili filtrelerdeki oturumların tamamını fiyatlar; bu yüzden iki tutar farklı olabilir.',
    mix: filters => 'Kullanım filtrelerin: ' + filters + '. Bu seçimdeki oturumların tamamı.',
    noneTitle: 'Kota ölçümü', noneState: 'Ölçüm yok', reading: 'Kayıtlar okunuyor. Ölçümler okuma bitince burada görünür.',
    noRecords: 'Bu bilgisayarda okunabilen Claude Code veya Codex kaydı bulunamadı. Codex kotası Codex kayıtlarından, Claude Code kotası terminal durum satırından gelir.',
    noCodex: 'Okunan Codex kayıtlarında kota değeri yok. Codex yanıtlarıyla birlikte bir değer yazdığında burada görünür.',
    noMeasure: 'Okunan kayıtlarda kota ölçümü yok.', sources: 'Kayıt kaynaklarını aç',
    conflict: 'Kayıt incelemesindeki kaynakları kontrol et.',
    historicalHint: 'Kayıtta yenilenme saati yok. Kalan kota hesaplanamadı.',
    forecast: 'Tahmini dolum', details: 'Planlar ve token dağılımı', now: 'şimdi', ago: 'önce'
  } : {
    info: 'About this', limit: 'limit', left: 'left', resetAt: 'Resets', sampled: 'Last reading',
    unlinked: 'Not connected', unlinkedTitle: 'Claude limits', copy: 'Copy', copied: 'Copied',
    unlinkedWhy: shell => `To see Claude Code limits, run this command once in a ${shell} window. You are asked before any setting changes.`,
    guideWhy: 'Enable the status line in your terminal to see Claude Code limits.', guide: 'Open the setup guide',
    unlinkedDesktop: 'Claude Desktop may not supply readings.',
    lasts: 'On track', fills: 'May run out', full: 'Full', stale: 'Awaiting a reading',
    reset: 'Window ended', historical: 'Reset time unknown', ambiguous: 'Conflicting sources',
    codex: { off: 'After Codex logs a new reading, choose “Read logs again” or turn the watch on.', watching: 'The watch is on. A new reading appears here by itself once Codex logs it.' },
    claude: { off: 'After Claude Code in your terminal records a new reading, choose “Read logs again” or turn the watch on.', watching: 'The watch is on. A new reading appears here by itself once Claude Code in your terminal records it.' },
    paused: 'The watch is waiting: you are editing a field or a window is open. It continues when you finish.', retry: 'The last read did not finish. The watch tries again by itself.',
    account: 'Account-wide: not affected by the agent, period and project filters.',
    plans: 'Last 30 days, all projects and sources; page filters are not applied. Only responses dated in these 30 days are priced. The Usage page prices the whole sessions in your selected filters, so the two amounts can differ.',
    mix: filters => 'Your Usage filters: ' + filters + '. The whole sessions in that selection.',
    noneTitle: 'Limit readings', noneState: 'No reading', reading: 'Reading records. Readings appear here when that finishes.',
    noRecords: 'No readable Claude Code or Codex records were found on this computer. Codex limits come from Codex logs, Claude Code limits from its terminal status line.',
    noCodex: 'The Codex records that were read hold no limit value. It appears here once Codex logs one with a response.',
    noMeasure: 'The records that were read hold no limit reading.', sources: 'Open record sources',
    conflict: 'Check the sources in Record review.',
    historicalHint: 'This reading has no reset time. Remaining quota is unknown.',
    forecast: 'Estimated to run out', details: 'Plans and token breakdown', now: 'now', ago: 'ago'
  };
  const strip = el('section', 'ws-quota-gauges');
  strip.hidden = true;
  const live = document.getElementById('usage-live');
  const scope = text => el('p', 'section-note ws-scope', text);
  const accountScope = scope(words.account), mixScope = scope('');
  page.prepend(live, accountScope, strip);
  const extra = el('details', 'ws-quota-details');
  extra.append(el('summary', '', words.details), document.getElementById('usage-plans'), document.getElementById('usage-mix'));
  extra.querySelector('#usage-plans').before(scope(words.plans)); extra.querySelector('#usage-mix').before(mixScope);
  page.append(extra);
  const time = value => new Date(value).toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' });
  const day = value => new Date(value).toLocaleDateString(lang, { weekday: 'short', day: 'numeric', month: 'short' });
  const span = ms => {
    const minutes = Math.max(0, Math.round(ms / 60000)), d = Math.floor(minutes / 1440), h = Math.floor(minutes % 1440 / 60), m = minutes % 60;
    return tr ? (d ? `${d} g ${h} sa` : h ? (m ? `${h} sa ${m} dk` : `${h} sa`) : `${m} dk`) : (d ? `${d}d ${h}h` : h ? (m ? `${h}h ${m}m` : `${h}h`) : `${m}m`);
  };
  const percent = new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 1 });
  let windows = [], claudeUnlinked = false;

  function stateText(row) {
    if (['reset', 'stale', 'historical', 'ambiguous'].includes(row.state)) return [words[row.state], 'muted'];
    if (row.state === 'fills_before_reset') return [words.fills, 'warn'];
    if (row.state === 'full' || row.used_percent >= 100) return [words.full, 'warn'];
    if (row.state === 'lasts_until_reset') return [words.lasts, 'ok'];
    return ['', 'muted'];
  }

  const waiting = row => {
    const state = typeof liveReadingState === 'function' ? liveReadingState() : 'off';
    return words[state] && ['paused', 'retry'].includes(state) ? words[state] : (row.agent === 'claude-code' ? words.claude : words.codex)?.[state === 'watching' ? 'watching' : 'off'];
  };

  function card(row) {
    const box = el('article', 'ws-gauge-card');
    const agent = row.agent === 'claude-code' ? 'Claude Code' : 'Codex', windowName = typeof usageWindow === 'function' ? usageWindow(row.window_minutes) : row.window_minutes + ' min';
    const head = el('div', 'ws-gauge-head'), title = el('div');
    // The window names the card; the agent is a small coloured tag, so two windows of one agent
    // do not read as the same card twice.
    const who = el('span', 'ws-gauge-agent');
    who.append(el('i', 'ws-swatch ws-swatch-' + (row.agent === 'claude-code' ? 'agent-claude' : 'agent-codex')), el('span', '', agent));
    title.append(el('strong', '', windowName + ' ' + words.limit), who);
    const [label, tone] = stateText(row);
    head.append(title);
    if (label) head.append(el('span', 'ws-gauge-state ' + tone, label));
    const gauge = el('div', 'ws-gauge');
    const known = !['reset', 'stale', 'historical', 'ambiguous'].includes(row.state) && Number.isFinite(row.used_percent);
    const left = known ? Math.max(0, Math.min(100, 100 - row.used_percent)) : null;
    const hint = row.state === 'ambiguous' ? words.conflict : row.state === 'historical' ? words.historicalHint : waiting(row);
    gauge.setAttribute('role', 'group');
    gauge.setAttribute('aria-label', [agent, windowName, known ? percent.format(left/100) + ' ' + words.left : label].join(' '));
    if (known) {
      const meter = el('progress', 'ws-remaining');
      meter.max = 100;
      meter.value = left;
      meter.setAttribute('aria-label', gauge.getAttribute('aria-label'));
      const value = el('div', 'ws-quota-value');
      value.append(el('strong', '', percent.format(left/100)), el('span', '', words.left));
      gauge.append(value, meter);
      box.classList.toggle('is-low', left <= 10 || tone === 'warn');
    } else {
      gauge.append(el('p', 'ws-quota-hint', hint));
    }
    const reset = el('p', 'ws-reset-time'), alert = el('p', 'ws-gauge-alert'), meta = el('p', 'ws-gauge-meta');
    box.append(head, gauge, reset, alert, meta);
    return { box, row, reset, alert, meta, known };
  }

  // Claude Code keeps no quota percentage in its logs. Say so where its card would be, with the one
  // command that adds the source, instead of a paragraph further down the page.
  function unlinked() {
    const box = el('article', 'ws-gauge-card is-unlinked'), head = el('div', 'ws-gauge-head'), title = el('div'), who = el('span', 'ws-gauge-agent');
    who.append(el('i', 'ws-swatch ws-swatch-agent-claude'), el('span', '', 'Claude Code'));
    title.append(el('strong', '', words.unlinkedTitle), who);
    head.append(title, el('span', 'ws-gauge-state muted', words.unlinked));
    const body = el('div', 'ws-unlinked-body'), command = el('div', 'ws-unlinked-command'), setup = claudeSetup(), code = el('code', '', setup?.command), copy = el('button', '', words.copy);
    copy.type = 'button';
    copy.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(code.textContent); copy.textContent = words.copied; setTimeout(() => { copy.textContent = words.copy; }, 1600); }
      catch { const range = document.createRange(); range.selectNodeContents(code); const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range); }
    });
    command.append(code, copy);
    const guide = el('a', '', words.guide); guide.href = '/help?lang=' + (tr ? 'tr' : 'en') + '#quota';
    body.append(...(setup ? [el('p', '', words.unlinkedWhy(setup.shell)), command] : [el('p', '', words.guideWhy), guide]), el('p', 'is-muted', words.unlinkedDesktop));
    box.append(head, body);
    return box;
  }

  // No reading is not zero use. Say which records are missing and where to check them.
  function absent([text, action]) {
    const box = el('article', 'ws-gauge-card is-absent'), head = el('div', 'ws-gauge-head');
    head.append(el('strong', '', words.noneTitle), el('span', 'ws-gauge-state muted', words.noneState));
    box.append(head, el('p', 'ws-quota-hint', text));
    if (action) { const open = el('button', 'secondary', words.sources); open.type = 'button'; open.addEventListener('click', () => document.dispatchEvent(new CustomEvent('pler-manage-sources'))); box.append(open); }
    return box;
  }

  function paint(item, now = Date.now()) {
    const { row, reset, alert, meta, known } = item;
    const end = Date.parse(row.resets_at), full = Date.parse(row.full_at), sample = Date.parse(row.at);
    const when = at => (new Date(at).toDateString() === new Date(now).toDateString() ? '' : day(at) + ' ') + time(at);
    reset.hidden = !Number.isFinite(end) || end <= now;
    if (!reset.hidden) reset.textContent = words.resetAt + ' · ' + when(end) + ' (' + span(end - now) + ')';
    alert.hidden = !(known && row.state === 'fills_before_reset' && full > now && full < end);
    if (!alert.hidden) alert.textContent = words.forecast + ' · ' + when(full);
    meta.hidden = !Number.isFinite(sample);
    if (!meta.hidden) {
      const age = now - sample < 60000 ? words.now : span(now - sample) + ' ' + words.ago;
      meta.textContent = words.sampled + ' · ' + when(sample) + ' · ' + age;
    }
  }

  const current = row => typeof quotaWindowNow === 'function' ? quotaWindowNow(row) : row;
  let items = [], missing = [], watch = '';
  function draw() {
    items = windows.map(row => card(current(row)));
    strip.replaceChildren(...items.map(item => item.box), ...missing.map(absent), ...(claudeUnlinked ? [unlinked()] : []));
    strip.hidden = !strip.childElementCount; accountScope.hidden = strip.hidden;
    document.body.classList.toggle('has-unlinked-agent', claudeUnlinked || missing.length > 0);
    document.body.classList.toggle('has-quota-gauges', !strip.hidden);
    watch = watchState();
    for (const item of items) paint(item);
  }

  // The advice on a waiting card follows the watch: turned on or off, held up by an edit, or retrying.
  const watchState = () => typeof liveReadingState === 'function' ? liveReadingState() : '';
  const syncWatch = () => { if (!strip.hidden && document.body.dataset.screen === 'quota' && watch !== watchState()) draw(); };
  document.getElementById('usage-live-watch').addEventListener('change', syncWatch);
  for (const name of ['focusin', 'focusout']) document.addEventListener(name, () => setTimeout(syncWatch));
  window.plerUI.subscribe(['readError', 'loading'], () => queueMicrotask(syncWatch));

  function refreshClock() {
    if (strip.hidden || document.body.dataset.screen !== 'quota') return;
    if (windows.some((row, index) => current(row).state !== items[index]?.row.state)) draw();
    else for (const item of items) paint(item);
  }
  setInterval(refreshClock, 30000);
  document.addEventListener('visibilitychange', refreshClock);

  // Notes become an ⓘ beside the section heading. The text is unchanged; it waits one click away.
  function tuck(section) {
    if (!section || section.querySelector(':scope > h2 .ws-info-host')) return;
    const heading = section.querySelector(':scope > h2'), notes = [...section.querySelectorAll(':scope > p.section-note')];
    if (!heading || !notes.length) return;
    const host = el('span', 'ws-info-host');
    heading.append(host);
    notes.forEach(note => note.remove());
    createRoot(host).render(<InfoTip label={words.info} nodes={notes} />);
  }

  return {
    update(data) {
      const outlook = data?.outlook || [], codex = outlook.filter(row => row.agent !== 'claude-code'), claude = outlook.filter(row => row.agent === 'claude-code');
      const rows = [...(codex.length ? codex : data?.quota?.latest || []), ...claude];
      windows = rows;
      extra.hidden = ['usage-plans', 'usage-mix'].every(id => document.getElementById(id).hidden);
      claudeUnlinked = data?.sources?.claude_files > 0 && data?.claude_statusline === false && !claude.length && !rows.some(row => row.agent === 'claude-code');
      const files = (data?.sources?.claude_files || 0) + (data?.sources?.codex_files || 0), sessions = data?.setup?.sessions || 0;
      missing = data?.state === 'scanning' && !rows.length && !sessions ? [[words.reading]]
        : !files && !sessions && !rows.length ? [[words.noRecords, true]]
        : data?.sources?.codex_files > 0 && !rows.some(row => row.agent !== 'claude-code') ? [[words.noCodex]]
        : !rows.length && !claudeUnlinked ? [[words.noMeasure, true]] : [];
      const picked = [...document.querySelectorAll('.usage-filters select')].map(select => select.selectedOptions[0]?.textContent).filter(Boolean);
      mixScope.textContent = words.mix(picked.join(' · ')); mixScope.hidden = document.getElementById('usage-mix').hidden;
      draw();
      for (const id of ['usage-quota', 'usage-plans', 'usage-mix']) tuck(document.getElementById(id));
    },
    resize: refreshClock
  };
}
