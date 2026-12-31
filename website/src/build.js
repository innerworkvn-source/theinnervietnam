/* Dựng website tĩnh: mỗi trang, mỗi ngôn ngữ là một file HTML có sẵn chữ (tốt cho Google). Chạy: node src/build.js  →  dist/ */
const fs = require("fs"), path = require("path");
global.window = {};
const {CONTENT: C, SITE: S, SLUGS, ROUTES} = require("./content.js");
const ROOT = path.join(__dirname, ".."), OUT = path.join(ROOT, "dist"), LANGS = ["vi", "en"];
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const ver = f => require("crypto").createHash("md5").update(fs.readFileSync(path.join(ROOT, f))).digest("hex").slice(0, 8);
const plain = s => s.replace(/\*/g, "");
const abs = p => S.url + p;
const TILES = ["t-green", "t-ink", "t-orange", "t-gd"];
const IMG = {0: "/assets/branding_mockup.png", 1: "/assets/web_mockup.png"};
const arrow = '<span class="ar" aria-hidden="true"><span>→</span><span>→</span></span>';
const btn = (href, label, cls = "") => `<a class="btn primary ${cls}" href="${href}"><span>${esc(label)}</span>${arrow}</a>`;
const realSocials = () => S.socials.filter(([, h]) => h && h !== "#");

// chữ có dấu *...* là chữ nghiêng serif; tách từng từ để làm hiệu ứng trượt lên (aria-label giữ nguyên câu cho trình đọc)
function rv(text, extra = "") {
  const out = []; let serif = false;
  text.split(/(\*)/).forEach(part => { if (part === "*") { serif = !serif; return; } part.split(/\s+/).filter(Boolean).forEach(w => out.push([w, serif])); });
  return `<span class="rv ${extra}" aria-label="${esc(plain(text))}">` + out.map(([w, s]) => `<span class="g" aria-hidden="true"><span class="m"><span class="w${s ? " serif" : ""}">${esc(w)}</span></span></span>`).join("") + "</span>";
}

function other(lang) { return lang === "vi" ? "en" : "vi"; }
// đường dẫn tương đương ở ngôn ngữ còn lại
function pathFor(page, lang) {
  const R = ROUTES[lang];
  if (page === "home") return R.home;
  if (page.startsWith("service-")) return R.service(+page.slice(8));
  return R[page];
}

function header(lang, page) {
  const t = C[lang].nav, R = ROUTES[lang], cur = page.startsWith("service-") ? "services" : page;
  const links = [[R.services, t.services, "services"], [R.showcase, t.showcase, "showcase"], [R.contact, t.contact, "contact"], [R.showcase + "?f=pickleball", t.pickleball, "pickleball"]];
  const mark = '<span class="logoMark"><img class="c" src="/assets/logo.svg" alt="" width="44" height="44"><img class="wh" src="/assets/logo-mono.svg" alt="" width="44" height="44"></span>';
  const alt = pathFor(page, other(lang));
  return `<header class="hd" id="hd"><div class="container bar"><a class="logoFree" href="${R.home}" aria-label="The Inner Vietnam">${mark}</a>
<div class="navRight"><a class="logoDock" href="${R.home}" aria-label="The Inner Vietnam">${mark}</a><nav class="nav" id="nav" aria-label="Primary">${links.map(([h, l, k]) => `<a class="navLink${cur === k ? " active" : ""}" href="${h}">${esc(l)}</a>`).join("")}</nav>
<span class="navDivider"></span><div class="lang"><a href="${lang === "en" ? "#" : alt}" hreflang="en" lang="en" class="${lang === "en" ? "on" : ""}">EN</a><span>/</span><a href="${lang === "vi" ? "#" : alt}" hreflang="vi" lang="vi" class="${lang === "vi" ? "on" : ""}">VI</a></div><button class="menuBtn" id="menuBtn" type="button" aria-controls="nav" aria-expanded="false" aria-label="${esc(t.menu)}"><span></span><span></span></button></div></div></header>`;
}

