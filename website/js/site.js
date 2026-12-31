/* Hành vi phía trình duyệt cho trang đã dựng sẵn HTML (hiệu ứng, lọc dự án, form liên hệ). */
(function () {
  const page = document.body.dataset.page, reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = id => document.getElementById(id);

  // hiệu ứng hiện dần khi cuộn tới
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), {rootMargin: "0px 0px -8% 0px"});
  document.querySelectorAll(".rv,.fade").forEach(el => io.observe(el));
  const hero = $("hero"); if (hero) requestAnimationFrame(() => requestAnimationFrame(() => hero.classList.add("in")));

  // thanh menu: thu logo vào viên thuốc khi cuộn, đổi màu khi qua vùng tối
  const hd = $("hd");
  if (hd) {
    const tick = () => {
      hd.classList.toggle("docked", scrollY > 60);
      const dark = [...document.querySelectorAll("[data-dark='1']")].some(e => { const r = e.getBoundingClientRect(); return r.top <= 44 && r.bottom >= 44; });
      hd.classList.toggle("onDark", dark);
    };
    addEventListener("scroll", tick, {passive: true}); tick();
  }
  // menu trên điện thoại
  const mb = $("menuBtn");
  if (hd && mb) {
    const set = o => { hd.classList.toggle("open", o); mb.setAttribute("aria-expanded", o); };
    mb.addEventListener("click", () => set(!hd.classList.contains("open")));
    $("nav").addEventListener("click", e => { if (e.target.closest("a")) set(false); });
    document.addEventListener("click", e => { if (!e.target.closest(".navRight")) set(false); });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && hd.classList.contains("open")) { set(false); mb.focus(); } });
  }
  const top = $("toTop"); if (top) top.addEventListener("click", () => scrollTo({top: 0, behavior: "smooth"}));
  document.querySelectorAll(".lang a[href='#']").forEach(a => a.addEventListener("click", e => e.preventDefault()));

  // video Showreel nặng ~17 MB: chỉ tải sau khi trang đã sẵn sàng để không làm chậm lần hiển thị đầu
  const vid = document.querySelector("#reelFrame video");
  // giây 1–2 của video là đoạn chuyển cảnh đen: lần phát đầu vào thẳng giây thứ 3 (trùng ảnh bìa)
  if (vid) vid.addEventListener("loadedmetadata", () => { vid.currentTime = 3; }, {once: true});
  if (vid) { const go = () => { if (!vid.src) { vid.src = vid.dataset.src; vid.play().catch(() => {}); } }; if (document.readyState === "complete") setTimeout(go, 300); else addEventListener("load", () => setTimeout(go, 300)); }

  // trình duyệt chặn tự phát có tiếng nên video luôn bắt đầu ở chế độ tắt tiếng; khách bấm nút loa để nghe
  const snd = $("reelSound");
  if (vid && snd) {
    const show = () => { const on = !vid.muted, t = on ? snd.dataset.off : snd.dataset.on; snd.classList.toggle("on", on); snd.setAttribute("aria-label", t); snd.title = t; };
    snd.addEventListener("click", () => { vid.muted = !vid.muted; if (!vid.muted) { vid.volume = 1; if (!vid.src) vid.src = vid.dataset.src; vid.play().catch(() => {}); } });
    vid.addEventListener("volumechange", show); show();
    // cuộn qua khỏi video thì tự tắt tiếng
    new IntersectionObserver(es => { if (!es[es.length - 1].isIntersecting) vid.muted = true; }).observe(vid);
  }

  // khung video bay từ góc phải vào khung 16:9 khi cuộn
  const lerp = (a, b, p) => a + (b - a) * p, ease = p => 1 - Math.pow(1 - p, 3);
  let raf = 0;
  function reel() {
    const frame = $("reelFrame"), target = $("reelTarget"); if (!frame || !target) return;
    cancelAnimationFrame(raf);
    if (innerWidth <= 900) { target.appendChild(frame); frame.removeAttribute("style"); $("reelSound")?.removeAttribute("style"); return; }
    if (frame.parentNode === target) document.body.appendChild(frame);
    const place = () => {
      const vw = innerWidth, vh = innerHeight, w0 = Math.min(240, Math.max(160, vw * .16)), h0 = w0 * 4 / 3, l0 = vw - vw * .06 - w0, t0 = vh * .30, tr = target.getBoundingClientRect();
      const p = reduce ? 1 : Math.min(1, Math.max(0, scrollY / Math.max(1, tr.top + scrollY - vh * .12))), e = ease(p);
      frame.style.left = lerp(l0, tr.left, e) + "px"; frame.style.top = lerp(t0, tr.top, e) + "px";
      frame.style.width = lerp(w0, tr.width, e) + "px"; frame.style.height = lerp(h0, tr.height, e) + "px";
      frame.style.transform = `rotate(${lerp(-3, 0, e)}deg)`; frame.style.boxShadow = e > .98 ? "none" : "";
      frame.style.borderColor = e > .98 ? "transparent" : ""; frame.querySelector(".reelTag").style.opacity = e > .6 ? 0 : 1; frame.style.zIndex = e > .98 ? 1 : 40;
      // video phóng to cao hơn màn hình: giữ nút loa trong phần đang nhìn thấy
      const sb = $("reelSound"), ft = lerp(t0, tr.top, e), fh = lerp(h0, tr.height, e);
      if (sb) sb.style.bottom = Math.min(Math.max(12, ft + fh - vh + 20), Math.max(12, fh - 56)) + "px";
      raf = requestAnimationFrame(place);
    };
    place();
  }
  if (page === "home") { reel(); addEventListener("resize", reel); }

  // danh sách dịch vụ ở trang chủ: rê chuột đổi ô xem trước
  const list = $("svcList");
  if (list) {
    const tile = $("pvTile"), idx = $("pvIdx"), txt = $("pvText");
    const set = a => { list.querySelectorAll(".listItem").forEach(x => x.classList.toggle("act", x === a)); tile.className = "previewTile " + a.dataset.tile; idx.textContent = String(+a.dataset.i + 1).padStart(2, "0"); txt.textContent = a.dataset.text;
      tile.querySelectorAll(".ball").forEach(b => b.remove()); if (a.dataset.i === "8") tile.insertAdjacentHTML("afterbegin", '<span class="ball"></span>'); };
    list.querySelectorAll(".listItem").forEach(a => { a.addEventListener("mouseenter", () => set(a)); a.addEventListener("focus", () => set(a)); });
  }

  // lọc dự án
  const box = $("filters");
  if (box) {
    const cats = ["all", "branding", "digital", "production", "pickleball"];
    const apply = f => { box.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.f === f)); document.querySelectorAll("#wgrid .card").forEach(c => { c.style.display = f === "all" || c.dataset.cat === f ? "" : "none"; }); };
    box.addEventListener("click", e => { const b = e.target.closest("button"); if (b) apply(b.dataset.f); });
    const q = new URLSearchParams(location.search).get("f"); if (q && cats.includes(q)) apply(q);
  }

  // form liên hệ → app nội bộ
  const f = $("cform");
  if (f) {
    const err = $("formErr"), b = $("sendBtn"), d = f.dataset;
    f.addEventListener("submit", async e => {
      e.preventDefault(); err.textContent = "";
      if (!f.reportValidity()) return;
      const body = Object.fromEntries(new FormData(f)); b.disabled = true; b.firstElementChild.textContent = d.sending;
      try {
        const r = await fetch(d.endpoint, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({...body, lang: d.lang})});
        if (!r.ok) throw new Error("http " + r.status);
        const w = $("formWrap"); w.replaceChildren();
        const s = document.createElement("div"); s.className = "success";
        const h = document.createElement("h3"); h.className = "successTitle"; h.textContent = d.okTitle;
        const p = document.createElement("p"); p.className = "successBody"; p.textContent = d.okBody; s.append(h, p); w.append(s);
      } catch (_) { err.textContent = d.err; b.disabled = false; b.firstElementChild.textContent = d.send; }
    });
  }
})();
