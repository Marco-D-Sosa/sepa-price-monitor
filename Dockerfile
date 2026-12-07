FROM n8nio/n8n:3.4.5
USER root

# apk fue removido de la imagen endurecida: se copia binario + libapk + claves desde Alpine
COPY --from=alpine:3.24 /sbin/apk /sbin/apk
COPY --from=alpine:3.24 /usr/lib/libapk.so* /usr/lib/
COPY --from=alpine:3.24 /etc/apk/keys /etc/apk/keys

COPY requirements.txt /tmp/requirements.txt

# repos públicos de Alpine (los de la imagen apuntan a dhi.io)
RUN printf '%s\n' \
  "https://dl-cdn.alpinelinux.org/alpine/v3.24/main" \
  "https://dl-cdn.alpinelinux.org/alpine/v3.24/community" \
  > /etc/apk/repositories \
 && apk add --no-cache python3 py3-pip \
 && python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt \
 && rm /tmp/requirements.txt

ENV PATH="/opt/venv/bin:$PATH"
USER node