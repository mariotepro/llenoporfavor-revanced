FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary :all: --require-hashes -r requirements.txt && pip uninstall -y pip
COPY web.py ./
COPY static static
COPY templates templates
RUN useradd --uid 1000 lleno
USER lleno
EXPOSE 8000
CMD ["python", "web.py"]
