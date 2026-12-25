FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary :all: --require-hashes -r requirements.txt && pip uninstall -y pip
COPY accounts.py common_passwords.txt limits.py passwords.py store.py web.py ./
COPY static static
COPY templates templates
RUN useradd --uid 1000 lleno && install -d -m 700 -o lleno /data
USER lleno
ENV LLENO_DB=/data/lleno.db
VOLUME /data
EXPOSE 8000
CMD ["python", "web.py"]
