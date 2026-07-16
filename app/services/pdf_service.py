"""E-ticket PDF generation with QR code (ReportLab)."""
import io
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import settings
from app.utils.logger import logger


class PDFService:
    @staticmethod
    def generate_eticket(order_data: Dict[str, Any]) -> bytes:
        """
        Generate an e-ticket PDF.
        Falls back to a simple text-based PDF if ReportLab QR extras fail.
        """
        try:
            return PDFService._reportlab_ticket(order_data)
        except Exception as e:
            logger.warning("ReportLab ticket failed (%s); using minimal PDF", e)
            return PDFService._minimal_pdf(order_data)

    @staticmethod
    def _reportlab_ticket(order_data: Dict[str, Any]) -> bytes:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=20 * mm,
            leftMargin=20 * mm,
            topMargin=20 * mm,
            bottomMargin=20 * mm,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "TitleAir",
            parent=styles["Heading1"],
            textColor=colors.HexColor("#0B3D91"),
            fontSize=22,
            spaceAfter=12,
        )
        story = []
        story.append(Paragraph("AirLynk E-Ticket", title_style))
        story.append(
            Paragraph(
                f"Order Reference: <b>{order_data.get('order_reference', '')}</b>",
                styles["Normal"],
            )
        )
        story.append(
            Paragraph(
                f"Status: {order_data.get('status', '')} &nbsp;|&nbsp; "
                f"Total: {order_data.get('currency', 'USD')} {order_data.get('total_amount', '')}",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 10 * mm))

        for booking in order_data.get("bookings", []):
            story.append(
                Paragraph(
                    f"PNR: <b>{booking.get('pnr_code', '')}</b> — "
                    f"Flight {booking.get('flight_number', '')}",
                    styles["Heading3"],
                )
            )
            rows = [
                ["Route", f"{booking.get('origin_code', '')} → {booking.get('destination_code', '')}"],
                ["Departure", str(booking.get("departure_time", ""))],
                ["Arrival", str(booking.get("arrival_time", ""))],
                ["Class", str(booking.get("class_type", ""))],
                ["Passengers", str(booking.get("passenger_count", ""))],
            ]
            for p in booking.get("passengers", []):
                seat = ""
                if p.get("seat"):
                    seat = p["seat"].get("seat_number", "") if isinstance(p["seat"], dict) else ""
                rows.append(["Passenger", f"{p.get('full_name', '')}  Seat: {seat}"])

            table = Table(rows, colWidths=[40 * mm, 120 * mm])
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8F0FE")),
                        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1a1a1a")),
                        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 10),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 6 * mm))

        # QR payload
        try:
            import qrcode
            from reportlab.platypus import Image as RLImage

            qr_data = f"AIRLYNK|{order_data.get('order_reference')}|{order_data.get('id', '')}"
            qr = qrcode.QRCode(version=1, box_size=4, border=2)
            qr.add_data(qr_data)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            qr_buf = io.BytesIO()
            img.save(qr_buf, format="PNG")
            qr_buf.seek(0)
            story.append(RLImage(qr_buf, width=40 * mm, height=40 * mm))
            story.append(Paragraph("Scan for boarding verification", styles["Normal"]))
        except Exception as e:
            logger.debug("QR generation skipped: %s", e)
            story.append(
                Paragraph(
                    f"Boarding code: {order_data.get('order_reference', '')}",
                    styles["Normal"],
                )
            )

        story.append(Spacer(1, 8 * mm))
        carbon = order_data.get("carbon_kg_total")
        if carbon:
            story.append(
                Paragraph(
                    f"Estimated carbon footprint: <b>{carbon} kg CO₂</b>",
                    styles["Normal"],
                )
            )
        story.append(
            Paragraph(
                f"Issued: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} · AirLynk",
                styles["Normal"],
            )
        )
        doc.build(story)
        return buffer.getvalue()

    @staticmethod
    def _minimal_pdf(order_data: Dict[str, Any]) -> bytes:
        """Bare PDF without ReportLab layout (emergency fallback)."""
        text = (
            f"AirLynk E-Ticket\n"
            f"Order: {order_data.get('order_reference')}\n"
            f"Total: {order_data.get('total_amount')} {order_data.get('currency')}\n"
        )
        # Minimal valid PDF
        content = f"BT /F1 12 Tf 50 750 Td ({text.replace(chr(10), ') Tj T* (')}) Tj ET"
        pdf = (
            b"%PDF-1.4\n"
            b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
            b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
            b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
        )
        stream = content.encode("latin-1", errors="replace")
        pdf += f"4 0 obj<< /Length {len(stream)} >>stream\n".encode() + stream + b"\nendstream endobj\n"
        pdf += b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n"
        pdf += b"xref\n0 6\n0000000000 65535 f \n"
        pdf += b"trailer<< /Size 6 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
        return pdf

    @staticmethod
    def save_ticket(order_data: Dict[str, Any], filename: Optional[str] = None) -> str:
        pdf_bytes = PDFService.generate_eticket(order_data)
        storage = Path(settings.LOCAL_STORAGE_PATH) / "tickets"
        storage.mkdir(parents=True, exist_ok=True)
        name = filename or f"eticket_{order_data.get('order_reference', 'unknown')}.pdf"
        path = storage / name
        path.write_bytes(pdf_bytes)
        return str(path)
