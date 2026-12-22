FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir 'yt-dlp[default]'
WORKDIR /app
COPY app.py import_keys.py stack_setup.py /app/
COPY static /app/static
ENV PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3)"
CMD ["python", "-u", "app.py"]
