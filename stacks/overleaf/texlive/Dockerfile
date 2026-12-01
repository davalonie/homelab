FROM overleafcep/sharelatex:6.3.0-ext-v5.1@sha256:3077cb674adff9155d5f7f3ddbb52c384565adbb1011f610706e7ae3dfd8d962

RUN tlmgr update --self \
    && tlmgr install babel-spanish hyphen-spanish float needspace caption listings xcolor \
        booktabs colortbl multitoc pgf \
    && fmtutil-sys --byfmt pdflatex \
    && tlmgr path add