function footer(lang) {
  const f = C[lang].footer, n = C[lang].nav, R = ROUTES[lang];
  return `<footer class="ft"><div class="container">
<div class="statement"><p class="quote">${esc(f.tag)}</p><div class="author"><span class="authorName">${esc(f.brand)}</span><span class="authorRole">${esc(f.sub)}</span></div></div>
<div class="cta2"><a class="ctaLink" href="${R.contact}">${esc(f.cta)}</a></div>
<div class="columns">
<div class="column"><span class="columnLabel">${esc(f.general)}</span><a href="mailto:${S.email}">${S.email}</a><span class="columnLabel">${esc(f.newBiz)}</span><a href="${R.contact}">${esc(f.newBizLink)}</a></div>
<div class="column"><span class="columnLabel">${esc(f.sitemap)}</span><a href="${R.home}">${esc(f.home)}</a><a href="${R.showcase}">${esc(n.showcase)}</a><a href="${R.services}">${esc(n.services)}</a><a href="${R.contact}">${esc(n.contact)}</a></div>
<div class="column"><span class="columnLabel">${esc(f.studio)}</span><span>${esc(f.city)}</span><a href="tel:${S.tel}">${S.phone}</a></div>
<div class="column">${realSocials().length ? `<span class="columnLabel">${esc(f.social)}</span>${realSocials().map(([l, h]) => `<a href="${esc(h)}" rel="noopener" target="_blank">${esc(l)}</a>`).join("")}` : ""}<button class="back" type="button" id="toTop">${esc(f.top)}</button><p class="rights">© ${new Date().getFullYear()} The Inner Vietnam. ${esc(f.rights)}</p></div>
</div></div></footer>`;
}

const ctaBanner = lang => { const c = C[lang].cta; return `<section class="section cta" data-dark="1"><div class="container inner"><span class="eyebrow" style="color:#ffffffa6">${esc(c.eyebrow)}</span><h2>${rv(c.title)}</h2><p class="fade">${esc(c.body)}</p><div class="bw fade">${btn(ROUTES[lang].contact, c.btn, "lg")}</div></div></section>`; };

function card(lang, i, cls) {
  const p = C[lang].projects[i], cat = C[lang].cats[p[1]];
  const visual = IMG[i] ? `<div class="imgw"><img src="${IMG[i]}" alt="${esc(p[0])}" width="1920" height="1440" loading="lazy" decoding="async"></div>`
    : `<div class="imgw"><div class="tile ${TILES[(i + 2) % 4]}" role="img" aria-label="${esc(p[0])}">${p[1] === "pickleball" ? '<span class="ball"></span>' : ""}<span class="tileTitle">${esc(p[0].split(" — ")[0])}</span></div></div>`;
  return `<article class="card ${cls} fade" data-cat="${p[1]}"><div class="overlay"><span>${esc(cat)}</span><span>${p[2]}</span></div>${visual}<div class="info"><h3 class="title">${esc(p[0])}</h3><span class="meta">${esc(cat)} — ${p[2]}</span></div></article>`;
}
const clients = () => { const logos = Array.from({length: 24}, (_, i) => `<div class="logoItem"><img src="/assets/clients/client-${String(i + 1).padStart(2, "0")}.png" alt="" width="140" height="56" loading="lazy" decoding="async"></div>`).join(""); return `<div class="marqueeWrap" aria-hidden="true"><div class="marquee"><div class="track">${logos}${logos}</div></div></div>`; };

