@echo off
rem Drag a Knitting Chart PDF onto this file, or run: convert_pdf.bat "C:\path\chart.pdf"
python "%~dp0pdf_to_pattern.py" %*
pause
