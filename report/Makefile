.PHONY: all clean

all: report.pdf

report.pdf: report.tex references.bib
	pdflatex -interaction=nonstopmode -halt-on-error report.tex
	bibtex report
	pdflatex -interaction=nonstopmode -halt-on-error report.tex
	pdflatex -interaction=nonstopmode -halt-on-error report.tex

clean:
	rm -f report.aux report.bbl report.blg report.log report.out report.toc
