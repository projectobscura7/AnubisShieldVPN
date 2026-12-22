# AnubisShield VPN - Database Schema

Generated from `backend/api/app/db_models.py`

---

## `User`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `email` | `str` |  | NO |  |
| `password_hash` | `str` |  | NO |  |
| `is_active` | `bool` |  | NO |  |
| `created_at` | `datetime` |  | NO |  |

## `SubscriptionPlan`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `code` | `str` |  | NO |  |
| `display_name` | `str` |  | NO |  |
| `monthly_price_cents` | `int` |  | NO |  |
| `max_devices` | `int` |  | NO |  |
| `created_at` | `datetime` |  | NO |  |

## `UserSubscription`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `user_id` | `str` |  | NO |  |
| `plan_id` | `str` |  | NO |  |
| `started_at` | `datetime` |  | NO |  |
| `ends_at` | `datetime?` |  | YES |  |

## `Device`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `user_id` | `str?` |  | YES |  |
| `external_device_id` | `str` |  | NO |  |
| `platform` | `Platform` |  | NO |  |
| `public_key` | `str` |  | NO |  |
| `private_key` | `str` |  | NO |  |
| `is_revoked` | `bool` |  | NO |  |
| `created_at` | `datetime` |  | NO |  |

## `TunnelSession`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `device_id` | `str` |  | NO |  |
| `assigned_region` | `str` |  | NO |  |
| `endpoint` | `str` |  | NO |  |
| `server_public_key` | `str` |  | NO |  |
| `client_private_key` | `str` |  | NO |  |
| `client_address` | `str` |  | NO |  |
| `dns_csv` | `str` |  | NO |  |
| `issued_at` | `datetime` |  | NO |  |
| `expires_at` | `datetime?` |  | YES |  |

## `BillingInvoice`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `user_id` | `str` |  | NO |  |
| `stripe_invoice_id` | `str?` |  | YES |  |
| `subscription_id` | `str?` |  | YES |  |
| `amount_cents` | `int` |  | NO |  |
| `currency` | `str` |  | NO |  |
| `period_start` | `datetime` |  | NO |  |
| `period_end` | `datetime` |  | NO |  |
| `due_at` | `datetime?` |  | YES |  |
| `paid_at` | `datetime?` |  | YES |  |
| `description` | `str?` |  | YES |  |
| `created_at` | `datetime` |  | NO |  |

## `RefreshToken`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `user_id` | `str` |  | NO |  |
| `token_hash` | `str` |  | NO |  |
| `jti` | `str` |  | NO |  |
| `issued_at` | `datetime` |  | NO |  |
| `expires_at` | `datetime` |  | NO |  |
| `revoked_at` | `datetime?` |  | YES |  |

## `AdminIncident`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `title` | `str` |  | NO |  |
| `description` | `str` |  | NO |  |
| `affected_service` | `str?` |  | YES |  |
| `detected_at` | `datetime` |  | NO |  |
| `resolved_at` | `datetime?` |  | YES |  |
| `created_by` | `str?` |  | YES |  |
| `assigned_to` | `str?` |  | YES |  |
| `created_at` | `datetime` |  | NO |  |

## `AdminOperationLog`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `admin_id` | `str` |  | NO |  |
| `action` | `str` |  | NO |  |
| `resource_type` | `str` |  | NO |  |
| `resource_id` | `str` |  | NO |  |
| `details` | `str?` |  | YES |  |
| `ip_address` | `str?` |  | YES |  |
| `status` | `str` |  | NO |  |
| `created_at` | `datetime` |  | NO |  |

## `BetaInvite`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `code` | `str` |  | NO |  |
| `wave` | `int` |  | NO |  |
| `email` | `str?` |  | YES |  |
| `created_by` | `str` |  | NO |  |
| `expires_at` | `datetime?` |  | YES |  |
| `accepted_at` | `datetime?` |  | YES |  |
| `created_at` | `datetime` |  | NO |  |

## `BetaFeedback`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `wave` | `int` |  | NO |  |
| `rating` | `int | None` |  | YES |  |
| `message` | `str` |  | NO |  |
| `app_version` | `str?` |  | YES |  |
| `os_version` | `str?` |  | YES |  |
| `device_model` | `str?` |  | YES |  |
| `session_id` | `str?` |  | YES |  |
| `created_at` | `datetime` |  | NO |  |

## `SupportTicket`

| Column | Type | PK | Nullable | FK |
|--------|------|----|---------|----|
| `id` | `str` | PK | NO |  |
| `user_id` | `str` |  | NO |  |
| `email` | `str` |  | NO |  |
| `category` | `str` |  | NO |  |
| `subject` | `str` |  | NO |  |
| `message` | `str` |  | NO |  |
| `device_id` | `str?` |  | YES |  |
| `session_id` | `str?` |  | YES |  |
| `request_id` | `str?` |  | YES |  |
| `app_version` | `str?` |  | YES |  |
| `admin_notes` | `str?` |  | YES |  |
| `resolved_at` | `datetime?` |  | YES |  |
| `created_at` | `datetime` |  | NO |  |

