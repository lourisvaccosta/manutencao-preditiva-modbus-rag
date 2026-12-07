"""Indexação e busca em manuais técnicos (.md, .txt, .pdf) com TF-IDF de caracteres.

TF-IDF de n-gramas de caracteres funciona offline, sem baixar modelos, e tolera variações
de português (vibração/vibrações, aquece/aquecimento). Para busca semântica mais forte,
troque a classe Indice por embeddings mantendo a mesma interface (buscar).
"""
import re
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel


def carregar_trechos(pasta="manuais"):
    trechos = []
    for arq in sorted(Path(pasta).glob("*")):
        if arq.suffix in (".md", ".txt"):
            texto = arq.read_text(encoding="utf-8")
            m = re.match(r"#\s+(.+)", texto)
            doc = m.group(1).strip() if m else arq.stem
            for i, parte in enumerate(re.split(r"(?m)^## ", texto)[1:], 1):
                linhas = parte.strip().split("\n", 1)
                trechos.append(dict(id=f"{arq.stem}#{i}", fonte=arq.name, doc=doc, secao=linhas[0].strip(),
                                    texto=linhas[1].strip() if len(linhas) > 1 else ""))
        elif arq.suffix == ".pdf":
            from pypdf import PdfReader   # pip install pypdf
            for p, pag in enumerate(PdfReader(arq).pages, 1):
                t = (pag.extract_text() or "").strip()
                if t:
                    trechos.append(dict(id=f"{arq.stem}#p{p}", fonte=arq.name, doc=arq.stem, secao=f"página {p}", texto=t))
    if not trechos:
        raise SystemExit(f"Nenhum manual encontrado em '{pasta}'.")
    return trechos


class Indice:
    def __init__(self, trechos):
        self.trechos = trechos
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), strip_accents="unicode",
                                   lowercase=True, sublinear_tf=True)
        self.M = self.vec.fit_transform([f"{t['doc']} {t['secao']} {t['texto']}" for t in trechos])

    def buscar(self, consulta, k=5):
        s = linear_kernel(self.vec.transform([consulta]), self.M).ravel()
        ordem = s.argsort()[::-1][:k]
        return [(float(s[i]), self.trechos[i]) for i in ordem if s[i] > 0]
