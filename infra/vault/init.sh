#!/bin/bash
# Vault initialization script for AnubisShield VPN
# Run after Vault server is started

set -e

VAULT_ADDR="http://localhost:8200"
export VAULT_ADDR

echo "Initializing Vault..."

# Initialize Vault (only run once)
if ! vault status >/dev/null 2>&1; then
    echo "Vault not initialized. Initializing..."
    INIT_OUTPUT=$(vault operator init -key-shares=5 -key-threshold=3 -format=json)
    echo "$INIT_OUTPUT" > /vault/init-keys.json
    
    # Extract unseal keys and root token
    UNSEAL_KEYS=$(echo "$INIT_OUTPUT" | jq -r '.unseal_keys_b64[]')
    ROOT_TOKEN=$(echo "$INIT_OUTPUT" | jq -r '.root_token')
    
    echo "Root token: $ROOT_TOKEN"
    echo "Unseal keys saved to /vault/init-keys.json"
    echo "IMPORTANT: Store unseal keys securely!"
    
    # Unseal Vault
    for key in $UNSEAL_KEYS; do
        vault operator unseal $key
    done
    
    # Login with root token
    vault login $ROOT_TOKEN
    
    # Enable KV v2 secrets engine
    vault secrets enable -path=secret kv-v2
    
    # Create policies
    vault policy write api-policy /vault/policies/api-policy.hcl
    vault policy write control-plane-policy /vault/policies/control-plane-policy.hcl
    vault policy write admin-policy /vault/policies/admin-policy.hcl
    
    # Create example secrets (replace with real values)
    vault kv put secret/api/database url="postgresql://user:pass@postgres:5432/anubis"
    vault kv put secret/api/jwt secret="your-jwt-secret" previous_keys="old-key-1,old-key-2"
    vault kv put secret/api/stripe secret="sk_test_xxx" webhook_secret="whsec_xxx"
    vault kv put secret/api/config environment="staging" log_level="info"
    
    vault kv put secret/control-plane/admin token="admin-token-here"
    
    echo "Vault initialized successfully!"
else
    echo "Vault already initialized. Checking seal status..."
    vault status
fi

echo "Vault setup complete!"