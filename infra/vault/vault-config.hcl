# Vault configuration for AnubisShield VPN
# Run with: vault server -config=vault-config.hcl

storage "file" {
  path = "/vault/data"
}

listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = true  # For dev only; use TLS in production
}

ui = true

api_addr = "http://0.0.0.0:8200"
cluster_addr = "https://0.0.0.0:8201"

# Enable audit logging
audit "file" {
  path = "/vault/logs/audit.log"
  mode = "0644"
}