"""Build the Project I progress report (PDF) from the repo's data and lexicons.

Run:  .venv/bin/python docs/progress_report/make_report.py
Output: docs/progress_report/ClinicaLM_Progress_Report.pdf (+ figures in fig/)

All numbers are computed from the files, so re-running after new data updates the report.
"""
import collections
import csv
import datetime as dt
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
FIG = OUT / "fig"
FIG.mkdir(exist_ok=True)
GEN = ROOT / "data" / "generated"
SILVER = GEN / "silver_v1.jsonl"
REJECTS = GEN / "silver_v1.rejects.jsonl"
LOG = GEN / "silver_v1.log"
RUN_START = dt.datetime(2026, 12, 12, 18, 53, 38)
RUN_TARGET = 2000
SPLIT = GEN / "split_v1"
SILVER11 = GEN / "silver_v1.1.jsonl"
GOLD_AI = GEN / "gold_ai_v1"
RULES = GEN / "split_v1.1_rules"
BERT = ROOT / "models" / "bert_rules" / "gold_scores.json"  # scripts/score_gold_ablation.py
BERT_SEEDS = (2026, 2027, 2028)
EXAMPLE_ID = "scn-2026-00021"

STUDENT = "Ayyasamy D"
ROLL = "Roll No.: PA2511AIH08"
PROGRAMME = "M.S. in Artificial Intelligence & Cyber Security"
SEMESTER = "Semester III"
SUPERVISOR = "Sampath Kumaran Ganesan, Data Scientist, Objective Medical Systems"
TITLE = ("Adapting Large Language Models to Extract and Standardise Information "
         "from Indian Clinical Notes and Prescriptions")

# ---------------------------------------------------------------- data


def jsonl(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def csv_rows(name):
    with open(ROOT / "lexicon" / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run_info(n_done):
    # pgrep -f also matches shells whose command line mentions the script, so trust the count first
    running = n_done < RUN_TARGET and shutil.which("pgrep") and subprocess.run(
        ["pgrep", "-f", "python.*generate_notes.py --n 2000"], capture_output=True).returncode == 0
    end = dt.datetime.fromtimestamp(LOG.stat().st_mtime) if LOG.exists() else dt.datetime.now()
    secs = (end - RUN_START).total_seconds()
    return dict(running=running, end=end, secs=secs,
                s_per_note=secs / max(n_done, 1), per_hour=n_done / secs * 3600)


REJECT_KINDS = [
    ("Dose outside the allowed range", r"outside .* per dose|mg/day|per day"),
    ("Dose too high for the child's age", r"too high for a|avoid in children|year-old"),
    ("Unusual frequency for the drug", r"frequency .* unusual"),
    ("Form not available (e.g. oral ORS)", r"form .* not available"),
    ("Long-term drug for a short course", r"long-term drug"),
    ("More than one antibiotic", r"antibiotic"),
    ("Malformed tags (parse error)", r"unexpected|nested|unknown|assertion|generic"),
]


def reject_kind(err):
    first = err.split(";")[0]
    for name, pat in REJECT_KINDS:
        if re.search(pat, first, re.I):
            return name
    return "Other"


def stats(recs, rejects):
    lab = collections.Counter(e["label"] for r in recs for e in r["entities"])
    asr = collections.Counter(e["assertion"] for r in recs for e in r["entities"]
                              if e["label"] == "PROBLEM")
    drugs = [e for r in recs for e in r["entities"] if e["label"] == "DRUG"]
    abbr = collections.Counter(a["abbr"] if isinstance(a, dict) else a[0]
                               for r in recs for a in r.get("abbreviations", []))
    src = collections.Counter(r["source"].split(":")[0] for r in recs)
    cond = collections.Counter(r["source"].split(":", 1)[1] for r in recs
                               if r["source"].startswith("scenario:"))
    words = [len(r["text"].split()) for r in recs]
    rej = collections.Counter(reject_kind(r["error"]) for r in rejects)
    texts = collections.Counter(r["text"] for r in recs)
    return dict(n=len(recs), labels=lab, assertions=asr, n_drugs=len(drugs),
                n_brand=sum(1 for d in drugs if d.get("brand")),
                generics=len({d.get("generic") for d in drugs}),
                abbr_uses=sum(abbr.values()), abbr_distinct=len(abbr), abbr_top=abbr.most_common(12),
                sources=src, conditions=cond, words=words, rejects=rej,
                n_rejects=len(rejects), dup_texts=sum(v - 1 for v in texts.values() if v > 1))


def bert_scores():
    """Returns f(setup, get) -> (mean, sample standard deviation) of get(run) over the seeds."""
    with open(BERT, encoding="utf-8") as f:
        runs = json.load(f)

    def over_seeds(arm, get):
        values = [get(runs[f"{arm}_s{seed}"]) for seed in BERT_SEEDS]
        return statistics.mean(values), statistics.stdev(values)

    return over_seeds


# ---------------------------------------------------------------- figures
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False})


