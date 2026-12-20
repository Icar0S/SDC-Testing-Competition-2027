# TeX Live for the tool paper: the medium scheme, plus IEEEtran, which it lacks.
# Used by `make paper`; the build needs the internet once, for tlmgr.
# The base is TeX Live 2026; once TeX Live 2027 is out, tlmgr may refuse to
# install from the newer repository: then move to a newer digest.
FROM texlive/texlive:latest-medium@sha256:11a58b379c3b0db3697db5e3ec45a07c2bd0ed681521f8afdf71fc481f4c09af
RUN tlmgr install ieeetran
