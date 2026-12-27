"""The web catalogue: one HTML file with everything inside, that works offline and asks nothing of any server."""

from __future__ import annotations

import base64
import html
import json
import time
from pathlib import Path

from ..i18n import tr
from .covers import cover
from .model import Book
from .offline import Thumbnails, available, saved
from .text import clean, plain

# Embedding a cover costs about 10 KB and some time, so a huge library gets drawn covers from here on.
MAX_COVERS = 1500
MAX_SECONDS = 120
COVER_HEIGHT = 300


def _script_safe(data) -> str:
    """JSON that can sit inside <script>: no text can close the tag or open a comment."""
    s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    for c in "<>&\u2028\u2029":
        s = s.replace(c, f"\\u{ord(c):04x}")
    return s


def _cover(book: Book, thumbnails: Thumbnails | None) -> str:
    image = thumbnails.get(book) if thumbnails else cover(book, COVER_HEIGHT)
    if not image:
        return ""
    kind = "webp" if image[8:12] == b"WEBP" else "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(image).decode()}"


def write_html(file: str, books: list[Book], name: str, language: str, root: Path | None = None) -> None:
    thumbnails = Thumbnails(root) if root and not available(root) and saved(root) else None
    deadline = time.monotonic() + MAX_SECONDS
    rows, covers = [], 0
    for b in books:
        image = _cover(b, thumbnails) if covers < MAX_COVERS and time.monotonic() < deadline else ""
        covers += bool(image)
        author = clean(b.author)
        row = {
            "t": clean(b.title),
            "a": author,
            "o": clean(b.co_authors),
            "s": clean(b.series),
            "n": b.number,
            "g": tr(b.genre) if b.genre else "",
            "l": b.language,
            "y": b.year,
            "p": clean(b.publisher),
            "i": b.isbn,
            "d": clean(b.description)[:900],
            "f": " · ".join(b.formats),
            "k": b.pages or "",
            "c": image,
        }
        row["q"] = plain(" ".join(str(row[k]) for k in "taosgiy"))
        rows.append({k: v for k, v in row.items() if v})
    if thumbnails:
        thumbnails.close()
    texts = {
        k: tr(v)
        for k, v in {
            "unknown": "Unknown author",
            "none": "Undetermined",
            "one": "1 book",
            "many": "{n} books",
            "number": "No. {n}",
            "series": "Series",
            "others": "Other authors",
            "genre": "Genre",
            "language": "Language",
            "year": "Year",
            "publisher": "Publisher",
            "pages": "Pages",
            "formats": "Formats",
            "isbn": "ISBN",
        }.items()
    }
    authors = len({b.author for b in books if b.author})
    values = {
        "LANG": html.escape(language),
        "NAME": html.escape(name),
        "SUMMARY": html.escape(
            f"{texts['one'] if len(books) == 1 else texts['many'].replace('{n}', str(len(books)))} · "
            f"{tr('Authors')}: {authors}"
        ),
        "SEARCH": html.escape(tr("Search title, author, series or ISBN")),
        "ALL_GENRES": html.escape(tr("All genres")),
        "ALL_LANGUAGES": html.escape(tr("All languages")),
        "BY_AUTHOR": html.escape(tr("By author")),
        "BY_TITLE": html.escape(tr("By title")),
        "BY_YEAR": html.escape(tr("Newest first")),
        "EMPTY": html.escape(tr("No book matches your search")),
        "CLEAR": html.escape(tr("Clear filters")),
        "CLOSE": html.escape(tr("Close")),
        "MADE": html.escape(tr("Made with OrdenaLibros")),
        "NOSCRIPT": html.escape(tr("This page needs JavaScript to show the books. It works without internet.")),
        "SORT": html.escape(tr("Order")),
        "GENRE": html.escape(texts["genre"]),
        "LANGUAGE": html.escape(texts["language"]),
        "TEXTS": _script_safe(texts),
        "DATA": _script_safe(rows),
    }
    # The data go last and in one pass, so that a title such as «@@DATA@@» is only a title.
    parts = _PAGE.split("@@")
    with open(file, "w", encoding="utf-8") as f:
        f.writelines(values[p] if i % 2 else p for i, p in enumerate(parts))


