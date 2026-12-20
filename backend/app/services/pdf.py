"""Informe PDF determinista (ReportLab invariant=1) con QR, fotos, hashes y firmas."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import segno
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT_MARKER = "fianzaguard-root:"
STATUS_LABELS = {
    None: "Sin revisar",
    "BUENO": "Bueno",
    "DESGASTE_NORMAL": "Desgaste normal",
    "DANADO": "Dañado",
    "FALTA": "Falta",
}


@dataclass(slots=True)
class ReportPhoto:
    sha256_original: str
    sha256_stored: str
    thumb: bytes | None


@dataclass(slots=True)
class ReportElement:
    name: str
    status: str | None
    note: str
    photos: list[ReportPhoto] = field(default_factory=list)


@dataclass(slots=True)
class Report:
    inspection_id: str
    kind: str
    reference: str
    address: str
    contract_start: str
    deposit_cents: int
    rooms: list[tuple[str, list[ReportElement]]]
    signatures: list[tuple[str, str, str]]  # rol, nombre, fecha
    comments: list[tuple[str, str, str, str]]  # rol, texto, fecha, «elemento · estancia» o ''
    root_hash: str | None = None  # None = borrador
    sealed_at: str | None = None
    verify_url: str | None = None


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=12.5)
    return {
        "base": base,
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=8),
        "h3": ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", spaceBefore=4),
        "mono": ParagraphStyle("mono", parent=base, fontName="Courier", fontSize=7, leading=9),
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#555555")),
    }


def _text(value: str, style: ParagraphStyle) -> Paragraph:
    """Todo texto de usuario se escapa; lo que Helvetica no puede pintar se sustituye por '?'."""
    printable = value.encode("cp1252", errors="replace").decode("cp1252")
    return Paragraph(escape(printable).replace("\n", "<br/>"), style)


def _money(cents: int) -> str:
    euros, rest = divmod(cents, 100)
    return f"{euros:,}".replace(",", ".") + f",{rest:02d} €"


def _qr(url: str) -> Image:
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind="png", scale=6, border=2)
    buffer.seek(0)
    return Image(buffer, width=35 * mm, height=35 * mm)


def _plain_table(rows: list, widths: list, valign: str) -> Table:
    table = Table(rows, colWidths=widths)
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), valign), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return table


def _photo_row(photo: ReportPhoto, styles: dict) -> Table:
    if photo.thumb is None:
        picture = _text("Fichero no disponible", styles["small"])
    else:
        picture = Image(io.BytesIO(photo.thumb), width=50 * mm, height=38 * mm, kind="proportional")
    hashes = [
        _text("SHA-256 guardado:", styles["small"]),
        _text(photo.sha256_stored, styles["mono"]),
        _text("SHA-256 del original:", styles["small"]),
        _text(photo.sha256_original, styles["mono"]),
    ]
    return _plain_table([[picture, hashes]], [54 * mm, 120 * mm], "TOP")


def _header(report: Report, styles: dict) -> list:
    contract = f"Inicio del contrato: {report.contract_start} · Fianza: {_money(report.deposit_cents)}"
    story = [
        _text(f"FianzaGuard · Informe de {report.kind.lower()}", styles["title"]),
        _text(f"Vivienda: {report.reference}", styles["base"]),
        _text(f"Dirección: {report.address}", styles["base"]),
        _text(contract, styles["base"]),
        _text(f"Inspección: {report.inspection_id}", styles["small"]),
        Spacer(1, 4 * mm),
    ]
    if report.root_hash is None:
        story.append(_text("BORRADOR: sin sellar. Este documento no es una prueba.", styles["h2"]))
        return story
    seal_text = [
        _text(f"Sellado el {report.sealed_at} (UTC)", styles["h3"]),
        _text("Hash raíz:", styles["small"]),
        _text(report.root_hash, styles["mono"]),
        _text("Verificación:", styles["small"]),
        _text(report.verify_url, styles["mono"]),
    ]
    story.append(_plain_table([[_qr(report.verify_url), seal_text]], [40 * mm, 134 * mm], "MIDDLE"))
    return story


def _body(report: Report, styles: dict) -> list:
    story: list = []
    for room_name, elements in report.rooms:
        story.append(_text(room_name, styles["h2"]))
        for element in elements:
            block = [_text(f"{element.name}: {STATUS_LABELS[element.status]}", styles["h3"])]
            if element.note:
                block.append(_text(element.note, styles["base"]))
            story.append(KeepTogether(block))
            story.extend(_photo_row(photo, styles) for photo in element.photos)
    if report.comments:
        story.append(_text("Comentarios", styles["h2"]))
        for role, text, at, target in report.comments:
            about = f" sobre {target}" if target else ""
            story.append(_text(f"{role} ({at}){about}: {text}", styles["base"]))
    story.append(_text("Firmas", styles["h2"]))
    story.extend(_text(f"{role}: {name} · firmado el {at}", styles["base"]) for role, name, at in report.signatures)
    if not report.signatures:
        story.append(_text("Sin firmas.", styles["base"]))
    story.append(Spacer(1, 6 * mm))
    story.append(_text("FianzaGuard ordena y sella pruebas; no presta asesoramiento legal.", styles["small"]))
    return story


def render_report(report: Report) -> bytes:
    styles = _styles()

    def decorate(canvas, document) -> None:
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("Helvetica", 7.5)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {document.page}")
        if report.root_hash is None:
            canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.16))
            canvas.setFont("Helvetica-Bold", 90)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "BORRADOR")
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"FianzaGuard - {report.kind}",
        author="FianzaGuard",
        keywords=ROOT_MARKER + report.root_hash if report.root_hash else "",
        invariant=1,
    )
    document.build(_header(report, styles) + _body(report, styles), onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()
