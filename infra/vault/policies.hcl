# Vault policies for AnubisShield VPN

# Policy for API service - read secrets for database, Stripe, etc.
path "secret/data/api/*" {
  capabilities = ["read", "list"]
}

path "secret/data/shared/*" {
  capabilities = ["read", "list"]
}

# Policy for Control Plane - read node configs, WireGuard keys
path "secret/data/control-plane/*" {
  capabilities = ["read", "list", "create", "update"]
}

# Policy for mobile app (if needed for direct Vault access)
path "secret/data/mobile/*" {
  capabilities = ["read"]
}

# Admin policy - full access
path "secret/*" {
  capabilities = ["create", "read", "update", "delete", "list", "sudo"]
}

path "sys/*" {
  capabilities = ["read", "list"]
}

path "auth/*" {
  capabilities = ["read", "list", "create", "update", "delete"]
}