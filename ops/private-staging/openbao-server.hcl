# Dedicated staging-only instance. Host Compose publishing must be loopback-only.
# Prefer an unprivileged process; require encrypted swap or disable swap on host.
disable_mlock = true
ui = false
api_addr = "https://support-secrets:8200"

storage "file" {
  path = "/bao/file"
}
listener "tcp" {
  address = "0.0.0.0:8200"
  tls_cert_file = "/certs/bao.crt"
  tls_key_file  = "/certs/bao.key"
  tls_min_version = "tls12"
}
