# Renders DOCX templates to PDF with LibreOffice headless, inside the deployment.
# There is deliberately no online conversion service anywhere in this image.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SOFFICE_BINARY=/usr/bin/soffice \
    SOFFICE_PROFILE_DIR=/var/lib/salesdocs/lo-profile \
    SOFFICE_PREWARM=1 \
    STORAGE_BACKEND=s3 \
    PDFTOTEXT_BINARY=/usr/bin/pdftotext
# No operator secret is baked into the image: APP_OPERATOR_HMAC_SECRET must be
# injected at run time (-e / secret manager). The service exits at startup when
# it is missing, so a container without it can never serve unauthenticated.

# LibreOffice Writer (headless) is the PDF engine; fonts-noto-cjk is required or
# Chinese text renders as boxes; poppler-utils provides pdftotext for the AC3
# assertion and for text extraction fallbacks.  libreoffice-writer alone is not
# enough on slim images: libreoffice-core + the filters are pulled in as deps.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libreoffice-writer \
      libreoffice-core \
      fonts-noto-cjk \
      fonts-dejavu-core \
      poppler-utils \
      curl \
 && rm -rf /var/lib/apt/lists/*

# Headless usage: soffice --headless --convert-to pdf --outdir <dir> <file>
# with -env:UserInstallation=file:///var/lib/salesdocs/lo-profile so conversions
# reuse one profile instead of rebuilding it (that alone costs seconds).

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts
COPY README.md ./

RUN mkdir -p /var/lib/salesdocs/lo-profile /var/lib/salesdocs/storage \
 && useradd --create-home --uid 10001 appuser \
 && chown -R appuser:appuser /app /var/lib/salesdocs
USER appuser

ENV STORAGE_LOCAL_ROOT=/var/lib/salesdocs/storage \
    DATABASE_URL=postgresql+psycopg://app:CHANGE_ME@db:5432/sales_docs

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

# Migrate, seed the three fictional templates, then serve.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
