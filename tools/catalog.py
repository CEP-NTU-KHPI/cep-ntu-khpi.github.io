"""Render home pages and libraries from one JSON card per book. Standard library only."""
import argparse
from datetime import date
from html import escape
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
ORG = "CEP-NTU-KHPI"
HOST = "https://cep-ntu-khpi.github.io/"
LANGS = ("uk", "en")
RESERVED = {"library", "assets", "en", "uk", "docs", "catalog", "tools", "con", "prn", "aux", "nul",
            "my-course", "index", "github", "repositories", "profile", "admin", "api"}
START = "<!-- BOOKS:START -->"
END = "<!-- BOOKS:END -->"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def safe_path(path, folder=False):
    info = path.lstat()
    require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode)),
            f"Очікувався звичайний файл або каталог без переспрямувань — {path}")
    return info


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "Повторений ключ JSON")
    return dict(pairs)


def valid_text(value, limit):
    return (type(value) is str and 0 < len(value) <= limit and value == value.strip()
            and not any(unicodedata.category(c).startswith("C") or c in "<>\u2028\u2029" for c in value))


KINDS = {
    "textbook": ("Підручник", "Textbook"), "guide": ("Посібник", "Study guide"),
    "self": ("Самостійна робота", "Self-study"), "practice": ("Практикум", "Practical guide"),
    "labs": ("Лабораторні роботи", "Lab work"), "project": ("Курсовий проєкт", "Course project"),
    "lectures": ("Лекції", "Lectures"), "other": ("Інше", "Other"),
}
LEVELS = {"bachelor": ("Бакалаврат", "Bachelor’s"), "master": ("Магістратура", "Master’s"),
          "phd": ("Аспірантура", "Doctoral")}
LANGUAGES = {"uk": "УКР", "en": "EN", "repo": "GitHub", "bilingual": "УКР / EN"}
FIELDS = {"cover", "repository", "path", "year", "course", "semester", "level", "kind", "language"}
LOCALIZED = {"title": 150, "description": 320, "label": 54, "authors": 200, "subject": 140}


def valid_slug(value):
    return (isinstance(value, str) and len(value) <= 48 and
            bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value)) and value not in RESERVED
            and not re.fullmatch(r"(?:lpt|com)[0-9]|stbp-[0-9]+", value))