def hbar(items, path, xlabel, color=BLUE, width=6.2):
    names = [k for k, _ in items][::-1]
    vals = [v for _, v in items][::-1]
    fig, ax = plt.subplots(figsize=(width, 0.32 * len(items) + 0.7))
    ax.barh(names, vals, color=color, height=0.62, edgecolor="white", linewidth=1)
    for i, v in enumerate(vals):
        ax.text(v + max(vals) * 0.01, i, f"{v:,}", va="center", fontsize=8, color=INK)
    ax.set_xlabel(xlabel)
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlim(0, max(vals) * 1.12)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def pilot_fig(path):
    rows = [("v4 (seed 42)\nQwen3-8B", 54, ORANGE), ("v4 (seed 42)\nQwen3-32B 4-bit", 92, BLUE),
            ("v5 (seed 7)\nQwen3-32B 4-bit", 83, BLUE)]
    fig, ax = plt.subplots(figsize=(5.2, 2.6))
    xs = range(len(rows))
    ax.bar(xs, [r[1] for r in rows], color=[r[2] for r in rows], width=0.55, edgecolor="white")
    for x, r in zip(xs, rows):
        ax.text(x, r[1] + 2, f"{r[1]}%", ha="center", fontsize=9, color=INK)
    ax.set_xticks(list(xs), [r[0] for r in rows], fontsize=8)
    ax.set_ylim(0, 100)
    ax.set_ylabel("Notes accepted (%)")
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def pipeline_fig(path):
    steps = ["Seed\n(OPD scenario or\ncase report)", "Qwen3-32B\n(4-bit, local)\nwrites tagged\nnote",
             "Parse tags\n→ exact spans,\nsplit lists", "Generic → Indian\nbrand swap\n(form-aware)",
             "Abbreviation\ndetection\n(lexicon)", "Prescription\nchecker\n(drug rules)"]
    fig, ax = plt.subplots(figsize=(7.0, 2.0))
    ax.set_xlim(0, len(steps) * 1.25 + 0.9)
    ax.set_ylim(0, 2)
    ax.axis("off")
    for i, s in enumerate(steps):
        x = 0.1 + i * 1.25
        ax.add_patch(FancyBboxPatch((x - 0.04, 0.45), 1.08, 1.1, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc="#eef5fd", ec=BLUE, lw=1))
        ax.text(x + 0.5, 1.0, s, ha="center", va="center", fontsize=6.9, color=INK)
        if i < len(steps) - 1:
            ax.annotate("", (x + 1.22, 1.0), (x + 1.02, 1.0),
                        arrowprops=dict(arrowstyle="->", color=INK2, lw=1))
    x = 0.1 + len(steps) * 1.25
    ax.annotate("", (x + 0.05, 1.45), (x - 0.23, 1.15), arrowprops=dict(arrowstyle="->", color=INK2))
    ax.annotate("", (x + 0.05, 0.55), (x - 0.23, 0.85), arrowprops=dict(arrowstyle="->", color=INK2))
    ax.text(x + 0.1, 1.5, "accepted\n.jsonl", fontsize=7.6, va="center", color=INK)
    ax.text(x + 0.1, 0.5, "rejects\n(kept)", fontsize=7.6, va="center", color=INK)
    fig.tight_layout()
    fig.savefig(path, dpi=220)
    plt.close(fig)


# ---------------------------------------------------------------- PDF styles
def font(linux, windows):
    path = Path("/usr/share/fonts/truetype") / linux
    return str(path if path.exists() else Path("C:/Windows/Fonts") / windows)


pdfmetrics.registerFont(TTFont("Serif", font("liberation/LiberationSerif-Regular.ttf", "times.ttf")))
pdfmetrics.registerFont(TTFont("Serif-B", font("liberation/LiberationSerif-Bold.ttf", "timesbd.ttf")))
pdfmetrics.registerFont(TTFont("Serif-I", font("liberation/LiberationSerif-Italic.ttf", "timesi.ttf")))
pdfmetrics.registerFont(TTFont("Serif-BI", font("liberation/LiberationSerif-BoldItalic.ttf", "timesbi.ttf")))
pdfmetrics.registerFont(TTFont("Mono", font("dejavu/DejaVuSansMono.ttf", "consola.ttf")))
pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-B", italic="Serif-I", boldItalic="Serif-BI")

BODY = ParagraphStyle("body", fontName="Serif", fontSize=11, leading=14.5, alignment=TA_JUSTIFY,
                      spaceAfter=6)
BUL = ParagraphStyle("bul", parent=BODY, leftIndent=16, bulletIndent=4, spaceAfter=3)
H1 = ParagraphStyle("h1", fontName="Serif-B", fontSize=15, leading=19, spaceBefore=14, spaceAfter=8,
                    keepWithNext=1)
H2 = ParagraphStyle("h2", fontName="Serif-B", fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=5,
                    keepWithNext=1)
CAP = ParagraphStyle("cap", fontName="Serif-I", fontSize=10, leading=13, alignment=TA_CENTER,
                     spaceBefore=3, spaceAfter=10)
CELL = ParagraphStyle("cell", fontName="Serif", fontSize=9.5, leading=11.5)
CELLB = ParagraphStyle("cellb", parent=CELL, fontName="Serif-B")
REF = ParagraphStyle("ref", parent=BODY, fontSize=10.5, leading=13.5, leftIndent=18, firstLineIndent=-18,
                     alignment=0)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=7.8, leading=10.2, backColor="#f5f5f5",
                      borderPadding=6, leftIndent=6, rightIndent=6)
CENTER = ParagraphStyle("c", parent=BODY, alignment=TA_CENTER)

story = []
fig_no = [0]
tab_no = [0]


def p(text, style=BODY):
    story.append(Paragraph(text, style))


def bullets(items):
    for it in items:
        story.append(Paragraph(it, BUL, bulletText="•"))


def figure(path, width_cm, caption, head=None):
    fig_no[0] += 1
    img = Image(str(path))
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth, img.drawHeight = width_cm * cm, width_cm * cm * ratio
    story.append(KeepTogether(([head] if head else []) + [img, Paragraph(f"Figure {fig_no[0]}: {caption}", CAP)]))


