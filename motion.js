// Motion augments the existing controls. Data and navigation stay in their owners.
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const ease = "cubic-bezier(.23,1,.32,1)";
  const nav = document.querySelector(".bottom-nav-inner");
  function syncTab() {
    const active = nav.querySelector('[aria-expanded=true]') || nav.querySelector('[aria-current=page]');
    nav.style.setProperty("--tab", Math.max(0, [...nav.children].indexOf(active)));
  }
  new MutationObserver(syncTab).observe(nav, {
    attributes: true, subtree: true, attributeFilter: ["aria-current", "aria-expanded"]
  });
  syncTab();

  const toast = document.createElement("div");
  toast.className = "warai-toast";
  toast.role = "status";
  document.body.append(toast);
  let timeout;
  window.waraiToast = message => {
    clearTimeout(timeout);
    const host = document.querySelector("dialog[open]") || document.body;
    if (host !== toast.parentNode) host.append(toast);
    toast.textContent = message;
    toast.classList.add("visible");
    timeout = setTimeout(() => toast.classList.remove("visible"), 1700);
  };
  document.querySelector("#weeklyDownload").addEventListener("click", () => window.waraiToast("PNGの保存を開始しました"));

  const months = [
    ["#calendarGrid", "#prevMonth", "#nextMonth"],
    ["#streamCalendarGrid", "#streamPrevMonth", "#streamNextMonth"],
    ["#presaleRows", '[data-move="-1"]', '[data-move="1"]'],
    ["#monthlyListView", "#monthlyPrev", "#monthlyNext"]
  ];
  const running = new WeakMap();
  function reveal(node, x = 0) {
    if (!node || reduce.matches || !node.animate) return;
    const previous = running.get(node);
    const start = previous?.playState === "running" ? getComputedStyle(node) : null;
    const frame = {
      transform: start?.transform || (x ? `translateX(${x}px)` : "scale(.97)"),
      opacity: start?.opacity || .65
    };
    previous?.cancel();
    running.set(node, node.animate([frame, {transform: "none", opacity: 1}], {duration: 180, easing: ease}));
  }

  // Keep the outgoing cells at the finger's release position while the
  // real, interactive grid renders the next month. Never duplicate IDs.
  function leaveGrid(node, velocity) {
    if (reduce.matches || !node.animate || !node.matches(".calendar-grid,.stream-calendar-grid")) return;
    const rect = node.getBoundingClientRect();
    const copy = node.cloneNode(true);
    copy.removeAttribute("id");
    copy.querySelectorAll("[id]").forEach(child => child.removeAttribute("id"));
    copy.inert = true;
    copy.setAttribute("aria-hidden", "true");
    if (node.id === "calendarGrid") copy.classList.add("live-copy");
    Object.assign(copy.style, {
      position: "fixed", top: rect.top + "px", left: rect.left + "px",
      width: rect.width + "px", height: rect.height + "px", margin: "0",
      transform: "none", pointerEvents: "none", zIndex: 2
    });
    document.body.append(copy);
    const exit = copy.animate([{opacity: 1, transform: "none"},
      {opacity: 0, transform: `translateX(${Math.max(-90, Math.min(90, velocity * 75))}px)`}],
      {duration: 140, easing: ease});
    exit.onfinish = exit.oncancel = () => copy.remove();
  }

  // Capture before a renderer replaces the clicked control.
  let suppress;
  let gestureClick = false;
  document.addEventListener("click", event => {
    const target = event.target;
    if (suppress && suppress.contains(target) && event.detail) {
      event.preventDefault();
      event.stopImmediatePropagation();
      suppress = null;
      return;
    }
    if (!event.detail && !gestureClick) return;
    for (const [grid, prev, next] of months) {
      const direction = target.closest(prev) ? -1 : target.closest(next) ? 1 : 0;
      if (direction) {
        queueMicrotask(() => reveal(document.querySelector(grid), direction * 22));
        return;
      }
    }
    if (target.closest(".day-cell,.stream-day-cell")) {
      const grid = target.closest("#calendarGrid,#streamCalendarGrid");
      requestAnimationFrame(() => reveal(grid?.querySelector(".selected")));
    }
    const favorite = target.closest(".media-card [aria-pressed], .flyer-gallery [aria-pressed]");
    if (favorite) {
      const adding = favorite.getAttribute("aria-pressed") !== "true";
      window.waraiToast(adding ? "お気に入りに追加しました" : "お気に入りを解除しました");
    }
    if (target.closest("#favoriteButton")) requestAnimationFrame(() => reveal(document.querySelector("#favoriteButton")));
  }, true);

  // The browser owns vertical scrolling and pinch zoom. Only capture a
  // single pointer after its direction is clear, never on an ordinary tap.
  let drag;
  // Cancel native fling only after horizontal intent is established.
  // Otherwise Chromium can consume the next tap as a brake.
  for (const [selector] of months.slice(0, 3)) {
    document.querySelector(selector)?.addEventListener("touchmove", event => {
      if (drag?.tracking && event.cancelable && event.touches.length === 1) event.preventDefault();
    }, {passive: false});
  }
  function finish(cancelled, time) {
    const d = drag;
    if (!d) return;
    drag = null;
    if (!d.tracking) return;
    const {node, distance, monthsForGrid} = d;
    const velocity = time - d.time > 90 ? 0 : d.velocity;
    const projected = distance + velocity * 100;
    const changeMonth = monthsForGrid && !cancelled && Math.abs(distance) > 16 && Math.abs(projected) > 55;
    if (changeMonth) leaveGrid(node, velocity);
    node.style.transition = "";
    node.style.transform = "";
    if (monthsForGrid) {
      suppress = node;
      if (changeMonth) {
        gestureClick = true;
        document.querySelector(monthsForGrid[projected < 0 ? 2 : 1]).click();
        gestureClick = false;
      } else if (!reduce.matches) {
        reveal(node, distance);
      }
    } else if (!cancelled && distance > 12 && projected > Math.min(120, node.offsetHeight * .3)) {
      node.style.setProperty("--settle", velocity > .8 ? "160ms" : "240ms");
      node.querySelector("button").click();
      requestAnimationFrame(() => node.style.removeProperty("--settle"));
    }
  }
  document.addEventListener("pointerdown", event => {
    suppress = null;
    if (!event.isPrimary || event.button !== 0) return finish(true, event.timeStamp);
    if (event.pointerType === "mouse" && !event.target.closest(".sheet-handle,.stream-sheet-handle")) return;
    const handle = event.target.closest(".sheet-handle,.stream-sheet-handle");
    const monthsForGrid = months.slice(0, 3).find(([grid]) => event.target.closest(grid));
    const node = handle?.parentElement || (monthsForGrid && event.target.closest(monthsForGrid[0]));
    if (!node) return;
    drag = {node, monthsForGrid, id: event.pointerId, x: event.clientX, y: event.clientY,
      time: event.timeStamp, distance: 0, velocity: 0};
  });
  document.addEventListener("pointermove", event => {
    const d = drag;
    if (!d || event.pointerId !== d.id) return;
    const dx = event.clientX - d.x, dy = event.clientY - d.y;
    const delta = d.monthsForGrid ? dx : dy;
    if (!d.tracking) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 7) return;
      if (Math.abs(delta) < 1.35 * Math.abs(d.monthsForGrid ? dy : dx)) {
        drag = null;
        return;
      }
      const matrix = new DOMMatrixReadOnly(getComputedStyle(d.node).transform);
      d.offset = d.monthsForGrid ? matrix.m41 : matrix.m42;
      running.get(d.node)?.cancel();
      d.node.setPointerCapture(d.id);
      d.node.style.transition = "none";
      d.tracking = true;
    }
    d.velocity = (delta - d.distance) / Math.max(8, event.timeStamp - d.time);
    d.time = event.timeStamp;
    d.distance = delta;
    if (!reduce.matches) {
      d.node.style.transform = d.monthsForGrid
        ? `translateX(${d.offset + delta}px)`
        : `translateY(${Math.max(0, d.offset + delta)}px)`;
    }
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    document.addEventListener(type, event => {
      if (type === "lostpointercapture" && event.target !== drag?.node) return;
      if (event.pointerId === drag?.id) finish(type !== "pointerup", event.timeStamp);
    });
  }
  // Playbill: brief motion when actual content changes, never on scroll.
  function enter(node) {
    if (!node || reduce.matches || node.hidden || !node.getClientRects().length) return;
    node.classList.remove("playbill-enter");
    requestAnimationFrame(() => {
      if (!node.hidden && node.getClientRects().length) {
        node.classList.add("playbill-enter");
        setTimeout(() => node.classList.remove("playbill-enter"), 230);
      }
    });
  }
  document.addEventListener("warai:page", () => requestAnimationFrame(() => enter(document.querySelector(".page-section.show, #calendarView:not([style*='none'])"))));
  for (const name of ["monthly","media","presale"]) {
    document.addEventListener(`warai:${name}-open`, () => requestAnimationFrame(() => enter(document.querySelector({monthly:"#monthlyListView",media:"#mediaView",presale:"#presaleCalendarView"}[name]))));
  }
  document.addEventListener("click", event => {
    const t = event.target.closest("button,[role=button],a");
    if (!t) return;
    if (t.matches("#normalCalendarMode,#streamCalendarMode,#streamListMode,#streamLayoutCalendar")) requestAnimationFrame(()=>enter(document.querySelector("#streamCalendarView.show, #calendarView")));
    if (t.matches(".day-cell,#calendarWeekToggle,#allPerformersFilter,[data-performer-filter]")) requestAnimationFrame(()=>enter(document.querySelector("#daySection")));
    if (t.matches("[data-stream-status],[data-stream-filter]")) requestAnimationFrame(()=>enter(document.querySelector("#streamTicketList")));
  });
})();
