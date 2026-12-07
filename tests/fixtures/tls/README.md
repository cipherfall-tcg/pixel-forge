These are public, test-only localhost TLS credentials, never used by the app or
any deployed service. `localhost.pem` is a self-signed test CA/server certificate
with a DNS SAN for localhost (deliberately no IP SAN). `localhost-key.pem` is its
test-only private key. Both are distributed only with source tests, not in releases.

Regenerate before expiry with:

```sh
openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -nodes \
  -keyout localhost-key.pem -out localhost.pem -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost'
```
