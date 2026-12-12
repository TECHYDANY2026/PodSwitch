import tempfile, zipfile
from pathlib import Path
import cloud
from converters import convert


def uniq(out, stem, ext):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    p, n = out / f"{stem}.{ext}", 1
    while p.exists():
        p = out / f"{stem}_{n}.{ext}"; n += 1
    return p


def _fitz():
    import fitz
    return fitz


def merge(files, out, opt, log):
    f = _fitz(); d = f.open()
    for x in files:
        d.insert_pdf(f.open(str(x)))
    p = uniq(out, "merged", "pdf"); d.save(str(p)); return [p]


def split(files, out, opt, log):
    f = _fitz(); res = []
    for x in files:
        src = f.open(str(x)); z = uniq(out, x.stem + "_pages", "zip")
        with zipfile.ZipFile(z, "w") as zf:
            for i in range(len(src)):
                d = f.open(); d.insert_pdf(src, from_page=i, to_page=i)
                zf.writestr(f"{x.stem}_p{i+1}.pdf", d.tobytes())
        res.append(z)
    return res


def _each(fn, suffix):
    def run(files, out, opt, log):
        f = _fitz(); res = []
        for x in files:
            d = f.open(str(x)); p = uniq(out, f"{x.stem}_{suffix}", "pdf")
            fn(d, opt, f, p); res.append(p)
        return res
    return run


def _compress(d, o, f, p): d.save(str(p), garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True)
def _rotate(d, o, f, p):
    for pg in d: pg.set_rotation((pg.rotation + int(o or 90)) % 360)
    d.save(str(p))
def _nums(d, o, f, p):
    for i, pg in enumerate(d):
        pg.insert_text((pg.rect.width / 2 - 6, pg.rect.height - 22), str(i + 1), fontsize=11)
    d.save(str(p))
def _mark(d, o, f, p):
    for pg in d:
        pg.insert_text((pg.rect.width / 8, pg.rect.height / 2), o or "CONFIDENTIAL", fontsize=54,
                       color=(0.6, 0.6, 0.6), fill_opacity=0.35)
    d.save(str(p))
def _protect(d, o, f, p):
    if not o: raise RuntimeError("Enter a password")
    d.save(str(p), encryption=f.PDF_ENCRYPT_AES_256, user_pw=o, owner_pw=o)
def _unlock(d, o, f, p):
    if d.needs_pass and not d.authenticate(o or ""): raise RuntimeError("Wrong password")
    d.save(str(p))


def conv(fmt):
    def run(files, out, opt, log):
        return [Path(convert(x, fmt, out, "offline", "", log)) for x in files]
    return run


def anyto(files, out, opt, log):
    return conv((opt or "pdf").strip().lower().lstrip("."))(files, out, opt, log)


def get_text(p, log):
    e = p.suffix[1:].lower()
    if e == "pdf":
        return "\n".join(pg.get_text() for pg in _fitz().open(str(p)))
    if e in ("txt", "md", "csv"):
        return p.read_text(errors="ignore")
    return Path(convert(p, "txt", tempfile.mkdtemp(), "offline", "", log)).read_text(errors="ignore")


def ai(task):
    def run(files, out, opt, log):
        res = []
        for x in files:
            log(f"Asking AI about {x.name}...")
            txt = get_text(x, log)
            if not txt.strip():
                raise RuntimeError("No readable text (scanned PDFs need OCR)")
            p = uniq(out, f"{x.stem}_{task}", "md"); p.write_text(cloud.ai(task, txt, opt), encoding="utf-8"); res.append(p)
        return res
    return run


