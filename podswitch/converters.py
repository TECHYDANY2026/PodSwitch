"""PodSwitch conversion engine. Offline: LibreOffice, pandoc, ffmpeg, Pillow, PyMuPDF.
Online: optional CloudConvert fallback (needs an API key)."""
import os, shutil, socket, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

IMG = {"jpg", "jpeg", "png", "gif", "bmp", "tiff", "webp", "ico"}
AV = {"mp3", "wav", "ogg", "flac", "aac", "m4a", "mp4", "mkv", "avi", "mov", "webm"}
OFFICE = {"doc", "docx", "docm", "odt", "rtf", "txt", "html", "pdf", "ppt", "pptx", "pptm", "odp",
          "xls", "xlsx", "xlsm", "ods", "csv", "epub"}

# Microsoft Office (Word / Excel / PowerPoint) via COM, Windows only
WORD_IN = {"doc", "docx", "docm", "rtf", "txt", "html", "odt", "pdf"}
WORD_OUT = {"doc": 0, "docx": 16, "docm": 13, "rtf": 6, "txt": 2, "html": 8, "odt": 23, "pdf": 17}
XL_IN = {"xls", "xlsx", "xlsm", "csv", "ods"}
XL_OUT = {"xls": 56, "xlsx": 51, "xlsm": 52, "csv": 6, "ods": 60, "html": 44, "pdf": 0}
PP_IN = {"ppt", "pptx", "pptm", "odp"}
PP_OUT = {"ppt": 1, "pptx": 24, "pptm": 25, "odp": 35, "pdf": 32}
PANDOC = {"md", "tex", "rst", "epub", "docx", "odt", "html", "txt", "pptx", "rtf"}
ALL_FORMATS = sorted(IMG | AV | OFFICE | PANDOC)


def find_tool(*names):
    for n in names:
        for base in (APP_DIR / "tools", APP_DIR / "tools" / "bin"):
            for ext in ("", ".exe"):
                p = base / (n + ext)
                if p.exists():
                    return str(p)
        p = shutil.which(n)
        if p:
            return p
    for n in names:  # common Windows install paths
        for root in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
            p = Path(root) / "LibreOffice" / "program" / (n + ".exe")
            if root and p.exists():
                return str(p)
    return None


def has_msoffice():
    if sys.platform != "win32":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
        return True
    except OSError:
        return False


def engines():
    found = []
    if has_msoffice(): found.append("MS Office")
    for label, names in (("LibreOffice", ("soffice", "libreoffice")), ("pandoc", ("pandoc",)),
                         ("ffmpeg", ("ffmpeg",))):
        if find_tool(*names): found.append(label)
    return found


def is_online():
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        return True
    except OSError:
        return False


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NOWIN)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "tool failed").strip()[:400])


def _pillow(src, dst, fmt):
    from PIL import Image
    img = Image.open(src)
    if fmt in ("jpg", "jpeg", "bmp") and img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    img.save(dst, {"jpg": "JPEG", "tif": "TIFF"}.get(fmt, fmt.upper().replace("JPEG", "JPEG")))


def _pdf_to_images(src, dst, fmt):
    import fitz
    doc = fitz.open(src)
    pages = []
    for i, page in enumerate(doc):
        p = Path(dst).with_name(f"{Path(dst).stem}_p{i+1}.{fmt}")
        page.get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(p))
        pages.append(p)
    if len(pages) == 1:
        pages[0].replace(dst)
        return
    z = Path(dst).with_suffix(".zip")
    with zipfile.ZipFile(z, "w") as zf:
        for p in pages:
            zf.write(p, p.name); p.unlink()


def _soffice(src, dst, sfmt, dfmt):
    exe = find_tool("soffice", "libreoffice")
    if not exe:
        raise RuntimeError("LibreOffice not found")
    out = Path(tempfile.mkdtemp())
    profile = (out / "profile").as_uri()
    cmd = [exe, f"-env:UserInstallation={profile}", "--headless"]
    if sfmt == "pdf":
        cmd.append("--infilter=" + ("impress_pdf_import" if dfmt in ("ppt", "pptx", "odp")
                                    else "writer_pdf_import"))
    run(cmd + ["--convert-to", dfmt, "--outdir", str(out), str(src)])
    made = out / (Path(src).stem + "." + dfmt)
    if not made.exists():
        raise RuntimeError("LibreOffice produced no output")
    shutil.move(str(made), dst)


