(() => {
  const view = document.getElementById("mediaView");
  if (!view) return;
  const storageKey = "warai-media-favorites-v1";
  const workflow = "https://github.com/wani01-dot/-02/actions/workflows/media.yml";
  const normalize = value => String(value ?? "").normalize("NFKC").toLowerCase();
  const state = {query: "", performer: "", category: "", year: "", order: "desc", favoriteOnly: false};
  let articles, request, favorites;
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey) || "[]");
    favorites = new Set(Array.isArray(stored) ? stored.filter(url => typeof url === "string") : []);
  } catch {
    favorites = new Set();
  }

  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (className) el.className = className;
    return el;
  }

  function publicUrl(value, httpsOnly = false) {
    try {
      const url = new URL(value);
      if (url.username || url.password) return "";
      return url.protocol === "https:" || !httpsOnly && url.protocol === "http:" ? url.href : "";
    } catch {
      return "";
    }
  }

  function optionControl(label, key, options, update) {
    const field = node("label", label);
    const select = node("select");
    select.setAttribute("aria-label", label);
    for (const [value, text] of options) {
      const option = node("option", text);
      option.value = value;
      select.append(option);
    }
    select.value = state[key];
    select.onchange = () => { state[key] = select.value; update(); };
    field.append(select);
    return field;
  }

  function card(row, actors, update) {
    const result = node("article", "", "media-card");
    const image = publicUrl(row.thumbnail, true);
    if (image) {
      const thumbnail = node("img");
      thumbnail.alt = "";
      thumbnail.loading = "lazy";
      thumbnail.referrerPolicy = "no-referrer";
      thumbnail.src = image;
      thumbnail.onerror = () => thumbnail.remove();
      result.append(thumbnail);
    }
    const content = node("div", "", "media-card-content");
    const headline = node("h3", row.title);
    const age = Date.now() - Date.parse(row.firstSeenAt);
    if (age >= 0 && age <= 48 * 3600 * 1000) headline.append(node("span", "NEW", "media-new"));
    const info = node("p", "", "media-meta");
    const date = node("time", row.date);
    date.dateTime = row.date;
    info.append(date, document.createTextNode(` · ${row.source} · ${row.category}`));
    const credits = node("div", "", "media-card-actions");
    for (const id of row.performers) {
      const actor = actors.find(item => item.id === id);
      if (!actor) continue;
      const badge = node("span", actor.name, "media-credit");
      badge.style.borderColor = actor.color;
      credits.append(badge);
    }
    const actions = node("div", "", "media-card-actions");
    const source = node("a", row.category === "フライヤー" ? "掲載元を開く ↗" : "元記事を開く ↗");
    source.href = row.url;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    const favorite = node("button", favorites.has(row.url) ? "★ お気に入り済み" : "☆ お気に入り");
    favorite.type = "button";
    favorite.setAttribute("aria-pressed", String(favorites.has(row.url)));
    favorite.onclick = () => {
      if (favorites.has(row.url)) favorites.delete(row.url);
      else favorites.add(row.url);
      try { localStorage.setItem(storageKey, JSON.stringify([...favorites])); } catch {}
      if (state.favoriteOnly) update();
      else {
        favorite.textContent = favorites.has(row.url) ? "★ お気に入り済み" : "☆ お気に入り";
        favorite.setAttribute("aria-pressed", String(favorites.has(row.url)));
      }
    };
    actions.append(source, favorite);
    content.append(headline, info, credits, actions);
    result.append(content);
    return result;
  }

  function render() {
    if (view.hidden) return;
    view.replaceChildren(node("h2", "メディア", "page-title"));
    if (!articles) {
      view.append(node("p", request ? "読み込み中…" : "メディア記事を読み込めませんでした。"));
      return;
    }
    const actors = window.WaraiMonthly?.getPerformers() || [];
    const controls = node("div", "", "archive-controls media-controls");
    const results = node("div");
    const count = node("p");
    count.setAttribute("role", "status");
    const search = node("input", "", "search-input");
    search.type = "search";
    search.placeholder = "記事名・掲載元・出演者を検索";
    search.setAttribute("aria-label", "メディア検索");
    search.value = state.query;
    search.oninput = () => { state.query = search.value; update(); };

    function update() {
      const terms = normalize(state.query).trim().split(/\s+/).filter(Boolean);
      const matches = articles.filter(row => {
        if (state.performer && !row.performers.includes(state.performer)) return false;
        if (state.category && row.category !== state.category) return false;
        if (state.year && !(state.year.endsWith("s")
            ? row.date.startsWith(state.year.slice(0, 3)) : row.date.startsWith(state.year + "-"))) return false;
        if (state.favoriteOnly && !favorites.has(row.url)) return false;
        const text = normalize([row.title, row.source, row.category, row.date,
          ...actors.filter(p => row.performers.includes(p.id)).map(p => p.name)].join(" "));
        return terms.every(term => text.includes(term));
      }).sort((a, b) => (state.order === "asc" ? 1 : -1) * a.date.localeCompare(b.date));
      count.textContent = `${matches.length}件`;
      results.replaceChildren(...matches.map(row => card(row, actors, update)));
    }

    const categories = [...new Set(["フライヤー", ...articles.map(row => row.category)])].sort();
    const years = [...new Set(articles.map(row => row.date.slice(0, 4)))].sort().reverse();
    const decades = [...new Set(years.map(year => year.slice(0, 3) + "0"))];
    const savedLabel = node("label", "お気に入りのみ");
    const saved = node("input");
    saved.type = "checkbox";
    saved.checked = state.favoriteOnly;
    saved.onchange = () => { state.favoriteOnly = saved.checked; update(); };
    savedLabel.prepend(saved);
    controls.append(
      optionControl("出演者", "performer", [["", "すべて"], ...actors.map(p => [p.id, p.name])], update),
      optionControl("分類", "category", [["", "すべて"], ...categories.map(v => [v, v])], update),
      optionControl("年", "year", [["", "すべて"], ...decades.map(v => [v + "s", v + "年代"]),
        ...years.map(v => [v, v])], update),
      optionControl("順序", "order", [["desc", "新しい順"], ["asc", "古い順"]], update),
      savedLabel
    );
    const manual = node("a", "URLで記事を追加（管理者）↗", "media-admin");
    manual.href = workflow;
    manual.rel = "noopener noreferrer";
    manual.target = "_blank";
    view.append(search, controls, manual, count, results);
    update();
  }

  document.addEventListener("warai:media-open", () => {
    if (!articles && !request) {
      request = fetch("media_events.json", {cache: "no-store"}).then(response => {
        if (!response.ok) throw Error(response.status);
        return response.json();
      }).then(async data => {
        const flyers = await window.WaraiExtras.catalog("flyer_events.json").catch(() => []);
        const grouped = new Map();
        for (const row of flyers) {
          const url = publicUrl(row.sourceUrl, true);
          if (!url || !row.permission || !Array.isArray(row.performers)) continue;
          const prior = grouped.get(url);
          if (prior) {
            prior.performers = [...new Set([...prior.performers, ...row.performers])];
          } else {
            grouped.set(url, {url, title: row.title, source: row.publisher, date: row.date,
              performers: row.performers, thumbnail: row.imageUrl, category: "フライヤー"});
          }
        }
        articles = Array.isArray(data) ? data.filter(row =>
          row && publicUrl(row.url) && typeof row.title === "string" &&
          typeof row.date === "string" && Array.isArray(row.performers)) : [];
        articles.push(...grouped.values());
      }).catch(() => {}).finally(() => { request = null; render(); });
    }
    render();
  });
  document.addEventListener("warai-data-updated", render);
})();
