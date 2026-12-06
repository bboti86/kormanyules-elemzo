/* ==========================================================================
   Kormányülés-elemző (2010–2012) – Vanilla JS Interaktivitás
   ========================================================================== */

(function () {
  'use strict';

  function stripAccents(str) {
    return (str || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  /* ------------------------------------------------------------------------
     1. Olvasási folyamatjelző és aktív fejezet követése
     ------------------------------------------------------------------------ */
  const progressBar = document.getElementById('reading-progress-bar');
  const navLinks = Array.from(document.querySelectorAll('.nav-link'));
  const sections = navLinks
    .map((link) => document.querySelector(link.getAttribute('href')))
    .filter(Boolean);

  function updateScrollState() {
    const scrollTop = window.scrollY || document.documentElement.scrollTop;
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    const pct = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
    if (progressBar) {
      progressBar.style.width = pct.toFixed(1) + '%';
    }

    let currentId = '';
    const offset = scrollTop + 140;
    for (const sec of sections) {
      if (sec.offsetTop <= offset) {
        currentId = '#' + sec.id;
      }
    }
    for (const link of navLinks) {
      link.classList.toggle('active', link.getAttribute('href') === currentId);
    }
  }

  window.addEventListener('scroll', updateScrollState, { passive: true });
  updateScrollState();

  /* ------------------------------------------------------------------------
     2. Kormánytag nézetváltó (Mindkettő / Csak egyéni / Összes)
     ------------------------------------------------------------------------ */
  const soloCard = document.getElementById('fig-card-member-solo');
  const allCard = document.getElementById('fig-card-member-all');
  const segButtons = Array.from(document.querySelectorAll('[data-member-view]'));

  segButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const mode = btn.getAttribute('data-member-view');
      segButtons.forEach((b) => b.classList.toggle('active', b === btn));
      if (soloCard && allCard) {
        soloCard.classList.toggle('hidden-panel', mode === 'all');
        allCard.classList.toggle('hidden-panel', mode === 'solo');
      }
    });
  });

  /* ------------------------------------------------------------------------
     3. Teljes képernyős Lightbox nagyító minden diagramhoz
     ------------------------------------------------------------------------ */
  const lightbox = document.getElementById('figure-lightbox');
  const lightboxImg = document.getElementById('lightbox-img');
  const lightboxTitle = document.getElementById('lightbox-caption-title');
  const lightboxCloseBtn = document.getElementById('lightbox-close-btn');
  const lightboxBody = document.getElementById('lightbox-body-area');

  function openLightbox(src, title) {
    if (!lightbox || !lightboxImg) return;
    lightboxImg.src = src;
    if (lightboxTitle) lightboxTitle.textContent = title || 'Diagram';
    lightbox.classList.add('open');
    document.body.style.overflow = 'hidden';
  }

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove('open');
    document.body.style.overflow = '';
  }

  document.querySelectorAll('[data-zoom-src]').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      openLightbox(el.getAttribute('data-zoom-src'), el.getAttribute('data-zoom-title'));
    });
  });

  if (lightboxCloseBtn) {
    lightboxCloseBtn.addEventListener('click', closeLightbox);
  }
  if (lightboxBody) {
    lightboxBody.addEventListener('click', (e) => {
      if (e.target === lightboxBody) closeLightbox();
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && lightbox && lightbox.classList.contains('open')) {
      closeLightbox();
    }
  });

  /* ------------------------------------------------------------------------
     4. Interaktív Jegyzőkönyv-kereső (126 kormányülés)
     ------------------------------------------------------------------------ */
  const searchInput = document.getElementById('explorer-search-input');
  const yearSelect = document.getElementById('explorer-year-select');
  const ministrySelect = document.getElementById('explorer-ministry-select');
  const resetBtn = document.getElementById('explorer-reset-btn');
  const summaryEl = document.getElementById('explorer-results-summary');
  const listEl = document.getElementById('explorer-meetings-list');
  const loadMoreWrap = document.getElementById('explorer-load-more-wrap');
  const loadMoreBtn = document.getElementById('explorer-load-more-btn');
  const quickTagBtns = Array.from(document.querySelectorAll('[data-quick-query]'));

  let allMeetings = [];
  let filteredMeetings = [];
  let visibleCount = 12;

  function matchesQueryTerms(normText, orTerms) {
    if (!orTerms.length) return true;
    return orTerms.some((term) => normText.includes(term));
  }

  function applyFilters() {
    const rawQ = (searchInput ? searchInput.value : '').trim();
    const orTerms = rawQ
      ? rawQ
          .split('/')
          .map((s) => stripAccents(s.trim()))
          .filter(Boolean)
      : [];
    const yrVal = yearSelect ? yearSelect.value : 'all';
    const minVal = ministrySelect ? ministrySelect.value : 'all';

    let totalMatchedItems = 0;
    filteredMeetings = [];

    for (const m of allMeetings) {
      if (yrVal !== 'all' && String(m.year) !== yrVal) continue;

      const matchedItems = m.items.filter((it) => {
        if (minVal !== 'all' && !(it.ministries || []).includes(minVal)) {
          return false;
        }
        if (!orTerms.length) return true;
        const hay = stripAccents(
          it.title + ' ' + (it.domain || '') + ' ' + (it.decision || '') + ' ' + (it.ministries || []).join(' ')
        );
        return matchesQueryTerms(hay, orTerms);
      });

      const meetingHeaderMatch =
        orTerms.length > 0 &&
        matchesQueryTerms(stripAccents(m.date_label + ' ' + m.title), orTerms) &&
        (minVal === 'all' || (m.ministries || []).includes(minVal));

      if (orTerms.length === 0 && minVal === 'all') {
        totalMatchedItems += m.items.length;
        filteredMeetings.push({ meeting: m, itemsToShow: m.items, isFilteredSub: false });
      } else if (matchedItems.length > 0 || meetingHeaderMatch) {
        const chosen = matchedItems.length > 0 ? matchedItems : m.items;
        totalMatchedItems += chosen.length;
        filteredMeetings.push({
          meeting: m,
          itemsToShow: chosen,
          isFilteredSub: orTerms.length > 0 || minVal !== 'all',
        });
      }
    }

    if (summaryEl) {
      summaryEl.innerHTML =
        'Találat: <strong>' +
        filteredMeetings.length +
        ' kormányülés</strong> (' +
        totalMatchedItems +
        ' napirendi blokk)';
    }

    visibleCount = 12;
    renderList();
  }

  function renderList() {
    if (!listEl) return;
    if (!filteredMeetings.length) {
      listEl.innerHTML =
        '<div class="callout" style="margin:0.5rem 0;"><p>Nincs a szűrési feltételeknek megfelelő kormányülés. Próbálj meg rövidebb kulcsszót megadni vagy töröld a szűrőket.</p></div>';
      if (loadMoreWrap) loadMoreWrap.style.display = 'none';
      return;
    }

    const slice = filteredMeetings.slice(0, visibleCount);
    const htmlParts = slice.map((entry, idx) => {
      const m = entry.meeting;
      const openByDefault = idx === 0 && entry.isFilteredSub ? ' open' : '';
      const durText = m.duration_hours
        ? m.duration_hours < 1
          ? Math.round(m.duration_hours * 60) + ' perc'
          : m.duration_hours.toFixed(1).replace('.', ',') + ' óra'
        : null;
      const clockSpan =
        m.start_clock && m.end_clock ? m.start_clock + '–' + m.end_clock : null;
      const costText = m.employer_cost_huf
        ? m.employer_cost_huf >= 1000000
          ? (m.employer_cost_huf / 1000000).toFixed(2).replace('.', ',') + ' M Ft'
          : Math.round(m.employer_cost_huf / 1000) + ' eFt'
        : null;

      const itemsHtml = entry.itemsToShow
        .map((it) => {
          const minBadges = (it.ministries || [])
            .map((ms) => '<span class="mini-tag ministry-tag">' + escapeHtml(ms) + '</span>')
            .join('');
          return (
            '<li class="agenda-li">' +
            '<div class="agenda-li-title">' +
            escapeHtml(it.title) +
            '</div>' +
            '<div class="agenda-li-tags">' +
            minBadges +
            '<span class="mini-tag">' +
            escapeHtml(it.domain) +
            '</span>' +
            '<span class="mini-tag">' +
            escapeHtml(it.decision) +
            '</span>' +
            '</div>' +
            '</li>'
          );
        })
        .join('');

      const pdfLinkHtml = m.pdf_url
        ? '<a class="btn-chip" href="' +
          escapeHtml(m.pdf_url) +
          '" target="_blank" rel="noopener">Eredeti PDF (kormany.hu) ↗</a>'
        : '';

      const minAttText =
        m.ministers_present != null
          ? ' · Miniszterek: <strong>' +
            m.ministers_present +
            ' jelen</strong>' +
            (m.ministers_absent ? ' (' + m.ministers_absent + ' távol)' : ' (hiánytalan)')
          : '';

      return (
        '<div class="meeting-card' +
        openByDefault +
        '">' +
        '<button type="button" class="meeting-summary">' +
        '<div class="meeting-left">' +
        '<span class="meeting-date-badge">' +
        escapeHtml(m.date_label) +
        '</span>' +
        '<span class="meeting-title-text">' +
        escapeHtml(m.title) +
        '</span>' +
        '</div>' +
        '<div class="meeting-meta">' +
        '<span class="meta-pill">' +
        (entry.isFilteredSub
          ? entry.itemsToShow.length + ' találat / ' + m.topics_count + ' téma'
          : m.topics_count + ' téma') +
        '</span>' +
        '<span class="meta-pill">' +
        m.pages +
        ' oldal</span>' +
        (durText ? '<span class="meta-pill">' + durText + '</span>' : '') +
        (costText ? '<span class="meta-pill cost-pill" title="Becsült teljes munkáltatói bérköltség">' + costText + '</span>' : '') +
        '</div>' +
        '</button>' +
        '<div class="meeting-details">' +
        '<div class="meeting-details-top">' +
        '<span>Érintett tárcák: <strong>' +
        escapeHtml((m.ministries || []).join(', ') || '–') +
        '</strong>' +
        (clockSpan ? ' · Idősáv: <strong>' + escapeHtml(clockSpan) + '</strong>' : '') +
        minAttText +
        (m.attendees ? ' · Címlapon összesen: ' + m.attendees + ' fő' : '') +
        '</span>' +
        pdfLinkHtml +
        '</div>' +
        '<ul class="agenda-items-ul">' +
        itemsHtml +
        '</ul>' +
        '</div>' +
        '</div>'
      );
    });

    listEl.innerHTML = htmlParts.join('');

    listEl.querySelectorAll('.meeting-summary').forEach((btn) => {
      btn.addEventListener('click', () => {
        const card = btn.closest('.meeting-card');
        if (card) card.classList.toggle('open');
      });
    });

    if (loadMoreWrap && loadMoreBtn) {
      if (filteredMeetings.length > visibleCount) {
        loadMoreWrap.style.display = 'block';
        loadMoreBtn.textContent =
          'További ülések megjelenítése (' + (filteredMeetings.length - visibleCount) + ' maradt)';
      } else {
        loadMoreWrap.style.display = 'none';
      }
    }
  }

  if (loadMoreBtn) {
    loadMoreBtn.addEventListener('click', () => {
      visibleCount += 18;
      renderList();
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', () => {
      quickTagBtns.forEach((b) => b.classList.remove('active'));
      applyFilters();
    });
  }
  if (yearSelect) yearSelect.addEventListener('change', applyFilters);
  if (ministrySelect) ministrySelect.addEventListener('change', applyFilters);

  quickTagBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const q = btn.getAttribute('data-quick-query') || '';
      const isAlready = btn.classList.contains('active');
      quickTagBtns.forEach((b) => b.classList.remove('active'));
      if (searchInput) {
        searchInput.value = isAlready ? '' : q;
      }
      if (!isAlready) btn.classList.add('active');
      applyFilters();
    });
  });

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      if (searchInput) searchInput.value = '';
      if (yearSelect) yearSelect.value = 'all';
      if (ministrySelect) ministrySelect.value = 'all';
      quickTagBtns.forEach((b) => b.classList.remove('active'));
      applyFilters();
    });
  }

  /* ------------------------------------------------------------------------
     5. Interaktív 'Ki kicsoda' személyi adattár
     ------------------------------------------------------------------------ */
  const whoSearch = document.getElementById('who-search-input');
  const whoCat = document.getElementById('who-category-select');
  const whoReset = document.getElementById('who-reset-btn');
  const whoSummary = document.getElementById('who-results-summary');
  const whoTbody = document.getElementById('who-table-tbody');
  let allWho = [];

  function categoryBadgeClass(cat) {
    if (!cat) return 'cat-badge';
    if (cat.indexOf('Kormánytag') === 0) return 'cat-badge cat-kormanytag';
    if (cat.indexOf('Államtitkár') === 0) return 'cat-badge cat-allamtitkar';
    if (cat.indexOf('Kormánybiztos') === 0) return 'cat-badge cat-biztos';
    if (cat.indexOf('Közjogi') === 0) return 'cat-badge cat-kozjogi';
    if (cat.indexOf('Képviselő') === 0) return 'cat-badge cat-kepviselo';
    if (cat.indexOf('Gazdasági') === 0) return 'cat-badge cat-gazdasagi';
    return 'cat-badge cat-kulfoldi';
  }

  function renderWho() {
    if (!whoTbody) return;
    const q = stripAccents((whoSearch ? whoSearch.value : '').trim());
    const cVal = whoCat ? whoCat.value : 'all';
    const rows = allWho.filter((r) => {
      if (cVal !== 'all' && r.category !== cVal) return false;
      if (!q) return true;
      const hay = stripAccents(
        r.person + ' ' + r.category + ' ' + r.office + ' ' + r.institution + ' ' + r.notable_context
      );
      return hay.includes(q);
    });
    if (whoSummary) {
      whoSummary.innerHTML =
        'Megjelenítve: <strong>' + rows.length + ' személy</strong> (összesen ' + allWho.length + ' azonosított szereplőből)';
    }
    whoTbody.innerHTML = rows
      .map(
        (r) =>
          '<tr>' +
          '<td><strong>' +
          escapeHtml(r.person) +
          '</strong></td>' +
          '<td><span class="' +
          categoryBadgeClass(r.category) +
          '">' +
          escapeHtml(r.category) +
          '</span></td>' +
          '<td class="office-cell">' +
          escapeHtml(r.office) +
          '</td>' +
          '<td>' +
          escapeHtml(r.institution) +
          '</td>' +
          '<td class="num-col"><strong>' +
          r.meetings_count +
          '</strong> (' +
          r.mentions_count +
          ')</td>' +
          '<td>' +
          escapeHtml(r.years_active) +
          '</td>' +
          '<td class="context-cell">' +
          escapeHtml(r.notable_context) +
          '</td>' +
          '</tr>'
      )
      .join('');
  }

  if (whoSearch) whoSearch.addEventListener('input', renderWho);
  if (whoCat) whoCat.addEventListener('change', renderWho);
  if (whoReset) {
    whoReset.addEventListener('click', () => {
      if (whoSearch) whoSearch.value = '';
      if (whoCat) whoCat.value = 'all';
      renderWho();
    });
  }

  /* ------------------------------------------------------------------------
     6. Interaktív Magyarországi Településtáblázat
     ------------------------------------------------------------------------ */
  const placesSearch = document.getElementById('places-search-input');
  const placesCounty = document.getElementById('places-county-select');
  const placesReset = document.getElementById('places-reset-btn');
  const placesSummary = document.getElementById('places-results-summary');
  const placesTbody = document.getElementById('places-table-tbody');
  let allPlaces = [];

  function populateCountyDropdown(counties) {
    if (!placesCounty) return;
    const prevVal = placesCounty.value || 'all';
    placesCounty.innerHTML = '<option value="all">Minden megye és Budapest</option>';
    let stillExists = false;
    (counties || []).forEach((c) => {
      const opt = document.createElement('option');
      opt.value = c.county;
      opt.textContent = c.county + ' (' + c.places_count + ' település)';
      if (c.county === prevVal) stillExists = true;
      placesCounty.appendChild(opt);
    });
    placesCounty.value = stillExists ? prevVal : 'all';
  }

  function renderPlaces() {
    if (!placesTbody) return;
    const q = stripAccents((placesSearch ? placesSearch.value : '').trim());
    const cVal = placesCounty ? placesCounty.value : 'all';
    const rows = allPlaces.filter((r) => {
      if (cVal !== 'all' && r.county !== cVal) return false;
      if (!q) return true;
      const hay = stripAccents(r.place + ' ' + r.county + ' ' + (r.sample_context || ''));
      return hay.includes(q);
    });
    if (placesSummary) {
      placesSummary.innerHTML =
        'Megjelenítve: <strong>' + rows.length + ' település</strong> (összesen ' + allPlaces.length + ' hazai településből)';
    }
    placesTbody.innerHTML = rows
      .map(
        (r) =>
          '<tr>' +
          '<td><strong>' +
          escapeHtml(r.place) +
          '</strong></td>' +
          '<td>' +
          escapeHtml(r.county) +
          '</td>' +
          '<td class="num-col"><strong>' +
          r.mentions_count +
          '</strong></td>' +
          '<td class="num-col">' +
          r.meetings_count +
          '</td>' +
          '<td class="context-cell">' +
          escapeHtml(r.sample_context) +
          '</td>' +
          '</tr>'
      )
      .join('');
  }

  if (placesSearch) placesSearch.addEventListener('input', renderPlaces);
  if (placesCounty) placesCounty.addEventListener('change', renderPlaces);
  if (placesReset) {
    placesReset.addEventListener('click', () => {
      if (placesSearch) placesSearch.value = '';
      if (placesCounty) placesCounty.value = 'all';
      renderPlaces();
    });
  }

  /* ------------------------------------------------------------------------
     7. Interaktív Külföldi Országok Táblázata (44 állam)
     ------------------------------------------------------------------------ */
  const countriesSearch = document.getElementById('countries-search-input');
  const countriesReg = document.getElementById('countries-region-select');
  const countriesReset = document.getElementById('countries-reset-btn');
  const countriesSummary = document.getElementById('countries-results-summary');
  const countriesTbody = document.getElementById('countries-table-tbody');
  let allCountries = [];

  function renderCountries() {
    if (!countriesTbody) return;
    const q = stripAccents((countriesSearch ? countriesSearch.value : '').trim());
    const rVal = countriesReg ? countriesReg.value : 'all';
    const rows = allCountries.filter((r) => {
      if (rVal !== 'all' && r.region !== rVal) return false;
      if (!q) return true;
      const hay = stripAccents(r.country + ' ' + r.iso3 + ' ' + r.region + ' ' + r.key_topics + ' ' + (r.sample_context || ''));
      return hay.includes(q);
    });
    if (countriesSummary) {
      countriesSummary.innerHTML =
        'Megjelenítve: <strong>' + rows.length + ' külföldi ország</strong> (összesen ' + allCountries.length + ' említett államból)';
    }
    countriesTbody.innerHTML = rows
      .map(
        (r) =>
          '<tr>' +
          '<td class="num-col">' +
          r.rank +
          '.</td>' +
          '<td><strong>' +
          escapeHtml(r.country) +
          '</strong> <span class="mini-tag">' +
          escapeHtml(r.iso3) +
          '</span></td>' +
          '<td><span class="cat-badge">' +
          escapeHtml(r.region) +
          '</span></td>' +
          '<td class="num-col"><strong>' +
          r.meetings_count +
          '</strong></td>' +
          '<td class="num-col">' +
          r.mentions_count +
          '</td>' +
          '<td>' +
          escapeHtml(r.years) +
          '</td>' +
          '<td class="context-cell">' +
          escapeHtml(r.key_topics) +
          '</td>' +
          '</tr>'
      )
      .join('');
  }

  if (countriesSearch) countriesSearch.addEventListener('input', renderCountries);
  if (countriesReg) countriesReg.addEventListener('change', renderCountries);
  if (countriesReset) {
    countriesReset.addEventListener('click', () => {
      if (countriesSearch) countriesSearch.value = '';
      if (countriesReg) countriesReg.value = 'all';
      renderCountries();
    });
  }

  /* ------------------------------------------------------------------------
     8. Globális Adatforrás-kapcsoló: Sima OCR (v1) <-> AI-feljavított OCR (v2)
        Mind a 19 diagram, letöltési link, KPI és 4 interaktív táblázat váltása
     ------------------------------------------------------------------------ */
  const editionButtons = Array.from(document.querySelectorAll('[data-ocr-edition]'));
  const editionStatusEl = document.getElementById('ocr-edition-status');
  const editionCache = {};
  let currentEdition = 'v1';

  function rewriteAssetUrl(url, edition) {
    if (!url) return url;
    const targetPrefix = edition === 'v2' ? 'assets_v2/' : 'assets/';
    return url.replace(/^assets(?:_v2)?\//, targetPrefix);
  }

  function loadEditionDatasets(edition) {
    if (editionCache[edition]) {
      applyEditionData(editionCache[edition]);
      return;
    }
    const dataPrefix = edition === 'v2' ? 'data_v2/' : 'data/';
    Promise.all([
      fetch(dataPrefix + 'meetings_explorer.json').then((r) => r.json()),
      fetch(dataPrefix + 'who_is_who.json').then((r) => r.json()),
      fetch(dataPrefix + 'hungary_places.json').then((r) => r.json()),
      fetch(dataPrefix + 'foreign_countries.json').then((r) => r.json()),
    ])
      .then(([explorerData, whoData, placesData, countriesData]) => {
        const bundle = {
          meetings: Array.isArray(explorerData) ? explorerData : [],
          who: Array.isArray(whoData) ? whoData : [],
          places: placesData && Array.isArray(placesData.places) ? placesData.places : [],
          counties: placesData && Array.isArray(placesData.counties) ? placesData.counties : [],
          countries: Array.isArray(countriesData) ? countriesData : [],
        };
        editionCache[edition] = bundle;
        if (currentEdition === edition) {
          applyEditionData(bundle);
        }
      })
      .catch(() => {
        if (summaryEl) summaryEl.textContent = 'Nem sikerült betölteni a kereső adatfájlját.';
      });
  }

  function applyEditionData(bundle) {
    allMeetings = bundle.meetings;
    applyFilters();

    allWho = bundle.who;
    renderWho();

    allPlaces = bundle.places;
    populateCountyDropdown(bundle.counties);
    renderPlaces();

    allCountries = bundle.countries;
    renderCountries();
  }

  /* ------------------------------------------------------------------------
     8/b. „Mit változtatott az AI-javítás?” – csak az AI-javított (v2) nézetben
     ------------------------------------------------------------------------ */
  let aiChanges = null;
  let aiChangesLoading = false;
  const fmtNum = (n) =>
    typeof n === 'number'
      ? n.toLocaleString('hu-HU', { maximumFractionDigits: 2, useGrouping: 'always' }).replace(/\u00a0/g, ' ')
      : escapeHtml(String(n));
  const fmtDelta = (d) => {
    const cls = d > 0 ? 'delta-up' : d < 0 ? 'delta-down' : 'delta-zero';
    const txt = (d > 0 ? '+' : d < 0 ? '−' : '±') + fmtNum(Math.abs(d));
    return '<span class="delta-pill ' + cls + '">' + txt + '</span>';
  };
  const setHtml = (id, html) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = html;
  };

  function renderAiSamples() {
    if (!aiChanges) return;
    const qEl = document.getElementById('ai-sample-search');
    const cEl = document.getElementById('ai-sample-cat');
    const q = stripAccents((qEl ? qEl.value : '').trim());
    const c = cEl ? cEl.value : 'all';
    const rows = aiChanges.sample_corrections.filter((s) => {
      if (c !== 'all' && s.category !== c) return false;
      if (!q) return true;
      return stripAccents(s.before + ' ' + s.after + ' ' + s.category + ' ' + s.date_label).includes(q);
    });
    setHtml(
      'ai-sample-summary',
      'Megjelenítve: <strong>' + rows.length + ' minta</strong> (összesen ' + aiChanges.sample_corrections.length +
        ' a naplóból; a teljes napló ' + fmtNum(aiChanges.ocr_quality.total_logged_improvements) + ' javítást tartalmaz)'
    );
    setHtml(
      'ai-sample-tbody',
      rows
        .map(
          (s) =>
            '<tr><td class="nowrap">' + escapeHtml(s.date_label) + '<br /><small>' + s.pdf_page + '. oldal</small></td>' +
            '<td><span class="mini-tag">' + escapeHtml(s.category) + '</span></td>' +
            '<td class="ai-before">' + escapeHtml(s.before) + '</td>' +
            '<td class="ai-after">' + escapeHtml(s.after) + '</td></tr>'
        )
        .join('')
    );
  }

  function renderAiChanges(d) {
    const q = d.ocr_quality;
    const card = (val, label) =>
      '<div class="ai-kpi-card"><div class="ai-kpi-value">' + val + '</div><div class="ai-kpi-label">' + label + '</div></div>';
    setHtml(
      'ai-quality-cards',
      card(fmtNum(q.v1_98dpi_garbled_lines) + ' → ' + fmtNum(q.v2_ai_corrected_garbled_lines),
        'torzult (olvashatatlan) OCR-sor<br /><span class="delta-pill delta-up">−' + fmtNum(q.garbled_lines_reduction_pct) + '%</span>') +
        card(fmtNum(q.total_logged_improvements), 'naplózott szövegjavítás<br />(' + fmtNum(q.distinct_ai_phrase_rules) + ' AI-kifejezésszabály)') +
        card(fmtNum(q.visually_reconstructed_pages), 'szkennelt oldal képi újraolvasása<br />(vízjel alatti szöveg)') +
        card(
          fmtNum(d.kpi_deltas[0].v1) + ' → ' + fmtNum(d.kpi_deltas[0].v2),
          'felismert napirendi téma ' + fmtDelta(d.kpi_deltas[0].delta)
        ) +
        card(fmtNum(d.people.new_in_v2.length), 'új személy a „Ki kicsoda” listában<br />' + fmtDelta(d.people.new_in_v2.length))
    );

    let lastGroup = '';
    setHtml(
      'ai-kpi-tbody',
      d.kpi_deltas
        .map((k) => {
          let head = '';
          if (k.group !== lastGroup) {
            lastGroup = k.group;
            head = '<tr class="ai-group-row"><td colspan="4">' + escapeHtml(k.group) + '</td></tr>';
          }
          const unit = k.unit ? ' ' + escapeHtml(k.unit) : '';
          const pct = k.delta_pct !== null && k.delta !== 0 ? ' <small>(' + (k.delta_pct > 0 ? '+' : '') + fmtNum(k.delta_pct) + '%)</small>' : '';
          return (
            head + '<tr><td>' + escapeHtml(k.metric) + '</td><td class="num-col">' + fmtNum(k.v1) + unit +
            '</td><td class="num-col"><strong>' + fmtNum(k.v2) + unit + '</strong></td><td class="num-col">' +
            fmtDelta(k.delta) + pct + '</td></tr>'
          );
        })
        .join('')
    );

    setHtml(
      'ai-cat-tbody',
      d.ocr_categories
        .map((c) => '<tr><td>' + escapeHtml(c.category) + '</td><td class="num-col"><strong>' + fmtNum(c.count) + '</strong></td></tr>')
        .join('')
    );

    const ocrYear = {};
    d.ocr_by_year.forEach((y) => (ocrYear[y.year] = y));
    setHtml(
      'ai-year-tbody',
      d.topics_by_year
        .map((y) => {
          const o = ocrYear[y.year] || {};
          return (
            '<tr><td><strong>' + y.year + '</strong></td><td class="num-col">' + fmtNum(y.v1) + ' → ' + fmtNum(y.v2) + ' ' +
            fmtDelta(y.delta) + '</td><td class="num-col">' + fmtNum(o.fixes || 0) + '</td><td class="num-col">' +
            fmtNum(o.v1_garbled || 0) + ' → ' + fmtNum(o.v2_ai_garbled || 0) + '</td><td class="num-col">' +
            fmtNum(o.reconstructed_pages || 0) + '</td></tr>'
          );
        })
        .join('')
    );

    const catSel = document.getElementById('ai-sample-cat');
    if (catSel && catSel.options.length <= 1) {
      Array.from(new Set(d.sample_corrections.map((s) => s.category))).forEach((c) => {
        const o = document.createElement('option');
        o.value = c;
        o.textContent = c;
        catSel.appendChild(o);
      });
    }
    renderAiSamples();

    setHtml(
      'ai-members-tbody',
      d.members
        .filter((m) => m.all_delta !== 0 || m.solo_delta !== 0)
        .map(
          (m) =>
            '<tr><td><strong>' + escapeHtml(m.person) + '</strong></td><td>' + escapeHtml(m.office) + '</td><td class="num-col">' +
            fmtNum(m.solo_v1) + ' → ' + fmtNum(m.solo_v2) + '</td><td class="num-col">' + fmtNum(m.all_v1) + ' → ' +
            fmtNum(m.all_v2) + '</td><td class="num-col">' + fmtDelta(m.all_delta) + '</td></tr>'
        )
        .join('')
    );

    const p = d.people;
    setHtml(
      'ai-people-intro',
      'Az AI-javított szövegben <strong>' + p.new_in_v2.length + ' új személyt</strong> sikerült azonosítani, ' +
        (p.dropped_in_v2.length ? p.dropped_in_v2.length + ' név kiesett, ' : 'egyetlen korábbi név sem esett ki, ') +
        'és <strong>' + p.meetings_changed.length + ' személynél</strong> változott, hány ülés jegyzőkönyvében szerepel ' +
        '(jellemzően mert a sima OCR-ben torzult a neve, pl. „Fellegi Tamágy”).'
    );
    setHtml(
      'ai-newpeople-tbody',
      p.new_in_v2
        .map((r) => '<tr><td><strong>' + escapeHtml(r.person) + '</strong></td><td>' + escapeHtml(r.office) + '</td></tr>')
        .join('')
    );
    setHtml(
      'ai-changedpeople-tbody',
      p.meetings_changed
        .map(
          (r) =>
            '<tr><td><strong>' + escapeHtml(r.person) + '</strong><br /><small>' + escapeHtml(r.office) + '</small></td>' +
            '<td class="num-col">' + r.v1 + ' → ' + r.v2 + '</td><td class="num-col">' + fmtDelta(r.delta) + '</td></tr>'
        )
        .join('')
    );

    const geoRows = (list, areaKey) =>
      list
        .map(
          (r) =>
            '<tr><td><strong>' + escapeHtml(r.name) + '</strong><br /><small>' + escapeHtml(r[areaKey] || '') + '</small></td>' +
            '<td><span class="mini-tag ' + (r.status.indexOf('új') === 0 ? 'tag-new' : r.status.indexOf('kiszűrve') === 0 ? 'tag-gone' : '') +
            '">' + escapeHtml(r.status) + '</span></td><td class="num-col">' + r.v1 + ' → ' + r.v2 + ' ' + fmtDelta(r.delta) + '</td></tr>'
        )
        .join('');
    setHtml('ai-places-tbody', geoRows(d.places, 'county'));
    setHtml('ai-countries-tbody', geoRows(d.countries, 'region'));

    setHtml(
      'ai-topmeetings-tbody',
      d.top_fixed_meetings
        .map(
          (m) =>
            '<tr><td><strong>' + escapeHtml(m.date_label) + '</strong></td><td class="num-col">' + m.pages + '</td><td class="num-col">' +
            m.reconstructed_pages + '</td><td class="num-col">' + m.v1_garbled + ' → ' + m.v2_hires_garbled + ' → <strong>' +
            m.v2_ai_garbled + '</strong></td><td class="num-col"><strong>' + m.fixes + '</strong></td></tr>'
        )
        .join('')
    );
  }

  function loadAiChanges() {
    if (aiChanges) return;
    if (aiChangesLoading) return;
    aiChangesLoading = true;
    fetch('data_v2/ai_changes_summary.json')
      .then((r) => r.json())
      .then((d) => {
        aiChanges = d;
        renderAiChanges(d);
      })
      .catch(() => setHtml('ai-quality-cards', '<p>Nem sikerült betölteni az AI-változás kimutatást.</p>'))
      .finally(() => {
        aiChangesLoading = false;
      });
  }

  ['ai-sample-search', 'ai-sample-cat'].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener(id === 'ai-sample-cat' ? 'change' : 'input', renderAiSamples);
  });

  function setOcrEdition(edition, persist) {
    const ed = edition === 'v2' ? 'v2' : 'v1';
    currentEdition = ed;
    document.body.setAttribute('data-active-ocr', ed);

    // 1. Gombok aktív állapota (Hero nagy kapcsoló + Sticky sáv gyorskapcsoló)
    editionButtons.forEach((btn) => {
      const isAct = btn.getAttribute('data-ocr-edition') === ed;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
    });

    // 2. Státuszsor frissítése a Hero kapcsoló alatt
    if (editionStatusEl) {
      if (ed === 'v2') {
        editionStatusEl.innerHTML =
          'Aktív nézet: <strong>AI-feljavított OCR (v2 · 185–200 DPI + 90 képi oldalrekonstrukció + AI-lektorálás)</strong> — mind a 19 diagram, letölthető CSV és keresőtáblázat a javított adatforrásból töltődik be. <a href="#ai-valtozasok">Mit változtatott az AI-javítás? →</a>';
      } else {
        editionStatusEl.innerHTML =
          'Aktív nézet: <strong>Sima OCR (v1 · eredeti 98 DPI alapszöveg)</strong> — ugyanezek a diagramok egyetlen kattintással átválthatók az AI-feljavított <code>v2</code> adatforrásra.';
      }
    }

    // 3. Mind a 19 diagram képforrása (img src), nagyítás (data-zoom-src) és letöltőgombok (SVG/PNG/CSV)
    document.querySelectorAll('.figure-card img').forEach((img) => {
      const curSrc = img.getAttribute('src');
      const nextSrc = rewriteAssetUrl(curSrc, ed);
      if (nextSrc && nextSrc !== curSrc) {
        img.setAttribute('src', nextSrc);
      }
    });

    document.querySelectorAll('[data-zoom-src]').forEach((el) => {
      const curZ = el.getAttribute('data-zoom-src');
      const nextZ = rewriteAssetUrl(curZ, ed);
      if (nextZ && nextZ !== curZ) {
        el.setAttribute('data-zoom-src', nextZ);
      }
    });

    document.querySelectorAll('a[href^="assets/"], a[href^="assets_v2/"]').forEach((a) => {
      const curH = a.getAttribute('href');
      const nextH = rewriteAssetUrl(curH, ed);
      if (nextH && nextH !== curH) {
        a.setAttribute('href', nextH);
      }
    });

    if (lightbox && lightbox.classList.contains('open') && lightboxImg) {
      const curLb = lightboxImg.getAttribute('src');
      if (curLb) lightboxImg.setAttribute('src', rewriteAssetUrl(curLb, ed));
    }

    // 4. KPI-kártyák és dinamikus szöveges jelzőszámok frissítése
    document.querySelectorAll('[data-v1][data-v2]').forEach((el) => {
      el.innerHTML = el.getAttribute(ed === 'v2' ? 'data-v2' : 'data-v1') || '';
    });

    // 5. URL-paraméter / sessionStorage frissítése oldalújratöltés nélkül
    if (persist) {
      try {
        sessionStorage.setItem('korm_ocr_edition', ed);
        const url = new URL(window.location.href);
        if (ed === 'v2') {
          url.searchParams.set('ocr', 'v2');
        } else {
          url.searchParams.delete('ocr');
        }
        window.history.replaceState({}, '', url.toString());
      } catch (_) {}
    }

    // 6. Interaktív táblázatok és kereső adatforrásának betöltése
    loadEditionDatasets(ed);
    if (ed === 'v2') loadAiChanges();
  }

  editionButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetEd = btn.getAttribute('data-ocr-edition') || 'v1';
      setOcrEdition(targetEd, true);
    });
  });

  // Kezdeti állapot meghatározása (?ocr=v2 vagy sessionStorage, alapértelmezett: v1 Sima OCR)
  let initialEdition = 'v1';
  try {
    const params = new URLSearchParams(window.location.search);
    if (params.get('ocr') === 'v2') {
      initialEdition = 'v2';
    } else if (sessionStorage.getItem('korm_ocr_edition') === 'v2') {
      initialEdition = 'v2';
    }
  } catch (_) {}

  setOcrEdition(initialEdition, false);
})();
