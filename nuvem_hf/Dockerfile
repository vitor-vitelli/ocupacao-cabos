# App de Ocupação de Cabos num Space Docker do Hugging Face.
# O Space roda o contêiner como o usuário 1000 e encaminha a porta 7860.
FROM python:3.12-slim

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    OCUP_PROJETOS=/home/user/projetos
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user app ./app
COPY --chown=user ocupacao ./ocupacao
RUN mkdir -p /home/user/projetos

EXPOSE 7860
# Um processo só: o app guarda os projetos em arquivos e usa uma trava em memória.
CMD ["gunicorn", "--bind", "0.0.0.0:7860", "--workers", "1", "--threads", "8", "--timeout", "900", "--chdir", "app", "servidor:app"]
