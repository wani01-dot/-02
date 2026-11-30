(() => {
  const dialog = document.getElementById("flyerArchive");
  const zoom = document.getElementById("flyerZoom");
  const content = dialog.querySelector("section");
  const savedKey = "warai-flyer-favorites-v1";
  let favorites;
  try { favorites = new Set(JSON.parse(localStorage.getItem(savedKey) || "[]")); }
  catch { favorites = new Set(); }

  const normal = value => String(value || "").normalize("NFKC").toLowerCase();
  function element(tag, text, className) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (className) item.className = className;
    return item;
  }
  function url(value) {
    try {
      const parsed = new URL(value);
      return parsed.protocol === "https:" && !parsed.username && !parsed.password ? parsed.href : "";
    } catch { return ""; }
  }
  function external(value, label) {
    const link = element("a", label);
    link.href = value;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }
  function lockScroll() {
    document.documentElement.classList.toggle("warai-gallery-open", dialog.open || zoom.open);
  }
  dialog.addEventListener("close", lockScroll);
  zoom.addEventListener("close", lockScroll);
  dialog.querySelector("[data-close]").onclick = () => dialog.close();

  function render(rows) {
    const performers = window.WaraiMonthly.getPerformers();
    const controls = element("form", "", "archive-controls flyer-filters");
    controls.onsubmit = event => event.preventDefault();
    const search = element("input");
    search.type = "search";
    search.placeholder = "公演名を検索";
    search.setAttribute("aria-label", "公演名を検索");
    controls.append(search);
    function selector(label, values, all) {
      const input = element("select");
      input.setAttribute("aria-label", label);
      for (const [value, text] of all ? [["", label + "すべて"], ...values] : values) {
        const option = element("option", text);
        option.value = value;
        input.append(option);
      }
      controls.append(input);
      return input;
    }
    const actor = selector("出演者", performers.map(p => [p.id, p.name]), true);
    const year = selector("年", [...new Set(rows.map(r => r.date.slice(0, 4)))].sort().reverse().map(v => [v, v]), true);
    const venue = selector("開催場所", [...new Set(rows.map(r => r.venue).filter(Boolean))].sort().map(v => [v, v]), true);
    const sort = selector("並び順", [["desc", "新しい順"], ["asc", "古い順"]], false);
    const favoriteFilter = element("label", "お気に入りのみ");
    const check = element("input");
    check.type = "checkbox";
    favoriteFilter.prepend(check);
    controls.append(favoriteFilter);

    const count = element("p");
    count.setAttribute("role", "status");
    const grid = element("div", "", "flyer-gallery");
    const more = element("button", "もっと表示");
    more.type = "button";
    const manage = external("https://github.com/wani01-dot/-02/actions/workflows/media.yml", "URLで追加（管理者） ↗");
    const licensed = row => !row.linkOnly && row.permission && url(row.imageUrl);
    const key = row => row.sourceUrl + "|" + (row.imageUrl || row.title);
    let limit = 24;

    function thumbnail(row, sourceLink) {
      const imageUrl = licensed(row);
      if (!imageUrl) return element("p", "リンクのみ", "flyer-placeholder");
      const image = element("img");
      image.alt = row.title + "のフライヤー";
      image.loading = "lazy";
      image.referrerPolicy = "no-referrer";
      const button = element("button");
      button.type = "button";
      button.setAttribute("aria-label", row.title + "のフライヤーを拡大");
      button.append(image);
      image.onerror = () => button.replaceWith(external(sourceLink, "画像を掲載元で見る ↗"));
      image.src = imageUrl;
      button.onclick = () => {
        const full = image.cloneNode();
        full.loading = "eager";
        full.onerror = () => full.remove();
        zoom.querySelector("div").replaceChildren(full, external(sourceLink, row.publisher + " ↗"));
        zoom.showModal();
        lockScroll();
      };
      return button;
    }

    function card(row) {
      const article = element("article", "", "flyer-card");
      const source = url(row.sourceUrl);
      article.append(thumbnail(row, source), element("h3", row.title),
        element("p", [row.date + (row.dateEnd ? "〜" + row.dateEnd : ""), row.venue].filter(Boolean).join(" · ")));
      const names = element("div");
      for (const actor of performers.filter(person => row.performers.includes(person.id))) {
        const badge = element("span", actor.name, "media-credit");
        badge.style.borderColor = actor.color;
        names.append(badge);
      }
      const favorite = element("button", favorites.has(key(row)) ? "★ お気に入り済み" : "☆ お気に入り");
      favorite.type = "button";
      favorite.setAttribute("aria-pressed", String(favorites.has(key(row))));
      favorite.onclick = () => {
        if (favorites.has(key(row))) favorites.delete(key(row));
        else favorites.add(key(row));
        try { localStorage.setItem(savedKey, JSON.stringify([...favorites])); } catch {}
        if (check.checked) draw();
        else {
          favorite.textContent = favorites.has(key(row)) ? "★ お気に入り済み" : "☆ お気に入り";
          favorite.setAttribute("aria-pressed", String(favorites.has(key(row))));
        }
      };
      article.append(names, external(source, row.publisher + " ↗"), favorite);
      if (licensed(row) && row.credit && url(row.permissionUrl)) article.append(external(url(row.permissionUrl), "画像: " + row.credit));
      return article;
    }

    function draw() {
      const words = normal(search.value).trim().split(/\s+/).filter(Boolean);
      const found = rows.filter(row => words.every(word => normal(row.title).includes(word)) &&
        (!actor.value || row.performers.includes(actor.value)) && (!year.value || row.date.startsWith(year.value)) &&
        (!venue.value || row.venue === venue.value) && (!check.checked || favorites.has(key(row))));
      found.sort((a, b) => (sort.value === "asc" ? 1 : -1) * a.date.localeCompare(b.date));
      const images = found.filter(licensed).length;
      count.textContent = `${found.length}件（画像 ${images}・リンクのみ ${found.length - images}）`;
      grid.replaceChildren(...found.slice(0, limit).map(card));
      more.hidden = found.length <= limit;
    }
    controls.oninput = () => { limit = 24; draw(); };
    more.onclick = () => { limit += 24; draw(); };
    content.replaceChildren(controls, manage, count, grid, more);
    draw();
  }

  document.getElementById("flyerArchiveOpen").onclick = async () => {
    window.WaraiMonthly.closeDrawer();
    content.textContent = "読み込み中…";
    dialog.showModal();
    lockScroll();
    try {
      const rows = await window.WaraiExtras.catalog("flyer_events.json");
      render(rows.filter(row => url(row.sourceUrl) && Array.isArray(row.performers) && typeof row.date === "string"));
    } catch {
      content.textContent = "フライヤーを読み込めませんでした。";
    }
  };
})();
