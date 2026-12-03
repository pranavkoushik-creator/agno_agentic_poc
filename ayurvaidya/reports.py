"""Render the Ayurvedic Health Dossier as Markdown and PDF (reportlab)."""
from __future__ import annotations

import io
from typing import Any, Dict, List

from ayurvaidya.schemas import FinalDossier


def to_markdown(f: FinalDossier) -> str:
    d, a, ap = f.dossier, f.safety_audit, f.approval
    L: List[str] = []
    w = L.append
    w(f"# {d.title}\n")
    w(f"**Dossier:** {f.dossier_id} · **Status:** {ap.status.upper()}"
      + (f" · **Approved by:** {ap.clinician_name} ({ap.decided_at})" if ap.clinician_name else ""))
    w("\n## 01 · Patient snapshot")
    s = d.snapshot
    w(f"- **Chief complaint:** {s.chief_complaint} ({s.duration})\n- **Agni:** {s.agni_status}\n- **Ama indicators:** {s.ama_indicators}\n"
      f"- **Sleep / stress:** {s.sleep_stress}\n- **Medications:** {', '.join(s.medications) or 'none'}\n"
      f"- **Allergies:** {', '.join(s.allergies) or 'none'}\n- **Pregnancy:** {s.pregnancy_status}")
    sp = d.samprapti
    w("\n## 02 · Ayurvedic pathophysiology (Samprapti)")
    w(f"- **Prakriti:** {sp.prakriti}\n- **Vikriti:** {sp.vikriti}")
    if sp.nidana:
        w(f"- **Nidana:** {', '.join(sp.nidana)}")
    if sp.dhatus_involved:
        w(f"- **Dhatus:** {', '.join(sp.dhatus_involved)}")
    if sp.srotas_involved:
        w(f"- **Srotas:** {', '.join(sp.srotas_involved)}")
    w(f"\n{sp.explanation}")
    cp = d.care_protocol
    w("\n## 03 · Natural, gentle care protocol")
    for h in cp.herbs:
        w(f"- **{h.herb}** ({h.form}) — {h.rationale} _Dose guidance:_ {h.dose_guidance} _Anupana:_ {h.anupana}")
    for title, items in (("Pathya (favour)", cp.pathya), ("Apathya (avoid)", cp.apathya), ("Dinacharya", cp.dinacharya), ("Gentle yoga", cp.gentle_yoga)):
        if items:
            w(f"\n**{title}**\n" + "\n".join(f"- {i}" for i in items))
    if cp.meal_timing:
        w(f"\n**Meal timing:** {cp.meal_timing}")
    w("\n## 04 · Safety, contraindication & monitoring matrix")
    w(d.safety_summary + "\n")
    w("| Herb | Verdict | Check | Finding | Rule |\n|---|---|---|---|---|")
    for r in a.rows:
        w(f"| {r.herb} | {r.action.upper()} | {r.check} | {r.finding} | {r.rule_id} |")
    if a.unresolved_medications:
        w(f"\n⚠ Medications not recognised (interactions cannot be excluded): {', '.join(a.unresolved_medications)}")
    m = d.monitoring
    w("\n**Stop & consult a doctor immediately if:**\n" + "\n".join(f"- {x}" for x in m.stop_and_consult_if))
    w(f"\n**Follow-up:** {m.follow_up}\n\n> {m.do_not_stop_prescribed_medication}")
    if d.citations:
        w("\n## Classical & evidence citations")
        for c in d.citations:
            loc = " · ".join(x for x in (c.source, c.sthana, f"ch. {c.chapter}" if c.chapter and c.chapter != "Unspecified" else "", f"verse {c.verse}" if c.verse else "") if x)
            w(f"- **[{c.ref_id}]** {loc} — {c.topic}" + (f"\n  > {c.shloka}" if c.shloka else ""))
    if ap.clinician_note:
        w(f"\n**Clinician note:** {ap.clinician_note}")
    w(f"\n---\n_{d.disclaimer}_")
    return "\n".join(L)