_PAGE = r"""<!DOCTYPE html>
<html lang="@@LANG@@">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<title>@@NAME@@</title>
<style>
:root{
  --ground:#eef1ee;--panel:#fbfcfb;--ink:#18211d;--soft:#5b6a63;--line:#d3dad5;--cloth:#2c5646;--on-cloth:#f3f7f4;
  --shadow:0 1px 2px #13201a29,0 10px 22px -10px #13201a59;
  --serif:"Iowan Old Style","Palatino Linotype",Palatino,"URW Palladio L","Book Antiqua",Georgia,serif;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
@media (prefers-color-scheme:dark){:root{
  --ground:#101614;--panel:#19211e;--ink:#e6ece8;--soft:#97a69f;--line:#2b3631;--cloth:#8fc4ac;--on-cloth:#0f1a15;
  --shadow:0 1px 2px #0008,0 12px 24px -10px #000c;
}}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);font:15px/1.5 var(--sans)}
.wrap{max-width:1360px;margin-inline:auto;padding-inline:clamp(16px,4vw,48px)}
header{padding-block:clamp(36px,6vw,72px) clamp(20px,3vw,34px)}
h1{margin:0;font:400 clamp(38px,7vw,84px)/1.02 var(--serif);letter-spacing:-.025em;text-wrap:balance;overflow-wrap:anywhere}
header p{margin:14px 0 0;color:var(--soft);font-size:16px}
.tools{position:sticky;top:0;z-index:2;background:var(--ground);border-block:1px solid var(--line)}
.tools .wrap{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding-block:12px}
input,select,.plain{font:inherit;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:8px;height:42px;padding:0 12px}
input{flex:1 1 260px;min-width:0}
select{flex:0 1 auto;max-width:210px;cursor:pointer}
input::placeholder{color:var(--soft);opacity:1}
:focus-visible{outline:2px solid var(--cloth);outline-offset:2px}
#count{margin-left:auto;color:var(--soft);font-variant-numeric:tabular-nums;white-space:nowrap}
main{padding-block:28px 72px;min-height:50vh}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(148px,1fr));gap:30px 24px;margin:0;padding:0;list-style:none}
.letter{grid-column:1/-1;display:flex;align-items:center;gap:16px;font:400 30px/1 var(--serif);color:var(--cloth);margin-top:14px}
.letter::after{content:"";flex:1;height:1px;background:var(--line)}
.letter:first-child{margin-top:0}
.book{display:block;width:100%;padding:0;border:0;background:none;color:inherit;font:inherit;text-align:left;cursor:pointer;border-radius:4px}
.cover{position:relative;display:block;aspect-ratio:2/3;border-radius:3px 5px 5px 3px;overflow:hidden;box-shadow:var(--shadow);transition:transform .18s ease}
.book:hover .cover{transform:translateY(-4px)}
.cover::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#0003 0,#fff3 2.5%,#0002 5%,#0000 9%);pointer-events:none}
.cover img{width:100%;height:100%;object-fit:cover;display:block}
.drawn{display:flex;flex-direction:column;justify-content:space-between;height:100%;padding:15% 11% 11% 14%;color:#f6f1e4;background:var(--c)}
.drawn::before{content:"";position:absolute;inset:5% 6% 5% 9%;border:1px solid #f6f1e466;border-radius:1px}
.drawn b{font:400 clamp(16px,1.35em,21px)/1.16 var(--serif);overflow-wrap:anywhere;hyphens:auto;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:6;overflow:hidden}
.drawn i{font:500 11.5px/1.35 var(--sans);opacity:.9;overflow-wrap:anywhere;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.name{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;margin-top:12px;font:500 16px/1.28 var(--serif);overflow-wrap:anywhere}
.by,.in{display:block;margin-top:3px;font-size:13px;line-height:1.35;color:var(--soft);overflow-wrap:anywhere}
.in{color:var(--cloth)}
#empty{padding:72px 0;text-align:center;font:400 24px/1.3 var(--serif)}
.plain{cursor:pointer;margin-top:18px;font:500 15px var(--sans)}
dialog{width:min(780px,calc(100vw - 32px));max-height:calc(100dvh - 32px);padding:0;border:0;border-radius:12px;background:var(--panel);color:var(--ink);box-shadow:0 30px 80px #0008}
dialog::backdrop{background:#0a100dB3}
.sheet{display:grid;grid-template-columns:220px minmax(0,1fr);gap:32px;padding:34px}
.sheet .cover{align-self:start}
.sheet h2{margin:0;padding-right:44px;font:400 32px/1.12 var(--serif);letter-spacing:-.01em;overflow-wrap:anywhere;text-wrap:balance}
.sheet .who{margin:8px 0 0;font-size:17px;color:var(--soft)}
.sheet .about{margin:18px 0 0;max-width:62ch;overflow-wrap:anywhere}
dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 20px;margin:20px 0 0;padding-top:18px;border-top:1px solid var(--line);font-size:14px}
dt{color:var(--soft)}dd{margin:0;overflow-wrap:anywhere}
#close{position:absolute;top:14px;right:14px;width:42px;height:42px;padding:0;margin:0;font-size:20px;line-height:1}
footer{border-top:1px solid var(--line);padding-block:22px 40px;color:var(--soft);font-size:13px}
[hidden]{display:none!important}
@media (max-width:620px){
  #grid{grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:24px 16px}
  select{flex:1 1 30%;min-width:0}#count{flex-basis:100%;margin:0}.tools{position:static}
  .sheet{grid-template-columns:1fr;gap:22px;padding:24px}.sheet .cover{width:150px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
@media print{.tools,footer{display:none}.cover{box-shadow:none}}
</style>
</head>
<body>
<header class="wrap"><h1>@@NAME@@</h1><p>@@SUMMARY@@</p></header>
<div class="tools"><div class="wrap">
  <input id="search" type="search" placeholder="@@SEARCH@@" aria-label="@@SEARCH@@" autocomplete="off">
  <select id="genre" aria-label="@@GENRE@@"><option value="">@@ALL_GENRES@@</option></select>
  <select id="language" aria-label="@@LANGUAGE@@"><option value="">@@ALL_LANGUAGES@@</option></select>
  <select id="sort" aria-label="@@SORT@@"><option value="a">@@BY_AUTHOR@@</option><option value="t">@@BY_TITLE@@</option><option value="y">@@BY_YEAR@@</option></select>
  <span id="count" role="status"></span>
</div></div>
<main class="wrap">
  <noscript>@@NOSCRIPT@@</noscript>
  <ul id="grid"></ul>
  <div id="empty" hidden>@@EMPTY@@<br><button class="plain" id="clear" type="button">@@CLEAR@@</button></div>
  <div id="more"></div>
</main>
<footer><div class="wrap">@@MADE@@</div></footer>
<dialog id="detail" aria-labelledby="detail-title"><button class="plain" id="close" type="button" aria-label="@@CLOSE@@">✕</button><div class="sheet" id="sheet"></div></dialog>
<script type="application/json" id="texts">@@TEXTS@@</script>
<script type="application/json" id="data">@@DATA@@</script>
<script>
"use strict";
const $=id=>document.getElementById(id),T=JSON.parse($("texts").textContent),books=JSON.parse($("data").textContent);
const lang=document.documentElement.lang,order=new Intl.Collator(lang,{numeric:true,sensitivity:"base"});
// Cloth colours for the books that have no cover; each author always gets the same one.
const cloths=["#2c5646","#7a2e35","#28456b","#5d4a7a","#8a5a1f","#1f5f66","#4a5230","#7c3f5c","#3b3f4a","#94452f"];
const fold=s=>s.normalize("NFKD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e};
const many=n=>n===1?T.one:T.many.replace("{n}",n.toLocaleString(lang));
function languageName(code){try{const n=new Intl.DisplayNames([lang],{type:"language"}).of(code);return n[0].toLocaleUpperCase(lang)+n.slice(1)}catch{return code}}
function cover(b){
  const box=el("span","cover");
  if(b.c){const i=el("img");i.src=b.c;i.alt="";i.loading="lazy";i.decoding="async";box.append(i);return box}
  let h=0;for(const c of b.a||b.t)h=(h*31+c.codePointAt(0))>>>0;
  const d=el("span","drawn");d.style.setProperty("--c",cloths[h%cloths.length]);
  d.append(el("b","",b.t),el("i","",b.a||""));box.append(d);return box;
}
const inSeries=b=>b.s?(b.n?b.s+" · "+T.number.replace("{n}",b.n).replace(/ /g,"\u00a0"):b.s):"";
function card(b){
  const li=el("li"),btn=el("button","book");btn.type="button";
  btn.append(cover(b),el("span","name",b.t),el("span","by",b.a||T.unknown));
  if(b.s)btn.append(el("span","in",inSeries(b)));
  btn.addEventListener("click",()=>show(b));li.append(btn);return li;
}
function show(b){
  const side=el("div"),h=el("h2","",b.t),list=el("dl");h.id="detail-title";
  side.append(h,el("p","who",b.a||T.unknown));
  if(b.d)side.append(el("p","about",b.d));
  for(const [k,v] of [[T.series,inSeries(b)],[T.others,b.o],[T.genre,b.g||T.none],[T.language,b.l&&languageName(b.l)],[T.year,b.y],[T.publisher,b.p],[T.pages,b.k],[T.formats,b.f],[T.isbn,b.i]])
    if(v)list.append(el("dt","",k),el("dd","",v));
  side.append(list);$("sheet").replaceChildren(cover(b),side);$("detail").showModal();$("detail").scrollTop=0;
}
function fill(select,field,label){
  const n=new Map();for(const b of books)n.set(b[field]||"",(n.get(b[field]||"")||0)+1);
  const known=[...n].filter(x=>x[0]).map(x=>[x[0],label(x[0]),x[1]]).sort((a,b)=>order.compare(a[1],b[1]));
  if(n.has("")&&known.length)known.push(["?",T.none,n.get("")]);
  for(const [value,text,count] of known){const o=el("option","",text+" ("+count+")");o.value=value;select.append(o)}
  if(known.length<2)select.hidden=true;
}
const sorts={
  a:(x,y)=>(!x.a-!y.a)||order.compare(x.a||"",y.a||"")||order.compare(x.s||"",y.s||"")||(+x.n||0)-(+y.n||0)||order.compare(x.t,y.t),
  t:(x,y)=>order.compare(x.t,y.t),
  y:(x,y)=>(+y.y||0)-(+x.y||0)||order.compare(x.t,y.t)};
let shown=[],drawn=0,letter=null;
function heading(b){
  const by=$("sort").value,s=by==="a"?b.a||"":by==="t"?b.t:"";
  if(by==="y")return b.y||"—";
  const c=(fold(s).match(/[\p{L}\p{N}]/u)||["—"])[0];return /\p{N}/u.test(c)?"#":c.toLocaleUpperCase(lang);
}
function more(){
  const part=document.createDocumentFragment();
  for(const b of shown.slice(drawn,drawn+72)){
    const l=shown.length<60?letter:heading(b); // letters only help in a long list
    if(l!==letter){letter=l;part.append(el("li","letter",l))}
    part.append(card(b));
  }
  drawn+=72;$("grid").append(part);
}
function update(){
  const words=fold($("search").value).split(/\s+/).filter(Boolean),g=$("genre").value,l=$("language").value;
  const fits=(v,x)=>!x||(x==="?"?!v:v===x);
  shown=books.filter(b=>fits(b.g,g)&&fits(b.l,l)&&words.every(w=>b.q.includes(w))).sort(sorts[$("sort").value]);
  drawn=0;letter=null;$("grid").replaceChildren();more();
  $("count").textContent=many(shown.length);$("empty").hidden=shown.length>0;
}
fill($("genre"),"g",x=>x);fill($("language"),"l",languageName);
let timer;$("search").addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(update,90)});
for(const id of ["genre","language","sort"])$(id).addEventListener("change",update);
$("clear").addEventListener("click",()=>{$("search").value=$("genre").value=$("language").value="";update();$("search").focus()});
$("close").addEventListener("click",()=>$("detail").close());
$("detail").addEventListener("click",e=>{if(e.target===$("detail"))$("detail").close()});
new IntersectionObserver(e=>{if(e[0].isIntersecting&&drawn<shown.length)more()},{rootMargin:"900px"}).observe($("more"));
update();
</script>
</body>
</html>
"""  # noqa: E501 (a web page, not code)
