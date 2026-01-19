import fitz
import pdfplumber
from pathlib import Path
import re
from statistics import median

# klasör yolları
PDF_DIR = Path(r"C:\Users\user\mevzuat_rag\tfrs_2024")
OUT_DIR = Path(r"C:\Users\user\mevzuat_rag\tfrs_md")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# yardımcılar
LIGATURES = {
    "\u00ad": "",
    "ﬁ": "fi",
    "ﬂ": "fl",
    "\u200b": "",
}

def clean_text(s: str) -> str:
    if not s:
        return ""
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()

def serialize_table(tbl):
    if not tbl:
        return ""
    rows = [[clean_text(c or "") for c in row] for row in tbl]
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    def fmt_row(r):
        return "| " + " | ".join(r[i].ljust(widths[i]) for i in range(len(widths))) + " |"
    md = [fmt_row(rows[0])]
    md.append("| " + " | ".join("-" * w for w in widths) + " |")
    for r in rows[1:]:
        md.append(fmt_row(r))
    return "\n".join(md)

def is_heading(text: str, size: float, size_threshold: float) -> bool:
    if not text:
        return False
    if len(text) <= 90 and size >= size_threshold:
        return True
    if len(text) <= 80 and text.isupper():
        return True
    if re.match(r"^(Ek|Bölüm|Kısım|Madde)\b", text, re.I):
        return True
    return False

def pdf_to_markdown(pdf_path: Path, out_path: Path):
    md_lines = []

    with fitz.open(str(pdf_path)) as doc:
        for page_num, page in enumerate(doc, start=1):
            md_lines.append(f"<!-- page: {page_num} -->")

            d = page.get_text("dict")
            spans = []
            for b in d.get("blocks", []):
                for l in b.get("lines", []):
                    for s in l.get("spans", []):
                        text = clean_text(s.get("text", ""))
                        if text:
                            spans.append({
                                "text": text,
                                "size": float(s.get("size", 0)),
                                "y": l.get("bbox", [0,0,0,0])[1],
                                "x": l.get("bbox", [0,0,0,0])[0],
                            })

            if not spans:
                md_lines.append("")
                continue

            sizes = [sp["size"] for sp in spans]
            thr = median(sizes) + 1.0

            spans.sort(key=lambda s: (round(s["y"], 1), s["x"]))

            current_para = []
            last_y = None
            for sp in spans:
                t = sp["text"]
                if is_heading(t, sp["size"], thr):
                    if current_para:
                        md_lines.append(" ".join(current_para).strip())
                        md_lines.append("")
                        current_para = []
                    md_lines.append(f"## {t}")
                    continue

                if last_y is None or abs(sp["y"] - last_y) < 2.0:
                    current_para.append(t)
                else:
                    if current_para:
                        md_lines.append(" ".join(current_para).strip())
                        md_lines.append("")
                    current_para = [t]
                last_y = sp["y"]

            if current_para:
                md_lines.append(" ".join(current_para).strip())
                md_lines.append("")

    with pdfplumber.open(str(pdf_path)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            if tables:
                md_lines.append(f"<!-- page: {i} table -->")
                for tbl in tables:
                    tmd = serialize_table(tbl)
                    if tmd.strip():
                        md_lines.append(tmd)
                        md_lines.append("")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    print(f" Markdown çıktı: {out_path}")

if __name__ == "__main__":
    pdf_files = list(PDF_DIR.glob("*.pdf"))
    for pdf_file in pdf_files:
        out_file = OUT_DIR / (pdf_file.stem + ".md")
        pdf_to_markdown(pdf_file, out_file)