def to_pdf(f: FinalDossier) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    GREEN, OCHRE, CREAM = colors.HexColor("#2f5d3a"), colors.HexColor("#b8741a"), colors.HexColor("#fbf5e9")
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Title"], textColor=GREEN, fontName="Times-Bold", fontSize=22, alignment=0)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=OCHRE, fontName="Times-Bold", fontSize=13, spaceBefore=10)
    B = ParagraphStyle("B", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.2, leading=13)
    SM = ParagraphStyle("SM", parent=B, fontSize=8, textColor=colors.HexColor("#555555"))

    def esc(x: Any) -> str:
        return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    d, a, ap = f.dossier, f.safety_audit, f.approval
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"AyurVaidya Health Dossier {f.dossier_id}", author="AyurVaidya")
    S: List[Any] = [Paragraph("AyurVaidya", H1), Paragraph(esc(d.title), ss["Heading3"]),
                    Paragraph(f"Dossier {esc(f.dossier_id)} · Status: <b>{esc(ap.status.upper())}</b>"
                              + (f" · Approved by {esc(ap.clinician_name)} on {esc(ap.decided_at or '')}" if ap.clinician_name else ""), SM),
                    HRFlowable(width="100%", color=OCHRE, thickness=1.2, spaceBefore=4, spaceAfter=6)]

    def bullets(items: List[str]):
        return ListFlowable([ListItem(Paragraph(esc(i), B), leftIndent=10) for i in items], bulletType="bullet", start="•", leftIndent=12)

    s = d.snapshot
    S += [Paragraph("01 · Patient snapshot", H2),
          Paragraph(f"<b>Chief complaint:</b> {esc(s.chief_complaint)} ({esc(s.duration)})<br/><b>Agni:</b> {esc(s.agni_status)} · <b>Ama:</b> {esc(s.ama_indicators)}<br/>"
                    f"<b>Sleep/stress:</b> {esc(s.sleep_stress)}<br/><b>Medications:</b> {esc(', '.join(s.medications) or 'none')}<br/>"
                    f"<b>Allergies:</b> {esc(', '.join(s.allergies) or 'none')} · <b>Pregnancy:</b> {esc(s.pregnancy_status)}", B)]
    sp = d.samprapti
    S += [Paragraph("02 · Ayurvedic pathophysiology (Samprapti)", H2),
          Paragraph(f"<b>Prakriti:</b> {esc(sp.prakriti)} · <b>Vikriti:</b> {esc(sp.vikriti)}", B)]
    if sp.nidana:
        S.append(Paragraph(f"<b>Nidana:</b> {esc(', '.join(sp.nidana))}", B))
    if sp.dhatus_involved or sp.srotas_involved:
        S.append(Paragraph(f"<b>Dhatus:</b> {esc(', '.join(sp.dhatus_involved))} · <b>Srotas:</b> {esc(', '.join(sp.srotas_involved))}", B))
    S += [Spacer(1, 3), Paragraph(esc(sp.explanation), B)]
    cp = d.care_protocol
    S.append(Paragraph("03 · Natural, gentle care protocol", H2))
    for h in cp.herbs:
        S.append(Paragraph(f"<b>{esc(h.herb)}</b> ({esc(h.form)}) — {esc(h.rationale)}<br/><i>Dose guidance:</i> {esc(h.dose_guidance)} · <i>Anupana:</i> {esc(h.anupana)}", B))
        S.append(Spacer(1, 2))
    for title, items in (("Pathya (favour)", cp.pathya), ("Apathya (avoid)", cp.apathya), ("Dinacharya", cp.dinacharya), ("Gentle yoga", cp.gentle_yoga)):
        if items:
            S += [Paragraph(f"<b>{title}</b>", B), bullets(items)]
    S += [Paragraph("04 · Safety, contraindication & monitoring matrix", H2), Paragraph(esc(d.safety_summary), B), Spacer(1, 4)]
    col = {"WITHHOLD": colors.HexColor("#f4c7c3"), "ESCALATE": colors.HexColor("#fde7b0"), "MONITOR": colors.HexColor("#e3eefc"), "CLEAR": colors.HexColor("#d7ecd9")}
    rows = [["Herb", "Verdict", "Check", "Finding"]]
    styles = [("BACKGROUND", (0, 0), (-1, 0), GREEN), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 7.6),
              ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc"))]
    for i, r in enumerate(a.rows, start=1):
        rows.append([Paragraph(esc(r.herb), B), r.action.upper(), Paragraph(esc(r.check), SM), Paragraph(esc(r.finding), SM)])
        styles.append(("BACKGROUND", (1, i), (1, i), col.get(r.action.upper(), colors.white)))
    if len(rows) > 1:
        t = Table(rows, colWidths=[30 * mm, 20 * mm, 40 * mm, 84 * mm], repeatRows=1)
        t.setStyle(TableStyle(styles))
        S.append(t)
    if a.unresolved_medications:
        S.append(Paragraph(f"⚠ Medications not recognised (interactions cannot be excluded): {esc(', '.join(a.unresolved_medications))}", B))
    m = d.monitoring
    S += [Spacer(1, 4), Paragraph("<b>Stop and consult a doctor immediately if:</b>", B), bullets(m.stop_and_consult_if),
          Paragraph(f"<b>Follow-up:</b> {esc(m.follow_up)}", B), Paragraph(f"<i>{esc(m.do_not_stop_prescribed_medication)}</i>", B)]
    if d.citations:
        S.append(Paragraph("Citations", H2))
        for c in d.citations:
            loc = " · ".join(x for x in (c.source, c.sthana, f"ch. {c.chapter}" if c.chapter and c.chapter != "Unspecified" else "", f"verse {c.verse}" if c.verse else "") if x)
            S.append(Paragraph(f"<b>[{esc(c.ref_id)}]</b> {esc(loc)} — {esc(c.topic)}", SM))
    S += [Spacer(1, 8), HRFlowable(width="100%", color=colors.HexColor("#cccccc")), Paragraph(esc(d.disclaimer), SM)]
    doc.build(S)
    return buf.getvalue()
