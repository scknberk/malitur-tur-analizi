(() => {
  'use strict';

  const FIRMS = [
    { index: 0, id: 'malitur', name: 'Malitur', domain: 'malitur.com', accent: '#C4121F', fg: '#991B1B', bg: '#FFF1F2', bd: '#FECDD3' },
    { index: 1, id: 'jolly', name: 'Jolly Tur', domain: 'jollytur.com', accent: '#EA580C', fg: '#9A3412', bg: '#FFF7ED', bd: '#FED7AA' },
    { index: 2, id: 'tatilbudur', name: 'TatilBudur', domain: 'tatilbudur.com', accent: '#2563EB', fg: '#1E40AF', bg: '#EFF6FF', bd: '#BFDBFE' },
    { index: 3, id: 'pronto', name: 'Prontotour', domain: 'prontotour.com', accent: '#7C3AED', fg: '#5B21B6', bg: '#F5F3FF', bd: '#DDD6FE' },
    { index: 4, id: 'ssc', name: 'SSC Tur', domain: 'ssc.com.tr', accent: '#0D9488', fg: '#115E59', bg: '#F0FDFA', bd: '#99F6E4' },
    { index: 5, id: 'gezinomi', name: 'Gezinomi', domain: 'gezinomi.com', accent: '#DB2777', fg: '#9D174D', bg: '#FDF2F8', bd: '#FBCFE8' },
  ];

  function firmMeta(idx) {
    return FIRMS[idx] || FIRMS[0];
  }

  function firmCssVars(idx) {
    const m = firmMeta(idx);
    return `--firm-accent:${m.accent};--firm-fg:${m.fg};--firm-bg:${m.bg};--firm-bd:${m.bd};`;
  }

  function firmTagHtml(idx) {
    const m = firmMeta(idx);
    return `<span class="firm-tag" style="${firmCssVars(idx)}"><span class="firm-dot"></span>${escapeHtml(m.name)}</span>`;
  }

  const PRESETS = {
    domestic: ['Kapadokya', 'GAP, Mardin', 'Karadeniz, Rize', 'Doğu Ekspresi, Kars', 'Ege, Fethiye', 'Bozcaada, Assos'],
    abroad: ['Batum, Tiflis', 'İtalya, Roma, Venedik', 'Balkanlar, Belgrad', 'Orta Avrupa, Prag', 'Mısır, Kahire', 'Dubai', 'Noel Pazarları'],
  };

  const CURRENCY_LOCALES = {
    TRY: { style: 'currency', currency: 'TRY', maximumFractionDigits: 2 },
    EUR: { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 },
    USD: { style: 'currency', currency: 'USD', maximumFractionDigits: 2 },
    GBP: { style: 'currency', currency: 'GBP', maximumFractionDigits: 2 },
  };

  const $ = (id) => document.getElementById(id);

  function emptyFirmState(f, currency = 'TRY') {
    return {
      index: f.index,
      id: f.id,
      name: f.name,
      domain: f.domain,
      url: '',
      title: '',
      date: '',
      price: '',
      currency,
      priceBasis: '',
      quoteEvidence: '',
      duration: '',
      transport: '',
      departureCity: '',
      includes: '',
      extras: '',
      notes: '',
      evidence: '',
      body: '',
      pasteText: '',
      offers: [],
      candidates: [],
      checked: false,
      autoQuote: false,
      isAutoCandidate: false,
      blocked: false,
      statusMsg: '',
      statusTone: '',
      checkedAt: '',
      runId: 0,
    };
  }

  let appState = {
    id: '',
    name: '',
    scope: 'domestic',
    currency: 'TRY',
    terms: '',
    termsAuto: '',
    firms: FIRMS.map((f) => emptyFirmState(f, 'TRY')),
  };

  let historyCache = [];
  let historyScopeFilter = 'all';
  let selectedPeriodMonth = '';
  let activePeriodTab = 'matrix';
  let draftTimer = null;

  const TR_MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];

  function fmtMonthTR(ym) {
    if (!ym || !/^\d{4}-\d{2}$/.test(ym)) return ym || 'Diğer';
    const [y, m] = ym.split('-');
    return `${TR_MONTHS[Number(m) - 1] || m} ${y}`;
  }

  // ---------- Helpers ----------

  function fmtMoney(val, currency = appState.currency) {
    const n = Number(val);
    if (!Number.isFinite(n)) return '—';
    const cur = CURRENCY_LOCALES[currency] ? currency : 'TRY';
    return n.toLocaleString('tr-TR', CURRENCY_LOCALES[cur]);
  }

  function fmtDateTR(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso || '—';
    const [y, m, d] = iso.split('-');
    return `${d}.${m}.${y}`;
  }

  function dayDiffInfo(targetIso, baseIso) {
    if (!targetIso || !baseIso) return { days: null, label: '—', tone: 'muted' };
    const t1 = Date.parse(targetIso + 'T00:00:00Z');
    const t0 = Date.parse(baseIso + 'T00:00:00Z');
    if (Number.isNaN(t1) || Number.isNaN(t0)) return { days: null, label: '—', tone: 'muted' };
    const d = Math.round((t1 - t0) / 86400000);
    if (d === 0) return { days: 0, label: 'Aynı gün (0g)', tone: 'good' };
    return { days: d, label: d > 0 ? `+${d} gün sonra` : `${d} gün önce`, tone: 'warn' };
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;');
  }

  function isOfficialUrl(siteIdx, url) {
    try {
      const u = new URL(url);
      const dom = FIRMS[siteIdx].domain;
      return (
        u.protocol === 'https:' &&
        (u.hostname === dom || u.hostname === 'www.' + dom) &&
        !u.port &&
        !u.username &&
        !u.password
      );
    } catch {
      return false;
    }
  }

  function toast(message, tone = '') {
    const el = document.createElement('div');
    el.className = 'toast' + (tone ? ' is-' + tone : '');
    el.textContent = message;
    $('toastStack').appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  async function api(path, options = {}) {
    const headers = Object.assign({ 'X-Tur-Analiz': '2' }, options.headers || {});
    if (options.body && typeof options.body === 'object' && !(options.body instanceof Blob)) {
      headers['Content-Type'] = 'application/json';
      options = Object.assign({}, options, { body: JSON.stringify(options.body) });
    }
    const resp = await fetch(path, Object.assign({}, options, { headers }));
    if (!resp.ok) {
      let msg = `Sunucu hatası (${resp.status})`;
      try {
        const j = await resp.json();
        if (j && j.error) msg = j.error;
      } catch {}
      throw new Error(msg);
    }
    return resp;
  }

  function destinationsFromUrl(url) {
    if (!isOfficialUrl(0, url)) return '';
    try {
      const slug = decodeURIComponent(new URL(url).pathname.split('/').filter(Boolean).pop() || '');
      const words = slug
        .normalize('NFD')
        .replace(/\p{M}/gu, '')
        .toLowerCase()
        .replaceAll('ı', 'i')
        .split(/[^a-z0-9]+/)
        .filter(Boolean);
      const cut = words.findIndex((w) => ['tur', 'turu', 'turlari'].includes(w));
      const slice = cut > 0 ? words.slice(0, cut) : words;
      const stop = /^(?:ucakli|otobuslu|ozel|yilbasi|noel|pazarlari|somestir|sezonu|sezon|istanbul|cikisli|hareketli|gece|gun|konaklamali|otel|ile|ve|yeni|yil|vizesiz|bayrami|ramazan|kurban|hafta|sonu|bambaska|buyuk|klasik|ekspres|ekspresi|thy|ajet|pegasus|genclik|masali|kis|yaz|bahar|sonbahar|dolu|flex|cizme|rotasi|incisi|gorkemli|efsane|harikasi|kesif|butik|ekonomik|luks|mega|super|vip|promosyon|kampanya|firsati|bir|ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik|\d+)$/i;
      const route = [...new Set(slice.filter((w) => w.length > 2 && !stop.test(w)))].slice(0, 5);
      return route.map((w) => w[0].toLocaleUpperCase('tr-TR') + w.slice(1)).join(', ');
    } catch {
      return '';
    }
  }

  function foldForMatch(str) {
    return String(str || '')
      .normalize('NFD')
      .replace(/\p{M}/gu, '')
      .toLowerCase()
      .replaceAll('ı', 'i');
  }

  function urlMatchesQuery(url, query) {
    if (!url || !query) return false;
    const uFold = foldForMatch(url);
    const toks = foldForMatch(query).split(/[^a-z0-9]+/).filter((w) => w.length > 2);
    return toks.length > 0 && toks.some((t) => uFold.includes(t));
  }

  function clearFirmQuoteData(i, keepUrl = true, keepCandidates = true) {
    const f = appState.firms[i];
    if (!keepUrl) f.url = '';
    if (!keepCandidates) f.candidates = [];
    f.title = '';
    f.date = '';
    f.price = '';
    f.priceBasis = '';
    f.quoteEvidence = '';
    f.duration = '';
    f.transport = '';
    f.departureCity = '';
    f.includes = '';
    f.extras = '';
    f.notes = '';
    f.evidence = '';
    f.body = '';
    f.offers = [];
    f.checked = false;
    f.autoQuote = false;
    f.isAutoCandidate = false;
    f.blocked = false;
    f.checkedAt = '';
    f.statusMsg = '';
    f.statusTone = '';
    syncFirmInputsFromState(i);
  }

  function hasValidQuote(f) {
    return Number(f.price) > 0;
  }

  function todayIso() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }

  function getNormalizedOffers(f) {
    const today = todayIso();
    const list = [];
    for (const o of (f.offers || [])) {
      const p = Number(o.price);
      const dt = String(o.date || '').trim();
      if (dt && dt < today) continue;
      if (Number.isFinite(p) && p > 0) {
        list.push({
          date: dt,
          price: p.toFixed(2),
          currency: (o.currency || f.currency || appState.currency || 'TRY').toUpperCase(),
          priceBasis: o.priceBasis || f.priceBasis || '',
        });
      }
    }
    const cp = Number(f.price);
    const cd = String(f.date || '').trim();
    const cc = (f.currency || appState.currency || 'TRY').toUpperCase();
    if (Number.isFinite(cp) && cp > 0 && (!cd || cd >= today)) {
      if (!list.some((o) => o.date === cd && o.currency === cc)) {
        list.push({ date: cd, price: cp.toFixed(2), currency: cc, priceBasis: f.priceBasis || 'Seçili dönem' });
      }
    }
    list.sort((a, b) => (a.date || '9999-99-99').localeCompare(b.date || '9999-99-99') || Number(a.price) - Number(b.price));
    return list;
  }

  function computeDiff(f) {
    const base = appState.firms[0];
    if (f.index === 0 || !hasValidQuote(base) || !hasValidQuote(f)) return null;
    if ((f.currency || appState.currency) !== (base.currency || appState.currency)) return 'currency_mismatch';
    const diff = Math.round((Number(base.price) - Number(f.price)) * 100) / 100;
    const pct = Number(f.price) > 0 ? ((Number(base.price) - Number(f.price)) / Number(f.price)) * 100 : 0;
    return { diff, pct };
  }

  function getFirmStatus(f) {
    const base = appState.firms[0];
    if (f.index === 0) {
      if (hasValidQuote(f)) return { text: f.checked ? 'Referans · Doğrulandı' : 'Referans', tone: 'brand' };
      return { text: f.url ? 'Fiyat bekleniyor' : 'Link bekleniyor', tone: 'muted' };
    }
    if (!hasValidQuote(f)) {
      if (f.blocked) return { text: 'Erişim kısıtlı (elle yapıştır)', tone: 'warn' };
      if (f.statusMsg) return { text: f.statusMsg.slice(0, 44), tone: f.statusTone === 'error' ? 'bad' : 'muted' };
      return { text: f.url ? 'Fiyat bekleniyor' : 'Ürün seçilmedi', tone: 'muted' };
    }
    const fCur = f.currency || appState.currency;
    const bCur = base.currency || appState.currency;
    if (fCur !== bCur) return { text: `Farklı birim (${fCur})`, tone: 'warn' };
    const prefix = f.checked ? 'Doğrulandı · ' : (f.isAutoCandidate ? 'Otomatik · ' : '');
    if (!base.date || !f.date) return { text: prefix + (f.date ? fmtDateTR(f.date) : 'Tarih girilmedi'), tone: 'warn' };
    if (f.date === base.date) return { text: prefix + 'Aynı hareket tarihi', tone: 'good' };
    return { text: prefix + 'Farklı hareket tarihi', tone: 'warn' };
  }

  // ---------- Scope (Yurtiçi / Yurtdışı) ----------

  function applyScope(scope, autoSwitchCurrency = true) {
    appState.scope = scope === 'abroad' ? 'abroad' : 'domestic';
    $('scopeDomestic').classList.toggle('is-active', appState.scope === 'domestic');
    $('scopeDomestic').setAttribute('aria-selected', String(appState.scope === 'domestic'));
    $('scopeAbroad').classList.toggle('is-active', appState.scope === 'abroad');
    $('scopeAbroad').setAttribute('aria-selected', String(appState.scope === 'abroad'));

    if (autoSwitchCurrency) {
      const targetCur = appState.scope === 'abroad' ? (appState.currency === 'USD' ? 'USD' : 'EUR') : 'TRY';
      appState.currency = targetCur;
      $('globalCurrency').value = targetCur;
      if (!hasValidQuote(appState.firms[0])) {
        appState.firms[0].currency = targetCur;
        syncFirmInputsFromState(0);
      }
    }

    $('analysisName').placeholder =
      appState.scope === 'abroad'
        ? 'Örn. Batum – Tiflis veya İtalya Turu Karşılaştırması'
        : 'Örn. Kapadokya veya GAP Kültür Turu Karşılaştırması';
    $('searchTerms').placeholder =
      appState.scope === 'abroad'
        ? 'Örn. Batum, Tiflis veya Roma, Venedik veya Balkanlar'
        : 'Örn. Kapadokya veya GAP, Mardin veya Karadeniz';

    renderPresetChips();
    renderAllSummaries();
  }

  function renderPresetChips() {
    const list = PRESETS[appState.scope] || PRESETS.domestic;
    const html = list
      .map((item) => `<button type="button" class="preset-chip" data-preset="${escapeHtml(item)}">${escapeHtml(item)}</button>`)
      .join('');
    for (const id of ['presetChips', 'presetChipsTop']) {
      const wrap = $(id);
      if (!wrap) continue;
      wrap.innerHTML = html;
      wrap.querySelectorAll('[data-preset]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const kw = btn.dataset.preset;
          appState.terms = kw;
          appState.termsAuto = '';
          $('searchTerms').value = kw;
          scheduleDraftSave();
          runSearchAll();
        });
      });
    }
  }

  // ---------- Auto-save Draft ----------

  function serializeState() {
    return {
      id: appState.id,
      name: appState.name,
      scope: appState.scope,
      currency: appState.currency,
      terms: appState.terms,
      firms: appState.firms.map((f) => ({
        index: f.index,
        id: f.id,
        name: f.name,
        domain: f.domain,
        url: f.url,
        title: f.title,
        date: f.date,
        price: f.price,
        currency: f.currency,
        priceBasis: f.priceBasis,
        quoteEvidence: f.quoteEvidence,
        duration: f.duration,
        transport: f.transport,
        departureCity: f.departureCity,
        includes: f.includes,
        extras: f.extras,
        notes: f.notes,
        evidence: f.evidence,
        offers: f.offers,
        candidates: f.candidates,
        checked: f.checked,
        autoQuote: f.autoQuote,
        isAutoCandidate: f.isAutoCandidate,
        blocked: f.blocked,
        statusMsg: f.statusMsg,
        statusTone: f.statusTone,
        checkedAt: f.checkedAt,
        statusText: getFirmStatus(f).text,
      })),
    };
  }

  function scheduleDraftSave() {
    clearTimeout(draftTimer);
    $('draftBadge').textContent = 'Kaydediliyor…';
    draftTimer = setTimeout(async () => {
      const payload = serializeState();
      try { localStorage.setItem('malitur_analiz_draft_v22', JSON.stringify(payload)); } catch {}
      try {
        await api('/api/draft', { method: 'POST', body: payload });
        $('draftBadge').textContent = 'Taslak · ' + new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
      } catch {
        $('draftBadge').textContent = 'Yerel taslak';
      }
    }, 550);
  }

  // ---------- Firm Form UI ----------

  function firmEl(i) { return $('firm-' + i); }
  function qFirm(i, sel) { return firmEl(i).querySelector(sel); }

  function buildFirmForm(i) {
    const f = appState.firms[i];
    const isBase = i === 0;
    const container = document.createElement('details');
    container.id = 'firm-' + i;
    container.className = 'firm-card';
    container.style.cssText = firmCssVars(i);
    container.innerHTML = `
      <summary>
        <div class="firm-summary-left">
          <span class="firm-chevron">▶</span>
          <div>
            <div class="firm-title"><span class="firm-dot"></span>${escapeHtml(f.name)}</div>
            <div class="firm-sub" data-role="summarySub">${escapeHtml(f.domain)}</div>
          </div>
        </div>
        <div class="firm-summary-right" data-role="summaryRight"></div>
      </summary>
    `;

    const body = document.createElement('div');
    body.className = 'firm-body';
    body.innerHTML = `
      <div class="field-row" data-role="candWrap" ${isBase ? 'hidden' : ''}>
        <div>
          <label class="field-label">${isBase ? 'Alternatif Malitur Turları' : 'Bulunan Tur Seçenekleri'}</label>
          <select data-k="candidates">
            <option value="">${isBase ? 'Malitur turu seçin…' : 'Tur seçin veya aşağıya link yapıştırın'}</option>
          </select>
        </div>
      </div>

      <div class="field-row cols-url">
        <div>
          <label class="field-label">${isBase ? 'Malitur Linki veya Tur Adı' : `Resmi Link (${escapeHtml(f.domain)})`}</label>
          <input type="${isBase ? 'text' : 'url'}" data-k="url" placeholder="${isBase ? 'Örn. kapadokya veya https://www.malitur.com/…' : `https://www.${escapeHtml(f.domain)}/…`}">
        </div>
        <div class="action-strip" style="margin-bottom:0">
          <button type="button" class="btn btn-primary" data-act="read">${isBase ? 'Oku' : 'Oku'}</button>
          <button type="button" class="btn btn-outline" data-act="open">Siteyi Aç ↗</button>
          ${!isBase ? '<button type="button" class="btn btn-soft" data-act="clipboardRead" title="Sayfayı açıp Ctrl+A, Ctrl+C yaptıktan sonra tıklayın">📋 Panodan Çek</button>' : ''}
          ${!isBase ? '<button type="button" class="btn btn-outline" data-act="google">Google</button>' : ''}
        </div>
      </div>

      <div class="status-line" data-role="status" role="status"></div>

      <div class="field-row">
        <div>
          <label class="field-label">Tur Adı</label>
          <input type="text" data-k="title" placeholder="Tur başlığı…">
        </div>
      </div>

      <div class="field-row cols-4">
        <div>
          <label class="field-label">Hareket Tarihi</label>
          <input type="date" data-k="date">
        </div>
        <div>
          <label class="field-label">Kişi Başı (DBL)</label>
          <input type="number" min="0.01" step="0.01" data-k="price" placeholder="0.00">
        </div>
        <div>
          <label class="field-label">Birim</label>
          <select data-k="currency">
            <option value="TRY">TRY (₺)</option>
            <option value="EUR">EUR (€)</option>
            <option value="USD">USD ($)</option>
          </select>
        </div>
        <div>
          <label class="field-label">Süre / Ulaşım</label>
          <input type="text" data-k="metaSummary" placeholder="Örn. 2 Gece · Otobüs">
        </div>
      </div>

      <!-- Multi-Period Manager (Month + Period Selector) -->
      <div class="periods-box">
        <div class="periods-head">
          <strong style="font-size:12.5px">📅 Hareket Dönemleri <span class="muted" data-role="periodCount"></span></strong>
          <button type="button" class="btn btn-soft btn-sm" data-act="toggleAddPeriod">+ Dönem Ekle</button>
        </div>
        <div class="periods-select-row" data-role="periodSelectRow" hidden>
          <select data-k="periodMonthSelect" aria-label="Ay seçin"></select>
          <select data-k="periodOfferSelect" aria-label="Hareket dönemi seçin"></select>
        </div>
        <div class="period-pills" data-role="periodPills"></div>
        <div class="add-period-row" data-role="addPeriodRow" hidden>
          <input type="date" data-k="newPeriodDate" aria-label="Yeni dönem tarihi">
          <input type="number" min="0.01" step="0.01" data-k="newPeriodPrice" placeholder="Kişi başı fiyat" aria-label="Yeni dönem fiyatı">
          <select data-k="newPeriodCur" aria-label="Para birimi">
            <option value="TRY">TRY</option>
            <option value="EUR">EUR</option>
            <option value="USD">USD</option>
          </select>
          <button type="button" class="btn btn-primary btn-sm" data-act="confirmAddPeriod">Ekle</button>
        </div>
      </div>

      <details class="sub-panel" data-role="pastePanel">
        <summary>📋 Metin Yapıştır (Site engelliyse)</summary>
        <div class="sub-panel-body">
          <textarea data-k="pasteText" rows="3" placeholder="Sayfadan kopyaladığınız tarih ve fiyat metnini buraya yapıştırın…"></textarea>
          <div class="action-strip" style="margin-top:8px;margin-bottom:0">
            <button type="button" class="btn btn-soft" data-act="parsePaste">Metni İşle</button>
          </div>
        </div>
      </details>

      <details class="sub-panel">
        <summary>📝 Program, Dahil Hizmetler ve Notlar</summary>
        <div class="sub-panel-body">
          <div class="field-row cols-2">
            <div>
              <label class="field-label">Dahil Hizmetler</label>
              <textarea data-k="includes" rows="3"></textarea>
            </div>
            <div>
              <label class="field-label">Dahil Olmayanlar / Ekstralar</label>
              <textarea data-k="extras" rows="3"></textarea>
            </div>
          </div>
          <div>
            <label class="field-label">Program / Not</label>
            <textarea data-k="notes" rows="3"></textarea>
          </div>
        </div>
      </details>

      <details class="sub-panel">
        <summary>🔎 Kaynak Kanıtı</summary>
        <div class="sub-panel-body">
          <div class="muted" data-role="priceBasisText"></div>
          <pre class="evidence-box" data-role="evidenceBox"></pre>
        </div>
      </details>

      <label class="check-row">
        <input type="checkbox" data-k="checked">
        <span>Fiyat ve tarihi kaynaktan doğruladım.</span>
      </label>
    `;

    container.appendChild(body);
    $(isBase ? 'baseContainer' : 'competitorsContainer').appendChild(container);
    wireFirmEvents(i);
  }

  function wireFirmEvents(i) {
    const f = () => appState.firms[i];

    qFirm(i, '[data-k="url"]').addEventListener('input', (e) => {
      f().url = e.target.value.trim();
      f().checked = false;
      f().isAutoCandidate = false;
      if (i === 0) {
        if (isOfficialUrl(0, f().url)) {
          maybeAutoFillTermsFromUrl(f().url);
        } else if (f().url && !/^https?:\/\//i.test(f().url)) {
          appState.terms = f().url;
          appState.termsAuto = f().url;
          $('searchTerms').value = f().url;
        }
      }
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-k="url"]').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (i === 0) handleMaliturAction();
        else readFirm(i, false);
      }
    });

    qFirm(i, '[data-k="title"]').addEventListener('input', (e) => {
      f().title = e.target.value;
      if (i === 0 && !appState.name.trim()) $('analysisName').placeholder = e.target.value || 'Analiz adı…';
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-k="date"]').addEventListener('change', (e) => {
      f().date = e.target.value;
      f().checked = false;
      if (i === 0) syncCompetitorsToBaseDate();
      renderFirmPeriods(i);
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-k="price"]').addEventListener('input', (e) => {
      f().price = e.target.value;
      f().checked = false;
      f().autoQuote = Number(e.target.value) > 0;
      renderFirmPeriods(i);
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-k="currency"]').addEventListener('change', (e) => {
      f().currency = e.target.value;
      if (i === 0) {
        appState.currency = e.target.value;
        $('globalCurrency').value = e.target.value;
      }
      renderFirmPeriods(i);
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-k="metaSummary"]').addEventListener('input', (e) => {
      const parts = e.target.value.split('·').map((s) => s.trim());
      f().duration = parts[0] || '';
      f().transport = parts[1] || '';
      f().departureCity = parts[2] || '';
      if (i === 0) renderBaseChips();
      scheduleDraftSave();
    });

    for (const key of ['includes', 'extras', 'notes', 'pasteText']) {
      qFirm(i, `[data-k="${key}"]`).addEventListener('input', (e) => {
        f()[key] = e.target.value;
        scheduleDraftSave();
      });
    }

    qFirm(i, '[data-k="periodMonthSelect"]').addEventListener('change', (e) => {
      f().selectedMonth = e.target.value;
      renderFirmPeriods(i);
    });

    qFirm(i, '[data-k="periodOfferSelect"]').addEventListener('change', (e) => {
      const idx = Number(e.target.value);
      selectFirmOfferByIndex(i, idx);
    });

    qFirm(i, '[data-act="toggleAddPeriod"]').addEventListener('click', () => {
      const row = qFirm(i, '[data-role="addPeriodRow"]');
      row.hidden = !row.hidden;
      if (!row.hidden) {
        qFirm(i, '[data-k="newPeriodCur"]').value = f().currency || appState.currency || 'TRY';
        qFirm(i, '[data-k="newPeriodDate"]').focus();
      }
    });

    qFirm(i, '[data-act="confirmAddPeriod"]').addEventListener('click', () => {
      const dt = qFirm(i, '[data-k="newPeriodDate"]').value.trim();
      const pr = Number(qFirm(i, '[data-k="newPeriodPrice"]').value);
      const cur = qFirm(i, '[data-k="newPeriodCur"]').value || appState.currency || 'TRY';
      if (!dt || !(pr > 0)) {
        toast('Yeni dönem için hareket tarihi ve pozitif fiyat girin.', 'bad');
        return;
      }
      if (!Array.isArray(f().offers)) f().offers = [];
      const existingIdx = f().offers.findIndex((o) => o.date === dt && o.currency === cur);
      const entry = { date: dt, price: pr.toFixed(2), currency: cur, priceBasis: 'Elle eklenen dönem' };
      if (existingIdx >= 0) f().offers[existingIdx] = entry;
      else f().offers.push(entry);
      f().offers.sort((a, b) => (a.date || '9999-99-99').localeCompare(b.date || '9999-99-99'));

      // If firm had no main price/date yet, select this period automatically
      if (!hasValidQuote(f()) || !f().date) {
        f().date = entry.date;
        f().price = entry.price;
        f().currency = entry.currency;
        f().autoQuote = true;
      }
      qFirm(i, '[data-k="newPeriodDate"]').value = '';
      qFirm(i, '[data-k="newPeriodPrice"]').value = '';
      syncFirmInputsFromState(i);
      renderAllSummaries();
      scheduleDraftSave();
      toast(`${f().name} için ${fmtDateTR(dt)} dönemi eklendi.`, 'good');
    });

    qFirm(i, '[data-k="checked"]').addEventListener('change', (e) => {
      if (e.target.checked) {
        if (!f().title.trim() || !(Number(f().price) > 0)) {
          e.target.checked = false;
          setFirmStatus(i, 'Onay için tur adı ve geçerli kişi başı fiyat gereklidir.', 'warn');
          return;
        }
        f().checked = true;
        if (!f().checkedAt) f().checkedAt = new Date().toLocaleString('tr-TR');
        setFirmStatus(i, 'Kaynak kontrol edilip doğrulandı.', 'good');
      } else {
        f().checked = false;
      }
      renderAllSummaries();
      scheduleDraftSave();
    });

    qFirm(i, '[data-act="read"]').addEventListener('click', () => (i === 0 ? handleMaliturAction() : readFirm(i, false)));
    qFirm(i, '[data-act="parsePaste"]').addEventListener('click', () => readFirm(i, true));
    qFirm(i, '[data-act="open"]').addEventListener('click', () => {
      if (isOfficialUrl(i, f().url)) {
        window.open(f().url, '_blank', 'noopener');
        return;
      }
      const kw = ($('searchTerms').value || '').trim();
      const firstSlug = foldForMatch(kw).split(/[^a-z0-9]+/).find((w) => w.length > 2) || '';
      if (i === 2 && firstSlug) {
        const prefix = appState.scope === 'abroad' ? 'yurtdisi-turlar' : 'kultur-turlari';
        window.open(`https://www.tatilbudur.com/${prefix}/${firstSlug}-turlari`, '_blank', 'noopener');
      } else if (firstSlug) {
        window.open(`https://www.${f().domain}/${firstSlug}-turlari`, '_blank', 'noopener');
      } else {
        window.open('https://www.' + f().domain + '/', '_blank', 'noopener');
      }
    });

    qFirm(i, '[data-k="candidates"]').addEventListener('change', (e) => {
      const chosen = e.target.value;
      if (!chosen) return;
      f().url = chosen;
      f().isAutoCandidate = false;
      qFirm(i, '[data-k="url"]').value = chosen;
      if (i === 0) maybeAutoFillTermsFromUrl(chosen);
      readFirm(i, false);
    });

    if (i > 0) {
      qFirm(i, '[data-act="google"]').addEventListener('click', () => {
        const q = `site:${f().domain} ${$('searchTerms').value || appState.firms[0].title}`;
        window.open('https://www.google.com/search?q=' + encodeURIComponent(q.trim()), '_blank', 'noopener');
      });
      qFirm(i, '[data-act="clipboardRead"]').addEventListener('click', async () => {
        try {
          const txt = await navigator.clipboard.readText();
          if (!txt || txt.trim().length < 20) {
            toast('Panoda yeterli sayfa metni bulunamadı. Önce "Kaynağı Aç" deyip Ctrl+A, Ctrl+C yapın.', 'bad');
            return;
          }
          f().pasteText = txt;
          qFirm(i, '[data-k="pasteText"]').value = txt;
          await readFirm(i, true);
        } catch {
          qFirm(i, '[data-role="pastePanel"]').open = true;
          qFirm(i, '[data-k="pasteText"]').focus();
          toast('Tarayıcı pano izni vermedi; Ctrl+V ile kutuya yapıştırıp "Yapıştırılan Metni İşle" deyin.', 'bad');
        }
      });
    }
  }

  function selectFirmOfferByIndex(i, idx) {
    const f = appState.firms[i];
    const off = (f.offers || [])[idx];
    if (!off) return;
    f.date = off.date || f.date;
    f.price = off.price || f.price;
    f.currency = off.currency || f.currency;
    f.priceBasis = off.priceBasis || f.priceBasis;
    f.autoQuote = Number(f.price) > 0;
    if (off.date) f.selectedMonth = off.date.slice(0, 7);
    if (i === 0) {
      appState.currency = f.currency;
      $('globalCurrency').value = f.currency;
      if (off.date) selectedPeriodMonth = off.date.slice(0, 7);
      syncCompetitorsToBaseDate();
    }
    syncFirmInputsFromState(i);
    renderAllSummaries();
    scheduleDraftSave();
  }

  function renderFirmPeriods(i) {
    const f = appState.firms[i];
    const pillsWrap = qFirm(i, '[data-role="periodPills"]');
    const countEl = qFirm(i, '[data-role="periodCount"]');
    const selRow = qFirm(i, '[data-role="periodSelectRow"]');
    const monthSel = qFirm(i, '[data-k="periodMonthSelect"]');
    const offerSel = qFirm(i, '[data-k="periodOfferSelect"]');
    const today = todayIso();
    if (Array.isArray(f.offers)) {
      f.offers = f.offers.filter((o) => !o.date || String(o.date).trim() >= today);
    }
    const offers = Array.isArray(f.offers) ? f.offers : [];
    countEl.textContent = offers.length ? `(${offers.length} dönem)` : '(Tek dönem)';

    if (!offers.length) {
      selRow.hidden = true;
      pillsWrap.innerHTML = '<span class="muted">Sayfada birden fazla dönem varsa buradan ay/dönem seçebilirsiniz veya "+ Dönem Ekle" ile ekleyebilirsiniz.</span>';
      return;
    }

    // Group offers by YYYY-MM
    const months = [];
    const monthCounts = new Map();
    offers.forEach((o) => {
      const ym = o.date ? o.date.slice(0, 7) : 'other';
      if (!monthCounts.has(ym)) {
        months.push(ym);
        monthCounts.set(ym, 0);
      }
      monthCounts.set(ym, monthCounts.get(ym) + 1);
    });

    // Pick default visible month (active offer's month or first month)
    const activeYm = f.date ? f.date.slice(0, 7) : '';
    if (!f.selectedMonth || (f.selectedMonth !== 'all' && !monthCounts.has(f.selectedMonth))) {
      f.selectedMonth = monthCounts.has(activeYm) ? activeYm : months[0];
    }

    // Populate Month Select + Period Select
    selRow.hidden = false;
    monthSel.innerHTML = '';
    months.forEach((ym) => {
      const lbl = ym === 'other' ? `Tarihsiz (${monthCounts.get(ym)})` : `${fmtMonthTR(ym)} (${monthCounts.get(ym)} dönem)`;
      monthSel.add(new Option(lbl, ym, false, f.selectedMonth === ym));
    });
    if (months.length > 1) {
      monthSel.add(new Option(`Tüm Aylar (${offers.length} dönem)`, 'all', false, f.selectedMonth === 'all'));
    }

    const visibleEntries = offers
      .map((o, idx) => ({ o, idx }))
      .filter(({ o }) => f.selectedMonth === 'all' || (o.date ? o.date.slice(0, 7) : 'other') === f.selectedMonth);

    offerSel.innerHTML = '';
    visibleEntries.forEach(({ o, idx }) => {
      const isSelected = o.date === f.date && Number(o.price) === Number(f.price);
      const lbl = `${o.date ? fmtDateTR(o.date) : 'Tarihsiz'}  ·  ${fmtMoney(o.price, o.currency)}`;
      offerSel.add(new Option(lbl, String(idx), false, isSelected));
    });

    pillsWrap.innerHTML = visibleEntries
      .map(({ o, idx }) => {
        const selected = o.date === f.date && Number(o.price) === Number(f.price);
        return `
          <div class="period-pill ${selected ? 'is-selected' : ''}" data-pick-offer="${idx}">
            <span>${o.date ? fmtDateTR(o.date) : 'Tarihsiz'} · <strong>${fmtMoney(o.price, o.currency)}</strong></span>
            <button type="button" class="period-pill-del" data-del-offer="${idx}" title="Dönemi kaldır">×</button>
          </div>
        `;
      })
      .join('');

    pillsWrap.querySelectorAll('[data-pick-offer]').forEach((el) => {
      el.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-del-offer]')) return;
        selectFirmOfferByIndex(i, Number(el.dataset.pickOffer));
      });
    });

    pillsWrap.querySelectorAll('[data-del-offer]').forEach((btn) => {
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        f.offers.splice(Number(btn.dataset.delOffer), 1);
        renderFirmPeriods(i);
        renderAllSummaries();
        scheduleDraftSave();
      });
    });
  }

  function setFirmStatus(i, msg, tone = '') {
    const f = appState.firms[i];
    f.statusMsg = msg;
    f.statusTone = tone;
    const el = qFirm(i, '[data-role="status"]');
    el.textContent = msg;
    el.className = 'status-line' + (tone ? ' is-' + tone : '');
  }

  function syncFirmInputsFromState(i) {
    const f = appState.firms[i];
    qFirm(i, '[data-k="url"]').value = f.url || '';
    qFirm(i, '[data-k="title"]').value = f.title || '';
    qFirm(i, '[data-k="date"]').value = f.date || '';
    qFirm(i, '[data-k="price"]').value = f.price || '';
    qFirm(i, '[data-k="currency"]').value = f.currency || appState.currency || 'TRY';
    qFirm(i, '[data-k="metaSummary"]').value = [f.duration, f.transport, f.departureCity].filter(Boolean).join(' · ');
    qFirm(i, '[data-k="includes"]').value = f.includes || '';
    qFirm(i, '[data-k="extras"]').value = f.extras || '';
    qFirm(i, '[data-k="notes"]').value = f.notes || '';
    qFirm(i, '[data-k="pasteText"]').value = f.pasteText || '';
    qFirm(i, '[data-k="checked"]').checked = Boolean(f.checked);

    const stEl = qFirm(i, '[data-role="status"]');
    stEl.textContent = f.statusMsg || '';
    stEl.className = 'status-line' + (f.statusTone ? ' is-' + f.statusTone : '');

    qFirm(i, '[data-role="priceBasisText"]').textContent = [f.priceBasis, f.quoteEvidence].filter(Boolean).join(' · ');
    qFirm(i, '[data-role="evidenceBox"]').textContent = f.evidence || 'Kaynak satırı yok.';

    renderFirmPeriods(i);

    const candSel = qFirm(i, '[data-k="candidates"]');
    const candWrap = qFirm(i, '[data-role="candWrap"]');
    if (candSel) {
      const list = f.candidates || [];
      if (candWrap && i === 0) candWrap.hidden = list.length === 0;
      candSel.innerHTML = `<option value="">${i === 0 ? 'Bir Malitur turu seçin…' : 'Aday tur seçin veya aşağıya link yapıştırın'}</option>`;
      list.forEach((u) => {
        let label = u;
        try { label = decodeURIComponent(new URL(u).pathname).split('/').filter(Boolean).pop() || u; } catch {}
        const opt = new Option(label, u);
        if (u === f.url) opt.selected = true;
        candSel.add(opt);
      });
    }

    if (i === 0) renderBaseChips();
  }

  function renderBaseChips() {
    const b = appState.firms[0];
    const items = [
      appState.scope === 'abroad' ? '✈️ Yurtdışı' : '🇹🇷 Yurtiçi',
      b.duration,
      b.transport,
      b.departureCity,
      b.offers?.length > 1 ? `${b.offers.length} dönem` : '',
    ].filter(Boolean);
    $('baseChips').innerHTML = items.map((x) => `<span class="meta-chip">${escapeHtml(x)}</span>`).join('');
  }

  function maybeAutoFillTermsFromUrl(url) {
    const derived = destinationsFromUrl(url);
    if (!derived) return;
    if (!appState.terms.trim() || appState.terms === appState.termsAuto) {
      appState.terms = derived;
      appState.termsAuto = derived;
      $('searchTerms').value = derived;
    }
  }

  function syncCompetitorsToBaseDate() {
    const baseDate = appState.firms[0].date;
    if (!baseDate) return;
    const baseTs = Date.parse(baseDate);
    if (Number.isNaN(baseTs)) return;

    for (let i = 1; i < appState.firms.length; i++) {
      const f = appState.firms[i];
      if (!Array.isArray(f.offers) || f.offers.length < 2 || f.checked) continue;
      const dated = f.offers.filter((o) => o.date && !Number.isNaN(Date.parse(o.date)));
      if (!dated.length) continue;
      dated.sort((a, b) => Math.abs(Date.parse(a.date) - baseTs) - Math.abs(Date.parse(b.date) - baseTs));
      const best = dated[0];
      if (best && (best.date !== f.date || best.price !== f.price)) {
        f.date = best.date;
        f.price = best.price;
        f.currency = best.currency || f.currency;
        f.priceBasis = best.priceBasis || f.priceBasis;
        syncFirmInputsFromState(i);
      }
    }
  }

  // ---------- Summaries, Period Matrix & Period Spreads ----------

  function renderPeriodAnalysis() {
    const cur = appState.firms[0].currency || appState.currency || 'TRY';
    const baseDate = appState.firms[0].date || '';

    // Build date -> firm price maps for matching currency
    const firmMaps = appState.firms.map((f) => {
      const mp = new Map();
      for (const o of getNormalizedOffers(f)) {
        if (o.date && o.currency === cur) {
          const p = Number(o.price);
          if (!mp.has(o.date) || p < mp.get(o.date)) mp.set(o.date, p);
        }
      }
      return mp;
    });

    const allDates = [...new Set(firmMaps.flatMap((m) => [...m.keys()]))].sort();

    // Group dates by YYYY-MM
    const monthBuckets = new Map();
    for (const dt of allDates) {
      const ym = dt.slice(0, 7);
      if (!monthBuckets.has(ym)) monthBuckets.set(ym, []);
      monthBuckets.get(ym).push(dt);
    }
    const months = [...monthBuckets.keys()];

    // Default selected month to Malitur's selected departure month (or first available month)
    if (!months.length) {
      selectedPeriodMonth = '';
    } else if (selectedPeriodMonth !== 'all' && !monthBuckets.has(selectedPeriodMonth)) {
      const baseYm = baseDate ? baseDate.slice(0, 7) : '';
      selectedPeriodMonth = monthBuckets.has(baseYm) ? baseYm : months[0];
    }

    // Render Month Filter Pills
    const tabsBar = $('monthTabsBar');
    if (tabsBar) {
      if (!months.length || activePeriodTab === 'monthly') {
        tabsBar.innerHTML = '';
      } else {
        tabsBar.innerHTML = [
          `<button type="button" class="month-tab ${selectedPeriodMonth === 'all' ? 'is-active' : ''}" data-month="all">Tümü <small>(${allDates.length})</small></button>`,
          ...months.map((ym) => `<button type="button" class="month-tab ${selectedPeriodMonth === ym ? 'is-active' : ''}" data-month="${ym}">${fmtMonthTR(ym)} <small>(${monthBuckets.get(ym).length})</small></button>`),
        ].join('');
        tabsBar.querySelectorAll('[data-month]').forEach((btn) => {
          btn.addEventListener('click', () => {
            selectedPeriodMonth = btn.dataset.month;
            renderPeriodAnalysis();
          });
        });
      }
    }

    // Precompute Malitur step-by-step period delta across ALL dates chronologically (so Jan 1st compares cleanly to Dec 30th!)
    const maliturStepMap = new Map();
    let runningPrevM = null;
    for (const dt of allDates) {
      const mVal = firmMaps[0].get(dt);
      if (mVal !== undefined) {
        if (runningPrevM !== null && runningPrevM > 0) {
          const pd = mVal - runningPrevM;
          const ppct = (pd / runningPrevM) * 100;
          maliturStepMap.set(dt, { pd, ppct });
        } else {
          maliturStepMap.set(dt, { first: true });
        }
        runningPrevM = mVal;
      }
    }

    const visibleDates = selectedPeriodMonth === 'all' ? allDates : (monthBuckets.get(selectedPeriodMonth) || []);

    // 1) Date x Firm Matrix (filtered by month, or grouped by month headers when 'Tümü')
    const matrixWrap = $('periodMatrixWrap');
    if (!allDates.length) {
      matrixWrap.innerHTML = '<div class="empty-box">Henüz tarihli dönem verisi yok. Malitur veya rakip turları okuduğunuzda ya da "+ Dönem Ekle" ile tarih eklediğinizde tüm tarihler ve periyot farkları burada otomatik oluşur.</div>';
    } else {
      const colSpanTotal = 4 + appState.firms.length;
      const rows = [];
      let lastYm = '';
      for (const dt of visibleDates) {
        const ym = dt.slice(0, 7);
        if (selectedPeriodMonth === 'all' && ym !== lastYm) {
          const mDates = monthBuckets.get(ym) || [];
          const mPrices = mDates.map((d) => firmMaps[0].get(d)).filter((v) => v !== undefined);
          const rangeTxt = mPrices.length
            ? ` · Malitur: ${fmtMoney(Math.min(...mPrices), cur)}${Math.min(...mPrices) !== Math.max(...mPrices) ? ' – ' + fmtMoney(Math.max(...mPrices), cur) : ''}`
            : '';
          rows.push(`<tr class="month-group-row"><td colspan="${colSpanTotal}">📅 ${fmtMonthTR(ym)} (${mDates.length} hareket tarihi${rangeTxt})</td></tr>`);
          lastYm = ym;
        }

        const isRef = dt === baseDate;
        const dd = dayDiffInfo(dt, baseDate);
        const mVal = firmMaps[0].get(dt);
        const rivalVals = [];
        const firmCells = appState.firms
          .map((_, fi) => {
            const v = firmMaps[fi].get(dt);
            if (v !== undefined) {
              if (fi > 0) rivalVals.push(v);
              return `<td class="num"><strong>${fmtMoney(v, cur)}</strong></td>`;
            }
            return '<td class="num muted">—</td>';
          })
          .join('');

        const minR = rivalVals.length ? Math.min(...rivalVals) : null;
        let diffVsRival = '<span class="muted">—</span>';
        if (mVal !== undefined && minR !== null) {
          const d = mVal - minR;
          const cls = d < 0 ? 'diff-good' : (d > 0 ? 'diff-bad' : 'diff-neutral');
          diffVsRival = `<span class="diff-pill ${cls}">${d > 0 ? '+' : ''}${fmtMoney(d, cur)}</span>`;
        }

        let periodStep = '<span class="muted">—</span>';
        const stInfo = maliturStepMap.get(dt);
        if (stInfo) {
          if (stInfo.first) {
            periodStep = '<span class="badge badge-muted">İlk dönem</span>';
          } else {
            const cls = stInfo.pd < 0 ? 'diff-good' : (stInfo.pd > 0 ? 'diff-bad' : 'diff-neutral');
            const sign = stInfo.pd > 0 ? '+' : '';
            periodStep = `<span class="diff-pill ${cls}">${sign}${fmtMoney(stInfo.pd, cur)} (${sign}${stInfo.ppct.toFixed(1)}%)</span>`;
          }
        }

        const canClick = mVal !== undefined;
        rows.push(`
          <tr class="${isRef ? 'row-base' : ''} ${canClick ? 'clickable-row' : ''}" ${canClick ? `data-jump-date="${dt}" title="Bu tarihe geç"` : ''}>
            <td><strong>${fmtDateTR(dt)}</strong>${isRef ? ' <span class="badge badge-brand">SEÇİLİ</span>' : ''}</td>
            <td><span class="badge badge-${dd.tone}">${escapeHtml(dd.label)}</span></td>
            ${firmCells}
            <td class="num">${diffVsRival}</td>
            <td class="num">${periodStep}</td>
          </tr>
        `);
      }

      matrixWrap.innerHTML = `
        <table class="summary-table">
          <thead>
            <tr>
              <th>Hareket Tarihi</th>
              <th>Tarih Farkı</th>
              ${appState.firms.map((f, fi) => `<th class="num firm-th" style="${firmCssVars(fi)}"><span class="firm-dot" style="display:inline-block;margin-right:5px;vertical-align:middle"></span>${escapeHtml(f.name)}</th>`).join('')}
              <th class="num">Malitur − En Ucuz</th>
              <th class="num">Malitur Periyot Farkı</th>
            </tr>
          </thead>
          <tbody>${rows.join('')}</tbody>
        </table>
      `;
      matrixWrap.querySelectorAll('[data-jump-date]').forEach((tr) => {
        tr.addEventListener('click', () => {
          const dt = tr.dataset.jumpDate;
          const baseOffers = appState.firms[0].offers || [];
          const idx = baseOffers.findIndex((o) => o.date === dt);
          if (idx >= 0) selectFirmOfferByIndex(0, idx);
        });
      });
    }

    // 1b) Monthly Summary Table (Ay Ay Özet)
    const monthlyWrap = $('periodMonthlyWrap');
    if (monthlyWrap) {
      if (!months.length) {
        monthlyWrap.innerHTML = '<div class="empty-box">Aylık özet için önce tarihli turları okuyun.</div>';
      } else {
        let prevMonthMinM = null;
        const mRows = months.map((ym) => {
          const mDates = monthBuckets.get(ym) || [];
          const firmMins = appState.firms.map((_, fi) => {
            const vals = mDates.map((d) => firmMaps[fi].get(d)).filter((v) => v !== undefined);
            if (!vals.length) return null;
            return { min: Math.min(...vals), max: Math.max(...vals), count: vals.length };
          });

          const mStat = firmMins[0];
          const rivalMins = firmMins.slice(1).filter(Boolean).map((x) => x.min);
          const minR = rivalMins.length ? Math.min(...rivalMins) : null;

          let diffCell = '<span class="muted">—</span>';
          if (mStat && minR !== null) {
            const d = mStat.min - minR;
            const cls = d < 0 ? 'diff-good' : (d > 0 ? 'diff-bad' : 'diff-neutral');
            diffCell = `<span class="diff-pill ${cls}">${d > 0 ? '+' : ''}${fmtMoney(d, cur)}</span>`;
          }

          let momCell = '<span class="muted">—</span>';
          if (mStat) {
            if (prevMonthMinM !== null && prevMonthMinM > 0) {
              const md = mStat.min - prevMonthMinM;
              const mpct = (md / prevMonthMinM) * 100;
              const cls = md < 0 ? 'diff-good' : (md > 0 ? 'diff-bad' : 'diff-neutral');
              const sign = md > 0 ? '+' : '';
              momCell = `<span class="diff-pill ${cls}">${sign}${fmtMoney(md, cur)} (${sign}${mpct.toFixed(1)}%)</span>`;
            } else {
              momCell = '<span class="badge badge-muted">İlk ay</span>';
            }
            prevMonthMinM = mStat.min;
          }

          const firmCols = firmMins
            .map((st) => {
              if (!st) return '<td class="num muted">—</td>';
              const range = st.min !== st.max ? `<br><small class="muted">↔ ${fmtMoney(st.max, cur)}</small>` : '';
              return `<td class="num"><strong>${fmtMoney(st.min, cur)}</strong>${range}</td>`;
            })
            .join('');

          const isBaseMonth = baseDate && baseDate.startsWith(ym);
          return `
            <tr class="${isBaseMonth ? 'row-base' : ''}">
              <td><strong>${fmtMonthTR(ym)}</strong>${isBaseMonth ? ' <span class="badge badge-brand">SEÇİLİ AY</span>' : ''}</td>
              <td>${mDates.length} tarih</td>
              ${firmCols}
              <td class="num">${diffCell}</td>
              <td class="num">${momCell}</td>
            </tr>
          `;
        });

        monthlyWrap.innerHTML = `
          <table class="summary-table">
            <thead>
              <tr>
                <th>Ay</th>
                <th>Tarih Sayısı</th>
                ${appState.firms.map((f, fi) => `<th class="num firm-th" style="${firmCssVars(fi)}"><span class="firm-dot" style="display:inline-block;margin-right:5px;vertical-align:middle"></span>${escapeHtml(f.name)}</th>`).join('')}
                <th class="num">Malitur − En Ucuz</th>
                <th class="num">Önceki Aya Fark</th>
              </tr>
            </thead>
            <tbody>${mRows.join('')}</tbody>
          </table>
        `;
      }
    }

    // 2) Per-firm Spread Table (filtered to selected month or all)
    const spreadRows = appState.firms
      .map((f, idx) => {
        const allFirmOffers = getNormalizedOffers(f).filter((o) => o.currency === cur);
        const offers = selectedPeriodMonth && selectedPeriodMonth !== 'all'
          ? allFirmOffers.filter((o) => !o.date || o.date.startsWith(selectedPeriodMonth))
          : allFirmOffers;
        const dated = offers.filter((o) => o.date);
        const firstD = dated.length ? fmtDateTR(dated[0].date) : '—';
        const lastD = dated.length ? fmtDateTR(dated[dated.length - 1].date) : '—';
        if (!offers.length) {
          return `<tr><td>${firmTagHtml(idx)}</td><td>0</td><td>—</td><td>—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td></tr>`;
        }
        const prices = offers.map((o) => Number(o.price));
        const lo = Math.min(...prices);
        const hi = Math.max(...prices);
        const spread = hi - lo;
        const pct = lo > 0 ? (spread / lo) * 100 : 0;
        const spanDays =
          dated.length >= 2
            ? Math.round((Date.parse(dated[dated.length - 1].date) - Date.parse(dated[0].date)) / 86400000)
            : 0;
        return `
          <tr class="${idx === 0 ? 'row-base' : ''}">
            <td>${firmTagHtml(idx)}</td>
            <td>${offers.length} dönem${spanDays > 0 ? ` <small class="muted">(${spanDays} gün aralık)</small>` : ''}</td>
            <td>${firstD}</td>
            <td>${lastD}</td>
            <td class="num">${fmtMoney(lo, cur)}</td>
            <td class="num">${fmtMoney(hi, cur)}</td>
            <td class="num">${spread > 0 ? `<span class="diff-pill diff-bad">+${fmtMoney(spread, cur)}</span>` : '<span class="badge badge-muted">Sabit</span>'}</td>
            <td class="num">${spread > 0 ? `<strong>+${pct.toFixed(1)}%</strong>` : '0%'}</td>
          </tr>
        `;
      })
      .join('');

    $('periodSpreadWrap').innerHTML = `
      <table class="summary-table">
        <thead>
          <tr>
            <th>Firma</th>
            <th>Dönem Sayısı</th>
            <th>İlk Tarih</th>
            <th>Son Tarih</th>
            <th class="num">En Ucuz Dönem</th>
            <th class="num">En Pahalı Dönem</th>
            <th class="num">Periyot Farkı (Max−Min)</th>
            <th class="num">Artış %</th>
          </tr>
        </thead>
        <tbody>${spreadRows}</tbody>
      </table>
    `;

    // 3) Step-by-step Period Deltas (filtered by selected month)
    const stepRows = [];
    for (const f of appState.firms) {
      const offers = getNormalizedOffers(f).filter((o) => o.currency === cur);
      let prevP = null;
      let prevD = null;
      for (const o of offers) {
        const p = Number(o.price);
        const dd = dayDiffInfo(o.date, baseDate);
        let stepDay = '—';
        if (prevD && o.date) {
          const gap = Math.round((Date.parse(o.date) - Date.parse(prevD)) / 86400000);
          stepDay = gap > 0 ? `+${gap} gün` : `${gap} gün`;
        }
        let stepPrice = '<span class="badge badge-muted">İlk dönem</span>';
        let stepPct = '0%';
        if (prevP !== null && prevP > 0) {
          const diff = p - prevP;
          const pct = (diff / prevP) * 100;
          const cls = diff < 0 ? 'diff-good' : (diff > 0 ? 'diff-bad' : 'diff-neutral');
          const sign = diff > 0 ? '+' : '';
          stepPrice = `<span class="diff-pill ${cls}">${sign}${fmtMoney(diff, cur)}</span>`;
          stepPct = `<strong>${sign}${pct.toFixed(1)}%</strong>`;
        }
        const matchMonth = !selectedPeriodMonth || selectedPeriodMonth === 'all' || !o.date || o.date.startsWith(selectedPeriodMonth);
        if (matchMonth) {
          stepRows.push(`
            <tr class="${f.index === 0 ? 'row-base' : ''}">
              <td>${firmTagHtml(f.index)}</td>
              <td>${fmtDateTR(o.date)}</td>
              <td><span class="badge badge-${dd.tone}">${escapeHtml(dd.label)}</span></td>
              <td>${stepDay}</td>
              <td class="num"><strong>${fmtMoney(p, cur)}</strong></td>
              <td class="num">${stepPrice}</td>
              <td class="num">${stepPct}</td>
            </tr>
          `);
        }
        prevP = p;
        if (o.date) prevD = o.date;
      }
    }

    $('periodStepsWrap').innerHTML = stepRows.length
      ? `
        <table class="summary-table">
          <thead>
            <tr>
              <th>Firma</th>
              <th>Dönem Tarihi</th>
              <th>Malitur'a Tarih Farkı</th>
              <th>Önceki Döneme Gün</th>
              <th class="num">Kişi Başı Fiyat</th>
              <th class="num">Önceki Döneme Fark</th>
              <th class="num">Değişim %</th>
            </tr>
          </thead>
          <tbody>${stepRows.join('')}</tbody>
        </table>
      `
      : '<div class="empty-box">Bu ayda kayıtlı dönem bulunamadı. Üstten başka bir ay veya "Tümü" seçebilirsiniz.</div>';
  }

  function syncQuickBaseBar() {
    const bar = $('quickBaseBar');
    const tourSel = $('quickBaseTour');
    const monSel = $('quickBaseMonth');
    const offSel = $('quickBaseOffer');
    if (!bar || !monSel || !offSel) return;

    const base = appState.firms[0];
    const offers = Array.isArray(base.offers) ? base.offers : [];
    const cands = Array.isArray(base.candidates) ? base.candidates : [];

    if (!offers.length && cands.length <= 1) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;

    if (tourSel) {
      if (cands.length > 1) {
        tourSel.hidden = false;
        tourSel.innerHTML = '';
        cands.forEach((u) => {
          let label = u;
          try { label = decodeURIComponent(new URL(u).pathname).split('/').filter(Boolean).pop().replace(/-/g, ' '); } catch {}
          if (label.length > 42) label = label.slice(0, 40) + '…';
          tourSel.add(new Option(label, u, false, u === base.url));
        });
      } else {
        tourSel.hidden = true;
      }
    }

    if (!offers.length) {
      monSel.hidden = true;
      offSel.hidden = true;
      return;
    }
    monSel.hidden = false;
    offSel.hidden = false;

    const months = [];
    const monthCounts = new Map();
    offers.forEach((o) => {
      const ym = o.date ? o.date.slice(0, 7) : 'other';
      if (!monthCounts.has(ym)) {
        months.push(ym);
        monthCounts.set(ym, 0);
      }
      monthCounts.set(ym, monthCounts.get(ym) + 1);
    });

    const activeYm = base.date ? base.date.slice(0, 7) : (months[0] || '');
    const selYm = (base.selectedMonth && base.selectedMonth !== 'all' && monthCounts.has(base.selectedMonth))
      ? base.selectedMonth
      : (monthCounts.has(activeYm) ? activeYm : months[0]);

    monSel.innerHTML = '';
    months.forEach((ym) => {
      const lbl = ym === 'other' ? `Tarihsiz (${monthCounts.get(ym)})` : `${fmtMonthTR(ym)} (${monthCounts.get(ym)})`;
      monSel.add(new Option(lbl, ym, false, ym === selYm));
    });

    const visible = offers
      .map((o, idx) => ({ o, idx }))
      .filter(({ o }) => (o.date ? o.date.slice(0, 7) : 'other') === selYm);

    offSel.innerHTML = '';
    visible.forEach(({ o, idx }) => {
      const isSel = o.date === base.date && Number(o.price) === Number(base.price);
      const lbl = `${o.date ? fmtDateTR(o.date) : 'Tarihsiz'} · ${fmtMoney(o.price, o.currency)}`;
      offSel.add(new Option(lbl, String(idx), false, isSel));
    });
  }

  function renderAllSummaries() {
    const base = appState.firms[0];
    const cur = base.currency || appState.currency || 'TRY';
    const basePrice = hasValidQuote(base) ? Number(base.price) : null;

    // Update Malitur collapsible header (firm-0)
    const mOffersCount = Array.isArray(base.offers) ? base.offers.length : 0;
    const baseSub = qFirm(0, '[data-role="summarySub"]');
    const baseRight = qFirm(0, '[data-role="summaryRight"]');
    if (baseSub) {
      baseSub.textContent = base.title || 'Henüz tur seçilmedi — yukarıdan arayın veya tıklayıp link yapıştırın';
    }
    if (baseRight) {
      baseRight.innerHTML = `
        ${base.date ? `<span class="muted" style="margin:0">${fmtDateTR(base.date)}</span>` : ''}
        ${basePrice ? `<strong style="color:#991b1b">${fmtMoney(basePrice, cur)}</strong>` : ''}
        ${mOffersCount > 1 ? `<span class="badge badge-muted">${mOffersCount} dönem</span>` : ''}
        <span class="badge badge-brand">Düzenle</span>
      `;
    }

    // Pinned Malitur reference strip right above the 5 competitors
    const refStrip = $('maliturRefStrip');
    if (refStrip) {
      refStrip.innerHTML = `
        <div class="malitur-ref-left">
          ${firmTagHtml(0)}
          <div>
            <div style="font-weight:700;font-size:13.5px">${escapeHtml(base.title || 'Malitur turu bekleniyor')}</div>
            <div class="firm-sub">${[base.duration, base.transport, base.departureCity, mOffersCount > 1 ? `${mOffersCount} dönem` : ''].filter(Boolean).join(' · ') || 'malitur.com'}</div>
          </div>
        </div>
        <div class="malitur-ref-right">
          ${base.date ? `<span class="muted" style="margin:0">${fmtDateTR(base.date)}</span>` : ''}
          ${basePrice ? `<strong style="font-size:15.5px;color:#991b1b">${fmtMoney(basePrice, cur)}</strong>` : '<span class="muted">Fiyat bekleniyor</span>'}
          <span class="badge badge-brand">REFERANS</span>
        </div>
      `;
    }

    for (let i = 1; i < appState.firms.length; i++) {
      const f = appState.firms[i];
      const st = getFirmStatus(f);
      const dd = dayDiffInfo(f.date, base.date);
      qFirm(i, '[data-role="summarySub"]').textContent =
        f.title || (f.candidates.length ? `${f.candidates.length} aday bulundu` : f.domain);

      const diffObj = computeDiff(f);
      let diffHtml = '';
      if (diffObj && diffObj !== 'currency_mismatch') {
        const cls = diffObj.diff < 0 ? 'diff-good' : (diffObj.diff > 0 ? 'diff-bad' : 'diff-neutral');
        diffHtml = `<span class="diff-pill ${cls}">${diffObj.diff > 0 ? '+' : ''}${fmtMoney(diffObj.diff, cur)}</span>`;
      }
      qFirm(i, '[data-role="summaryRight"]').innerHTML = `
        ${f.date ? `<span class="muted" style="margin:0">${fmtDateTR(f.date)}</span>` : ''}
        ${dd.days !== null ? `<span class="badge badge-${dd.tone}">${escapeHtml(dd.label)}</span>` : ''}
        ${hasValidQuote(f) ? `<strong>${fmtMoney(f.price, f.currency || cur)}</strong>` : ''}
        ${diffHtml}
        <span class="badge badge-${st.tone}">${escapeHtml(st.text)}</span>
      `;
    }

    // KPIs
    const sameCurRivals = appState.firms
      .slice(1)
      .filter((f) => hasValidQuote(f) && (f.currency || cur) === cur)
      .map((f) => ({ name: f.name, price: Number(f.price) }));

    $('kpiBasePrice').textContent = basePrice ? fmtMoney(basePrice, cur) : '—';
    $('kpiBaseSub').textContent = base.title
      ? `${base.date ? fmtDateTR(base.date) + ' · ' : ''}${base.title.slice(0, 40)}`
      : 'Referans tur okunmayı bekliyor';

    if (sameCurRivals.length) {
      const minR = sameCurRivals.reduce((a, b) => (a.price <= b.price ? a : b));
      const avg = sameCurRivals.reduce((acc, r) => acc + r.price, 0) / sameCurRivals.length;
      $('kpiMinRival').textContent = fmtMoney(minR.price, cur);
      $('kpiMinRivalSub').textContent = minR.name;
      $('kpiAvgRival').textContent = fmtMoney(avg, cur);
      $('kpiAvgRivalSub').textContent = `${sameCurRivals.length} rakip ortalaması`;

      const posCard = $('kpiPosCard');
      posCard.classList.remove('is-good', 'is-bad');
      if (basePrice) {
        const diffAvg = basePrice - avg;
        const pctAvg = (diffAvg / avg) * 100;
        const sign = diffAvg > 0 ? '+' : '';
        $('kpiPosition').textContent = `${sign}${pctAvg.toFixed(1)}%`;
        if (diffAvg < 0) {
          posCard.classList.add('is-good');
          $('kpiPositionSub').textContent = `Ortalamadan ${fmtMoney(Math.abs(diffAvg), cur)} daha ucuz`;
        } else if (diffAvg > 0) {
          posCard.classList.add('is-bad');
          $('kpiPositionSub').textContent = `Ortalamadan ${fmtMoney(diffAvg, cur)} daha pahalı`;
        } else {
          $('kpiPositionSub').textContent = 'Rakip ortalamasıyla eşit';
        }
      } else {
        $('kpiPosition').textContent = '—';
        $('kpiPositionSub').textContent = 'Malitur fiyatı girilmedi';
      }
    } else {
      $('kpiMinRival').textContent = '—';
      $('kpiMinRivalSub').textContent = 'Rakip fiyatı bekleniyor';
      $('kpiAvgRival').textContent = '—';
      $('kpiAvgRivalSub').textContent = '0 rakip karşılaştırıldı';
      $('kpiPosCard').classList.remove('is-good', 'is-bad');
      $('kpiPosition').textContent = '—';
      $('kpiPositionSub').textContent = 'Fark = Malitur − Rakip';
    }

    // Horizontal Bar Chart (each firm rendered in its own signature brand color)
    const chartItems = appState.firms
      .filter((f) => hasValidQuote(f) && (f.currency || cur) === cur)
      .map((f) => ({ index: f.index, name: f.name, price: Number(f.price) }));
    const chartEl = $('priceChart');
    if (chartItems.length >= 2) {
      const maxP = Math.max(...chartItems.map((x) => x.price));
      chartEl.innerHTML = chartItems
        .map((item) => {
          const widthPct = Math.max(8, Math.round((item.price / maxP) * 100));
          return `
            <div class="chart-row" style="${firmCssVars(item.index)}">
              <div class="chart-name"><span class="firm-dot"></span>${escapeHtml(item.name)}</div>
              <div class="chart-track"><div class="chart-fill" style="width:${widthPct}%"></div></div>
              <div class="chart-val">${fmtMoney(item.price, cur)}</div>
            </div>
          `;
        })
        .join('');
    } else {
      chartEl.innerHTML = '';
    }

    // Main Summary Table (clean 6-column layout)
    $('summaryBody').innerHTML = appState.firms
      .map((f) => {
        const st = getFirmStatus(f);
        const dd = f.index === 0 ? { label: 'Referans', tone: 'brand' } : dayDiffInfo(f.date, base.date);
        const diffObj = computeDiff(f);
        let diffCell = '<span class="muted">—</span>';
        if (f.index === 0) {
          diffCell = '<span class="badge badge-brand">Referans</span>';
        } else if (diffObj === 'currency_mismatch') {
          diffCell = '<span class="badge badge-warn">Farklı birim</span>';
        } else if (diffObj) {
          const cls = diffObj.diff < 0 ? 'diff-good' : (diffObj.diff > 0 ? 'diff-bad' : 'diff-neutral');
          const sign = diffObj.diff > 0 ? '+' : '';
          diffCell = `
            <div class="diff-cell-stack">
              <span class="diff-pill ${cls}">${sign}${fmtMoney(diffObj.diff, cur)}</span>
              <span class="diff-pct-sub">${sign}${diffObj.pct.toFixed(1)}%</span>
            </div>
          `;
        }
        const dateStack = f.date
          ? `<div class="date-cell-stack"><strong>${fmtDateTR(f.date)}</strong>${f.index > 0 && dd.days !== null ? `<span class="date-cell-sub">${escapeHtml(dd.label)}</span>` : ''}</div>`
          : '<span class="muted">—</span>';
        return `
          <tr class="${f.index === 0 ? 'row-base' : ''}">
            <td>${firmTagHtml(f.index)}</td>
            <td class="tour-cell" title="${escapeHtml(f.title)}">${escapeHtml(f.title || '—')}</td>
            <td>${dateStack}</td>
            <td class="num"><strong>${hasValidQuote(f) ? fmtMoney(f.price, f.currency || cur) : '—'}</strong></td>
            <td class="num">${diffCell}</td>
            <td><span class="badge badge-${st.tone}">${escapeHtml(st.text)}</span></td>
          </tr>
        `;
      })
      .join('');

    syncQuickBaseBar();
    renderBaseChips();
    renderPeriodAnalysis();
  }

  // ---------- Scraping Actions ----------

  async function readFirm(i, usePaste = false, preloaded = null) {
    const f = appState.firms[i];
    const url = f.url.trim();
    const rawText = usePaste ? f.pasteText.trim() : '';

    if (usePaste && !rawText) {
      setFirmStatus(i, 'Önce resmi sayfadan kopyaladığınız metni yapıştırın.', 'warn');
      return false;
    }
    if (!usePaste && !isOfficialUrl(i, url)) {
      setFirmStatus(i, `${f.name} için geçerli bir resmi HTTPS tur linki girin.`, 'error');
      return false;
    }

    const myRun = ++f.runId;
    const btn = qFirm(i, '[data-act="read"]');
    btn.disabled = true;
    clearFirmQuoteData(i, true, true);
    setFirmStatus(i, usePaste ? 'Yapıştırılan metin işleniyor…' : 'Resmi tur sayfası okunuyor…', '');
    renderAllSummaries();

    try {
      const data =
        preloaded ||
        (await (
          await api('/api/read', {
            method: 'POST',
            body: {
              site: i,
              url,
              text: rawText,
              targetDate: i > 0 ? appState.firms[0].date : '',
              targetCurrency: i > 0 ? appState.firms[0].currency : '',
            },
          })
        ).json());

      if (f.runId !== myRun) return false;

      if (data.error) {
        f.blocked = Boolean(data.blocked);
        setFirmStatus(i, data.error, data.blocked ? 'warn' : 'error');
        if (data.blocked) qFirm(i, '[data-role="pastePanel"]').open = true;
        renderAllSummaries();
        scheduleDraftSave();
        return false;
      }

      f.blocked = false;
      f.title = data.title || f.title;
      f.date = data.date || '';
      f.price = data.price || '';
      f.currency = data.currency || appState.currency || 'TRY';
      f.priceBasis = data.priceBasis || '';
      f.quoteEvidence = data.quoteEvidence || '';
      f.offers = Array.isArray(data.offers) ? data.offers : [];
      f.duration = data.duration || '';
      f.transport = data.transport || '';
      f.departureCity = data.departureCity || '';
      f.includes = data.includes || '';
      f.extras = data.extras || '';
      f.notes = data.itinerary || f.notes || '';
      f.evidence = data.evidence || '';
      f.body = data.body || '';
      f.checkedAt = new Date().toLocaleString('tr-TR');
      f.autoQuote = Number(f.price) > 0;
      f.checked = false;

      if (i === 0) {
        appState.currency = f.currency;
        $('globalCurrency').value = f.currency;
        if (f.currency === 'EUR' || f.currency === 'USD') {
          applyScope('abroad', false);
        }
        if (f.title) {
          appState.name = f.title;
          $('analysisName').value = f.title;
        }
        if (data.keywords && (!appState.terms.trim() || appState.terms === appState.termsAuto)) {
          appState.terms = data.keywords;
          appState.termsAuto = data.keywords;
          $('searchTerms').value = data.keywords;
        }
      }

      const offerNote = f.offers.length > 1 ? ` (${f.offers.length} dönem yakalandı)` : '';
      if (f.price && f.date) {
        setFirmStatus(i, `Tarih ve kişi başı fiyat kaynaktan okundu${offerNote}.`, 'good');
      } else if (f.price) {
        setFirmStatus(i, `Fiyat okundu ancak hareket tarihi netleşmedi; tarihi kontrol edin${offerNote}.`, 'warn');
      } else {
        setFirmStatus(i, 'Sayfa okundu fakat kişi başı fiyat ayrıştırılamadı. Kaynağı açıp metin yapıştırabilirsiniz.', 'warn');
      }

      syncFirmInputsFromState(i);
      renderAllSummaries();
      scheduleDraftSave();
      return Boolean(f.price);
    } catch (err) {
      if (f.runId === myRun) {
        setFirmStatus(i, err.message || 'Okuma tamamlanamadı.', 'error');
        renderAllSummaries();
      }
      return false;
    } finally {
      btn.disabled = false;
    }
  }

  function explicitDepartureCity(text) {
    const f = foldForMatch(text);
    const cities = [
      ['istanbul', 'İstanbul'], ['ankara', 'Ankara'], ['izmir', 'İzmir'],
      ['antalya', 'Antalya'], ['bursa', 'Bursa'], ['adana', 'Adana'],
      ['trabzon', 'Trabzon'], ['gaziantep', 'Gaziantep'], ['kayseri', 'Kayseri'],
      ['konya', 'Konya'], ['eskisehir', 'Eskişehir'], ['esekisehir', 'Eskişehir'],
      ['samsun', 'Samsun'], ['mersin', 'Mersin'],
    ];
    for (const [slug, name] of cities) {
      if (new RegExp(`\\b${slug}[\\s\\-_]*(?:cikisli|hareketli|kalkisli)`).test(f)) return name;
    }
    return '';
  }

  function matchesRequiredDeparture(requiredCity, url, title, depCity) {
    if (!requiredCity) return true;
    const reqFold = foldForMatch(requiredCity);
    const found = explicitDepartureCity(`${url} ${title}`) || depCity || '';
    if (!found) return true; // Generic/untagged tours (usually Istanbul) allowed unless explicitly another city
    return foldForMatch(found) === reqFold;
  }

  async function searchAndReadCompetitor(i, forceFresh = false) {
    const f = appState.firms[i];
    const words = $('searchTerms').value.trim();

    if (!forceFresh && f.url && isOfficialUrl(i, f.url) && (!words || urlMatchesQuery(f.url, words))) {
      await readFirm(i, false);
      return;
    }

    if (!words) {
      setFirmStatus(i, 'Önce aranacak destinasyon kelimelerini yazın.', 'warn');
      return;
    }

    const myRun = ++f.runId;
    clearFirmQuoteData(i, false, false);
    setFirmStatus(i, `${f.name} üzerinde "${words}" turları taranıyor…`, '');
    renderAllSummaries();

    try {
      const base = appState.firms[0];
      const reqCity = base.departureCity || explicitDepartureCity(`${base.url} ${base.title}`) || 'İstanbul';
      const searchRes = await (
        await api('/api/search', {
          method: 'POST',
          body: {
            site: i,
            words,
            transport: base.transport,
            targetDate: base.date,
            extraContext: `${base.title} ${base.url}`,
            scope: appState.scope,
            departureCity: reqCity,
            duration: base.duration,
          },
        })
      ).json();

      if (f.runId !== myRun) return;

      const links = Array.isArray(searchRes.links) ? searchRes.links : [];
      f.candidates = links;
      f.blocked = Boolean(searchRes.blocked);
      syncFirmInputsFromState(i);

      if (!links.length) {
        setFirmStatus(
          i,
          searchRes.blocked
            ? `${f.name} erişim kısıtlı. 'Kaynağı Aç' → '📋 Panodan Çek' kullanabilirsiniz.`
            : 'Bu program acentada satışa açık değil',
          'warn'
        );
        renderAllSummaries();
        return;
      }

      setFirmStatus(i, `${links.length} aday bulundu, ${reqCity} çıkışlı en uygun tur okunuyor…`, '');
      const attempts = await Promise.all(
        links.slice(0, 4).map(async (candUrl) => {
          try {
            const r = await api('/api/read', {
              method: 'POST',
              body: { site: i, url: candUrl, targetDate: base.date, targetCurrency: base.currency },
            });
            return { url: candUrl, data: await r.json() };
          } catch {
            return { url: candUrl, data: null };
          }
        })
      );

      if (f.runId !== myRun) return;

      // Reject candidates whose title/departure city explicitly belongs to a different city (e.g. Eskişehir/Ankara/Bursa when İstanbul is required)
      const cityMatched = attempts.filter(
        (a) => a.data && !a.data.error && matchesRequiredDeparture(reqCity, a.url, a.data.title, a.data.departureCity)
      );

      if (!cityMatched.length) {
        clearFirmQuoteData(i, false, true);
        setFirmStatus(i, 'Bu program acentada satışa açık değil', 'warn');
        renderAllSummaries();
        scheduleDraftSave();
        return;
      }

      const priced = cityMatched.filter((a) => Number(a.data.price) > 0);
      if (priced.length && base.date) {
        const bTs = Date.parse(base.date);
        priced.sort((a, b) => {
          const da = a.data.date ? Math.abs(Date.parse(a.data.date) - bTs) : 9e15;
          const db = b.data.date ? Math.abs(Date.parse(b.data.date) - bTs) : 9e15;
          return da - db;
        });
      }

      const chosen = priced[0] || cityMatched[0];
      f.url = chosen.url;
      f.isAutoCandidate = true;
      await readFirm(i, false, chosen.data);
    } catch (err) {
      if (f.runId === myRun) {
        setFirmStatus(i, err.message || 'Arama sırasında hata oluştu.', 'error');
        renderAllSummaries();
      }
    }
  }

  async function handleMaliturAction() {
    const raw = appState.firms[0].url.trim();
    if (!raw) {
      const kw = $('searchTerms').value.trim();
      if (kw) {
        await searchAndReadMalitur(kw);
      } else {
        setFirmStatus(0, 'Bir Malitur linki yapıştırın veya "kapadokya", "gap", "italya" gibi tur adı yazın.', 'warn');
      }
      return;
    }
    if (isOfficialUrl(0, raw)) {
      await readFirm(0, false);
    } else if (/^https?:\/\//i.test(raw)) {
      setFirmStatus(0, 'Malitur için resmi https://www.malitur.com/… bağlantısı girin veya doğrudan tur adı yazın.', 'error');
    } else {
      await searchAndReadMalitur(raw);
    }
  }

  async function searchAndReadMalitur(query) {
    const q = (query || '').trim();
    if (!q) return false;
    const f = appState.firms[0];
    const myRun = ++f.runId;
    const btn = qFirm(0, '[data-act="read"]');
    btn.disabled = true;

    // Lock user's clean destination keyword and clear stale non-matching competitor results
    appState.terms = q;
    appState.termsAuto = '';
    $('searchTerms').value = q;
    clearFirmQuoteData(0, true, false);
    for (let ci = 1; ci < appState.firms.length; ci++) {
      if (appState.firms[ci].url && !urlMatchesQuery(appState.firms[ci].url, q)) {
        clearFirmQuoteData(ci, false, false);
      }
    }
    setFirmStatus(0, `Malitur.com üzerinde "${q}" turları aranıyor…`, '');
    renderAllSummaries();

    try {
      const searchRes = await (
        await api('/api/search', {
          method: 'POST',
          body: { site: 0, words: q, scope: appState.scope },
        })
      ).json();

      if (f.runId !== myRun) return false;
      const links = Array.isArray(searchRes.links) ? searchRes.links : [];
      f.candidates = links;

      if (!links.length) {
        syncFirmInputsFromState(0);
        setFirmStatus(0, `Malitur.com'da "${q}" için tur bulunamadı. Farklı kelime deneyebilir veya resmi linki yapıştırabilirsiniz.`, 'warn');
        return false;
      }

      // Prefer standard tour URL (avoid "genclik" / "ozel" if a standard tour exists)
      const standardFirst = links.find((u) => !/(?:genclik|ozel|somestir|bayram|yilbasi)/i.test(u)) || links[0];
      f.url = standardFirst;
      syncFirmInputsFromState(0);
      toast(`Malitur'da ${links.length} tur bulundu; seçili tur okunuyor…`, 'good');
      return await readFirm(0, false);
    } catch (err) {
      if (f.runId === myRun) setFirmStatus(0, err.message || 'Malitur araması başarısız oldu.', 'error');
      return false;
    } finally {
      btn.disabled = false;
    }
  }

  async function runSearchAll() {
    const btn = $('btnSearchAll');
    btn.disabled = true;
    const progWrap = $('searchProgress');
    const progFill = $('progressFill');
    const progText = $('progressText');
    progWrap.hidden = false;
    progFill.style.width = '5%';
    progText.textContent = 'Malitur ve 5 rakip taranıyor…';

    try {
      const base = appState.firms[0];
      const words = $('searchTerms').value.trim();

      if (!isOfficialUrl(0, base.url)) {
        const maliturQuery = (!/^https?:\/\//i.test(base.url) && base.url) ? base.url : words;
        if (maliturQuery) {
          progText.textContent = `Malitur'da "${maliturQuery}" turu bulunuyor…`;
          await searchAndReadMalitur(maliturQuery);
        }
      } else if (words && !urlMatchesQuery(base.url, words)) {
        progText.textContent = `Malitur'da "${words}" turu bulunuyor…`;
        await searchAndReadMalitur(words);
      } else if (!hasValidQuote(base)) {
        await readFirm(0, false);
      }

      let done = 0;
      await Promise.all(
        [1, 2, 3, 4, 5].map(async (siteIdx) => {
          try {
            const rival = appState.firms[siteIdx];
            const needsFresh = !rival.url || !urlMatchesQuery(rival.url, words) || !rival.checked;
            await searchAndReadCompetitor(siteIdx, needsFresh);
          } finally {
            done++;
            progFill.style.width = `${Math.round((done / 5) * 100)}%`;
            progText.textContent = `${done}/5 firma tamamlandı`;
          }
        })
      );
      toast('Malitur ve 5 rakip firma taraması tamamlandı.', 'good');
    } finally {
      btn.disabled = false;
      setTimeout(() => { progWrap.hidden = true; }, 2200);
    }
  }

  // ---------- History Management ----------

  async function refreshHistoryList() {
    try {
      const res = await (await api('/api/history')).json();
      historyCache = Array.isArray(res.items) ? res.items : [];
      $('historyCount').textContent = String(historyCache.length);
      renderHistoryDrawer();
    } catch {}
  }

  function renderHistoryDrawer() {
    const q = ($('historyFilter').value || '').toLocaleLowerCase('tr-TR').trim();
    const list = $('historyList');
    const items = historyCache.filter((it) => {
      if (historyScopeFilter !== 'all' && (it.scope || 'domestic') !== historyScopeFilter) return false;
      if (!q) return true;
      return (it.name || '').toLocaleLowerCase('tr-TR').includes(q) || (it.terms || '').toLocaleLowerCase('tr-TR').includes(q);
    });
    if (!items.length) {
      list.innerHTML = '<p class="muted">Bu filtrede kayıtlı analiz yok. Üstteki "Kaydet" düğmesiyle çalışmalarınızı saklayabilirsiniz.</p>';
      return;
    }
    list.innerHTML = items
      .map((it) => {
        const scBadge = it.scope === 'abroad' ? '<span class="badge badge-brand">✈️ Yurtdışı</span>' : '<span class="badge badge-good">🇹🇷 Yurtiçi</span>';
        return `
          <div class="history-item">
            <div class="history-item-title">${scBadge} <span>${escapeHtml(it.name)}</span></div>
            <div class="history-item-meta">
              <span>${it.baseDate ? fmtDateTR(it.baseDate) : 'Tarihsiz'}</span>
              <span>·</span>
              <span>${it.basePrice ? fmtMoney(it.basePrice, it.currency) : 'Fiyatsız'}</span>
              <span>·</span>
              <span>${it.rivalCount} rakip</span>
              <span>·</span>
              <span>${it.savedAt ? new Date(it.savedAt).toLocaleString('tr-TR') : ''}</span>
            </div>
            <div class="history-item-actions">
              <button type="button" class="btn btn-soft btn-sm" data-load-id="${escapeHtml(it.id)}">Yükle</button>
              <button type="button" class="btn btn-danger-outline btn-sm" data-del-id="${escapeHtml(it.id)}">Sil</button>
            </div>
          </div>
        `;
      })
      .join('');

    list.querySelectorAll('[data-load-id]').forEach((btn) => btn.addEventListener('click', () => loadHistoryItem(btn.dataset.loadId)));
    list.querySelectorAll('[data-del-id]').forEach((btn) => btn.addEventListener('click', () => deleteHistoryItem(btn.dataset.delId)));
  }

  function applyLoadedState(saved) {
    if (!saved || typeof saved !== 'object') return;
    appState.id = saved.id || '';
    appState.name = saved.name || '';
    appState.scope = saved.scope === 'abroad' ? 'abroad' : 'domestic';
    appState.currency = saved.currency || (appState.scope === 'abroad' ? 'EUR' : 'TRY');
    appState.terms = saved.terms || '';
    appState.termsAuto = '';

    $('analysisName').value = appState.name;
    $('globalCurrency').value = appState.currency;
    $('searchTerms').value = appState.terms;

    const savedFirms = Array.isArray(saved.firms) ? saved.firms : [];
    appState.firms = FIRMS.map((meta, idx) => {
      const src = savedFirms[idx] || {};
      return Object.assign(emptyFirmState(meta, appState.currency), src, {
        index: meta.index,
        id: meta.id,
        name: meta.name,
        domain: meta.domain,
        runId: 0,
      });
    });

    applyScope(appState.scope, false);
    FIRMS.forEach((_, idx) => syncFirmInputsFromState(idx));
    renderAllSummaries();
  }

  async function saveCurrentToHistory() {
    const payload = serializeState();
    if (!payload.name.trim()) {
      payload.name = appState.firms[0].title || appState.terms || 'Malitur Tur Analizi';
      appState.name = payload.name;
      $('analysisName').value = payload.name;
    }
    try {
      const res = await (await api('/api/history', { method: 'POST', body: payload })).json();
      appState.id = res.id;
      await refreshHistoryList();
      scheduleDraftSave();
      toast(`"${res.name}" geçmişe kaydedildi.`, 'good');
    } catch (err) {
      toast(err.message || 'Kaydedilemedi.', 'bad');
    }
  }

  async function loadHistoryItem(id) {
    try {
      const res = await (await api('/api/history/' + encodeURIComponent(id))).json();
      if (res.item) {
        applyLoadedState(res.item);
        closeHistoryDrawer();
        scheduleDraftSave();
        toast(`"${res.item.name}" yüklendi.`, 'good');
      }
    } catch (err) {
      toast(err.message || 'Analiz yüklenemedi.', 'bad');
    }
  }

  async function deleteHistoryItem(id) {
    if (!confirm('Bu kayıtlı analizi silmek istiyor musunuz?')) return;
    try {
      await api('/api/history/' + encodeURIComponent(id), { method: 'DELETE' });
      if (appState.id === id) appState.id = '';
      await refreshHistoryList();
      toast('Kayıt silindi.');
    } catch (err) {
      toast(err.message || 'Silinemedi.', 'bad');
    }
  }

  function openHistoryDrawer() {
    $('historyOverlay').hidden = false;
    $('historyDrawer').hidden = false;
    refreshHistoryList();
  }

  function closeHistoryDrawer() {
    $('historyOverlay').hidden = true;
    $('historyDrawer').hidden = true;
  }

  // ---------- Mobile Tabs & 4G/5G Tunnel Modal ----------

  let activeMobileTab = 'malitur';

  function setMobileTab(tabName) {
    activeMobileTab = tabName || 'malitur';
    document.querySelectorAll('[data-mtab]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.mtab === activeMobileTab);
    });
    document.querySelectorAll('[data-mgroup]').forEach((sec) => {
      const groups = (sec.dataset.mgroup || '').split(/\s+/);
      sec.classList.toggle('is-mvisible', groups.includes(activeMobileTab));
    });
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function renderTunnelState(t) {
    const active = Boolean(t && t.active && t.url);
    $('tunnelBadge').textContent = active ? (t.provider || 'Canlı') : 'Kapalı';
    $('tunnelBadge').className = 'badge ' + (active ? 'badge-good' : 'badge-muted');
    $('tunnelUrlRow').hidden = !active;
    $('tunnelQrBox').hidden = !active;
    $('btnStartTunnel').hidden = active;
    $('btnStopTunnel').hidden = !active;
    if (active) {
      $('tunnelUrlInput').value = t.url;
      $('tunnelQrBox').innerHTML = t.qrSvg || '';
      $('tunnelSub').textContent = 'Canlı 4G/5G HTTPS adresi hazır! Telefon kamerasıyla QR kodu okutabilirsiniz.';
    } else {
      $('tunnelSub').textContent = (t && t.error) || 'Ofis/ev dışındayken 4G/5G ile erişmek için tek tıkla güvenli HTTPS tünel başlatın.';
    }
  }

  async function openMobileModal() {
    $('mobileOverlay').hidden = false;
    $('mobileModal').hidden = false;
    $('mobileQrBox').textContent = 'QR kod hazırlanıyor…';
    try {
      const info = await (await api('/api/mobile-info')).json();
      $('mobileQrBox').innerHTML = info.qrSvg || '';
      $('mobileUrlInput').value = info.url || '';
      if ($('cloudQrBox')) {
        $('cloudQrBox').innerHTML = info.cloudQrSvg || info.qrSvg || '';
        $('cloudUrlInput').value = info.cloudUrl || info.url || 'https://malitur-tur-analizi.onrender.com';
      }
      renderTunnelState(info.tunnel || {});
      if (info.isCloud) {
        if ($('localTunnelBlock')) $('localTunnelBlock').hidden = true;
        $('btnStopTunnel').hidden = true;
        $('btnStartTunnel').hidden = true;
      }
    } catch (err) {
      $('mobileQrBox').textContent = 'Mobil bilgi alınamadı: ' + (err.message || '');
    }
  }

  async function startRemoteTunnel() {
    const btn = $('btnStartTunnel');
    btn.disabled = true;
    $('tunnelBadge').textContent = 'Bağlanıyor…';
    $('tunnelSub').textContent = 'Güvenli HTTPS tüneli açılıyor (5–15 sn sürebilir)…';
    try {
      const res = await (await api('/api/tunnel/start', { method: 'POST', body: {} })).json();
      renderTunnelState(res);
      if (res.active) toast('4G / 5G uzaktan erişim başlatıldı!', 'good');
      else toast(res.error || 'Tünel başlatılamadı.', 'bad');
    } catch (err) {
      toast(err.message || 'Tünel hatası.', 'bad');
      renderTunnelState({ active: false, error: err.message });
    } finally {
      btn.disabled = false;
    }
  }

  async function stopRemoteTunnel() {
    try {
      const res = await (await api('/api/tunnel/stop', { method: 'POST', body: {} })).json();
      renderTunnelState(res);
      toast('Uzaktan erişim tüneli durduruldu.');
    } catch {}
  }

  function closeMobileModal() {
    $('mobileOverlay').hidden = true;
    $('mobileModal').hidden = true;
  }

  function resetNewAnalysis() {
    if (appState.firms.some((f) => f.title || f.price)) {
      if (!confirm('Mevcut ekran temizlenip yeni bir analiz başlatılacak. Devam edilsin mi?')) return;
    }
    const cur = appState.scope === 'abroad' ? 'EUR' : 'TRY';
    appState = {
      id: '',
      name: '',
      scope: appState.scope,
      currency: cur,
      terms: '',
      termsAuto: '',
      firms: FIRMS.map((f) => emptyFirmState(f, cur)),
    };
    $('analysisName').value = '';
    $('globalCurrency').value = cur;
    $('searchTerms').value = '';
    FIRMS.forEach((_, idx) => syncFirmInputsFromState(idx));
    renderAllSummaries();
    scheduleDraftSave();
    toast('Yeni analiz ekranı hazırlandı.');
  }

  // ---------- Excel Export ----------

  async function downloadExcel() {
    const base = appState.firms[0];
    if (!hasValidQuote(base)) {
      toast('Excel raporu için önce Malitur kişi başı fiyatını girin veya okuyun.', 'bad');
      qFirm(0, '[data-k="url"]').focus();
      return;
    }
    const btn = $('btnExcel');
    btn.disabled = true;
    try {
      const payload = serializeState();
      const resp = await api('/api/excel', { method: 'POST', body: payload });
      const blob = await resp.blob();
      const a = document.createElement('a');
      const scopeTag = appState.scope === 'abroad' ? 'Yurtdisi' : 'Yurtici';
      const slug = (payload.name || base.title || 'Tur')
        .replace(/[^\p{L}\d]+/gu, '_')
        .replace(/^_+|_+$/g, '')
        .slice(0, 55);
      a.href = URL.createObjectURL(blob);
      a.download = `Malitur_${scopeTag}_${slug || 'Tur'}_Analiz.xlsx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      toast('4 sayfalı profesyonel Excel raporu indirildi.', 'good');
    } catch (err) {
      toast(err.message || 'Excel oluşturulamadı.', 'bad');
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- Init ----------

  async function init() {
    FIRMS.forEach((_, idx) => buildFirmForm(idx));

    // Scope buttons
    $('scopeDomestic').addEventListener('click', () => { applyScope('domestic', true); scheduleDraftSave(); });
    $('scopeAbroad').addEventListener('click', () => { applyScope('abroad', true); scheduleDraftSave(); });

    // Period matrix / monthly / spread sub-tabs
    document.querySelectorAll('[data-ptab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-ptab]').forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        activePeriodTab = btn.dataset.ptab;
        $('periodMatrixPane').hidden = activePeriodTab !== 'matrix';
        $('periodMonthlyPane').hidden = activePeriodTab !== 'monthly';
        $('periodSpreadPane').hidden = activePeriodTab !== 'spread';
        renderPeriodAnalysis();
      });
    });

    // History scope filter tabs
    document.querySelectorAll('[data-hscope]').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-hscope]').forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        historyScopeFilter = btn.dataset.hscope;
        renderHistoryDrawer();
      });
    });

    $('analysisName').addEventListener('input', (e) => { appState.name = e.target.value; scheduleDraftSave(); });
    $('globalCurrency').addEventListener('change', (e) => {
      appState.currency = e.target.value;
      appState.firms[0].currency = e.target.value;
      qFirm(0, '[data-k="currency"]').value = e.target.value;
      renderAllSummaries();
      scheduleDraftSave();
    });
    $('searchTerms').addEventListener('input', (e) => { appState.terms = e.target.value; scheduleDraftSave(); });
    $('searchTerms').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        runSearchAll();
      }
    });

    $('btnSearchAll').addEventListener('click', runSearchAll);

    // Quick Tour / Month / Date selectors inside the main comparison card
    if ($('quickBaseTour')) {
      $('quickBaseTour').addEventListener('change', (e) => {
        const chosen = e.target.value;
        if (!chosen) return;
        appState.firms[0].url = chosen;
        qFirm(0, '[data-k="url"]').value = chosen;
        maybeAutoFillTermsFromUrl(chosen);
        readFirm(0, false);
      });
    }
    if ($('quickBaseMonth')) {
      $('quickBaseMonth').addEventListener('change', (e) => {
        const ym = e.target.value;
        const base = appState.firms[0];
        base.selectedMonth = ym;
        selectedPeriodMonth = ym;
        const idx = (base.offers || []).findIndex((o) => (o.date ? o.date.slice(0, 7) : 'other') === ym);
        if (idx >= 0) {
          selectFirmOfferByIndex(0, idx);
        } else {
          renderFirmPeriods(0);
          renderAllSummaries();
        }
      });
    }
    if ($('quickBaseOffer')) {
      $('quickBaseOffer').addEventListener('change', (e) => {
        selectFirmOfferByIndex(0, Number(e.target.value));
      });
    }
    $('btnSave').addEventListener('click', saveCurrentToHistory);
    $('btnNew').addEventListener('click', resetNewAnalysis);
    $('btnExcel').addEventListener('click', downloadExcel);
    $('btnHistory').addEventListener('click', openHistoryDrawer);
    $('btnCloseHistory').addEventListener('click', closeHistoryDrawer);
    $('historyOverlay').addEventListener('click', closeHistoryDrawer);
    $('historyFilter').addEventListener('input', renderHistoryDrawer);

    // Mobile modal + tunnel + bottom tab navigation
    if (new URLSearchParams(location.search).get('mobile') === '1') {
      document.body.classList.add('is-mobile-mode');
    }
    setMobileTab('malitur');

    $('btnMobile').addEventListener('click', openMobileModal);
    $('btnCloseMobile').addEventListener('click', closeMobileModal);
    $('mobileOverlay').addEventListener('click', closeMobileModal);
    $('btnStartTunnel').addEventListener('click', startRemoteTunnel);
    $('btnStopTunnel').addEventListener('click', stopRemoteTunnel);

    async function copyInputVal(id, msgText) {
      const val = $(id).value;
      if (!val) return;
      try {
        await navigator.clipboard.writeText(val);
      } catch {
        $(id).select();
        document.execCommand('copy');
      }
      toast(msgText, 'good');
    }
    $('btnCopyMobileUrl').addEventListener('click', () => copyInputVal('mobileUrlInput', 'Wi-Fi adresi kopyalandı.'));
    $('btnCopyTunnelUrl').addEventListener('click', () => copyInputVal('tunnelUrlInput', '4G/5G HTTPS adresi kopyalandı.'));
    if ($('btnCopyCloudUrl')) {
      $('btnCopyCloudUrl').addEventListener('click', () => copyInputVal('cloudUrlInput', '7/24 bulut adresi kopyalandı.'));
    }

    document.querySelectorAll('[data-mtab]').forEach((btn) => {
      btn.addEventListener('click', () => setMobileTab(btn.dataset.mtab));
    });

    $('mToolExcel').addEventListener('click', downloadExcel);
    $('mToolSave').addEventListener('click', saveCurrentToHistory);
    $('mToolHistory').addEventListener('click', openHistoryDrawer);
    $('mToolMobile').addEventListener('click', openMobileModal);
    $('mToolNew').addEventListener('click', resetNewAnalysis);

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        if (!$('historyDrawer').hidden) closeHistoryDrawer();
        if (!$('mobileModal').hidden) closeMobileModal();
      }
    });

    // Restore draft
    let loaded = null;
    try {
      const res = await (await api('/api/draft')).json();
      if (res && res.draft) loaded = res.draft;
    } catch {}
    if (!loaded) {
      try {
        const raw = localStorage.getItem('malitur_analiz_draft_v22');
        if (raw) loaded = JSON.parse(raw);
      } catch {}
    }

    if (loaded) {
      applyLoadedState(loaded);
      $('draftBadge').textContent = 'Önceki çalışma geri yüklendi';
    } else {
      applyScope('abroad', true);
      appState.currency = 'TRY';
      $('globalCurrency').value = 'TRY';
      appState.firms[0].currency = 'TRY';
      appState.firms[0].url = 'https://www.malitur.com/ucakli-batum-tiflis-turu-3-gece-otel-konaklamali-istanbul-cikisli';
      maybeAutoFillTermsFromUrl(appState.firms[0].url);
      FIRMS.forEach((_, idx) => syncFirmInputsFromState(idx));
      renderAllSummaries();
    }

    await refreshHistoryList();
  }

  init();
})();