const pages = {
  home(lang) {
    const t = C[lang], h = t.hero, i = t.intro, R = ROUTES[lang];
    return `<section class="hero" id="hero"><div class="container inner"><span class="eyebrow">${esc(h.eyebrow)}</span>
<h1><span class="lw"><span class="ln">${esc(h.l1)}</span></span><span class="lw"><span class="ln l2 serif acc">${esc(h.l2)}</span></span><span class="lw"><span class="ln l3 acc">${esc(h.l3)}</span></span></h1>
<div class="bottom"><p class="sub">${esc(h.sub)}</p><div class="ctaRow">${btn(R.contact, h.cta, "lg")}</div></div></div>
<div class="reelProxy" id="reelProxy"></div><div class="scrollCue"><span class="scrollLine"></span>${esc(h.scroll)}</div></section>
<section class="reelSection" data-dark="0"><div class="container reelStage"><div class="reelTarget" id="reelTarget"></div></div></section>
<div class="reelFrame" id="reelFrame"><video data-src="/assets/hero-video.mp4" poster="/assets/hero-poster.jpg" autoplay muted loop playsinline preload="none" aria-label="${esc(h.reel)}"></video><span class="reelTag">${esc(h.reel)}</span><button type="button" class="reelSound" id="reelSound" data-on="${esc(h.soundOn)}" data-off="${esc(h.soundOff)}" aria-label="${esc(h.soundOn)}" title="${esc(h.soundOn)}"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path class="sOn" d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11"/><path class="sOff" d="m16 9.5 5 5m0-5-5 5"/></svg></button></div>
<section class="section intro"><div class="container"><div class="top"><div class="headingCol"><span class="eyebrow">${esc(i.eyebrow)}</span><h2>${rv(i.title)}</h2></div><p class="body fade">${esc(i.body)}</p></div>
<div class="stats"><span class="industriesLabel">${esc(i.label)}</span><div class="industriesRow">${i.inds.map(([a, b]) => `<div class="stat fade"><span class="statValue serif">${esc(a)}</span><span class="statLabel">${esc(b)}</span></div>`).join("")}</div></div></div></section>
<section class="section work"><div class="container"><div class="header"><div><span class="eyebrow">${esc(t.work.eyebrow)}</span><h2 class="headerTitle">${rv(t.work.title)}</h2></div><a class="viewAll" href="${R.showcase}">${esc(t.work.all)}</a></div>
<div class="wgrid asym">${[[0, "large"], [1, "small"], [2, "small"], [3, "large"]].map(([k, c]) => card(lang, k, c)).join("")}</div></div></section>
<section class="section svc"><div class="container"><div class="heroBlock"><h2 class="heroTitle gr">${rv(t.svcHome.title)}</h2></div>
<div class="body"><div class="grid"><ul class="list" id="svcList">${t.services.map((s, k) => `<li><a class="listItem${k === 0 ? " act" : ""}" href="${R.service(k)}" data-i="${k}" data-text="${esc(s[1])}" data-tile="${TILES[k % 4]}"><span class="listIndex">${String(k + 1).padStart(2, "0")}</span><span class="listTitle">${esc(s[0])}</span><span class="listArrow">→</span></a></li>`).join("")}</ul>
<aside class="preview"><div class="previewInner"><div class="previewTile t-green" id="pvTile"><span class="previewIndex" id="pvIdx">01</span></div><p class="previewText" id="pvText">${esc(t.services[0][1])}</p>
<a class="viewAll" href="${R.services}">${esc(t.svcHome.all)}</a></div></aside></div></div>${clients()}</div></section>`;
  },
  services(lang) {
    const t = C[lang], sp = t.svcPage, vm = t.vm, pr = t.process, R = ROUTES[lang];
    return `<section class="pageHero"><div class="container"><div class="content"><span class="eyebrow">${esc(sp.eyebrow)}</span><h1>${rv(sp.title)}</h1><p class="pbody fade">${esc(sp.body)}</p></div></div></section>
<section class="section" style="padding-top:0"><div class="container"><div class="fullList">${t.services.map((s, k) => `<div class="fullItem"><span class="fullIndex">${String(k + 1).padStart(2, "0")}</span>
<div class="fullContent"><h2 class="fullTitle"><a href="${R.service(k)}">${esc(s[0])}</a></h2><p class="fullDescription">${esc(s[2])}</p><div class="deliverables"><span class="deliverablesLabel">${esc(sp.incl)}</span><ul>${s[3].map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></div>
<div class="fullTile ${TILES[k % 4]}">${k === 8 ? '<span class="ball" style="width:64px;height:64px;top:20%;right:18%"></span>' : ""}</div></div>`).join("")}</div></div></section>
<section class="section principles"><div class="container"><div class="sectionHeader"><span class="eyebrow">${esc(vm.eyebrow)}</span><h2>${rv(vm.title)}</h2></div>
<div class="vmGrid"><div class="vmBlock"><span class="vmLabel">${esc(vm.vision)}</span><p class="vmText">${esc(vm.visionText)}</p></div><div class="vmBlock"><span class="vmLabel">${esc(vm.mission)}</span><p class="vmText">${esc(vm.missionText)}</p></div></div>
<div class="valuesWrap"><span class="valuesLabel">${esc(vm.values)}</span><div class="valuesGrid">${vm.list.map(([a, b]) => `<div class="value fade"><h3 class="valueTitle">${esc(a)}</h3><p class="valueDesc">${esc(b)}</p></div>`).join("")}</div></div></div></section>
<section class="section principles" style="padding-top:0"><div class="container"><div class="sectionHeader"><span class="eyebrow">${esc(pr.eyebrow)}</span><h2>${rv(pr.title)}</h2></div>
<div class="processGrid five">${pr.steps.map(([a, b], k) => `<div class="step fade"><span class="stepIndex">${String(k + 1).padStart(2, "0")}</span><h3 class="stepTitle">${esc(a)}</h3><p class="stepDesc">${esc(b)}</p></div>`).join("")}</div></div></section>${ctaBanner(lang)}`;
  },
  service(lang, k) {
    const t = C[lang], s = t.services[k], R = ROUTES[lang], sp = t.svcPage, x = t.seo, i = t.intro;
    return `<section class="pageHero"><div class="container"><div class="content"><nav class="crumbs" aria-label="breadcrumb"><a href="${R.home}">${esc(x.crumbHome)}</a> / <a href="${R.services}">${esc(t.nav.services)}</a></nav><span class="eyebrow">${String(k + 1).padStart(2, "0")} — ${esc(t.nav.services)}</span><h1>${esc(s[0])}</h1><p class="pbody">${esc(s[1])}</p></div></div></section>
<section class="section" style="padding-top:0"><div class="container"><div class="fullItem" style="border-top:0;padding-top:0"><span class="fullIndex"></span>
<div class="fullContent"><p class="fullDescription" style="color:var(--color-ink)">${esc(s[2])}</p><div class="deliverables"><span class="deliverablesLabel">${esc(sp.incl)}</span><ul>${s[3].map(y => `<li>${esc(y)}</li>`).join("")}</ul></div>
<div style="margin-top:24px">${btn(R.contact, t.cta.btn, "lg")}</div></div>
<aside class="procTile ${["t-green", "t-ink", "t-gd"][k % 3]}"><h2 class="procLabel">${esc(t.process.eyebrow)}</h2><ol>${t.process.steps.map(([a], j) => `<li><span class="serif">${String(j + 1).padStart(2, "0")}</span>${esc(a)}</li>`).join("")}</ol></aside></div>
<div class="indLine"><span class="deliverablesLabel">${esc(x.industries)}</span><p>${i.inds.map(([a, b]) => `<strong>${esc(a)}</strong> — ${esc(b)}`).join(" · ")}</p></div></div></section>
<section class="section principles" style="padding-top:0"><div class="container"><div class="sectionHeader"><h2>${esc(x.related)}</h2></div><ul class="relList">${t.services.map((y, j) => j === k ? "" : `<li><a href="${R.service(j)}"><span class="listIndex">${String(j + 1).padStart(2, "0")}</span><span>${esc(y[0])}</span></a></li>`).join("")}</ul>
<p style="margin-top:24px"><a class="viewAll" href="${R.services}">${esc(x.back)}</a></p></div></section>${ctaBanner(lang)}`;
  },
  showcase(lang) {
    const t = C[lang], s = t.showcase;
    return `<section class="pageHero"><div class="container"><div class="content"><span class="eyebrow">${esc(s.eyebrow)}</span><h1>${rv(s.title)}</h1><p class="pbody fade">${esc(s.body)}</p></div></div></section>
<section class="section work" style="padding-top:var(--space-16)"><div class="container"><div class="filters" id="filters">${["all", "branding", "digital", "production", "pickleball"].map(k => `<button type="button" data-f="${k}" class="${k === "all" ? "on" : ""}">${esc(t.cats[k])}</button>`).join("")}</div>
<div class="wgrid full" id="wgrid">${t.projects.map((_, k) => card(lang, k, "")).join("")}</div></div></section>${ctaBanner(lang)}`;
  },
  contact(lang) {
    const t = C[lang], c = t.contact, soc = realSocials();
    return `<section class="pageHero"><div class="container"><div class="content"><span class="eyebrow">${esc(c.eyebrow)}</span><h1>${rv(c.title)}</h1><p class="pbody fade">${esc(c.body)}</p></div></div></section>
<section class="section" style="padding-top:var(--space-16)"><div class="container"><div class="cgrid"><div class="infoCol">
<div class="infoBlock"><span class="infoLabel">${esc(c.email)}</span><span class="infoValue"><a href="mailto:${S.email}">${S.email}</a></span></div>
<div class="infoBlock"><span class="infoLabel">${esc(c.phone)}</span><span class="infoValue"><a href="tel:${S.tel}">${S.phone}</a></span></div>
<div class="infoBlock"><span class="infoLabel">${esc(c.studio)}</span><span class="infoValue">${esc(t.footer.city)}</span></div>
${soc.length ? `<div class="infoBlock"><span class="infoLabel">${esc(c.follow)}</span><div class="socialRow">${soc.map(([l, h]) => `<a href="${esc(h)}" rel="noopener" target="_blank">${esc(l)}</a>`).join("")}</div></div>` : ""}</div>
<div id="formWrap"><form class="form" id="cform" novalidate data-endpoint="${esc(S.contactEndpoint)}" data-lang="${lang}" data-sending="${esc(c.sending)}" data-send="${esc(c.send)}" data-ok-title="${esc(c.okTitle)}" data-ok-body="${esc(c.okBody)}" data-err="${esc(c.err)}"><div class="frow"><div class="field"><label for="name">${esc(c.name)}</label><input id="name" name="name" type="text" required maxlength="120" autocomplete="name"></div>
<div class="field"><label for="email">${esc(c.mail)}</label><input id="email" name="email" type="email" required maxlength="160" autocomplete="email"></div></div>
<div class="field"><label for="budget">${esc(c.budget)}</label><select id="budget" name="budget"><option value="" disabled selected>—</option>${c.budgets.map(b => `<option value="${esc(b)}">${esc(b)}</option>`).join("")}</select></div>
<div class="field"><label for="message">${esc(c.msg)}</label><textarea id="message" name="message" required maxlength="3000"></textarea></div>
<input class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true">
<div class="submitRow"><button class="btn primary" type="submit" id="sendBtn"><span>${esc(c.send)}</span>${arrow}</button><span class="formErr" id="formErr" role="alert"></span></div></form></div></div></div></section>`;
  },
  notfound(lang) { return `<section class="page404"><div class="container"><h1>404</h1><p style="margin-top:20px;color:var(--color-mute)">${esc(C[lang].notFound)}</p><p style="margin-top:24px"><a class="viewAll" href="${ROUTES[lang].home}">${esc(C[lang].footer.home)}</a></p></div></section>`; }
};

function trim(s, n = 158) { s = s.replace(/\s+/g, " ").trim(); if (s.length <= n) return s; const cut = s.slice(0, n); return cut.slice(0, cut.lastIndexOf(" ")).replace(/[,;:—-]+$/, "") + "…"; }

function meta(lang, page) {
  const x = C[lang].seo, R = ROUTES[lang];
  if (page.startsWith("service-")) { const k = +page.slice(8); return {title: x.svc[k], desc: trim(C[lang].services[k][2])}; }
  return {title: x[page][0], desc: x[page][1]};
}

function jsonld(lang, page, m, url) {
  const R = ROUTES[lang], t = C[lang], same = realSocials().map(([, h]) => h);
  const org = {"@type": ["ProfessionalService", "Organization"], "@id": S.url + "/#org", name: S.name, url: S.url + "/", logo: abs("/assets/logo.svg"), image: abs("/assets/branding_mockup.png"),
    telephone: S.tel, email: S.email, description: C.vi.seo.home[1], address: {"@type": "PostalAddress", addressLocality: "Đà Nẵng", addressCountry: "VN"}, areaServed: [{"@type": "City", name: "Đà Nẵng"}, {"@type": "Country", name: "Việt Nam"}],
    knowsAbout: ["Digital marketing", "Branding", "SEO", "Brand identity", "Pickleball", "Hospitality marketing", "F&B marketing"], ...(same.length ? {sameAs: same} : {})};
  const g = [org];
  if (page === "home") g.push({"@type": "WebSite", "@id": S.url + "/#site", url: S.url + "/", name: S.name, inLanguage: ["vi", "en"], publisher: {"@id": S.url + "/#org"}});
  if (page.startsWith("service-")) {
    const k = +page.slice(8), s = t.services[k];
    g.push({"@type": "Service", name: s[0], description: s[2], serviceType: s[0], provider: {"@id": S.url + "/#org"}, areaServed: "Đà Nẵng, Việt Nam", url});
    g.push({"@type": "BreadcrumbList", itemListElement: [[t.seo.crumbHome, R.home], [t.nav.services, R.services], [s[0], R.service(k)]].map(([n, p], i) => ({"@type": "ListItem", position: i + 1, name: n, item: abs(p)}))});
  } else if (page !== "home") {
    g.push({"@type": "BreadcrumbList", itemListElement: [[t.seo.crumbHome, R.home], [t.nav[page] || page, R[page]]].map(([n, p], i) => ({"@type": "ListItem", position: i + 1, name: n, item: abs(p)}))});
  }
  return JSON.stringify({"@context": "https://schema.org", "@graph": g}).replace(/</g, "\\u003c");
}

function html(lang, page, body, noindex = false) {
  const m = meta(lang, page) || {title: "404", desc: ""}, p = pathFor(page, lang), url = abs(p), al = other(lang);
  const alts = noindex ? "" : `<link rel="alternate" hreflang="${lang}" href="${url}"><link rel="alternate" hreflang="${al}" href="${abs(pathFor(page, al))}"><link rel="alternate" hreflang="x-default" href="${abs(pathFor(page, "vi"))}">`;
  const og = noindex ? "" : `<meta property="og:type" content="website"><meta property="og:site_name" content="The Inner Vietnam"><meta property="og:title" content="${esc(m.title)}"><meta property="og:description" content="${esc(m.desc)}"><meta property="og:url" content="${url}"><meta property="og:locale" content="${lang === "vi" ? "vi_VN" : "en_US"}"><meta property="og:locale:alternate" content="${al === "vi" ? "vi_VN" : "en_US"}"><meta property="og:image" content="${abs("/assets/branding_mockup.png")}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="${esc(m.title)}"><meta name="twitter:description" content="${esc(m.desc)}"><meta name="twitter:image" content="${abs("/assets/branding_mockup.png")}">`;
  return `<!doctype html>
<html lang="${lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(m.title)}</title>
${noindex ? '<meta name="robots" content="noindex,follow">' : `<meta name="description" content="${esc(m.desc)}"><link rel="canonical" href="${url}">`}
<meta name="theme-color" content="#005c4d">
${alts}
${og}
<link rel="icon" href="/assets/logo.svg" type="image/svg+xml">
<link rel="preload" href="/assets/fonts/VoldaSans.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/css/styles.css?v=${ver("css/styles.css")}">
${noindex ? "" : `<script type="application/ld+json">${jsonld(lang, page, m, url)}</script>`}
<noscript><style>.rv .w,.fade{transform:none!important;opacity:1!important}.hero .ln{transform:none!important}.menuBtn{display:none!important}.hd .nav{display:flex!important}</style></noscript>
</head>
<body data-page="${page.startsWith("service-") ? "service" : page}">
${header(lang, page)}
<main>${body}</main>
${footer(lang)}
<script src="/js/site.js?v=${ver("js/site.js")}" defer></script>
</body>
</html>
`;
}

function write(rel, content) { const f = path.join(OUT, rel); fs.mkdirSync(path.dirname(f), {recursive: true}); fs.writeFileSync(f, content); }
function copy(src, dst) { fs.cpSync(path.join(ROOT, src), path.join(OUT, dst), {recursive: true}); }

fs.rmSync(OUT, {recursive: true, force: true});
const urls = [];
for (const lang of LANGS) {
  const list = ["home", "services", "showcase", "contact", ...C[lang].services.map((_, k) => "service-" + k)];
  for (const page of list) {
    const body = page.startsWith("service-") ? pages.service(lang, +page.slice(8)) : pages[page](lang);
    const p = pathFor(page, lang); write(path.join(p, "index.html"), html(lang, page, body)); urls.push([page, lang, p]);
  }
}
// 404 (không đưa vào chỉ mục)
fs.mkdirSync(OUT, {recursive: true});
{ const lang = "vi", m = html(lang, "home", pages.notfound(lang), true).replace(/<title>[^<]*<\/title>/, "<title>404 | The Inner Vietnam</title>"); write("404.html", m); }
copy("css", "css"); copy("js/site.js", "js/site.js"); copy("assets", "assets");
const today = new Date().toISOString().slice(0, 10);
write("sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n` +
  urls.map(([page, lang, p]) => `<url><loc>${abs(p)}</loc><lastmod>${today}</lastmod><xhtml:link rel="alternate" hreflang="${lang}" href="${abs(p)}"/><xhtml:link rel="alternate" hreflang="${other(lang)}" href="${abs(pathFor(page, other(lang)))}"/><xhtml:link rel="alternate" hreflang="x-default" href="${abs(pathFor(page, "vi"))}"/></url>`).join("\n") + "\n</urlset>\n");
write("robots.txt", `User-agent: *\nAllow: /\n\nSitemap: ${S.url}/sitemap.xml\n`);
console.log("Đã dựng", urls.length, "trang →", OUT);
