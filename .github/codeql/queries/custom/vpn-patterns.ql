/**
 * Custom CodeQL queries for AnubisShield VPN
 * VPN-specific security patterns and best practices
 */

import python

/**
 * Detect hardcoded secrets in WireGuard configurations
 */
from Call call, StrLiteral literal
where
  call.getFunc().getName() = "generate_wg_keypair" and
  literal.getValue().matches(".*[a-zA-Z0-9+/=]{44}.*") and
  literal.getValue().length() >= 44
select call, "Potential hardcoded WireGuard private key detected"

/**
 * Detect hardcoded JWT secrets
 */
from Call call, StrLiteral literal
where
  call.getFunc().getName() = "create_access_token" and
  literal.getValue().matches(".*[a-zA-Z0-9_-]{32,}.*")
select call, "Potential hardcoded JWT secret detected"

/**
 * Detect hardcoded database URLs with credentials
 */
from Call call, StrLiteral literal
where
  call.getFunc().getName().matches(".*connect.*|.*create_engine.*|.*create_async_engine.*") and
  literal.getValue().matches(".*://.*:.*@.*")
select call, "Potential hardcoded database URL with credentials"

/**
 * Detect missing SSL verification in HTTP requests
 */
from Call call
where
  call.getFunc().getName().matches(".*get.*|.*post.*|.*request.*") and
  call.getArgumentByName("verify").getValue() = False
select call, "SSL verification disabled - potential MITM vulnerability"

/**
 * Detect hardcoded API keys in Stripe configuration
 */
from Call call, StrLiteral literal
where
  call.getFunc().getName() = "stripe.Webhook.construct_event" and
  literal.getValue().matches("sk_live_.*|sk_test_.*|whsec_.*")
select call, "Potential hardcoded Stripe secret key"

/**
 * Detect SQL injection vulnerabilities in raw SQL
 */
from Call call
where
  call.getFunc().getName() = "text" and
  call.getNumberOfArguments() > 0 and
  exists(Arg arg | arg = call.getArgument(0) and arg.getValue() instanceof StrLiteral and
    arg.(StrLiteral).getValue().matches(".*%.*|.*format.*|.*f\".*"))
select call, "Potential SQL injection via string formatting"

/**
 * Detect missing SSL verification in aiosqlite/asyncpg connections
 */
from Call call
where
  call.getFunc().getName().matches(".*connect.*|.*create_pool.*") and
  call.getArgumentByName("ssl").getValue() = False
select call, "Database connection without SSL verification"

/**
 * Detect missing input validation on user-controlled data
 */
from Call call, Parameter param
where
  call.getFunc().getName().matches(".*execute.*|.*query.*|.*filter.*") and
  param = call.getCorrespondingArgument() and
  param.getName().matches(".*user.*|.*input.*|.*data.*|.*payload.*") and
  not exists(Call validation | validation.getFunc().getName().matches(".*validate.*|.*sanitize.*|.*clean.*") and
    validation.getArgumentByName(param.getName()))
select call, "Potential missing input validation on user-controlled data"

/**
 * Detect missing rate limiting on sensitive endpoints
 */
from FunctionDefinition func, Decorator decorator
where
  func.getName().matches(".*login.*|.*auth.*|.*register.*|.*password.*|.*token.*") and
  not exists(decorator | decorator.getName() = "rate_limit" or decorator.getName() = "limiter")
select func, "Auth endpoint missing rate limiting decorator"

/**
 * Detect missing authentication on admin endpoints
 */
from FunctionDefinition func, Decorator decorator
where
  func.getName().matches(".*admin.*|.*delete.*|.*update.*|.*create.*") and
  not exists(decorator | decorator.getName() = "require_admin" or decorator.getName() = "require_auth" or decorator.getName() = "auth_required")
select func, "Admin endpoint missing authentication decorator"

/**
 * Detect hardcoded encryption keys
 */
from Call call, StrLiteral literal
where
  call.getFunc().getName().matches(".*encrypt.*|.*decrypt.*|.*cipher.*|.*aes.*|.*chaCha.*") and
  literal.getValue().matches(".*[a-zA-Z0-9+/=]{32,}.*") and
  literal.getValue().length() >= 32
select call, "Potential hardcoded encryption key"

/**
 * Detect missing audit logging on sensitive operations
 */
from FunctionDefinition func
where
  func.getName().matches(".*delete.*|.*update.*|.*create.*|.*transfer.*|.*payment.*|.*admin.*") and
  not exists(Call call | call = func.getBody().getACall() and
    call.getFunc().getName().matches(".*audit.*|.*log.*|.*record.*|.*audit.*"))
select func, "Sensitive operation missing audit logging"

/**
 * Detect weak random number generation
 */
from Call call
where
  call.getFunc().getName().matches("random.random|random.randint|random.choice") and
  call.getFunc().getQualifiedName().matches("random\..*")
select call, "Potential weak random number generation for security-sensitive operations"

/**
 * Detect missing timeout on HTTP requests
 */
from Call call
where
  call.getFunc().getName().matches(".*get.*|.*post.*|.*put.*|.*delete.*|.*patch.*|.*request.*") and
  not call.hasArgumentWithName("timeout")
select call, "HTTP request missing timeout - potential hanging request"

/**
 * Detect missing authentication on WebSocket endpoints
 */
from FunctionDefinition func
where
  func.getName().matches(".*websocket.*|.*ws.*|.*socket.*") and
  not exists(Decorator decorator | decorator.getName() = "auth_required" or decorator.getName() = "require_auth")
select func, "WebSocket endpoint missing authentication"