(() => {
  "use strict";

  const formatter = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  const japanTime = stamp => formatter.format(new Date(stamp)).split(" ");
  const dateKey = date => date.toISOString().slice(0, 10);
  const day = key => new Date(key + "T00:00:00Z");
  const move = (date, days) => new Date(+date + days * 86400000);
  const normalize = value => String(value || "").normalize("NFKC").trim().toLowerCase().replace(/\s+/g, "");
  const hostUrl = value => {
    try {
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password ? url.href : "";
    } catch { return ""; }
  };
  const venueKey = value => normalize(String(value || "").replace(/[（(](?:東京都|大阪府|京都府|北海道|[^()（）]+県)[）)]$/, ""));
  let flyers = [], programs = [];

  async function catalog(path) {
    const response = await fetch(path, {cache: "no-store"});
    if (!response.ok) return [];
    const data = await response.json();
    return Array.isArray(data) ? data : [];
  }

  async function load() {
    const [radio, images, rules] = await Promise.all([
      catalog("radio_events.json").catch(() => []),
      catalog("flyer_events.json").catch(() => []),
      catalog("radio-programs.json").catch(() => []),
    ]);
    flyers = images;
    programs = rules;
    return window.WaraiPrograms.combine(programs, radio).flatMap(row => {
      if (row.publishedAt) row = {...row, status: "配信済み"};
      if (!row.id || !Array.isArray(row.performers) || !Number.isFinite(Date.parse(row.airAt))) return [];
      const [date, startTime] = japanTime(row.airAt);
      return [{date, startTime, title: row.title, venue: row.station, source: row.station,
        sourceUrl: row.sourceUrl, trackedPerformers: row.performers,
        performersText: row.cast || [], radio: row}];
    });
  }

  function sameFlyer(row, group) {
    const eventUrl = hostUrl(row.eventUrl);
    const official = eventUrl && group.records.some(record => hostUrl(record.sourceUrl) === eventUrl);
    return row.date === group.date && row.startTime === group.startTime &&
      (official || normalize(row.title) === normalize(group.title)) &&
      venueKey(row.venue) === venueKey(group.venue) &&
      row.performers.some(id => group.trackedPerformers.includes(id));
  }

  function renderFlyers(root, group) {
    if (!root) return;
    const matches = flyers.filter(row => group.date === row.date && sameFlyer(row, group));
    if (!matches.length) return;
    const title = document.createElement("h3");
    title.textContent = "公演フライヤー";
    root.classList.add("flyer-list");
    root.append(title);
    for (const row of matches) {
      const source = hostUrl(row.sourceUrl);
      const image = row.permission && hostUrl(row.imageUrl);
      if (!source) continue;
      const figure = document.createElement("figure");
      const credit = document.createElement("a");
      credit.href = source;
      credit.target = "_blank";
      credit.rel = "noopener noreferrer";
      credit.textContent = row.publisher + "で見る ↗";
      if (image) {
        const button = document.createElement("button");
        button.type = "button";
        button.setAttribute("aria-label", "フライヤーを拡大");
        const img = new Image();
        img.alt = row.title + "のフライヤー";
        img.referrerPolicy = "no-referrer";
        img.onerror = () => button.remove();
        img.src = image;
        button.append(img);
        button.onclick = () => {
          const dialog = document.getElementById("flyerZoom");
          const zoom = img.cloneNode();
          zoom.onerror = () => zoom.remove();
          dialog.querySelector("div").replaceChildren(zoom, credit.cloneNode(true));
          dialog.showModal();
        };
        figure.append(button);
      }
      figure.append(credit);
      const license = hostUrl(row.permissionUrl);
      if (row.credit && license) {
        const attribution = document.createElement("a");
        attribution.href = license;
        attribution.target = "_blank";
        attribution.rel = "noopener noreferrer";
        attribution.textContent = "　画像: " + row.credit;
        figure.append(attribution);
      }
      root.append(figure);
    }
  }

  window.WaraiExtras = {load, japanTime, renderFlyers, catalog, flyers: () => flyers};
  const directory = document.getElementById("programDirectory");
  directory.querySelector("[data-close]").onclick = () => directory.close();
  document.getElementById("programsOpen").onclick = () => {
    window.WaraiMonthly.closeDrawer();
    window.WaraiPrograms.renderProgramDirectory(directory.querySelector("section"), programs,
      window.WaraiMonthly.getPerformers());
    directory.showModal();
  };
  const dialog = document.getElementById("weeklyDialog");
  const form = document.getElementById("weeklyControls");
  const preview = document.getElementById("weeklyPreview");
  const status = document.getElementById("weeklyStatus");
  const download = document.getElementById("weeklyDownload");
  const share = document.getElementById("weeklyShare");
  let blobUrl = "", file, generation = 0;
  for (const popover of [dialog, document.getElementById("flyerZoom")]) {
    popover.querySelector("[data-close]").onclick = () => popover.close();
  }

  const labels = {live: "", stream: "▶ 配信 ", sale: "発売 ", radio: "🎙 "};
  const weekdays = ["日", "月", "火", "水", "木", "金", "土"];
  function week(offset) {
    const current = day(japanTime(Date.now())[0]);
    const monday = move(current, -((current.getUTCDay() + 6) % 7) + offset * 7);
    form.elements.from.value = dateKey(monday);
    form.elements.to.value = dateKey(move(monday, 6));
  }
  for (const button of form.querySelectorAll("[data-week]")) {
    button.onclick = () => { week(Number(button.dataset.week)); render(); };
  }

  function selected(name) {
    return new Set(new FormData(form).getAll(name));
  }

  function schedule() {
    const api = window.WaraiMonthly;
    const regular = api.getGroups().map(group => ({title: group.title, date: group.date,
      time: group.startTime, venue: group.venue, ids: group.trackedPerformers,
      radio: group.radio, kind: group.radio ? "radio" : group.records.every(r => r.category === "stream") ? "stream" : "live"}));
    const streams = (window.WaraiStreamEntries?.() || []).map(row => ({title: row.title,
      date: row.date || row.streamStart?.slice(0, 10), time: row.startTime || row.streamStart?.slice(11, 16),
      venue: row.venue || row.source, ids: row.performerIds || row.trackedPerformers || [row.performerId], kind: "stream"}));
    const sales = (window.WaraiSaleEntries?.() || []).map(row => {
      const [date, time] = japanTime(row.start);
      return {date, time, title: row.title, venue: row.venue, ids: row.performerIds, kind: "sale"};
    });
    const merged = new Map();
    for (const row of [...regular, ...streams, ...sales]) {
      if (!row.title || !/^\d{4}-\d\d-\d\d$/.test(row.date)) continue;
      const key = [row.kind, row.date, row.time, normalize(row.title), normalize(row.venue)].join("|");
      if (merged.has(key)) row.ids = [...new Set([...merged.get(key).ids, ...row.ids])];
      merged.set(key, row);
    }
    return [...merged.values()].sort((a, b) => (a.time || "99:99").localeCompare(b.time || "99:99"));
  }

  const width = 1260, margin = 20, gutter = 110, column = (width - margin * 2 - gutter) / 7;
  const font = (size, weight = 400) => `${weight} ${size}px -apple-system, "Hiragino Sans", sans-serif`;
  const segmenter = typeof Intl.Segmenter === "function" ? new Intl.Segmenter("ja") : null;
  function wrap(ctx, value, max) {
    const lines = [];
    let line = "";
    const text = String(value || "");
    const characters = segmenter ? [...segmenter.segment(text)].map(item => item.segment) : Array.from(text);
    for (const character of characters) {
      if (line && ctx.measureText(line + character).width > max) {
        lines.push(line);
        line = "";
      }
      line += character;
    }
    if (line) lines.push(line);
    return lines;
  }

  function drawImage(from, to, actors, entries) {
    const canvas = document.createElement("canvas");
    const measure = canvas.getContext("2d");
    const lookup = new Map();
    for (const row of entries) {
      for (const id of new Set(row.ids)) {
        const key = row.date + "|" + id;
        if (!lookup.has(key)) lookup.set(key, []);
        lookup.get(key).push(row);
      }
    }
    const blocks = [];
    let height = 88;
    const first = move(from, -((from.getUTCDay() + 6) % 7));
    for (let start = first; start <= to; start = move(start, 7)) {
      const dates = Array.from({length: 7}, (_, index) => move(start, index));
      const areas = [];
      height += 39;
      for (const actor of actors) {
        const cells = dates.map(date => (date < from || date > to ? [] : lookup.get(dateKey(date) + "|" + actor.id) || [])
          .map(row => {
            measure.font = font(15, 700);
            const title = wrap(measure, labels[row.kind] + row.title + (row.radio?.status ? " ／ " + row.radio.status : ""), column - 16);
            measure.font = font(13);
            const venue = wrap(measure, row.venue, column - 16);
            return {time: row.time || "時刻未定", title, venue,
              height: 26 + title.length * 21 + venue.length * 18};
          }));
        const rowHeight = Math.max(62, ...cells.map(cell => cell.reduce((total, entry) => total + entry.height, 12)));
        areas.push({actor, cells, rowHeight});
        height += rowHeight;
      }
      height += 18;
      blocks.push({dates, areas});
    }
    const scale = Math.min(2, Math.sqrt(12000000 / (width * height)), 16000 / height);
    canvas.width = Math.floor(width * scale);
    canvas.height = Math.floor(height * scale);
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);
    ctx.textBaseline = "top";
    const rect = (x, y, w, h, color) => { ctx.fillStyle = color; ctx.fillRect(x, y, w, h); };
    const text = (value, x, y, size, color = "#302923", weight = 400) => {
      ctx.fillStyle = color;
      ctx.font = font(size, weight);
      ctx.fillText(value, x, y);
    };
    rect(0, 0, width, height, "#f4efe6");
    text("今週の3組", margin, 16, 32, "#302923", 800);
    text(dateKey(from) + " 〜 " + dateKey(to), margin, 59, 17);
    let y = 88;
    for (const {dates, areas} of blocks) {
      dates.forEach((date, i) => {
        const weekday = date.getUTCDay();
        const label = `${date.getUTCMonth() + 1}/${date.getUTCDate()} (${weekdays[weekday]})`;
        text(label, margin + gutter + i * column + 8, y + 9, 17,
          weekday === 6 ? "#48748d" : weekday === 0 ? "#b74b3e" : "#302923", 700);
      });
      y += 39;
      for (const {actor, cells, rowHeight} of areas) {
        rect(margin, y, gutter - 1, rowHeight - 1, "#eee5d7");
        rect(margin, y, 5, rowHeight - 1, actor.color);
        text(actor.name, margin + 12, y + 12, 17, "#302923", 800);
        cells.forEach((cell, i) => {
          const x = margin + gutter + i * column;
          rect(x, y, column - 1, rowHeight - 1, "#fffcf6");
          let top = y + 7;
          if (!cell.length) text("—", x + 8, top, 14, "#776d60");
          for (const entry of cell) {
            text(entry.time, x + 8, top, 13, "#b74b3e", 700);
            const middle = top + 19;
            entry.title.forEach((line, index) => text(line, x + 8, middle + index * 21, 15, "#302923", 700));
            entry.venue.forEach((line, index) => text(line, x + 8, middle + entry.title.length * 21 + index * 18, 13));
            top += entry.height;
          }
        });
        y += rowHeight;
      }
      y += 18;
    }
    return canvas;
  }

  async function render() {
    const attempt = ++generation;
    download.hidden = share.hidden = true;
    const links = document.getElementById("weeklyListen");
    links.replaceChildren();
    const from = day(form.elements.from.value);
    const to = day(form.elements.to.value);
    const people = selected("actor");
    const kinds = selected("kind");
    const actors = ["nansui", "maison", "pyuto"].map(id => window.WaraiMonthly.getPerformers().find(p => p.id === id))
      .filter(actor => actor && people.has(actor.id));
    if (!(to >= from && to <= move(from, 30)) || !actors.length || !kinds.size) {
      preview.replaceChildren();
      status.textContent = "31日以内の期間と、出演者・表示対象を選択してください。";
      return;
    }
    status.textContent = "画像を生成中…";
    try {
      const entries = schedule().filter(row => kinds.has(row.kind));
      for (const row of entries.filter(row => row.date >= dateKey(from) && row.date <= dateKey(to) &&
        row.ids.some(id => people.has(id)))) {
        const url = window.WaraiPrograms.listenLink(row.radio);
        if (!url) continue;
        const link = document.createElement("a");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = `${row.date} ${row.time} ${row.title} ${row.radio.status || ""} · stand.fmで聴く ↗`;
        links.append(link);
      }
      const canvas = drawImage(from, to, actors, entries);
      const png = await new Promise(resolve => {
        const fallback = setTimeout(() => {
          try {
            const base64 = canvas.toDataURL("image/png").split(",")[1];
            resolve(new Blob([Uint8Array.from(atob(base64), value => value.charCodeAt(0))],
              {type: "image/png"}));
          } catch { resolve(null); }
        }, 1500);
        canvas.toBlob(value => { clearTimeout(fallback); resolve(value); }, "image/png");
      });
      if (attempt !== generation) return;
      if (!png) throw new Error("PNG generation failed");
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      blobUrl = URL.createObjectURL(png);
      const filename = `warai-${dateKey(from)}.png`;
      file = new File([png], filename, {type: "image/png"});
      const image = new Image();
      image.alt = "週間スケジュール。横にスクロールすると全曜日を確認できます。";
      image.src = blobUrl;
      preview.replaceChildren(image);
      download.href = blobUrl;
      download.download = filename;
      download.hidden = false;
      share.hidden = !navigator.canShare?.({files: [file]});
      status.textContent = `${canvas.width} × ${canvas.height} PNG`;
    } catch {
      if (attempt === generation) status.textContent = "画像を作成できませんでした。期間を短くしてお試しください。";
    }
  }
  for (const event of ["warai-data-updated", "warai:weekly-data"]) {
    document.addEventListener(event, () => { if (dialog.open) render(); });
  }
  form.onsubmit = event => { event.preventDefault(); render(); };
  share.onclick = () => navigator.share({files: [file]}).catch(error => {
    if (error.name !== "AbortError") status.textContent = "共有できない場合はPNG保存をお使いください。";
  });
  document.getElementById("weeklyOpen").onclick = () => {
    window.WaraiMonthly.closeDrawer();
    week(0);
    dialog.showModal();
    render();
  };
})();
