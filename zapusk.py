#!/usr/bin/env python3
"""Готує папку сайту до публікації на власному домені.

Запуск: python3 -I zapusk.py <папка з index.html, vidhuky.js, img, cert> <домен> <нова папка> [--en]

Робочу версію не змінює. Без --en публікує лише українську сторінку, без перемикача мов.
З --en додає англійську сторінку за адресою /en/ (тоді в папці потрібен ще en.js).
Прибрано смужку чернетки й журнал, додано заголовки й адреси для пошуку, а документи,
відгуки й переклад записано прямо в сторінки, бо не всі чат-боти виконують скрипти.
Зупиняється, якщо чогось не знайдено.
"""
import datetime, html, json, pathlib, re, shutil, sys

TITLE = "Психолог-психотерапевт в Ужгороді та онлайн | Марина Кобенко"
# Переклади для прихованого опису (JSON-LD), яких немає в en.js.
LD_EN = {
    "Психолог-психотерапевт": "Psychologist and psychotherapist",
    "Марина Кобенко, психолог-психотерапевт": "Maryna Kobenko, psychologist and psychotherapist",
    "Психологічна допомога": "Psychological help",
    "Психологічна підтримка": "Psychological support",
    "Гештальт-терапія": "Gestalt therapy",
    "Емоційно-фокусована терапія": "Emotion-focused therapy",
    "Робота з сім'ями": "Work with families",
    "Робота з підлітками": "Work with teenagers",
    "Панічні атаки": "Panic attacks",
    "Самооцінка": "Self-esteem",
    "Кризове консультування": "Crisis counselling",
    "Ужгород": "Uzhhorod",
    "Індивідуальна терапія, робота з парами та підтримка компаній, онлайн або очно в Ужгороді. Сімейний психолог, психолог для пар, психолог для підлітка.":
        "Individual therapy, work with couples and support for companies, online or in person in Uzhhorod. "
        "Family psychologist, psychologist for couples, psychologist for teenagers.",
}
CYR = re.compile("[а-яіїєґ]", re.I)
esc = html.escape


def stop(msg):
    sys.exit("Зупинено: " + msg)


def once(pattern, repl, text, what):
    text, n = re.subn(pattern, lambda m: repl(m) if callable(repl) else repl, text, flags=re.S)
    if n != 1:
        stop(f"«{what}» знайдено {n} разів, а має бути 1.")
    return text


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def translator(words):
    """Ті самі правила, що у функції tr в en.js."""
    def tr(s):
        k = norm(s)
        if k in words:
            return words[k]
        if " · " in k:
            return " · ".join(tr(p) for p in k.split(" · "))
        if re.match(r"[\d.,]+ год", k):
            return re.sub(r"(\d) год(ин[аи]?)?$", r"\1 hours", re.sub(r"(\d),(\d)", r"\1.\2", k))
        m = re.match(r"(.+), (\d{4}(?:–\d{4})?)$", k)
        return f"{tr(m[1])}, {m[2]}" if m else s
    return tr


