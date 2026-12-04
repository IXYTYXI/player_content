FROM python:3.13-slim
WORKDIR /app
COPY server.py choices.json ./
COPY static/ ./static/
USER 65532:65532
EXPOSE 8080
CMD ["python", "-B", "-u", "server.py"]
