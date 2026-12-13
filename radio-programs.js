(() => {
  const dayMs = 86400000;
  const weekdays = "日月火水木金土";
  const programsUrl = id => "https://stand.fm/channels/" + id;
  const jstDay = time => new Date(time + 9 * 3600000).toISOString().slice(0, 10);
  const jstDate = day => Date.parse(day + "T00:00:00+09:00");

  // One-off broadcasts that are not part of the stand.fm feeds.
  const oneOffBroadcasts = [
    {
      "id": "abc-gacchanko|2026-12-16T02:00:00+09:00",
      "title": "マリーマリー×軟水の火曜がっちゃんこ（ゲスト：柏木成彦）",
      "program": "火曜がっちゃんこ",
      "station": "ABCラジオ",
      "airAt": "2026-12-16T02:00:00+09:00",
      "endAt": "2026-12-16T03:00:00+09:00",
      "status": "放送予定",
      "kind": "放送",
      "performers": [
        "nansui"
      ],
      "cast": [
        "マリーマリー",
        "軟水",
        "柏木成彦（素敵じゃないか）"
      ],
      "sourceUrl": "https://prtimes.jp/main/html/rd/p/000000822.000040629.html",
      "listenUrl": "https://radiko.jp/r_seasons/51425"
    },
  ];

  function combine(programs, episodes, now = Date.now()) {
    const result = [...episodes];
    for (const row of oneOffBroadcasts) {
      if (!result.some(existing => existing.id === row.id ||
        (existing.station === row.station && existing.program === row.program &&
         Date.parse(existing.airAt) === Date.parse(row.airAt)))) {
        result.push(Date.parse(row.endAt) <= now ? {...row, status: "放送終了"} : row);
      }
    }
    const monday = jstDate(jstDay(now));
    const start = monday - ((new Date(monday + 9 * 3600000).getUTCDay() + 6) % 7) * dayMs;
    for (const program of programs) {
      const channelUrl = programsUrl(program.id);
      const slots = [];
      for (let value = start; value < start + 63 * dayMs; value += dayMs) {
        const date = jstDay(value);
        if (date < program.effectiveFrom || new Date(value + 9 * 3600000).getUTCDay() !== program.weekday) continue;
        const change = program.exceptions?.[date];
        const airAt = change?.airAt || date + "T" + program.time + ":00+09:00";
        if (!Number.isFinite(Date.parse(airAt))) continue;
        slots.push({date, airAt, paused: change?.status === "休止", delayed: change?.status === "延期"});
      }
      const taken = new Set();
      const releases = episodes.filter(row => row.channelId === program.id && !row.special &&
        (row.publishedAt || row.scheduledAt));
      for (const row of releases.sort((a, b) => Date.parse(a.airAt) - Date.parse(b.airAt))) {
        const actual = Date.parse(row.scheduledAt || row.publishedAt);
        const maxShift = row.scheduledAt ? 1000 : 48 * 3600000;
        const candidates = slots.filter(slot => !slot.paused && !taken.has(slot.date) &&
          Math.abs(Date.parse(slot.airAt) - actual) <= maxShift);
        candidates.sort((a, b) => Math.abs(Date.parse(a.airAt) - actual) - Math.abs(Date.parse(b.airAt) - actual));
        if (candidates.length) taken.add(candidates[0].date);
      }
      for (const slot of slots) {
        if (taken.has(slot.date) || Date.parse(slot.airAt) < now - 7 * dayMs) continue;
        const status = slot.paused ? "休止" : slot.delayed ? "延期" :
          Date.parse(slot.airAt) > now ? "更新予定" : "配信確認中";
        result.push({id: "standfm-slot|" + program.id + "|" + slot.date, channelId: program.id,
          title: program.name, program: program.name, station: "stand.fm", airAt: slot.airAt,
          status, cast: program.cast, performers: program.performers, kind: "放送",
          channelUrl, listenUrl: channelUrl, sourceUrl: channelUrl, forecast: true});
      }
    }
    return result;
  }

  function listenLink(row) {
    if (!row || !row.channelId) return "";
    for (const value of [row.listenUrl, row.channelUrl, programsUrl(row.channelId)]) {
      try {
        const url = new URL(value);
        if (url.origin === "https://stand.fm" && /^\/(?:channels|episodes)\/[0-9a-f]{24}\/?$/i.test(url.pathname)) {
          return url.href;
        }
      } catch {}
    }
    return "";
  }

  function renderProgramDirectory(root, programs, performers) {
    root.replaceChildren();
    for (const program of programs) {
      const row = document.createElement("article");
      row.className = "radio-program";
      const name = document.createElement("h3");
      name.textContent = program.name;
      const time = document.createElement("p");
      time.textContent = `毎週${weekdays[program.weekday]}曜日 ${program.time}（JST）`;
      const credit = document.createElement("p");
      for (const actor of performers.filter(item => program.performers.includes(item.id))) {
        const badge = document.createElement("span");
        badge.className = "media-credit";
        badge.style.borderColor = actor.color;
        badge.textContent = program.cast.find(cast => cast.startsWith(actor.name)) || actor.name;
        credit.append(badge);
      }
      const link = document.createElement("a");
      link.href = programsUrl(program.id);
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "stand.fmで聴く ↗";
      row.append(name, time, credit, link);
      root.append(row);
    }
  }

  window.WaraiPrograms = {combine, listenLink, programsUrl, renderProgramDirectory};
})();