def translate_page(page, tr):
    """Перекладає видимі тексти й підписи. Скрипти, стилі, відгуки й перемикач мов не чіпає."""
    left, out, skip, depth = [], [], None, 0

    def text(s):
        raw = html.unescape(s)
        now = tr(raw)
        if CYR.search(now):
            left.append(norm(now))
        if now == raw:
            return s
        return re.match(r"\s*", s)[0] + esc(now.strip(), quote=False) + re.search(r"\s*$", s)[0]

    def attr(m):
        raw = html.unescape(m[2])
        now = tr(raw) if CYR.search(raw) else raw
        if CYR.search(now):
            left.append(norm(now))
        return m[0] if now == raw else f'{m[1]}"{esc(now)}"'

    head, body = page.split("<body>", 1)
    for tok in re.findall(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<[^>]*>|[^<]+", body, re.S):
        if skip:
            out.append(tok)
            if re.match(rf"<{skip}\b", tok):
                depth += 1
            elif tok.startswith(f"</{skip}"):
                depth -= 1
                if not depth:
                    skip = None
        elif tok.startswith(("<!--", "<script", "<style")):
            out.append(tok)
        elif re.match(r'<blockquote\b|<span\b[^>]*\bid="lang"', tok):
            skip, depth = re.match(r"<(\w+)", tok)[1], 1
            out.append(tok)
        elif tok[0] == "<":
            out.append(re.sub(r'(\b(?:aria-label|alt|placeholder|title)=)"([^"]*)"', attr, tok))
        else:
            out.append(text(tok) if norm(html.unescape(tok)) else tok)
    return head + "<body>" + "".join(out), left


def main(src, domain, out, with_en=False):
    src, out = pathlib.Path(src), pathlib.Path(out)
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain):
        sys.exit("Домен потрібен англійськими літерами, без https:// і без /, наприклад example.com.ua")
    if out.exists():
        sys.exit("Папка для результату вже існує, вкажіть нову.")
    base = f"https://{domain}/"
    url = {"uk": base, "en": base + "en/"} if with_en else {"uk": base}
    page, js = ((src / f).read_text(encoding="utf-8") for f in ("index.html", "vidhuky.js"))
    if with_en:
        enjs = (src / "en.js").read_text(encoding="utf-8")
        marks = enjs.split("/*JSON*/")
        if len(marks) != 3:
            stop("у en.js не знайдено переклади між позначками /*JSON*/.")
        en = json.loads(marks[1])
        tr = translator({**LD_EN, **en["t"]})

    # спільне для обох мов
    page = re.sub(r"<!--\s*СПІЛЬНА РОБОТА.*?-->\n?", "", page, flags=re.S)
    page = re.sub(r'<div style="[^"]*">Чернетка дизайну[^<]*</div>\n?', "", page)
    page = re.sub(r'<meta name="claude:search"[^>]*>\n?', "", page)
    for word in ("ЖУРНАЛ", "Чернетка дизайну", "claude:search"):
        if word in page:
            stop(f"не вдалося прибрати з чернетки «{word}».")
    if with_en:
        for lang, href in (("uk", "./"), ("en", "en/")):
            page = once(rf'<a\b[^>]*\bdata-l="{lang}"[^>]*>',
                        lambda m: re.sub(r'\bhref="[^"]*"', f'href="{href}" hreflang="{lang}"', m[0]), page, f"перемикач {lang}")
    else:
        page = re.sub(r'[ \t]*<script src="en\.js"[^>]*></script>\n?', "", page)
        page = re.sub(r'[ \t]*<span\b[^>]*\bid="lang"[^>]*>(?:(?!<span\b).)*?</span>\n?', "", page, flags=re.S)
        if 'id="lang"' in page or "en.js" in page:
            stop("не вдалося прибрати перемикач мов.")
    m = re.search(r"const D=(\[.*?\n\]);", page, re.S)
    if not m:
        stop("немає списку документів D.")
    docs = json.loads(m[1])
    ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    if not ld:
        stop("немає опису JSON-LD.")
    block = js[js.index("const R=["):js.index("const HOME=")]
    reviews = re.findall(r"\{w:'([^']*)',(?:lang:'(\w+)',)?t:`([^`]*)`\}", block)
    if not reviews or len(reviews) != block.count("{w:"):
        stop("не всі відгуки прочитано.")
    js = once(r"list\.append\(\.\.\.R\.map", "list.replaceChildren(...R.map", js, "вивід відгуків")
    pics = {d["img"] for d in docs if d.get("img")} | {p for p in re.findall(r'<img src="([^"]+)"', page) if "$" not in p}
    missing = sorted(p for p in pics if not (src / p).is_file())
    if missing:
        stop("бракує картинок: " + ", ".join(missing))

    def review(who, lang, text):
        if en_page:
            hit = next((r for r in en["r"] if norm(text).startswith(norm(r[0]))), None)
            if not hit:
                left.append("відгук: " + text[:40])
            else:
                src_lang = "Russian" if hit[2] == "ru" else "Ukrainian"
                who, lang, text = f"{tr(who)} · translated from {src_lang}", "en", hit[1]
        attr = f' lang="{lang}"' if lang else ""
        return f'<figure class="rc"><blockquote{attr}>{esc(text)}</blockquote><figcaption>{esc(who)}</figcaption></figure>'

    pages, left = {}, []
    for lang in url:
        en_page = lang == "en"
        title = en["title"] if en_page else TITLE
        p = page
        # заголовок і адреси
        links = "".join(f'<link rel="alternate" hreflang="{h}" href="{u}">\n'
                        for h, u in {**url, "x-default": url["uk"]}.items()) if with_en else ""
        p = once(r"<title>.*?</title>\n?",
                 f'<title>{esc(title)}</title>\n<link rel="canonical" href="{url[lang]}">\n{links}'
                 f'<meta property="og:url" content="{url[lang]}">\n'
                 f'<meta property="og:image" content="{base}img/marina.jpg">\n', p, "title")
        # опис для пошуковиків: повні адреси замість «#…»
        data = json.loads(ld[1].replace('"#', f'"{base}#'))
        for node in data["@graph"]:
            node["url"], node["image"] = url[lang], base + "img/marina.jpg"
        data = json.dumps(data, ensure_ascii=False)
        if en_page:
            data = re.sub(r'"([^"\\]*)"', lambda m: json.dumps(tr(m[1]), ensure_ascii=False) if CYR.search(m[1]) else m[0], data)
            left += ["JSON-LD: " + s for s in re.findall(r'"([^"]*)"', data) if CYR.search(s)]
            for name, value in (("description", en["description"]), ("og:title", title),
                                ("og:description", en["description"]), ("og:locale", "en_US")):
                p = once(rf'(<meta (?:name|property)="{name}" content=")[^"]*"', lambda m: f'{m[1]}{esc(value)}"', p, name)
            p = once(r'<html lang="uk">', '<html lang="en">', p, "мова сторінки")
        p = once(r'(<script type="application/ld\+json">).*?(</script>)',
                 lambda m: m[1] + "\n" + data.replace("<", "\\u003c") + "\n" + m[2], p, "JSON-LD")
        # документи й відгуки прямо в сторінці; скрипти потім малюють на їхньому місці звичайні картки
        items = "".join(f'<div><b>{esc(d["t"])}</b><br>{esc(d["org"])} · {esc(d["meta"])}</div>' for d in docs)
        p = once(r'(<div id="grid"[^>]*>)\s*</div>', lambda m: f"{m[1]}{items}</div>", p, "місце для документів")
        cards = "".join(review(*r) for r in reviews)
        p = once(r'<div id="rvall"></div>', f'<div id="rvall">{cards}</div>', p, "місце для відгуків")
        if en_page:
            p, rest = translate_page(p, tr)
            left += rest
            # сторінка лежить у підпапці
            p = p.replace('"img": "cert/', '"img": "../cert/').replace('<img src="img/', '<img src="../img/')
            p = re.sub(r'<script src="(?!https?:|/)', '<script src="../', p)
            p = p.replace('href="./" hreflang="uk"', 'href="../" hreflang="uk"').replace('href="en/" hreflang="en"', 'href="./" hreflang="en"')
        pages[lang] = p

    for p in pics:
        (out / p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / p, out / p)
    (out / "index.html").write_text(pages["uk"], encoding="utf-8")
    if with_en:
        (out / "en").mkdir()
        (out / "en" / "index.html").write_text(pages["en"], encoding="utf-8")
        (out / "en.js").write_text(enjs, encoding="utf-8")
    (out / "vidhuky.js").write_text(js, encoding="utf-8")
    # для GitHub Pages: адреса сайту і вимкнена зайва обробка файлів
    (out / "CNAME").write_text(domain + "\n")
    (out / ".nojekyll").write_text("")
    # підтвердження власниці для Google і Bing: без цих файлів доступ до їхньої статистики зникне
    for pattern in ("google*.html", "BingSiteAuth.xml"):
        for f in src.glob(pattern):
            shutil.copyfile(f, out / f.name)
    # відкрито всім пошуковикам і чат-ботам (Googlebot, OAI-SearchBot, Claude-SearchBot та іншим)
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}sitemap.xml\n")
    alt = "".join(f'    <xhtml:link rel="alternate" hreflang="{k}" href="{u}"/>\n' for k, u in url.items()) if with_en else ""
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(
            f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{datetime.date.today()}</lastmod>\n{alt}  </url>\n"
            for u in url.values()) + "</urlset>\n")
    print(f"Готово: {out}. Документів {len(docs)}, відгуків {len(reviews)}, картинок {len(pics)}.")
    if left:
        print("Без англійського перекладу (додайте в en.js):\n- " + "\n- ".join(dict.fromkeys(left)))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--en"]
    if len(args) != 3:
        sys.exit(__doc__)
    main(*args, with_en="--en" in sys.argv)