PDF, WORD, PPT = "PDF files (*.pdf)", "Word (*.doc *.docx *.odt *.rtf)", "PowerPoint (*.ppt *.pptx *.odp)"
XLS, IMG, DOCS = "Excel (*.xls *.xlsx *.ods *.csv)", "Images (*.jpg *.jpeg *.png *.bmp *.gif *.webp *.tiff)", "Documents (*.pdf *.docx *.txt *.md *.odt)"
O, G, B, Y, V, S, A = "#ef6c4d", "#8bbf5b", "#5b7fc9", "#d4b21e", "#b2678f", "#4a77aa", "#7455d9"
TOOLS = [
    dict(id="merge", title="Merge PDF", desc="Combine PDFs in the order you want.", cat="Organize", color=O, glyph="M", filter=PDF, run=merge),
    dict(id="split", title="Split PDF", desc="Separate every page into its own PDF (zip).", cat="Organize", color=O, glyph="S", filter=PDF, run=split),
    dict(id="rotate", title="Rotate PDF", desc="Rotate all pages the way you need.", cat="Organize", color=V, glyph="R", filter=PDF, opt=("Degrees (90, 180, 270)", "90"), run=_each(_rotate, "rotated")),
    dict(id="pagenums", title="Page numbers", desc="Add page numbers to your PDF.", cat="Edit", color=V, glyph="#", filter=PDF, run=_each(_nums, "numbered")),
    dict(id="watermark", title="Watermark", desc="Stamp text over your PDF pages.", cat="Edit", color=V, glyph="T", filter=PDF, opt=("Watermark text", "CONFIDENTIAL"), run=_each(_mark, "watermarked")),
    dict(id="compress", title="Compress PDF", desc="Reduce file size while keeping quality.", cat="Optimize", color=G, glyph="Z", filter=PDF, run=_each(_compress, "compressed")),
    dict(id="pdf2word", title="PDF to Word", desc="Turn PDFs into editable DOCX documents.", cat="Convert", color=B, glyph="W", filter=PDF, run=conv("docx")),
    dict(id="pdf2ppt", title="PDF to PowerPoint", desc="Turn PDFs into PPTX slideshows.", cat="Convert", color=O, glyph="P", filter=PDF, run=conv("pptx")),
    dict(id="pdf2xls", title="PDF to Excel", desc="Pull data from PDFs into spreadsheets.", cat="Convert", color=G, glyph="X", filter=PDF, run=conv("xlsx")),
    dict(id="word2pdf", title="Word to PDF", desc="Make DOC and DOCX easy to read as PDF.", cat="Convert", color=B, glyph="W", filter=WORD, run=conv("pdf")),
    dict(id="ppt2pdf", title="PowerPoint to PDF", desc="Make PPT and PPTX slideshows into PDF.", cat="Convert", color=O, glyph="P", filter=PPT, run=conv("pdf")),
    dict(id="xls2pdf", title="Excel to PDF", desc="Make spreadsheets easy to read as PDF.", cat="Convert", color=G, glyph="X", filter=XLS, run=conv("pdf")),
    dict(id="pdf2jpg", title="PDF to JPG", desc="Convert each PDF page into a JPG.", cat="Convert", color=Y, glyph="J", filter=PDF, run=conv("jpg")),
    dict(id="jpg2pdf", title="JPG to PDF", desc="Convert images to PDF in seconds.", cat="Convert", color=Y, glyph="J", filter=IMG, run=conv("pdf")),
    dict(id="any", title="Any to any", desc="Switch any file to another format.", cat="Convert", color="#23232b", glyph="A", filter="All files (*)", opt=("Target format (e.g. pptx, png, mp3)", "docx"), run=anyto),
    dict(id="protect", title="Protect PDF", desc="Encrypt a PDF with a password.", cat="Security", color=S, glyph="L", filter=PDF, opt=("Password", ""), run=_each(_protect, "protected")),
    dict(id="unlock", title="Unlock PDF", desc="Remove PDF password security.", cat="Security", color=S, glyph="U", filter=PDF, opt=("Current password", ""), run=_each(_unlock, "unlocked")),
    dict(id="summarize", title="AI Summarizer", desc="Concise summaries of articles and documents.", cat="Intelligence", color=A, glyph="AI", filter=DOCS, opt=("Length (short / detailed)", "short"), run=ai("summarize")),
    dict(id="translate", title="Translate PDF", desc="Translate a document into another language.", cat="Intelligence", color=A, glyph="Tr", filter=DOCS, opt=("Translate to", "English"), run=ai("translate")),
    dict(id="pdf2md", title="PDF to Markdown", desc="Turn PDFs into clean Markdown files.", cat="Intelligence", color=A, glyph="MD", filter=PDF, run=ai("markdown")),
]
BY_ID = {t["id"]: t for t in TOOLS}
CATS = ["All", "Workflows", "Organize", "Optimize", "Convert", "Edit", "Security", "Intelligence"]


def run_steps(steps, files, out, log):
    files = [Path(f) for f in files]
    for s in steps:
        t = BY_ID[s["tool"]]
        log(f"Step: {t['title']}")
        files = [Path(x) for x in t["run"](files, out, s.get("opt", ""), log)]
    return files
