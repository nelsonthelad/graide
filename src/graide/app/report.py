from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from math import isfinite
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)


def _one_decimal(value):
    # Match the result page's Number.toFixed(1), including halfway values.
    return str(
        Decimal.from_float(float(value)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
    )


def _percent(value):
    return f"{_one_decimal(value * 100)}%"


def _card_stats(stats):
    readings = dict.fromkeys(
        ("Centering", "Corners", "Edges", "Surface"), "Not assessed"
    )
    cap = stats.get("centering_cap")
    if cap is not None and isfinite(cap):
        grade = "6 or below" if cap == 6 else f"{cap:g}"
        readings["Centering"] = f"Centering limit · PSA {grade}"
    for name, key in (("Corners", "corner_whitening"), ("Edges", "edge_whitening")):
        value = stats.get(key)
        if value is not None and isfinite(value):
            readings[name] = (
                f"{_percent(1 - value)} without pale spots in checked areas"
            )
    corner = stats.get("weakest_corner")
    if corner is not None and isfinite(corner):
        readings["Corners"] = f"Weakest corner estimate · PSA {_one_decimal(corner)}"
    return readings


def grade_report(result):
    """Render the completed scan's measurements and local evidence as a PDF."""
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=letter,
        title="GrAIde grade report",
        leftMargin=48,
        rightMargin=48,
        topMargin=40,
        bottomMargin=40,
    )
    styles = getSampleStyleSheet()
    green = colors.HexColor("#20513d")
    styles["Heading2"].textColor = green
    story = []

    def paragraph(text, style="BodyText"):
        return Paragraph(escape(text), styles[style])

    def measurements(rows):
        table = Table(
            list(rows),
            colWidths=(145, 350),
            hAlign="LEFT",
            style=[
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                (
                    "ROWBACKGROUNDS",
                    (0, 0),
                    (-1, -1),
                    [colors.HexColor("#edf4ef"), colors.white],
                ),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ],
        )
        story.append(table)

    grade = result["grade"]
    probabilities = result["probabilities"]
    predicted = next(row for row in probabilities if row["label"] == grade)
    runner = max(
        (row for row in probabilities if row["label"] != grade),
        key=lambda row: row["value"],
    )
    story.extend(
        [
            paragraph("GrAIde grade report", "Title"),
            paragraph(
                f"Predicted PSA grade · {grade}" + (" Mint" if grade == "9" else ""),
                "Heading2",
            ),
        ]
    )
    measurements(
        [
            ("Model probability", _percent(predicted["value"])),
            (
                "Next most likely",
                f"PSA {runner['label']} · {_percent(runner['value'])}",
            ),
        ]
    )
    story.append(paragraph("Grade probabilities", "Heading2"))
    measurements(
        (f"PSA {row['label']}", _percent(row["value"])) for row in probabilities
    )
    story.append(paragraph("Card stats", "Heading2"))
    measurements(_card_stats(result.get("card_stats", {})).items())

    if result["criteria"] or result["annotations"]:
        story.append(paragraph("Grading evidence", "Heading2"))
    story.extend(paragraph(line) for line in result["criteria"])
    for item in result["annotations"]:
        caption = paragraph(item["caption"], "Heading3")
        if item["path"].is_file():
            image = Image(str(item["path"]), width=495, height=430, kind="proportional")
            story.append(KeepTogether([Spacer(1, 8), caption, image]))
        else:
            story.extend([caption, paragraph("Image unavailable")])
    doc.build(story)
    output.seek(0)
    return output
