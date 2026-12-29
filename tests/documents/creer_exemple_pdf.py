"""Crée exemple.pdf, le petit PDF utilisé par les tests.

À relancer seulement pour changer l'exemple :
    uv run --with reportlab python tests/documents/creer_exemple_pdf.py
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

HAUTEUR = A4[1]
page = canvas.Canvas(str(Path(__file__).with_name("exemple.pdf")), pagesize=A4)
page.setTitle("Exemple")


def ecrire(texte, y, police="Helvetica", taille=8, x=71):
    page.setFont(police, taille)
    page.drawString(x, HAUTEUR - y, texte)


def titrer(texte, y, niveau, taille):
    cle = texte.replace(" ", "-")
    page.bookmarkPage(cle)
    page.addOutlineEntry(texte, cle, level=niveau)
    ecrire(texte, y, "Helvetica-Bold", taille)


def dessiner_tableau(lignes, y, entete):
    tableau = Table(lignes, colWidths=[150, 80, 80], rowHeights=16)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]
    if entete:
        style.append(("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8))
        # Un nom en gras ne fait pas de sa ligne un en-tête
        style.append(("FONT", (0, 1), (0, 1), "Helvetica-Bold", 8))
    tableau.setStyle(TableStyle(style))
    tableau.wrapOn(page, 400, 400)
    tableau.drawOn(page, 71, HAUTEUR - y)


def habiller(numero):
    ecrire("Exemple Datasheet", 40)
    ecrire(str(numero), 810)


habiller(1)
ecrire("Mentions légales à ignorer.", 100)
page.showPage()

habiller(2)
titrer("1. Power", 100, 0, 16)
ecrire("The board needs a stable supply. It is described below, with all the", 125)
ecrire("limits that apply.", 137)
ecrire("• First point", 160)
ecrire("• Second point", 174)
page.setFillGray(0.965)
page.rect(71, HAUTEUR - 300, 300, 100, stroke=0, fill=1)
page.setFillGray(0)
ecrire("Texte dans une figure", 250)
titrer("1.1. Registers", 330, 1, 14)
ecrire("int main() {", 360, "Courier")
ecrire("}", 372, "Courier")
dessiner_tableau(
    [["Parameter", "Min", "Max"], ["Input voltage", "1.8", "5.5"]], 780, True
)
page.showPage()

habiller(3)
dessiner_tableau([["Output voltage", "3.2", "3.4"]], 90, False)
titrer("2. Pins", 140, 0, 16)
titrer("2.1. Registers", 170, 1, 14)
ecrire("GPIO0", 200, "Helvetica-Bold")
ecrire("General purpose pin, which is", 213, x=87)
page.showPage()

habiller(4)
ecrire("used as an input.", 70)
ecrire("Fin du document. " * 6, 100)
# Schéma dessiné sur fond blanc : ses mots sont décalés et plus petits
ecrire("Figure 1.", 200, "Helvetica-Bold")
ecrire("The power supply", 212, "Helvetica-Oblique")
ecrire("schema-VSYS", 250, x=150)
ecrire("schema-D1", 280, taille=5)
ecrire("Text after the figure.", 320)
dessiner_tableau([["Bits", "Description", "Type"], ["4:0", "0 apb", "RW"]], 780, True)
page.showPage()

habiller(5)
dessiner_tableau([["", "1 sram", ""]], 90, False)
page.showPage()

habiller(6)
for y in (130, 160, 190):
    ecrire("Encore du texte pour que la page ne soit pas vide. " * 2, y)
page.save()
