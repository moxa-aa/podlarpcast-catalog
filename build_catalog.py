#!/usr/bin/env python3
"""Builds the compact PodLarpCast catalog from the public Podcast Index dump.

Usage: build_catalog.py podcastindex_feeds.db OUTPUT_DIR
Only the standard library is used (SQLite must have FTS5).
"""
import hashlib, json, lzma, os, shutil, sqlite3, sys, time
from concurrent.futures import ProcessPoolExecutor

SCHEMA_VERSION = 1
YEAR = 365 * 86400
CHART_SIZE = 100
CHART_MIN_SHOWS = 200

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE show(
  id INTEGER PRIMARY KEY, url TEXT NOT NULL, title TEXT NOT NULL, author TEXT,
  image TEXT, lang TEXT, cats TEXT, pop INTEGER, newest INTEGER,
  episodes INTEGER, explicit INTEGER);
CREATE TABLE chart(
  lang TEXT, cat TEXT, rank INTEGER, show INTEGER,
  PRIMARY KEY(lang, cat, rank)) WITHOUT ROWID;
CREATE VIRTUAL TABLE fts USING fts5(
  title, author, content='', detail=none, tokenize='unicode61');
"""

SELECT = """
INSERT INTO show
SELECT id, url, trim(title), nullif(trim(itunesAuthor), ''), nullif(imageUrl, ''),
       lower(substr(language, 1, 2)),
       trim(replace(category1||','||category2||','||category3||','||category4||','||category5, ',,', ''), ','),
       popularityScore, newestItemPubdate, episodeCount, coalesce(explicit, 0)
FROM src.podcasts
WHERE dead = 0 AND coalesce(duplicateOf, 0) IN (0, '') AND episodeCount > 0
  AND trim(title) <> '' AND url LIKE 'http%'
  AND newestItemPubdate BETWEEN :oldest AND :newest AND ({extra})
"""


def build(source, target, now, extra):
    if os.path.exists(target):
        os.remove(target)
    db = sqlite3.connect(target, uri=True)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
    db.execute("ATTACH ? AS src", (f"file:{os.path.abspath(source)}?mode=ro",))
    db.execute(SELECT.format(extra=extra), {"oldest": now - YEAR, "newest": now + 2 * 86400})
    # "ё" is folded to "е" here and in the app query: people type either.
    db.execute("""INSERT INTO fts(rowid, title, author)
        SELECT id, replace(replace(title,'ё','е'),'Ё','Е'),
               replace(replace(coalesce(author,''),'ё','е'),'Ё','Е') FROM show""")
    db.execute("INSERT INTO fts(fts) VALUES('optimize')")
    build_charts(db, now)
    count = db.execute("SELECT count(*) FROM show").fetchone()[0]
    db.executemany("INSERT INTO meta VALUES(?,?)", [
        ("schema", str(SCHEMA_VERSION)), ("built", str(now)), ("shows", str(count)),
        ("source", "Podcast Index, https://podcastindex.org"),
    ])
    db.commit()
    db.execute("DETACH src")
    db.execute("VACUUM")
    db.close()
    return count


def build_charts(db, now):
    """Top shows per language and category: popular, alive and not explicit."""
    langs = [r[0] for r in db.execute(
        "SELECT lang FROM show WHERE lang<>'' GROUP BY lang HAVING count(*)>=?", (CHART_MIN_SHOWS,))]
    for lang in langs:
        charts = {}
        rows = db.execute("""SELECT id, cats, lower(title) FROM show
            WHERE lang=? AND explicit=0 AND image IS NOT NULL AND newest>=?
            ORDER BY pop DESC, episodes DESC, newest DESC, id""", (lang, now - 60 * 86400))
        for show, cats, title in rows:
            for cat in {""} | set((cats or "").split(",")):
                chart = charts.setdefault(cat, {})
                if len(chart) < CHART_SIZE and title not in chart:
                    chart[title] = show
        db.executemany("INSERT INTO chart VALUES(?,?,?,?)", (
            (lang, cat, rank, show)
            for cat, chart in charts.items()
            for rank, show in enumerate(chart.values())))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


VARIANTS = {
    # Shipped inside the app.
    "catalog-core": "lower(substr(language,1,2))='ru' OR "
                    "(lower(substr(language,1,2))='en' AND popularityScore>=5)",
    # Optional download from the app settings.
    "catalog-full": "1",
}


def produce(name, source, out, now):
    path = os.path.join(out, name + ".sqlite")
    count = build(source, path, now, VARIANTS[name])
    if count < 50_000:
        raise SystemExit(f"{name}: only {count} shows, refusing to publish")
    with open(path, "rb") as raw, lzma.open(path + ".xz", "wb", preset=6) as packed:
        shutil.copyfileobj(raw, packed, 1 << 20)
    return name, {
        "shows": count, "bytes": os.path.getsize(path), "sha256": sha256(path),
        "download": name + ".sqlite.xz", "downloadBytes": os.path.getsize(path + ".xz"),
    }


def main():
    source, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    now = int(time.time())
    with ProcessPoolExecutor(len(VARIANTS)) as pool:
        jobs = [pool.submit(produce, name, source, out, now) for name in VARIANTS]
        files = dict(job.result() for job in jobs)
    manifest = {"schema": SCHEMA_VERSION, "built": now, "files": files}
    with open(os.path.join(out, "manifest.json"), "w") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
