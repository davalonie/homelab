FROM overleafcep/sharelatex:6.3.0-ext-v5.1@sha256:3077cb674adff9155d5f7f3ddbb52c384565adbb1011f610706e7ae3dfd8d962

# Usa la distribución de TeX Live de la imagen base y conserva sus rutas.
RUN tlmgr update --self --all \
    && tlmgr install scheme-full \
    && tlmgr path add \
    && fmtutil-sys --byfmt pdflatex \
    && kpsewhich spanish.ldf \
    && kpsewhich needspace.sty \
    && kpsewhich biblatex.sty \
    && command -v biber
