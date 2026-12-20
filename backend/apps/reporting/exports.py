import csv
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(data, kind, extension):
    rows = data["results"]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    matrix = [keys, *[[safe(r.get(k)) for k in keys] for r in rows]]
    if not rows:
        matrix = [[data["message"]]]
    stream = BytesIO()
    if extension == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        csv.writer(response).writerows(matrix)
    elif extension == "xlsx":
        book = Workbook()
        for row in matrix:
            book.active.append(row)
        book.save(stream)
        response = HttpResponse(
            stream.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        styles = getSampleStyleSheet()
        style = styles["BodyText"]
        style.fontSize = 8
        style.leading = 10
        doc = SimpleDocTemplate(
            stream, pagesize=landscape(A4), leftMargin=30, rightMargin=30
        )
        grid = [
            [Paragraph(escape(str(v if v is not None else "")), style) for v in row]
            for row in matrix
        ]
        table = Table(
            grid,
            colWidths=[(doc.width - 12) / len(grid[0])] * len(grid[0]),
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), "#dbe9eb"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        doc.build(
            [
                Paragraph(
                    escape(data["company"] + " / " + kind.title()), styles["Title"]
                ),
                Paragraph(escape(data["message"]), style),
                table,
            ]
        )
        response = HttpResponse(stream.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{kind}.{extension}"'
    response["Cache-Control"] = "private, no-store"
    return response