def table(rows, widths, caption, head=True, align_right=()):
    tab_no[0] += 1
    data = [[Paragraph(str(c), CELLB if (head and i == 0) else CELL) for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if head else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9a9a9a")),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if head:
        st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef5fd")))
    t.setStyle(TableStyle(st))
    cap = Paragraph(f"Table {tab_no[0]}: {caption}", ParagraphStyle("tc", parent=CAP, keepWithNext=1))
    story.extend([cap, t, Spacer(1, 8)])


def footer(canvas, doc):
    if doc.page == 1:
        return
    canvas.saveState()
    canvas.setFont("Serif", 9)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawString(2.2 * cm, 1.3 * cm, "ClinicaLM — Project I progress report")
    canvas.drawRightString(A4[0] - 2.2 * cm, 1.3 * cm, str(doc.page))
    canvas.restoreState()


# ---------------------------------------------------------------- content


def build():
    recs, rejects = jsonl(SILVER), jsonl(REJECTS)
    s = stats(recs, rejects)
    n_done = s["n"] + s["n_rejects"]
    ri = run_info(n_done)
    abbrs, brands = csv_rows("abbreviations.csv"), csv_rows("brands.csv")
    conds, rules = csv_rows("opd_conditions.csv"), csv_rows("drug_rules.csv")
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    n_tests = int(re.search(r"(\d+) tests? collected", out).group(1))
    acc_pct = 100 * s["n"] / max(n_done, 1)
    n_ent = sum(s["labels"].values())
    n_train, n_dev, n_gold = (len(jsonl(SPLIT / f"{k}.jsonl")) for k in ("train", "dev", "gold_pool"))
    v11 = jsonl(SILVER11)
    n_v11, n_recovered = len(v11), sum(1 for r in v11 if r.get("recovered"))
    before, after = jsonl(SPLIT / "gold_pool.jsonl"), jsonl(GOLD_AI / "gold_ai_reviewed.jsonl")
    ent_key = lambda r: sorted(json.dumps(e, sort_keys=True) for e in r["entities"])
    n_changed = sum(ent_key(a) != ent_key(b) for a, b in zip(before, after))
    n_ent_silver, n_ent_ai = (sum(len(r["entities"]) for r in x) for x in (before, after))
    with open(GOLD_AI / "flags.csv", encoding="utf-8") as f:
        flags = list(csv.DictReader(f))
    n_flagged = len({r["note"] for r in flags})
    n_high = len({r["note"] for r in flags if r["severity"] == "high"})
    bert = bert_scores()
    f1 = lambda arm, part: bert(arm, lambda r: r[part]["micro"]["f1"])
    pm = lambda m: f"{m[0]:.3f} ± {m[1]:.3f}"
    n_train_all = len(jsonl(RULES / "train.jsonl"))
    n_label_changes = len(jsonl(RULES / "changes.jsonl"))
    gold_f1, silver_f1 = f1("both", "gold"), f1("silver", "gold")
    run_state = ("complete" if not ri["running"] and n_done >= RUN_TARGET
                 else f"in progress ({n_done:,} of {RUN_TARGET:,} notes generated at the time of writing)")

    # figures
    pipeline_fig(FIG / "pipeline.png")
    pilot_fig(FIG / "pilots.png")
    order = ["PROBLEM", "TEST", "DRUG", "FREQUENCY", "STRENGTH", "ROUTE", "RESULT", "DURATION",
             "PROCEDURE", "DOSE"]
    hbar([(k, s["labels"].get(k, 0)) for k in sorted(order, key=lambda k: -s["labels"].get(k, 0))],
         FIG / "labels.png", "Entity mentions in the accepted silver notes")
    hbar(s["conditions"].most_common(15), FIG / "conditions.png", "Accepted notes per seed condition (top 15)",
         width=6.6)

    # ---- title page
    story.append(Spacer(1, 2.2 * cm))
    p("<b>Indian Institute of Technology Patna</b>", ParagraphStyle("t0", parent=CENTER, fontSize=14))
    p(PROGRAMME, CENTER)
    p(SEMESTER, CENTER)
    story.append(Spacer(1, 1.6 * cm))
    p("Project I — Progress Report", ParagraphStyle("t1", parent=CENTER, fontSize=13, fontName="Serif-I"))
    story.append(Spacer(1, 0.4 * cm))
    p(f"<b>{TITLE}</b>", ParagraphStyle("t2", parent=CENTER, fontSize=18, leading=24))
    story.append(Spacer(1, 0.4 * cm))
    p("(ClinicaLM)", ParagraphStyle("t3", parent=CENTER, fontSize=12))
    story.append(Spacer(1, 2.4 * cm))
    p("Submitted by", CENTER)
    p(f"<b>{STUDENT}</b>", ParagraphStyle("t4", parent=CENTER, fontSize=13))
    p(ROLL, CENTER)
    story.append(Spacer(1, 1.0 * cm))
    p("Under the supervision of", CENTER)
    p(f"<b>{SUPERVISOR.split(',')[0]}</b>", ParagraphStyle("t5", parent=CENTER, fontSize=13))
    p(SUPERVISOR.split(", ", 1)[1], CENTER)
    story.append(Spacer(1, 2.4 * cm))
    p("December 2026", CENTER)
    story.append(PageBreak())

    # ---- abstract
    story.append(Paragraph("Abstract", H1))
    p("Indian clinicians write outpatient notes and prescriptions in a compact style of their own: "
      "abbreviations such as <i>c/o</i>, <i>h/o</i> and <i>k/c/o</i>, Indian brand names such as "
      "<i>Dolo 650</i> instead of generic names, and shorthand such as <i>1-0-1</i> or <i>x 5/7</i>. "
      "Tools trained on Western clinical text handle this poorly, and no annotated Indian clinical "
      "corpus is publicly available. This thesis builds a locally deployable system that extracts "
      "clinical entities from such text and maps them to SNOMED CT, ICD-10 and the Common Drug Codes "
      "for India, producing FHIR records for the Ayushman Bharat Digital Mission.")
    p(f"This report covers Project I. Because real patient notes cannot be used, the first step is a "
      f"<b>silver-standard corpus</b> generated on a single local GPU. A Qwen3-32B model (4-bit) writes "
      f"Indian OPD notes with inline entity tags; character offsets are computed from the tags, generic "
      f"drug names are swapped deterministically for Indian brands, and a rule-based prescription checker "
      f"rejects clinically wrong notes. Supporting resources were built: an annotation guideline with ten "
      f"entity types and five assertion values, a lexicon of {len(abbrs)} Indian clinical abbreviations, "
      f"{len(brands)} Indian brands, {len(conds)} weighted OPD conditions and dose rules for {len(rules)} "
      f"drugs. In pilots the 32B model produced 83–92% acceptable notes against 54% for an 8B model. "
      + (f"The first large run of {n_done:,} notes yielded {s['n']:,} accepted notes ({acc_pct:.0f}%) with "
         f"{n_ent:,} entity mentions." if run_state == "complete" else
         f"The first large run ({run_state}) has yielded {s['n']:,} accepted notes with {n_ent:,} entity "
         f"mentions.") + f" It is split into {n_train:,} training notes, {n_dev} development notes and a "
      f"held-out pool of {n_gold} notes for the gold set. After corrections to the checker, {n_v11:,} notes of "
      f"the same run pass it. The labels of the held-out pool have been reviewed by an AI (Claude); no doctor or "
      f"other person has checked them. In the AI's judgement, {n_high} of those {n_gold} notes contain a serious "
      f"clinical error or unsafe treatment although they passed the checker. A smaller model, Gemma 4 E4B, now "
      f"runs the same pipeline on a laptop with a 4 GB GPU and passed 79–83% of notes in two samples of 48. A BERT "
      f"baseline scores an exact-span micro F1 of {gold_f1[0]:.3f} on the AI-reviewed set, against "
      f"{silver_f1[0]:.3f} when trained on the unmodified silver labels. Much of that gain comes from the training "
      f"and gold labels following the same rules, so it is not a measure of clinical accuracy. Next steps are a "
      f"check of the gold labels by a person, further baselines and a QLoRA fine-tuned model.")

    # ---- 1 introduction
    story.append(Paragraph("1. Introduction", H1))
    p("Most clinical information in Indian hospitals and clinics is free text: outpatient (OPD) notes, "
      "discharge summaries and prescriptions. A typical OPD note reads <i>“45M k/c/o DM, HTN. c/o fever "
      "x 3 days. Adv: Tab. Dolo 650 TDS x 3 days”</i>. Such text cannot be searched, coded or exchanged "
      "reliably. The Ayushman Bharat Digital Mission (ABDM) expects providers to share structured FHIR "
      "records coded with SNOMED CT and national drug codes, and the Digital Personal Data Protection "
      "Act, 2023 favours processing health data inside the hospital rather than on external services.")
    p("General clinical NLP tools are trained on Western text. A standard English tokeniser splits "
      "<i>c/o</i> into three tokens, and no off-the-shelf model knows that <i>Dolo 650</i> is "
      "paracetamol 650 mg or that <i>k/c/o</i> marks an existing diagnosis. These errors produce wrong "
      "medication lists and wrong codes.")
    story.append(Paragraph("1.1 Objectives", H2))
    bullets([
        "Build a synthetic corpus of Indian-style clinical notes with a lexicon of Indian clinical "
        "abbreviations and brand names (Project I).",
        "Annotate clinical entities (problems, drugs with strength, dose, frequency, route and duration, "
        "tests, results, procedures) and their assertion status, and release a benchmark (Project I).",
        "Fine-tune open-weight language models with QLoRA on one local GPU and compare them with "
        "transformer NER baselines and existing toolkits (Project I–II).",
        "Normalise entities to SNOMED CT, ICD-10 and the Common Drug Codes for India, use a SNOMED CT "
        "knowledge graph to link related findings, and emit ABDM-aligned FHIR resources (Project II).",
        "Evaluate with precision, recall and F1 for extraction and accuracy for code mapping, with error "
        "analysis on Indian abbreviations and brands (Project II).",
    ])
    story.append(Paragraph("1.2 Scope of this report", H2))
    p("Project I (Semester 3) covers data, lexicons, annotation and the extraction models. This report "
      "describes the data survey (Section 3), the generation pipeline (Section 4), results so far "
      "(Section 5), limitations (Section 6) and the plan for the rest of the thesis (Section 7).")

    # ---- 2 related work
    story.append(Paragraph("2. Background and related work", H1))
    p("<b>Clinical information extraction.</b> Shared tasks such as the 2010 i2b2/VA challenge [1] and the "
      "2018 n2c2 medication extraction task [2] defined the problem of finding problems, tests, treatments "
      "and medication attributes in clinical notes, and NegEx [3] showed that assertion (negated, "
      "historical, family) matters as much as the entity itself. Transformer encoders such as BERT [4] "
      "and Clinical BERT [5] are the standard NER baselines; scispaCy [6] provides biomedical pipelines. "
      "All of these are trained on US or European notes.")
    p("<b>Large language models.</b> Large models can extract clinical information with few examples [7], "
      "and parameter-efficient fine-tuning with LoRA [8] and its quantised form QLoRA [9] makes it possible "
      "to adapt a model of tens of billions of parameters on a single GPU. This matters for Indian "
      "hospitals, where data must stay on premises. The Qwen3 family [10] provides open-weight models "
      "in sizes from about 1B to over 200B parameters.")
    p("<b>Synthetic clinical data.</b> Because real notes are hard to share, recent work trains clinical "
      "models on LLM-written notes: Asclepius [11] builds synthetic notes from published case reports "
      "(PMC-Patients [12]), and Tang et al. [13] report that synthetic data helps clinical text mining. "
      "This thesis follows the same idea but targets the Indian OPD style and checks the generated "
      "prescriptions against explicit dose rules.")
    p("<b>Indian context.</b> ABDM specifies FHIR R4 profiles [14] coded with SNOMED CT [15]; the national "
      "release centre (NRCeS) distributes SNOMED CT and the Common Drug Codes for India. Public Indian "
      "clinical text is scarce: the Mendeley Indian discharge-summary set [16] is template-generated, and "
      "Eka Care has released a small set of real de-identified prescriptions [17].")

    # ---- 3 data survey
    story.append(Paragraph("3. Data survey", H1))
    p("Public datasets were downloaded and analysed before deciding how to build the corpus (Table 1).")
    table([["Dataset", "Size / licence", "Finding", "Use in thesis"],
           ["Mendeley Indian notes [16]", "10,000 notes, CC BY 4.0",
            "Template-generated: 10 diagnoses, 4 medication lines, no c/o, h/o, k/c/o or brand names",
            "Layout reference and negative example only"],
           ["Augmented Clinical Notes [18]", "30,000 case reports, MIT",
            "Real published cases with structured summaries; mostly rare diseases",
            "10% of generation seeds"],
           ["Asclepius [11]", "158K instruction pairs, CC BY-NC-SA",
            "Machine labels, some wrong (e.g. an abbreviation expanded wrongly)",
            "Pre-training / instruction data only, never test data"],
           ["Eka Care records [17]", "288 real de-identified Indian prescriptions",
            "Gated on Hugging Face", "Real-world test set (access pending)"]],
          [3.4, 3.2, 5.6, 4.0], "Public datasets examined")
    p("<b>Conclusion.</b> No public dataset contains annotated Indian OPD shorthand, so the training "
      "corpus has to be generated, with the real Eka Care prescriptions and an AI-reviewed gold "
      "set kept for evaluation.")

    # ---- 4 method
    story.append(Paragraph("4. Method", H1))
    story.append(Paragraph("4.1 Annotation scheme", H2))
    p("An annotation guideline (v1.0) defines ten entity types and an assertion attribute (Table 2). "
      "Every DRUG also carries its generic name (combinations joined as <i>a + b</i>) and whether it was "
      "written as a brand. Every abbreviation found in the lexicon is stored with its expansion, so "
      "abbreviation expansion can be evaluated separately. A named disease or abnormality reported by a "
      "test (<i>ECG: LVH</i>) is a PROBLEM with an assertion, and the value of a test is a RESULT. This is one "
      "of ten rules for cases the guideline did not cover; they were written during the AI review of the gold "
      "pool (Section 5.7) and then frozen.")
    table([["Label", "Covers", "Examples"],
           ["PROBLEM", "Diagnoses, symptoms, signs, known conditions", "fever, DM, pedal oedema"],
           ["DRUG", "Medicine by brand or generic name", "Dolo 650, Pan-D, metformin"],
           ["STRENGTH / DOSE", "Strength of one unit / amount per intake", "500 mg, 60K / 1 tab, 2 puffs"],
           ["FREQUENCY / ROUTE", "How often / how given", "BD, 1-0-1, SOS / Tab., Inj., IV"],
           ["DURATION", "How long a drug is given", "x 5 days, x 1/12"],
           ["TEST / RESULT", "Investigation / its value", "HbA1c / 9.2%"],
           ["PROCEDURE", "Surgery or procedure", "PTCA, LSCS"],
           ["Assertion", "PROBLEM status", "present, absent, possible, history, family"]],
          [3.4, 6.4, 6.4], "Entity labels and attributes")

    story.append(Paragraph("4.2 Lexicons", H2))
    table([["Resource", "Entries", "Content"],
           ["abbreviations.csv", len(abbrs), "Indian clinical abbreviations with expansion and category "
            "(c/o, k/c/o, o/e, PICCLE, NVBS, r/v, 1/52 …)"],
           ["brands.csv", len(brands), "Indian brand → generic, strength and form (Dolo 650, Pan 40, "
            "Telma, Budecort …); to be verified against CDCI"],
           ["opd_conditions.csv", len(conds), "Common Indian OPD conditions with weights, age/sex range, "
            "keywords, usual tests and treatment"],
           ["drug_rules.csv", len(rules), "Per generic: allowed forms, dose range, daily maximum, "
            "frequencies, chronic/antibiotic flags, child age and child maximum dose"]],
          [3.6, 1.8, 10.8], "Lexicons built in Project I")

    figure(FIG / "pipeline.png", 16.6, "Silver-data generation pipeline",
           head=Paragraph("4.3 Generation pipeline", H2))
    p("<b>Seeds.</b> 90% of notes start from an invented scenario: a condition is drawn by weight from "
      "the OPD list, with an age and sex in its range, optional comorbidities, a differential and a past "
      "illness. 10% start from a keyword-filtered case report. Four writing styles (OPD case sheet, "
      "prescription-first, short discharge summary, follow-up visit) vary the layout.")
    p("<b>Tagged generation.</b> The model writes the note with inline tags, for example "
      "<font name='Mono' size='9'>&lt;PROBLEM assertion=\"absent\"&gt;chest pain&lt;/PROBLEM&gt;</font>. "
      "The tags are removed and character offsets computed from them, so spans are always exact. "
      "Unknown or nested tags, bad assertions and drugs without a generic name are rejected. Lists "
      "written inside one PROBLEM tag are split.")
    p("<b>Brand swap.</b> After generation, generic drug names are replaced with an Indian brand with "
      "probability 0.7. The swap is deterministic, so the generic label is known exactly. It is "
      "form-aware (an inhaler brand is never placed after <i>Tab.</i>) and strength-aware (a brand that "
      "carries its own strength, such as <i>Ecosprin 75</i>, is not used before a written strength).")
    p("<b>Prescription checker.</b> LLMs sometimes write clinically wrong prescriptions. The checker "
      "groups each drug with its strength, dose, frequency, route and duration and tests it against "
      "the drug rules (Table 4). Notes that fail are kept in a separate rejects file for audit.")
    table([["Rule", "Example of what it rejects"],
           ["Form must exist for the drug", "Tab. ceftriaxone; oral ORS tablet"],
           ["Dose per intake within range", "flunarizine 50 mg; bisoprolol 50 mg"],
           ["Daily maximum", "paracetamol above 4 g/day"],
           ["Allowed frequencies", "betahistine OD; methotrexate daily"],
           ["Long-term drug not given for under 7 days", "metformin x 5 days; levetiracetam x 5 days"],
           ["At most one antibiotic", "two antibiotics for a simple URTI"],
           ["Child limits by age (0 = avoid)", "adult montelukast 10 mg for a 12-year-old"],
           ["TB drug dose ranges, fixed-dose combinations", "rifampicin, isoniazid, HRZE"]],
          [7.2, 9.0], "Prescription checker rules")
    story.append(Paragraph("4.4 Engineering", H2))
    p(f"silver_v1 was generated locally on one NVIDIA RTX 5090 (32 GB) with Qwen3-32B loaded in 4-bit NF4 "
      f"(about 30 GB of GPU memory). Development has since moved to a laptop with a 4 GB GTX 1650, where the "
      f"same pipeline runs Gemma 4 E4B [19] through Ollama (Section 5.6). In both set-ups no clinical text "
      f"leaves the machine. The code is in a git repository with {n_tests} automated tests. A re-scoring "
      f"script re-parses every raw output with the current checker so that pilots run at different times are "
      f"judged by the same rules.")

    # ---- 5 results
    story.append(Paragraph("5. Results", H1))
    story.append(Paragraph("5.1 Pilot runs and model choice", H2))
    table([["Pilot", "Setup", "Accepted", "Main observations"],
           ["v1–v3", "Qwen3-8B, 24 notes each", "21–23 / 24",
            "Wrong assertions and merged lists (fixed by prompt rules); case reports give exotic diseases "
            "(fixed by scenario seeds); clinically odd prescriptions"],
           ["v4", "Qwen3-8B, 48 notes, seed 42", "26 / 48 (54%)",
            "Zinc 150 mg, bisoprolol 50 mg BD, Tab. ceftriaxone, metformin x 5 days"],
           ["v4", "Qwen3-32B 4-bit, same 48 seeds", "44 / 48 (92%)",
            "Correct heart-failure and angina regimens, paediatric zinc 10 mg; ~8 s per note"],
           ["v5", "Qwen3-32B 4-bit, new seed 7", "40 / 48 (83%)",
            "k/c/o used correctly; remaining rejects are real errors (anticonvulsant x 5 days)"]],
          [1.4, 4.0, 2.6, 8.2], "Pilot results (all re-scored with the current checker)")
    figure(FIG / "pilots.png", 10.5, "Accepted notes: 8B vs 32B on identical seeds and rules")
    p("The 32B model was chosen as the generator: on identical seeds it produced 38 percentage points "
      "more acceptable notes, and its accepted notes were clinically more plausible on reading them.")

    story.append(Paragraph("5.2 First silver corpus (silver_v1)", H2))
    p(f"A run of {RUN_TARGET:,} notes (seed 2026) " + ("ran on 12 December 2026 and took "
      f"{ri['secs']/3600:.1f} hours on one RTX 5090. " if run_state == "complete" else
      f"started on 12 December 2026 and is {run_state}. ") +
      "Table 6 summarises the accepted notes.")
    brand_pct = 100 * s["n_brand"] / max(s["n_drugs"], 1)
    words = sorted(s["words"]) or [0]
    table([["Measure", "Value"],
           ["Notes generated / accepted", f"{n_done:,} / {s['n']:,} ({acc_pct:.1f}%)"],
           ["Seed mix (scenario / case report)",
            f"{s['sources'].get('scenario', 0):,} / {s['sources'].get('augmented_clinical_notes', 0):,}"],
           ["Distinct seed conditions", f"{len(s['conditions'])}"],
           ["Note length (words), median [min–max]",
            f"{words[len(words) // 2]} [{words[0]}–{words[-1]}]"],
           ["Entity mentions", f"{n_ent:,} ({n_ent / max(s['n'], 1):.1f} per note)"],
           ["Drug mentions (brand / generic)",
            f"{s['n_drugs']:,} ({s['n_brand']:,} brand, {brand_pct:.0f}%; {s['generics']} distinct generics)"],
           ["Abbreviation uses (distinct)", f"{s['abbr_uses']:,} ({s['abbr_distinct']})"],
           ["Exact duplicate notes", f"{s['dup_texts']}"],
           ["Generation speed", f"{ri['s_per_note']:.1f} s per note, about {ri['per_hour']:.0f} notes per hour"]],
          [7.2, 9.0], "silver_v1 corpus statistics")
    figure(FIG / "labels.png", 13, "Entity label distribution in silver_v1")
    asr = s["assertions"]
    tot = sum(asr.values()) or 1
    p("PROBLEM assertions: " + ", ".join(f"{k} {v:,} ({100 * v / tot:.0f}%)" for k, v in asr.most_common())
      + ". Absent and possible findings are well represented, which is needed to train negation "
        "handling; family history is rare and will need targeted generation.")
    figure(FIG / "conditions.png", 13.5, "Most frequent seed conditions (accepted notes)")

    story.append(Paragraph("5.3 Rejected notes", H2))
    rej_rows = [["Reason", "Notes"]] + [[k, v] for k, v in s["rejects"].most_common()]
    table(rej_rows, [12.2, 4.0], f"Reasons for rejection ({s['n_rejects']} notes)")
    p("Many rejections are genuine: an anticonvulsant or metformin prescribed for five days, an adult "
      "dose for a child, two antibiotics. Reading the rejects also showed false rejections: the combined "
      "strength of an inhaler read as the formoterol dose, ORS and lactulose written only as <i>oral</i>, a "
      "drug taking the next drug's route, and limits that were too narrow for drotaverine, folic acid, "
      "cinnarizine and cephalexin. These were corrected, each change of a dose rule with a published "
      f"source. Re-checking the same run recovers {n_recovered} rejected notes and rejects none of the earlier "
      f"ones, giving silver_v1.1 with {n_v11:,} accepted notes ({100 * n_v11 / max(n_done, 1):.1f}%). "
      "silver_v1, and the split made from it, are unchanged, and the figures in Section 5.2 and the table "
      "above describe silver_v1. Some limits are still unclear and were left as they were, for example "
      "ferrous ascorbate 300 mg (salt or elemental strength) and metronidazole twice a day.")

    ex = next((r for r in recs if r["id"] == EXAMPLE_ID), recs[0] if recs else None)
    if ex:
        story.append(KeepTogether([
            Paragraph("5.4 Example", H2),
            Paragraph(f"A short accepted note ({ex['id']}, seed: {ex['source'].split(':', 1)[1]}) and some "
                      f"of its labels:", BODY),
            Preformatted(ex["text"], CODE, maxLineLength=105), Spacer(1, 6)]))
        ents = ([e for e in ex["entities"] if e["label"] == "PROBLEM"][:6]
                + [e for e in ex["entities"] if e["label"] == "DRUG"])
        table([["Span", "Label", "Attributes"]] +
              [[e["text"], e["label"],
                (f"assertion = {e['assertion']}" if e["label"] == "PROBLEM"
                 else f"generic = {e.get('generic')}, brand = {str(bool(e.get('brand'))).lower()}")]
               for e in ents], [4.5, 2.6, 9.1], "Selected entities of the example note")

    story.append(Paragraph("5.5 Split for training and evaluation", H2))
    table([["Part", "Notes", "Use"],
           ["Train", f"{n_train:,}", "Model training"],
           ["Development", f"{n_dev}", "Model selection and tuning (silver labels)"],
           ["Gold pool", f"{n_gold}", "Held out for evaluation; labels AI-reviewed (Section 5.7)"]],
          [3.6, 2.2, 10.4], "Split of silver_v1")
    p("The split is stratified by seed condition, and near-duplicate notes (word 3-gram Jaccard of 0.5 or "
      "more) are kept in the same part. There are no exact copies, but the notes resemble each other, so "
      "scores on the development set are likely to be optimistic.")

    story.append(Paragraph("5.6 Running on a laptop", H2))
    p("Smaller models were compared on a laptop (GTX 1650, 4 GB) using the seeds and checker of the "
      "earlier pilots.")
    table([["Model", "Seed 42 (n = 48)", "Seed 7 (n = 48)", "Bad tags / bad Rx (seed 42)"],
           ["Qwen3-32B 4-bit (server, for reference)", "44 (92%)", "40 (83%)", "1 / 3"],
           ["Gemma 4 E4B (laptop)", "38 (79%)", "40 (83%)", "2 / 8"],
           ["Qwen3.5 4B (laptop)", "28 (58%)", "not run", "7 / 13"],
           ["Qwen3-8B (server)", "26 (54%)", "not run", "5 / 17"],
           ["Gemma 4 E2B (laptop)", "27 (56%)", "not run", "11 / 10"]],
          [6.4, 3.0, 2.8, 4.0], "Accepted notes by model")
    p("Gemma 4 E4B was chosen for the laptop. It takes about 10–20 seconds a note, so 2,000 notes is roughly "
      "one overnight run. The 32B model was ahead on seed 42 and the two tied on seed 7; the samples are small "
      "and the server run on seed 42 predates a small prompt fix, so E4B should not be read as equal to the "
      "32B model. Passing the checker does "
      "not make a note medically correct: one accepted E4B note prescribed Brufen and aspirin in a possible "
      "ectopic pregnancy. silver_v1 was written by Qwen3-32B and is unchanged.")

    story.append(Paragraph("5.7 AI review of the gold pool", H2))
    p(f"All {n_gold} notes of the held-out pool were read, and their entity labels and assertions corrected "
      f"against the annotation guideline, starting from the silver labels. <b>The reviewer is an AI (Claude). "
      f"No doctor or other person has reviewed the labels or the flags described below.</b> {n_changed} notes "
      f"changed, and the labels went from {n_ent_silver:,} to {n_ent_ai:,} entity mentions. Most additions "
      f"are results, problems and tests inside investigation lines, which the silver labels often left "
      f"unmarked.")
    p(f"The review also listed clinical content that looks wrong. In the AI's judgement, {n_high} of the "
      f"{n_gold} notes contain a serious clinical error or unsafe treatment although they passed the "
      f"prescription checker ({n_flagged} notes have at least one flag of any severity). Examples are vitamin "
      f"D3 60,000 IU written once a day instead of once a week, and benign prostatic hyperplasia diagnosed in "
      f"a female patient. The flags were not checked one by one against clinical guidelines.")
    p("A random sample of 50 notes, with the original labels, has been set aside for a check by a person. "
      "That check has not been done, so no agreement figure is reported.")

    story.append(Paragraph("5.8 NER baseline (BERT)", H2))
    p("A BERT model (bert-base-cased [4]; 5 epochs, batch 8, learning rate 3e-5) was trained on the laptop to "
      "tag the ten entity types and to give each PROBLEM an assertion. It is scored on the AI-reviewed gold pool "
      "by exact span: an entity counts only if its start, end and label all match.")
    p(f"The first run, trained on the silver labels, mostly missed entities that the silver labels had not "
      f"marked either. A script therefore applied the frozen rules to the training and development labels "
      f"({n_label_changes:,} span removals and additions). It works by pattern matching and never opens the gold "
      f"pool. Four setups were then trained with three seeds each: with and without the rules, and with and "
      f"without the {n_train_all - n_train} notes recovered by the checker fixes.")
    table([["Training notes", "Training labels", "Development F1", "Gold F1"],
           *[[f"{n:,}", labels, pm(f1(arm, "dev_rules")), pm(f1(arm, "gold"))] for arm, n, labels in (
               ("silver", n_train, "silver"), ("notes", n_train_all, "silver"),
               ("rules", n_train, "rules applied"), ("both", n_train_all, "rules applied (chosen)"))]],
          [2.8, 5.0, 4.2, 4.2], "BERT micro F1, mean ± sample standard deviation over three seeds "
          "(development labels have the rules applied)")
    best = lambda key: bert("both", lambda r: r["gold"]["micro"][key])[0]
    p(f"The setup with the rules and {n_train_all:,} notes was chosen by mean development F1, not by the gold "
      f"score. Its gold precision is {best('precision'):.3f} and its recall {best('recall'):.3f}. It is tied "
      f"with the {n_train:,}-note rules setup within the spread, so the recovered notes add nothing that can be "
      f"measured here; the gain comes from the labels.")
    gold_of = lambda arm, group, name: bert(arm, lambda r: r["gold"][group][name]["f1"])[0]
    with open(BERT, encoding="utf-8") as f:
        counts = json.load(f)["both_s2026"]["gold"]
    rows = [[name, f"{v['gold']:,}", f"{gold_of('silver', 'labels', name):.2f}",
             f"{gold_of('both', 'labels', name):.2f}"]
            for name, v in sorted(counts["labels"].items(), key=lambda kv: -kv[1]["gold"])]
    rows.append(["PROBLEM with assertion <i>absent</i>", f"{counts['assertions']['absent']['gold']:,}",
                 f"{gold_of('silver', 'assertions', 'absent'):.2f}",
                 f"{gold_of('both', 'assertions', 'absent'):.2f}"])
    table([["Label", "Gold mentions", "Silver labels", "Chosen setup"], *rows],
          [6.4, 3.0, 3.4, 3.4], "Gold F1 by label, mean of three seeds")
    p("<b>How to read these scores.</b>")
    bullets([
        "They are not clinical accuracy. The gold labels were reviewed by an AI, and no doctor or other person "
        "has checked them.",
        "Much of the gain is labelling convention. Training and gold labels follow the same ten rules, which were "
        "written during the AI review and then frozen by the author; the script that applies them was also "
        "written by the AI.",
        f"Development scores favour the setups with rules, because the development labels come from the same "
        f"script as their training labels. Against silver development labels the order reverses "
        f"({f1('silver', 'dev_silver')[0]:.3f} against {f1('both', 'dev_silver')[0]:.3f}). They are used only to "
        f"choose a setup.",
        "The gold scores of the first seed of all four setups were seen before choosing by development score "
        "was fixed as the rule.",
        "On 40 training notes not used while writing the rules, the AI judged about 10 of 250 script changes "
        "wrong; missed mentions were not counted.",
    ])

    # ---- 6 limitations
    story.append(Paragraph("6. Limitations and ethics", H1))
    bullets([
        "<b>Silver labels are unverified.</b> Tags come from the model; some spans or assertions will be "
        "wrong, so scores against them are not quoted as results.",
        "<b>The gold set is AI-reviewed, not human-verified.</b> One AI reviewer started from the silver labels, "
        "so it may have left errors in place, and both the notes and the review come from language models. "
        "Models trained on silver labels will also differ from it where the labelling conventions differ, so "
        "part of any drop in score will be convention rather than error.",
        "<b>The BERT score is not clinical accuracy.</b> It shows how well the model follows the labelling rules "
        "on synthetic notes, against a gold set that no person has checked (Section 5.8).",
        f"<b>Unsafe treatment in accepted notes.</b> In the AI review's judgement, {n_high} of the {n_gold} "
        "held-out notes contain a serious clinical error or unsafe treatment although they passed the checker, "
        "and the rest of the corpus is likely to be similar. The notes are training text for finding and "
        "labelling information; they must not be used as examples of correct treatment.",
        "<b>No clinical review.</b> No doctor takes part in this work. Neither the AI review nor the checker "
        "establishes that a note or prescription is medically right.",
        "<b>Internal consistency.</b> Reading accepted notes shows slips the checker cannot see: a "
        "k/c/o disease contradicted by normal results, the route written after the drug (<i>Vertin 16 mg "
        "TDS Tab.</i>), or a chronic drug given only until the next review. A consistency check and a "
        "prompt revision are planned before the next run.",
        "<b>Synthetic is not real.</b> Generated notes are cleaner and more regular than real handwriting "
        "or typing. Evaluation on real de-identified prescriptions (Eka Care) is planned.",
        "<b>Brand list not yet verified</b> against the Common Drug Codes for India (registration with "
        "NRCeS pending).",
        "<b>Checker coverage.</b> Rules cover about a hundred common generics, some valid regimens may still be "
        "rejected (Section 5.3) and many errors are not looked for. The checker is a filter, not a clinical "
        "decision support tool.",
        "<b>Ethics and privacy.</b> Only public or synthetic data are used; no real patient notes or "
        "prescription images. All processing is local, in line with the DPDP Act, 2023.",
    ])

    # ---- 7 plan
    story.append(Paragraph("7. Next steps and timeline", H1))
    p("The thesis is to be completed by April 2027, so Project I closes at the end of January and "
      "Project II runs from February to March, leaving April for writing and buffer.")
    table([["Period", "Work"],
           ["Dec 2026", "Done: near-duplicate check, train/dev/gold split, laptop set-up, checker fixes and "
            "silver_v1.1, AI review of the gold pool, label rules frozen, BERT baseline scored on the "
            "AI-reviewed set. Remaining: mid-term presentation"],
           ["Jan 2027", "Human check of a sample of the AI-reviewed gold set; Clinical BERT and scispaCy "
            "baselines and a QLoRA fine-tuned open-weight model scored on the same set; Eka Care "
            "external test; target: Project I complete"],
           ["Feb 2027", "Project II: SNOMED CT / ICD-10 / CDCI normalisation; SNOMED CT knowledge graph "
            "for combined concepts"],
           ["Mar 2027", "FHIR (ABDM profiles) output; end-to-end evaluation; error analysis"],
           ["Apr 2027", "Thesis writing, final demo and buffer; submission by end of April"]],
          [3.2, 13.0], "Plan for the remaining work")

    # ---- references
    story.append(Paragraph("References", H1))
    refs = [
        "Ö. Uzuner, B. R. South, S. Shen, S. L. DuVall. 2010 i2b2/VA challenge on concepts, assertions, and "
        "relations in clinical text. <i>JAMIA</i> 18(5), 2011.",
        "S. Henry, K. Buchan, M. Filannino, A. Stubbs, Ö. Uzuner. 2018 n2c2 shared task on adverse drug "
        "events and medication extraction in electronic health records. <i>JAMIA</i> 27(1), 2020.",
        "W. W. Chapman et al. A simple algorithm for identifying negated findings and diseases in "
        "discharge summaries. <i>J. Biomed. Inform.</i> 34(5), 2001.",
        "J. Devlin, M.-W. Chang, K. Lee, K. Toutanova. BERT: Pre-training of deep bidirectional "
        "transformers for language understanding. <i>NAACL</i>, 2019.",
        "E. Alsentzer et al. Publicly available clinical BERT embeddings. <i>Clinical NLP Workshop</i>, 2019.",
        "M. Neumann, D. King, I. Beltagy, W. Ammar. ScispaCy: Fast and robust models for biomedical "
        "natural language processing. <i>BioNLP Workshop</i>, 2019.",
        "M. Agrawal, S. Hegselmann, H. Lang, Y. Kim, D. Sontag. Large language models are few-shot "
        "clinical information extractors. <i>EMNLP</i>, 2022.",
        "E. J. Hu et al. LoRA: Low-rank adaptation of large language models. <i>ICLR</i>, 2022.",
        "T. Dettmers, A. Pagnoni, A. Holtzman, L. Zettlemoyer. QLoRA: Efficient finetuning of quantized "
        "LLMs. <i>NeurIPS</i>, 2023.",
        "Qwen Team. Qwen3 technical report. arXiv:2505.09388, 2025.",
        "S. Kweon et al. Publicly shareable clinical large language model built on synthetic clinical "
        "notes. <i>Findings of ACL</i>, 2024.",
        "Z. Zhao, Q. Jin, F. Chen, T. Peng, S. Yu. A large-scale dataset of patient summaries for "
        "retrieval-based clinical decision support systems (PMC-Patients). <i>Scientific Data</i> 10, 2023.",
        "R. Tang, X. Han, X. Jiang, X. Hu. Does synthetic data generation of LLMs help clinical text "
        "mining? arXiv:2303.04360, 2023.",
        "National Health Authority. ABDM FHIR implementation guide (NRCeS profiles, FHIR R4).",
        "SNOMED International. SNOMED CT; distributed in India by NRCeS.",
        "Synthetic Indian clinical discharge summaries. Mendeley Data, doi:10.17632/nn5r5htbpx.1.",
        "Eka Care. medical_records_parsing_validation_set. Hugging Face datasets (gated).",
        "A. G. Bonnet. Augmented Clinical Notes. Hugging Face datasets, AGBonnet/augmented-clinical-notes.",
        "Google DeepMind. Gemma 4 model card. ai.google.dev/gemma/docs/core/model_card_4, 2026.",
    ]
    for i, r in enumerate(refs, 1):
        story.append(Paragraph(f"[{i}]&nbsp;&nbsp;{r}", REF))

    pdf = OUT / "ClinicaLM_Progress_Report.pdf"
    doc = SimpleDocTemplate(str(pdf), pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2.0 * cm, bottomMargin=2.0 * cm, title="ClinicaLM — Progress Report",
                            author=STUDENT)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(pdf, f"accepted={s['n']} done={n_done} running={ri['running']}")


if __name__ == "__main__":
    build()
