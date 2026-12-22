# Czcionki PDF (rachunek i raporty)

`DejaVuSans.ttf` i `DejaVuSans-Bold.ttf` (DejaVu Sans, pochodna Bitstream Vera; licencja w
`LICENSE_DEJAVU`: wolna redystrybucja z dołączoną licencją). Wyjęte z koła `matplotlib-3.11.2`
(PyPI, `matplotlib/mpl-data/fonts/ttf/`). Potrzebne, bo standardowe czcionki PDF nie mają polskich
liter; ReportLab osadza w pliku tylko użyte znaki (`apps/core/pdf.py`, używają go
`apps/utilities/services/bill_pdf.py` i `apps/reports/report_pdf.py`).
