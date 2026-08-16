FROM python:3.11-slim

# dnspython (DNS) is all we need — no heavy system deps
RUN pip3 install --no-cache-dir dnspython fastapi uvicorn[standard]

WORKDIR /app
COPY . .

# VALIDATOR_MODE=full   -> SMTP mailbox probes over port 25 (needs port 25 open)
# VALIDATOR_MODE=dns    -> no SMTP probes; syntax + MX + disposable/role checks
#                          (works on any host, incl. PaaS that block port 25)
ENV VALIDATOR_MODE=full
EXPOSE 8999

ENV VALIDATOR_SENDER_DOMAIN=
ENV VALIDATOR_DELAY=0.8
ENV VALIDATOR_TIMEOUT=15
ENV VALIDATOR_CATCH_ALL=true
ENV VALIDATOR_REPUTATION=true
ENV VALIDATOR_API_TOKEN=

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8999"]
