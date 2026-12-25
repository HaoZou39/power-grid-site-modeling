FROM python:3.11-slim AS cad-converter
COPY deploy/install_libredwg.sh /tmp/install_libredwg.sh
COPY third_party/libredwg/libredwg-0.14.tar.xz /tmp/libredwg.tar.xz
RUN sh /tmp/install_libredwg.sh

FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends osmium-tool libarchive-tools \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
COPY worker/requirements.txt /app/worker/requirements.txt
# The base deployment supports CPU. The routing CUDA overlay selects the matching CUDA wheel.
ARG TORCH_CUDA_INDEX_URL=
RUN if [ -n "$TORCH_CUDA_INDEX_URL" ]; then \
        pip install --no-cache-dir --index-url "$TORCH_CUDA_INDEX_URL" torch==2.11.0; \
    fi && pip install --no-cache-dir -r /app/worker/requirements.txt
COPY . /app
COPY --from=cad-converter /usr/local/bin/dwg2dxf /usr/local/bin/dwg2dxf

ENV PYTHONPATH=/app \
    CAD_DWG_CONVERTER=/usr/local/bin/dwg2dxf \
    SCENE_ROOT=/app/scenes \
    MASKING_DEVICE=auto \
    MASKING_OUTPUT_ROOT=/app/outputs/masking-sites \
    HF_HOME=/app/outputs/huggingface
CMD ["python", "-m", "worker.main"]
