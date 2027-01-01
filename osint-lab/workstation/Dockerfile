# OSINT analyst workstation: a batteries-included shell with the common
# open-source reconnaissance tooling pre-installed.
FROM python:3.12-slim-bookworm

ARG DEBIAN_FRONTEND=noninteractive
ARG AMASS_VERSION=5.1.3
ARG SUBFINDER_VERSION=2.17.0
ARG THEHARVESTER_REF=4.11.1
ARG DNSRECON_REF=1.6.3
ARG RECONNG_REF=v5.1.2
ARG PHOTON_REF=v1.3.0

RUN apt-get update && apt-get install -y --no-install-recommends \
        bash-completion ca-certificates curl dnsutils git iputils-ping jq less \
        libimage-exiftool-perl nano net-tools openssl procps unzip vim-tiny wget whois \
    && rm -rf /var/lib/apt/lists/*

# Go-based recon binaries (pinned releases)
RUN set -eux; \
    arch="$(dpkg --print-architecture)"; \
    curl -fsSL -o /tmp/amass.tgz \
      "https://github.com/owasp-amass/amass/releases/download/v${AMASS_VERSION}/amass_linux_${arch}.tar.gz"; \
    mkdir -p /tmp/amass && tar -xzf /tmp/amass.tgz -C /tmp/amass; \
    install -m 0755 "$(find /tmp/amass -type f -name amass | head -n1)" /usr/local/bin/amass; \
    curl -fsSL -o /tmp/subfinder.zip \
      "https://github.com/projectdiscovery/subfinder/releases/download/v${SUBFINDER_VERSION}/subfinder_${SUBFINDER_VERSION}_linux_${arch}.zip"; \
    unzip -q /tmp/subfinder.zip -d /tmp/subfinder; \
    install -m 0755 /tmp/subfinder/subfinder /usr/local/bin/subfinder; \
    rm -rf /tmp/amass* /tmp/subfinder*

# Python tooling
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Tools that are best installed from source (pinned to tags that support Python 3.12)
RUN set -eux; \
    git clone --depth 1 --branch "${THEHARVESTER_REF}" https://github.com/laramies/theHarvester.git /opt/theHarvester; \
    pip install --no-cache-dir /opt/theHarvester; \
    git clone --depth 1 --branch "${DNSRECON_REF}" https://github.com/darkoperator/dnsrecon.git /opt/dnsrecon; \
    pip install --no-cache-dir /opt/dnsrecon; \
    git clone --depth 1 --branch "${RECONNG_REF}" https://github.com/lanmaster53/recon-ng.git /opt/recon-ng; \
    pip install --no-cache-dir -r /opt/recon-ng/REQUIREMENTS; \
    ln -s /opt/recon-ng/recon-ng /usr/local/bin/recon-ng; \
    ln -s /opt/recon-ng/recon-cli /usr/local/bin/recon-cli; \
    git clone --depth 1 --branch "${PHOTON_REF}" https://github.com/s0md3v/Photon.git /opt/photon; \
    pip install --no-cache-dir -r /opt/photon/requirements.txt; \
    printf '#!/bin/sh\nexec python3 /opt/photon/photon.py "$@"\n' > /usr/local/bin/photon; \
    chmod +x /usr/local/bin/photon

COPY motd.txt /etc/motd
COPY bashrc /root/.bashrc
COPY bin/ /usr/local/bin/
RUN chmod +x /usr/local/bin/lab-*

WORKDIR /workspace
CMD ["/bin/bash"]
