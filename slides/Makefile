.PHONY: all clean

all: slides.pdf

slides.pdf: slides.tex
	pdflatex -interaction=nonstopmode -halt-on-error slides.tex
	pdflatex -interaction=nonstopmode -halt-on-error slides.tex

clean:
	rm -f slides.aux slides.log slides.nav slides.out slides.snm slides.toc
