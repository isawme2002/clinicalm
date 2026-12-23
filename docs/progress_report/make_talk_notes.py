"""Build the talking-points PDF for the progress presentation.

Reads the slide titles and speaker notes from docs/progress_report/deck/project/ and adds
key points, timing and likely panel questions.
Run: .venv/bin/python docs/progress_report/make_talk_notes.py
"""
import html
import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent
DECK = HERE / "deck" / "project"



def font(linux, windows):
    path = Path("/usr/share/fonts/truetype/liberation") / linux
    return str(path if path.exists() else Path("C:/Windows/Fonts") / windows)


pdfmetrics.registerFont(TTFont("Sans", font("LiberationSans-Regular.ttf", "arial.ttf")))
pdfmetrics.registerFont(TTFont("Sans-B", font("LiberationSans-Bold.ttf", "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Sans-I", font("LiberationSans-Italic.ttf", "ariali.ttf")))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans-I", boldItalic="Sans-B")
INK, BLUE = colors.HexColor("#14213D"), colors.HexColor("#1F6FC9")
BODY = ParagraphStyle("b", fontName="Sans", fontSize=10.5, leading=14.5, textColor=INK, spaceAfter=4)
SAY = ParagraphStyle("s", parent=BODY, leftIndent=8, borderPadding=(6, 8, 6, 8),
                     backColor=colors.HexColor("#F2F6FB"), spaceBefore=4, spaceAfter=8)
BUL = ParagraphStyle("u", parent=BODY, leftIndent=14, bulletIndent=3, spaceAfter=2)
H1 = ParagraphStyle("h1", fontName="Sans-B", fontSize=18, leading=22, textColor=INK, spaceAfter=6)
H2 = ParagraphStyle("h2", fontName="Sans-B", fontSize=12.5, leading=16, textColor=INK, spaceBefore=10,
                    spaceAfter=3)
META = ParagraphStyle("m", parent=BODY, fontSize=9.5, textColor=colors.HexColor("#4A5568"))

# slide id -> (minutes, key points)
POINTS = {
    "cover": ("0:30", ["Name, thesis title, supervisor.", "Say the agenda: problem, data, results, plan."]),
    "problem": ("1:00", ["Read the note aloud: it is all shorthand.",
                         "Three things software must handle: abbreviations, brands, negation.",
                         "Most Indian clinical information is free text like this."]),
    "gap": ("1:00", ["ABDM needs FHIR records with SNOMED CT / ICD-10 / CDCI codes.",
                     "Western tools break on c/o and do not know Indian brands.",
                     "No public annotated corpus; DPDP Act means real notes cannot be shared."]),
    "objectives": ("0:45", ["Five objectives, two phases.", "Project I = data + extraction; Project II = codes + FHIR.",
                            "Point at the Status column: first objective done."]),
    "data": ("0:45", ["I analysed four public datasets before generating anything.",
                      "Mendeley looks Indian but is template-made (10 diagnoses).",
                      "So: generate training data; keep real Eka Care prescriptions for testing."]),
    "pipeline": ("1:15", ["Walk the five boxes left to right.", "Key idea 1: tags give exact spans (no manual offsets).",
                          "Key idea 2: brand swap after generation, so the generic label is always correct.",
                          "Everything local on one GPU: privacy."]),
    "scheme": ("0:45", ["10 labels, 5 assertion values.", "Four lexicons; the abbreviation lexicon is a contribution.",
                        "Brands still to be verified against CDCI."]),
    "checker": ("0:45", ["LLMs write plausible but wrong prescriptions.", "Read two examples from the table.",
                         "Rejects are kept and re-scored when rules change."]),
    "pilots": ("1:00", ["Same seeds, same rules: 54% vs 92%.", "Give one 8B error (Tab. ceftriaxone).",
                        "Decision: Qwen3-32B 4-bit."]),
    "corpus": ("1:00", ["Read the four big numbers.", "19% negated problems: good for learning negation.",
                        "455 notes/hour: 10,000 notes is one day of compute.",
                        "With the checker fixes, 1,789 pass (silver_v1.1)."]),
    "example": ("1:00", ["Colours: blue present, grey absent, dotted possible, orange drug.",
                         "Point out brand → generic.", "Show the honest error: “No lymphadenopathy” tagged present."]),
    "laptop": ("0:45", ["Gemma 4 E4B on a 4 GB laptop: 79% and 83% against 92% and 83% for Qwen3-32B.",
                        "Small samples: 32B ahead once, tied once. Do not say “equal”.",
                        "A pass is not proof of medical correctness.", "silver_v1 is still the Qwen3-32B corpus."]),
    "ner": ("1:00", ["Silver labels: 0.85. With the label rules applied: 0.93.",
                     "Chosen by development score; the gain is from the labels, not the extra notes.",
                     "Say: not clinical accuracy; the gold set is AI-reviewed and follows the same rules."]),
    "limits": ("1:00", ["Four limits, briefly.", "Say “AI-reviewed”; no person has checked the labels.",
                        "50 of 250 notes: serious error or unsafe treatment, in the AI’s judgement.",
                        "No doctor is involved; say so plainly."]),
    "next": ("0:45", ["Dec: split, checker fixes, AI review and BERT baseline done. Jan: sample check + more models; target to complete Project I.","Feb: codes + knowledge graph. Mar: FHIR + evaluation. Apr: thesis, submit by end of April."]),
    "thanks": ("0:30", ["One-sentence summary.", "Offer the short demo if time permits.", "Thank the panel."]),
}

QUESTIONS = [
    ("Why synthetic data? Isn’t that a weakness?",
     "No public annotated Indian corpus exists and real notes cannot be shared under the DPDP Act. Synthetic "
     "data is used for training; evaluation will be on a held-out AI-reviewed set and on real de-identified "
     "Eka Care prescriptions, which is the test that matters."),
    ("How do you know the silver labels are correct?",
     "Spans are exact by construction (from tags), and the generic for each brand is exact (deterministic "
     "swap). Entity boundaries and assertions can still be wrong. An AI reviewed the 250 held-out notes and "
     "changed 242 of them, mostly adding results, problems and tests. No person has checked that review yet, so "
     "I do not report an agreement figure."),
    ("Did a doctor check the data?",
     "No. No doctor is involved. The checker filters obvious prescription errors and an AI reviewed the "
     "held-out notes, but clinical correctness is not verified, and I state that as a limitation."),
    ("Some notes have unsafe treatment. Can you still train on them?",
     "For finding and labelling information, yes: the task is to read what is written, right or wrong. They "
     "are not examples of correct care and must not be used to teach prescribing. In the AI review’s "
     "judgement 50 of the 250 held-out notes had a serious error or unsafe treatment, and I report that."),
    ("Does 0.93 mean the model is 93% accurate on clinical notes?",
     "No. It is the match with the labelling rules on synthetic notes, against a gold set that only an AI has "
     "reviewed. Much of the gain over 0.85 comes from training and gold following the same rules. Real notes "
     "will be harder, which is why the Eka Care test matters."),
    ("How did you choose the setup? Did you look at the gold scores?",
     "By development F1 averaged over three seeds. I had seen the first seed’s gold scores for all four setups "
     "before fixing that rule. The chosen setup is tied with the rules setup without the 75 recovered notes."),
    ("Why Gemma 4 E4B on the laptop?",
     "It was the best of the small models tried on the 4 GB GPU: 79% on the first 48 seeds and 83% on a second "
     "48. Qwen3-32B was ahead on the first set (92%) and tied on the second. The first corpus is still the one "
     "written by Qwen3-32B."),
    ("Won’t a model trained on LLM text just learn the LLM’s style?",
     "That risk is why the real Eka Care set is the external test, and why notes vary by 38 conditions, four "
     "writing styles and case-report seeds. Near-duplicates are kept on one side of the split, but the notes "
     "are still alike, so development scores will look optimistic."),
    ("Why Qwen3-32B and not GPT-4 or another API?",
     "Patient-data rules favour local processing, and the thesis goal is a hospital-deployable system. "
     "Qwen3-32B in 4-bit runs on one 32 GB GPU and was 38 points better than 8B in the pilots."),
    ("What is the prescription checker based on?",
     "Standard adult and paediatric dose ranges, forms and frequencies for about 105 common drugs, written as "
     "rules. It is a data-quality filter, not a clinical tool: some limits are still unclear, and it misses "
     "many errors."),
    ("How will you evaluate?",
     "Entity-level precision, recall and F1 (exact and partial match), assertion accuracy, and in Project II "
     "code-mapping accuracy, with error analysis on abbreviations and brands."),
    ("What is new compared with existing work?",
     "An Indian clinical abbreviation lexicon and annotation scheme, a reproducible pipeline for Indian-style "
     "notes with exact labels and brand normalisation, and later a SNOMED knowledge-graph step for combined "
     "concepts, all running locally."),
]


def slide_info(sid):
    s = (DECK / "slides" / f"{sid}.html").read_text(encoding="utf-8")
    title = re.search(r"<h[12][^>]*>(.*?)</h[12]>", s, re.S).group(1)
    aside = re.search(r"<aside>(.*?)</aside>", s, re.S).group(1).strip()
    return html.unescape(re.sub("<[^>]+>", "", title)), aside


def main():
    order = json.loads((DECK / "deck.json").read_text(encoding="utf-8"))["order"]
    story = [Paragraph("ClinicaLM — progress presentation: talking points", H1),
             Paragraph("One section per slide: rough time, the points to hit, and a script you can say in your "
                       "own words. Total about 13–14 minutes; trim slides 5, 7 and 12 if the panel gives 8.", META),
             Spacer(1, 8)]
    for i, sid in enumerate(order, 1):
        title, say = slide_info(sid)
        mins, pts = POINTS[sid]
        block = [Paragraph(f"<font color='#1F6FC9'>Slide {i}</font> · {html.escape(title)}", H2),
                 Paragraph(f"About {mins} min", META)]
        block += [Paragraph(html.escape(p), BUL, bulletText="•") for p in pts]
        block.append(Paragraph("<i>Say:</i> " + html.escape(say), SAY))
        story.append(KeepTogether(block))
    story.append(Paragraph("Likely panel questions", H1))
    rows = [[Paragraph(f"<b>{html.escape(q)}</b>", BODY), Paragraph(html.escape(a), BODY)] for q, a in QUESTIONS]
    t = Table(rows, colWidths=[5.2 * cm, 11.4 * cm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D3DF")),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(t)
    story.append(Spacer(1, 10))
    story.append(Paragraph("Tips: keep slides 2 and 6 slow (they carry the idea); read numbers off the slide, "
                           "do not recite them; if asked something you have not done yet, say it is in the plan "
                           "and which month.", META))
    out = HERE / "ClinicaLM_Talking_Points.pdf"
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=1.8 * cm,
                      bottomMargin=1.8 * cm, title="ClinicaLM — talking points").build(story)
    print(out)


if __name__ == "__main__":
    main()