def read_card(path):
    require(safe_path(path).st_size <= 8192, "Картка перевищує 8 КіБ")
    item = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    required = {"slug", "owner", "mode", *LANGS}
    require(type(item) is dict and required <= set(item) <= required | FIELDS,
            "Потрібні slug, owner, mode, uk та en. Звірте додаткові поля зі зразком")
    slug, owner = item["slug"], item["owner"]
    require(valid_slug(slug), "Перевірте ідентифікатор матеріалу (slug)")
    require(valid_slug(item.get("repository", slug)), "Перевірте назву репозиторію")
    if "cover" in item:
        require(item["cover"] in ("shared", "localized") and slug != "stbp", "Перевірте режим обкладинки")
    if "path" in item:
        val = item["path"]
        require(valid_text(val, 100) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*(?:/[a-z0-9][a-z0-9_-]*)*", val),
                "Шлях має містити лише назви підкаталогів без початкової та кінцевої риски")
    for field, lo, hi in (("year", 1000, 2099), ("course", 1, 6), ("semester", 1, 12)):
        if field in item:
            require(type(item[field]) is int and lo <= item[field] <= hi, "Перевірте поле " + field)
    for key, choices in (("level", LEVELS), ("kind", KINDS), ("language", ("uk","en","bilingual"))):
        if key in item:
            require(type(item[key]) is str and item[key] in choices, "Перевірте поле " + key)
    require("language" not in item or item["mode"] == "repo", "Для сайту мову визначає mode")
    require(isinstance(owner, str) and len(owner) <= 39 and owner.lower() != "github-name"
            and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", owner), "Перевірте GitHub-ім’я власника")
    require(item["mode"] in ("repo", "uk", "en", "bilingual"), "mode має бути repo, uk, en або bilingual")
    if slug == "stbp":
        require(owner == ORG and item["mode"] == "bilingual" and "path" not in item
                and item.get("repository", slug) == slug, "Перевірте власника і мови СТБП")
    for lang in LANGS:
        data = item[lang]
        require(type(data) is dict and {"title", "description"} <= set(data) <= set(LOCALIZED),
                f"{lang} потребує title, description та допускає label, authors, subject")
        for key, value in data.items():
            require(valid_text(value, LOCALIZED[key]),
                    f"Перевірте текст {lang}.{key}")
    return item


def read_all(root, extra=None):
    folder = root / "catalog"
    safe_path(folder, True)
    books = {}
    for path in sorted(folder.iterdir()):
        try:
            item = read_card(path)
            slug = item["slug"]
            require(path.name == slug + ".json", "Назва файла має збігатися зі slug")
            require(slug not in books, "Дублікат")
            books[slug] = item
        except (ValueError, RecursionError) as error:
            raise ValueError(f"{path.name} — {error}") from error
    if extra:
        require(extra["slug"] not in books, "Така картка вже є. Для оновлення відредагуйте її та виконайте build")
        books[extra["slug"]] = extra
    require("stbp" in books, "Відсутня стартова картка stbp.json")
    for b in books.values():
        for lang in LANGS if b.get("cover") == "localized" else ("uk",):
            if "cover" in b:
                cover = root / "docs" / cover_file(b, lang)
                for folder in (root / "docs", cover.parent.parent, cover.parent):
                    safe_path(folder, True)
                require(safe_path(cover).st_size <= 750_000, "Зменште обкладинку до 750 кБ")
                data = cover.read_bytes()
                require(data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"), "Потрібен JPEG")
    targets = [links(b, "uk")[0] for b in books.values()]
    require(len(set(url.lower() for url in targets)) == len(targets), "Таке посилання в каталозі вже є")
    # Coordinator-owned order. A card cannot set its own position on the home page.
    journal = root / "additions.json"
    safe_path(journal)
    rows = json.loads(journal.read_text(encoding="utf8"), object_pairs_hook=unique)
    require(type(rows) is list, "Некоректний журнал додавання")
    dates = {}
    for row in rows:
        require(type(row) is dict and set(row) == {"slug", "date"} and valid_slug(row["slug"])
                and row["slug"] not in dates and valid_text(row["date"], 10)
                and date.fromisoformat(row["date"]).isoformat() == row["date"], "Перевірте additions.json")
        dates[row["slug"]] = row["date"]
    fresh = [slug for slug in books if slug not in dates]
    order = [s for s in dates if s in books] + fresh
    today = date.today().isoformat()
    return [dict(books[s], added=dates.get(s, today)) for s in reversed(order)]


def links(book, lang):
    owner, slug, mode = book["owner"], book["slug"], book["mode"]
    repository = book.get("repository", slug)
    repo = f"https://github.com/{owner}/{repository}"
    sub = book.get("path", "")
    if mode == "repo":
        return (repo + "/tree/main/" + sub if sub else repo), repo
    base = f"https://{owner.lower()}.github.io/{repository}/" + (sub + "/" if sub else "")
    return (base + "en/" if lang == "en" and mode == "bilingual" else base), repo


def icon(external=False):
    path = "M5 19 19 5M6 5h13v13" if external else "M4 12h16m-7-7 7 7-7 7"
    return ('<svg class="ic" aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" '
            f'stroke-width="1.85"><path d="{path}"/></svg>')


def summary(book, lang):
    level = LEVELS.get(book.get("level"), ("", ""))[lang == "en"]
    parts = [book[lang].get("label", level), LANGUAGES[book.get("language", book["mode"])]]
    return " · ".join(escape(x) for x in parts if x)


def cover_file(book, lang):
    tail = "-" + lang if book.get("cover") == "localized" else ""
    return f'assets/covers/{book["slug"]}{tail}.jpg'


def generated_cover(book, lang, prefix):
    if "cover" in book:
        return f'<img src="{prefix}{cover_file(book,lang)}" loading="lazy" width="145" alt="">'
    # Fall back to a local typographic cover.
    data = book[lang]
    words = data.get("subject", data["title"]).split()
    initials = "".join(word[0] for word in words if len(word) > 1)[:4].upper()
    if len(initials) < 2:
        initials = words[0][:5].upper()
    initials = next((w for w in words if w in ("C++","Java","SQL","C#")), initials)
    number = list(KINDS).index(book.get("kind","other")) % 5
    return (f'<span class="plain-cover shade-{number}" aria-hidden="true">'
            f'<small>CEP / F7</small><b>{escape(initials)}</b></span>')


def entry(book, lang, offline):
    en = lang == "en"
    slug, data = book["slug"], book[lang]
    prefix = "../../" if en else "../"
    url, _ = links(book, lang)
    guide = slug == "stbp" or (offline and re.fullmatch(r"stbp-[0-9]+", slug))
    if guide:
        if offline:
            url = prefix + slug + ("/en/index.html" if en else "/index.html")
        cover = f'<img src="{prefix}assets/cover-{lang}.jpg" width="134" alt="">'
    else:
        cover = generated_cover(book, lang, prefix)
    tags = {
        "slug": slug, "year": book.get("year",""), "title": data["title"],
        "course": book.get("course",""), "semester": book.get("semester",""),
        "kind": book.get("kind","other"), "level": book.get("level",""),
        "language": book.get("language", book["mode"]),
        "search": " ".join([slug] + [book[l].get(key, "") for l in LANGS
                                       for key in ("title","authors","subject")]),
    }
    attrs = " ".join(f'data-{k}="{escape(str(v))}"' for k,v in tags.items())
    kind = KINDS[tags["kind"]][en]
    authors = escape(data.get("authors", ""))
    author_line = f'<p class="authors">{authors}</p>' if authors else ""
    info = [kind, str(tags["year"]), LANGUAGES[tags["language"]]]
    eyebrow = " · ".join(i for i in info if i)
    title = escape(data["title"])
    label = (("View on GitHub" if en else "На GitHub") if book["mode"] == "repo"
             else ("Open" if en else "Відкрити"))
    if guide:
        label = "Open guide" if en else "Відкрити посібник"
    return f'''<article class="entry" {attrs} id="book-{slug}">
<a class="entry-cover" href="{url}" tabindex="-1" aria-hidden="true">{cover}</a>
<div class="entry-info"><div class="entry-meta">{eyebrow}</div>
<h2><a href="{url}">{title}</a></h2>{author_line}
<p class="abstract">{escape(data["description"])}</p></div>
<a class="entry-link lineLink" href="{url}" aria-label="{label} · {title}">{label} {icon(book["mode"]=="repo")}</a>
</article>'''


def select_box(key, label, items, hint):
    opts = "".join(f'<option value="{val}">{name}</option>' for val, name in items)
    return (f'<label class="pick" for="{key}">{label}<select id="{key}">'
            f'<option value="">{hint}</option>{opts}</select></label>')


def library(root, books, lang, offline=False):
    en = lang == "en"
    def t(uk, eng):
        return eng if en else uk
    base = "../../" if en else "../"
    home = "../index.html"
    other = t("../en/library/index.html", "../../library/index.html")
    source = root / "docs" / t("index.html","en/index.html")
    page = source.read_text(encoding="utf8")
    head = page.split("<title>",1)[0]
    header = page[page.index('<a class="skip"'):page.index('<main id="main">')]
    header = (header.replace('src="' + ("../" if en else "") + 'assets/', 'src="' + base + 'assets/')
              .replace('href="index.html" class="brand"', f'href="{home}" class="brand"')
              .replace('href="#study"', f'href="{home}#study"')
              .replace('href="#admissions"', f'href="{home}#admissions"')
              .replace('href="library/index.html"', 'href="#main" aria-current="page"'))
    header = re.sub(r'href="[^"]+" hreflang=', f'href="{other}" hreflang=', header)
    header = re.sub(r'href="(?:\.\./)?assets/qr/department\.svg"',
                    f'href="{base}assets/qr/library-{lang}.svg"', header)
    footer = page[page.index('<footer class="foot"'):]
    url_uk, url_en = HOST + "library/", HOST + "en/library/"
    canonical = t(url_uk, url_en)
    name = t("Бібліотека кафедри", "Department library")
    title = name + t(" · Комп’ютерна інженерія F7 · НТУ «ХПІ»", " · Computer Engineering F7 · NTU “KhPI”")
    desc = t("Навчальні матеріали кафедри комп’ютерної інженерії та програмування НТУ «ХПІ». Пошук за назвою, автором і дисципліною.",
             "Open learning resources from the Department of Computer Engineering and Programming at NTU “KhPI”. Search by title, author or subject.")
    index = {"@context": "https://schema.org", "@type": "CollectionPage", "url": canonical,
             "name": title, "inLanguage": lang,
             "mainEntity": {"@type": "ItemList", "numberOfItems": len(books), "itemListElement": [
                 {"@type": "ListItem", "position": i, "name": b[lang]["title"], "url": links(b,lang)[0]}
                 for i,b in enumerate(books,1)]}}
    structured = json.dumps(index,ensure_ascii=False).replace("<", "\\u003c")
    def values(field):
        return [(str(x),str(x)) for x in sorted({b[field] for b in books if field in b})]
    def choices(field, mapping):
        seen = {b.get(field, "other") for b in books}
        return [(code, label[en]) for code,label in mapping.items() if code in seen]
    any_label = t("Усі", "All")
    lang_choices = [("uk",t("Українська","Ukrainian")),("en",t("Англійська","English")),
                    ("bilingual", t("Обидві мови","Bilingual"))]
    filters = "".join((
        select_box("kind",t("Тип матеріалу", "Resource type"),choices("kind", KINDS),any_label),
        select_box("level",t("Рівень освіти","Degree level"),choices("level", LEVELS),any_label),
        select_box("course",t("Курс","Year of study"),values("course"),any_label),
        select_box("semester",t("Семестр","Semester"),values("semester"),any_label),
        select_box("language",t("Мова","Language"),lang_choices,any_label)))
    grid = t("Обкладинки","Covers")
    compact = t("Список","List")
    records = "\n".join(entry(b,lang,offline) for b in books)
    return f'''{head}<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="uk" href="{url_uk}"><link rel="alternate" hreflang="en" href="{url_en}">
<link rel="alternate" hreflang="x-default" href="{url_uk}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:type" content="website"><meta property="og:url" content="{canonical}">
<meta property="og:image" content="{HOST}assets/preview-{lang}.png">
<link rel="icon" href="{base}assets/mark.svg" type="image/svg+xml">
<link rel="stylesheet" href="{base}assets/style.css"><link rel="stylesheet" href="{base}assets/library.css">
<script type="application/ld+json">{structured}</script>
<link rel="stylesheet" href="{base}assets/qr.css"><script defer src="{base}assets/qr.js"></script>
<script defer src="{base}assets/main.js"></script><script defer src="{base}assets/library.js"></script>
</head><body class="catalogue" id="top">
{header}<main id="main">
<div class="library-head"><div class="wrap">
<a class="back" href="{home}">{t("← Комп’ютерна інженерія F7","← Computer Engineering F7")}</a>
<h1>{name}</h1>
<div id="controls" hidden>
<div class="search-row">
<label class="search-field"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
<input id="search" type="search" maxlength="160" aria-label="{t("Пошук","Search")}" placeholder="{t("Назва, автор або дисципліна","Title, author or subject")}"></label>
<button id="filter-toggle" type="button" aria-expanded="false" aria-controls="filters">{t("Фільтри","Filters")} <span id="filter-number"></span></button>
<button type="button" id="reset">{t("Скинути","Reset")}</button></div>
<div id="filters">{filters}</div></div></div></div>
<div class="wrap shelf-content">
<div class="result-bar">
<div class="total" role="status" aria-live="polite">{t("Матеріали","Resources")} <span id="count">{len(books)}</span></div>
<div class="tools" hidden>
<select id="sort" aria-label="{t("Упорядкувати","Sort by")}"><option value="newest">{t("Спочатку нові","Newest first")}</option>
<option value="title">{t("За назвою","Title A–Z")}</option><option value="year">{t("За роком видання","Publication year")}</option></select>
<div class="view-switch" role="group" aria-label="{t("Вигляд","View")}">
<button type="button" id="grid-view" title="{grid}" aria-label="{grid}" aria-pressed="true"><svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true"><path d="M1 1h7v7H1zM10 1h7v7h-7zM1 10h7v7H1zM10 10h7v7h-7z"/></svg></button>
<button type="button" id="list-view" title="{compact}" aria-label="{compact}" aria-pressed="false"><svg width="18" height="18" viewBox="0 0 18 18" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 3h16M1 9h16M1 15h16"/></svg></button>
</div></div></div>
<div id="results" class="entries">{records}</div>
<div id="empty" hidden><h2>{t("Матеріалів не знайдено","No matching resources")}</h2>
<p>{t("Змініть пошуковий запит або скиньте фільтри.","Try a different search or clear your filters.")}</p>
<button class="btn secondary" id="show-all">{t("Показати всі матеріали","Show all resources")}</button></div>
</div></main>{footer}'''


def card(book, lang, offline):
    uk = lang == "uk"
    prefix = "" if uk else "../"
    slug = book["slug"]
    data = book[lang]
    title, description = escape(data["title"]), escape(data["description"])
    url, repo = links(book, lang)
    mode = book["mode"]
    guide = slug == "stbp" or (offline and slug.startswith("stbp-") and slug[5:].isdigit())
    base = prefix + slug + "/" if offline and guide else HOST + slug + "/"
    if offline and guide:
        url = base + ("index.html" if uk else "en/index.html")
    if guide:
        face = f'<img width="174" src="{prefix}assets/cover-{lang}.jpg" alt="">'
    else:
        face = generated_cover(book, lang, prefix)
    label = summary(book, lang)
    if mode == "repo":
        cta = "Відкрити на GitHub" if uk else "View on GitHub"
    else:
        cta = ("Відкрити посібник" if uk else "Open the guide") if guide else ("Відкрити матеріал" if uk else "Open resource")
    actions = f'<a class="btn primary book-open" href="{url}">{cta} {icon(mode == "repo")}</a>'
    if guide:
        topic = "До теми 1" if uk else "Topic 1"
        actions += f'<a class="lineLink" href="{base}{lang}/01.html">{topic} {icon()}</a>'
    if repo != url and not (offline and guide):
        actions += f'<a class="lineLink" href="{repo}" aria-label="GitHub · {title}">GitHub {icon(True)}</a>'
    return f'''<article class="feature book-card" data-slug="{slug}">
<a class="shelf" href="{url}" aria-label="{title}">{face}</a>
<div><div class="kicker">{label}</div><h3 class="book-title"><a href="{url}">{title}</a></h3>
<p>{description}</p><div class="actions">{actions}</div></div></article>'''


def replace_block(path, content):
    safe_path(path)
    text = path.read_text(encoding="utf8")
    require(text.count(START) == text.count(END) == 1 and text.index(START) < text.index(END),
            f"Відсутні маркери каталогу у {path}")
    return text.split(START)[0] + START + "\n" + content + "\n" + END + text.split(END)[1]


def homepage(root, books, lang, offline=False):
    file = root / "docs" / ("index.html" if lang == "uk" else "en/index.html")
    cards = "\n".join(card(b, lang, offline) for b in books[:3])
    variant = ("single" if len(books) == 1 else "pair" if len(books) == 2 else "many")
    heading, button = (("Нові матеріали кафедри", "Усі матеріали") if lang == "uk"
                       else ("Latest resources", "All resources"))
    section = (f'<div class="sectionLine"><h2>{heading}</h2>'
               f'<a class="btn primary library-all" href="library/index.html">{button} ({len(books)}) {icon()}</a></div>'
               f'\n<div class="books {variant}">\n{cards}\n</div>')
    return replace_block(file, section)


def outputs(root, books):
    docs = root / "docs"
    safe_path(docs, True)
    safe_path(docs / "en", True)
    files = {docs / fn: homepage(root, books, lang)
             for fn, lang in (("index.html", "uk"), ("en/index.html", "en"))}
    log = [{"slug": b["slug"], "date": b["added"]} for b in reversed(books)]
    files[root / "additions.json"] = json.dumps(log, indent=2) + "\n"
    for lang in LANGS:
        folder = docs / ("library" if lang == "uk" else "en/library")
        safe_path(folder, True)
        files[folder / "index.html"] = library(root, books, lang)
    rows = []
    for book in books:
        uk, repo = links(book, "uk")
        en, _ = links(book, "en")
        # Only plain, escaped labels are inserted in Markdown.
        def md(lang):
            return re.sub(r"([\\\[\]()*_~\x60|!])", r"\\\1", escape(book[lang]["title"]))
        row = f"- [{md('uk')}]({uk}) · [{md('en')}]({en})"
        if repo != uk:
            row += f" · [GitHub]({repo})"
        rows.append(row)
    files[root / "README.md"] = replace_block(root / "README.md", "\n".join(rows))
    return files


def save(path, text):
    import tempfile
    if path.exists() or path.is_symlink():
        safe_path(path)
        if path.read_text(encoding="utf8") == text:
            return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                                     encoding="utf8", newline="\n") as f:
        f.write(text)
    os.replace(f.name, path)


def process(root, action, source=None):
    extra = read_card(source) if action == "add" else None
    books = read_all(root, extra)
    files = outputs(root, books)
    for f in files:
        if f.exists() or f.is_symlink():
            safe_path(f)
    if action == "check":
        stale = [p.name for p, data in files.items() if p.read_text(encoding="utf8") != data]
        require(not stale, "Виконайте build. Потребують оновлення " + ", ".join(stale))
    else:
        if extra:
            path = root / "catalog" / (extra["slug"] + ".json")
            with path.open("x", encoding="utf8", newline="\n") as f:
                f.write(json.dumps(extra, ensure_ascii=False, indent=2) + "\n")
        for path, text in files.items():
            save(path, text)
    print(f"OK · {action} · {len(books)} · UK + EN")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["build", "check", "add"])
    cli.add_argument("file", nargs="?", type=Path)
    args = cli.parse_args()
    if (args.action == "add") != bool(args.file):
        cli.error("Файл потрібен лише для add")
    try:
        process(ROOT, args.action, args.file)
    except (ValueError, OSError, RecursionError) as error:
        sys.exit(f"Помилка — {error}")
