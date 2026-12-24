FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# The three local packages, copied next to this one by the sync workflow before
# push (see .github/workflows/sync-hf-space.yml): on HF there is no monorepo
# context. Same neighbours as in the repository, because uv.lock names them by
# relative path (../api).
COPY vendor/data-adapters /build/data-adapters
COPY vendor/api /build/api
COPY vendor/mcp-core /build/mcp-core
# OhMyWind's version, which openwind-mcp-core takes at build time from
# ../web/package.json (see its pyproject): the only file of the web package
# the Space needs.
COPY vendor/web/package.json /build/web/package.json
COPY pyproject.toml uv.lock /build/hf-space/

# Every version comes from uv.lock, the file the CI installs from: two builds
# of one commit run the same code, and it is the code that was tested.
# --no-editable installs the local packages for good, so /build is not needed
# afterwards. Bytecode is compiled here because the Space runs as a user who
# cannot write it later.
ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    PATH=/app/.venv/bin:$PATH
RUN pip install uv==0.13.15 && \
    uv sync --project /build/hf-space --frozen --no-dev --no-editable --no-cache && \
    rm -rf /build

# Pull the tidal atlas dataset at build time (MARC PREVIMER + SHOM Atlas C2D).
# The dataset is private so we need an HF token with read access.
#
# It has to STAY private. It holds raw MARC PREVIMER NetCDF, which we are
# allowed to use under a no-redistribution commitment, and flipping the
# dataset to public would break that commitment in one click. fetch_atlases.py
# prints a loud warning at build time when the visibility has changed. On HF
# Spaces, define the secret in Settings -> Variables and secrets -> Secrets:
#   HF_TOKEN  (User Access Token with read scope on Qdonnars/openwind-tidal-atlas)
# Runtime reads MARC subdirs via MARC_ATLAS_DIR and the SHOM Parquet+JSON via
# SHOM_C2D_DIR; both point at the same shared directory because the layout
# inside the dataset places SHOM artefacts at root next to the per-atlas MARC
# subdirs.
#
# The build FAILS when the atlases do not come down (no secret, an expired
# token, the dataset unreachable or incomplete): an image without them plans
# the coast on Open-Meteo's 8 km global current and looks healthy from
# outside. ALLOW_MISSING_ATLASES=1 is the explicit escape hatch for a local
# build or a fork without access to the dataset:
#   docker build --build-arg ALLOW_MISSING_ATLASES=1 .
# It is kept in the runtime environment too, where the server logs at ERROR
# when it starts without atlases it was not allowed to miss. The secret mount
# stays required=false so that the escape hatch works without a secret; the
# script, not the mount, is what refuses a build that has none.
ARG ALLOW_MISSING_ATLASES=0
ARG REQUIRED_ATLASES=""
ENV ALLOW_MISSING_ATLASES=${ALLOW_MISSING_ATLASES}
ENV HF_DATASET_ID=Qdonnars/openwind-tidal-atlas
# The exact version of the dataset this code runs on: a commit of the dataset,
# never a branch name. The dev Space tries a new version while production keeps
# its own, and a promotion carries the atlases along with the code. It also
# makes Docker fetch again: without a changed line, the layer below is cached.
ENV HF_DATASET_REVISION=d4083d02591b9571ab9bfb3a44c756d883598d58
# The same version, for the answers of the API: the server knows nothing of
# where its atlases come from.
ENV OPENWIND_ATLAS_VERSION=${HF_DATASET_REVISION}
ENV ATLAS_DATA_DIR=/app/data/atlas
ENV MARC_ATLAS_DIR=/app/data/atlas
ENV SHOM_C2D_DIR=/app/data/atlas
COPY fetch_atlases.py /tmp/fetch_atlases.py
RUN --mount=type=secret,id=HF_TOKEN,required=false \
    sh -c 'if [ -f /run/secrets/HF_TOKEN ]; then export HF_TOKEN="$(cat /run/secrets/HF_TOKEN)"; fi; \
           python /tmp/fetch_atlases.py'

# The entry point, and the one thing that is about this host: where sailors'
# reports are kept. Everything else lives in the packages installed above.
COPY app.py bucket_reports.py fetch_global_parts.py /app/

# Landing assets (the demo video's poster, the Inter font). Served from this origin by the
# /static route, so that a visit loads nothing from YouTube until play.
COPY static /app/static

EXPOSE 7860

CMD ["python", "/app/app.py"]
