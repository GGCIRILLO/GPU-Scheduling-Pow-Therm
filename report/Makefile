.PHONY: all clean

all: report.pdf report_aos.pdf

report.pdf: report.tex references.bib
	pdflatex -interaction=nonstopmode -halt-on-error report.tex
	bibtex report
	pdflatex -interaction=nonstopmode -halt-on-error report.tex
	pdflatex -interaction=nonstopmode -halt-on-error report.tex

report_aos.pdf: report_aos.tex references.bib
	pdflatex -interaction=nonstopmode -halt-on-error report_aos.tex
	bibtex report_aos
	pdflatex -interaction=nonstopmode -halt-on-error report_aos.tex
	pdflatex -interaction=nonstopmode -halt-on-error report_aos.tex

clean:
	rm -f *.aux *.bbl *.blg *.log *.out *.toc
