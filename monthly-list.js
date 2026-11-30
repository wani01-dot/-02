(() => {
  const api = window.WaraiMonthly;
  const view = document.getElementById("monthlyListView");
  if (!api || !view) return;

  const weekdays = ["日", "月", "火", "水", "木", "金", "土"];
  const pad = value => String(value).padStart(2, "0");
  const escape = value => String(value ?? "").replace(/[&<>"']/g, char =>
    ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[char]);
  let month = api.getMonth();
  let filter = "";

  function render() {
    if (view.hidden) return;
    const year = month.getFullYear();
    const index = month.getMonth();
    const prefix = `${year}-${pad(index + 1)}`;
    const performers = api.getPerformers();
    const byDate = new Map();
    for (const group of api.getGroups()) {
      if (!group.date.startsWith(prefix) || filter && !group.trackedPerformers.includes(filter)) continue;
      if (!byDate.has(group.date)) byDate.set(group.date, []);
      byDate.get(group.date).push(group);
    }

    view.innerHTML = `
      <div class="monthly-head">
        <button id="monthlyPrev" type="button" aria-label="前の月">‹</button>
        <input id="monthlyMonth" aria-label="年月" type="month" value="${prefix}">
        <button id="monthlyNext" type="button" aria-label="次の月">›</button>
        <button id="monthlyToday" type="button">今月</button>
        <label>出演者 <select id="monthlyFilter"><option value="">すべて</option>
          ${performers.map(p => `<option value="${escape(p.id)}">${escape(p.name)}</option>`).join("")}
        </select></label>
      </div>
      ${Array.from({length: new Date(year, index + 1, 0).getDate()}, (_, i) => {
        const day = i + 1;
        const date = `${prefix}-${pad(day)}`;
        const weekday = new Date(year, index, day).getDay();
        const events = byDate.get(date) || [];
        return `<div class="monthly-day">
          <time class="monthly-date" datetime="${date}" data-weekday="${weekday}">${day} ${weekdays[weekday]}</time>
          <div>${events.map(group => {
            const cast = performers.filter(p => group.trackedPerformers.includes(p.id));
            const url = window.WaraiPrograms.listenLink(group.radio);
            return `<button type="button" class="monthly-event" data-key="${escape(group.key)}">
              ${cast.map(p => `<span class="mini-badge" style="background:${escape(p.color)}">${escape(p.short || p.name)}</span>`).join("")}
              ${group.radio ? "🎙 " : ""}${escape(group.startTime || "--:--")} ${escape(group.title)}
              <small>${escape([group.radio?.status || group.radio?.kind, group.records.some(row => row.category === "stream") ? "配信" : "", group.venue, cast.map(p => p.name).join("・")].filter(Boolean).join("　"))}</small>
            </button>${url ? `<a class="radio-listen" target="_blank" rel="noopener noreferrer" href="${escape(url)}">stand.fmで聴く ↗</a>` : ""}`;
          }).join("")}</div></div>`;
      }).join("")}`;

    function changeMonth(id, value) {
      month = value;
      render();
      view.querySelector(id)?.focus();
    }
    view.querySelector("#monthlyPrev").onclick = () => changeMonth("#monthlyPrev", new Date(year, index - 1, 1));
    view.querySelector("#monthlyNext").onclick = () => changeMonth("#monthlyNext", new Date(year, index + 1, 1));
    view.querySelector("#monthlyToday").onclick = () => changeMonth("#monthlyToday", new Date());
    view.querySelector("#monthlyMonth").onchange = event => {
      const [targetYear, targetMonth] = event.target.value.split("-").map(Number);
      if (targetYear && targetMonth) changeMonth("#monthlyMonth", new Date(targetYear, targetMonth - 1, 1));
    };
    const select = view.querySelector("#monthlyFilter");
    select.value = filter;
    select.onchange = () => {
      filter = select.value;
      render();
      view.querySelector("#monthlyFilter")?.focus();
    };
    view.querySelectorAll("[data-key]").forEach(button => {
      button.onclick = () => api.open(button.dataset.key);
    });
  }

  document.addEventListener("warai:monthly-open", render);
  document.addEventListener("warai-data-updated", render);
})();
