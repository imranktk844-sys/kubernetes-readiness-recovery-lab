FROM python:3.12-slim
WORKDIR /app
COPY --chown=10001:10001 service.py /app/service.py
USER 10001:10001
EXPOSE 8080
CMD ["python", "-B", "service.py", "--bind", "0.0.0.0"]
