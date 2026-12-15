# NoLlama at the commit before the owner's fix, without git history, with the packages its tests import.
# No model and no Intel device are needed: the tests use fakes in place of openvino_genai pipelines.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git libsndfile1 patch && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir flask==3.1.3 numpy==2.4.6 openvino==2026.4.1 openvino-genai==2026.4.1.0 \
    openvino-tokenizers==2026.4.1.0 pillow==12.3.0 soundfile==0.14.0
RUN git clone https://github.com/aweussom/NoLlama.git /app && git -C /app checkout 36f51f54d7a8ef4900ee51cd864262b86a994d43 && rm -rf /app/.git
WORKDIR /app
