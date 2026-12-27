#!/bin/bash
set -euo pipefail

systemctl enable --now amazon-ssm-agent
dnf install -y nginx
printf 'Hello from %s\n' "$(hostname)" > /usr/share/nginx/html/index.html
systemctl enable --now nginx