def _msoffice(src, dst, s, d):
    if sys.platform != "win32":
        raise RuntimeError("MS Office engine is Windows-only")
    try:
        import pythoncom
        import win32com.client as wc
    except ImportError:
        raise RuntimeError("pywin32 not available")
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    pythoncom.CoInitialize()
    try:
        if s in WORD_IN and d in WORD_OUT:
            app = wc.DispatchEx("Word.Application"); app.DisplayAlerts = 0
            try:
                doc = app.Documents.Open(src, False, True)
                doc.SaveAs2(dst, WORD_OUT[d]); doc.Close(False)
            finally:
                app.Quit()
        elif s in XL_IN and d in XL_OUT:
            app = wc.DispatchEx("Excel.Application"); app.DisplayAlerts = False
            try:
                wb = app.Workbooks.Open(src, 0, True)
                if d == "pdf":
                    wb.ExportAsFixedFormat(0, dst)
                else:
                    wb.SaveAs(dst, XL_OUT[d])
                wb.Close(False)
            finally:
                app.Quit()
        elif s in PP_IN and d in PP_OUT:
            app = wc.DispatchEx("PowerPoint.Application")
            try:
                pres = app.Presentations.Open(src, -1, 0, 0)
                pres.SaveAs(dst, PP_OUT[d]); pres.Close()
            finally:
                app.Quit()
        else:
            raise RuntimeError("No MS Office route")
    finally:
        pythoncom.CoUninitialize()


def direct(src, dst):
    s, d = Path(src).suffix[1:].lower(), Path(dst).suffix[1:].lower()
    if s in IMG and d in IMG | {"pdf"}:
        return _pillow(src, dst, d)
    if s == "pdf" and d in ("png", "jpg", "jpeg"):
        return _pdf_to_images(src, dst, d)
    if s in AV and d in AV:
        exe = find_tool("ffmpeg")
        if not exe:
            raise RuntimeError("ffmpeg not found")
        return run([exe, "-y", "-i", str(src), str(dst)])
    errs = []
    if s in OFFICE and d in OFFICE and has_msoffice():
        try:
            return _msoffice(src, dst, s, d)
        except Exception as e:
            errs.append(str(e))
    if s in PANDOC and d in PANDOC and not (s in OFFICE and d in OFFICE and s != "epub"):
        exe = find_tool("pandoc")
        if exe:
            try:
                return run([exe, str(src), "-o", str(dst)])
            except RuntimeError as e:
                errs.append(str(e))
    if s in OFFICE and d in OFFICE:
        try:
            return _soffice(src, dst, s, d)
        except RuntimeError as e:
            errs.append(str(e))
    exe = find_tool("pandoc")
    if exe and s in PANDOC and d in PANDOC:
        return run([exe, str(src), "-o", str(dst)])
    raise RuntimeError(errs[0] if errs else f"No local route {s} -> {d}")


def local_convert(src, dst, log):
    try:
        return direct(src, dst)
    except Exception as first:
        log(f"Direct route failed ({first}); trying two-step routes...")
    d = Path(dst).suffix[1:]
    for mid in ("docx", "odt", "pdf", "png"):
        if mid == d:
            continue
        tmp = Path(tempfile.mkdtemp()) / (Path(src).stem + "." + mid)
        try:
            direct(src, tmp); direct(tmp, dst)
            log(f"Converted via {mid}")
            return
        except Exception:
            continue
    raise RuntimeError("No offline route found. Install LibreOffice / pandoc / ffmpeg, or use online mode.")


def cloud_convert(src, dst, key, log):
    import requests
    h = {"Authorization": f"Bearer {key}"}
    base = "https://api.cloudconvert.com/v2"
    job = requests.post(f"{base}/jobs", headers=h, json={"tasks": {
        "i": {"operation": "import/upload"},
        "c": {"operation": "convert", "input": "i", "output_format": Path(dst).suffix[1:]},
        "e": {"operation": "export/url", "input": "c"}}}, timeout=30).json()["data"]
    form = next(t for t in job["tasks"] if t["name"] == "i")["result"]["form"]
    with open(src, "rb") as f:
        requests.post(form["url"], data=form["parameters"], files={"file": f}, timeout=300).raise_for_status()
    for _ in range(300):
        j = requests.get(f"{base}/jobs/{job['id']}", headers=h, timeout=30).json()["data"]
        if j["status"] == "finished":
            url = next(t for t in j["tasks"] if t["name"] == "e")["result"]["files"][0]["url"]
            Path(dst).write_bytes(requests.get(url, timeout=300).content)
            return
        if j["status"] == "error":
            raise RuntimeError("Online conversion failed")
        time.sleep(2)
    raise RuntimeError("Online conversion timed out")


def convert(src, fmt, outdir, mode="auto", key="", log=print):
    src = Path(src); fmt = fmt.lower().lstrip(".")
    if src.suffix[1:].lower() == fmt:
        raise RuntimeError("File is already in that format")
    dst = Path(outdir) / f"{src.stem}.{fmt}"
    n = 1
    while dst.exists():
        dst = Path(outdir) / f"{src.stem}_{n}.{fmt}"; n += 1
    if mode == "online":
        cloud_convert(src, dst, key, log)
    else:
        try:
            local_convert(src, dst, log)
        except Exception as e:
            if mode == "auto" and key and is_online():
                log(f"Offline failed ({e}); switching to online...")
                cloud_convert(src, dst, key, log)
            else:
                raise
    return dst.with_suffix(".zip") if dst.with_suffix(".zip").exists() and not dst.exists() else dst
