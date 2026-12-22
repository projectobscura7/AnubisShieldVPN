# Privacy Policy

**AnubisShield VPN**
**Effective Date:** 2025-05-01 (Beta)
**Last Updated:** 2025-05-17

---

## 1. Introduction

AnubisShield VPN ("we", "us", "our") provides a Virtual Private Network service ("Service"). This Privacy Policy explains what personal data we collect, how we use it, and your rights under applicable law including the EU General Data Protection Regulation (GDPR) and the California Consumer Privacy Act (CCPA).

By using the Service, you agree to this Privacy Policy.

---

## 2. Data We Collect

### 2.1 Account Data
| Data | Purpose | Retention |
|------|---------|-----------|
| Email address | Account identity, communications | Until deletion |
| Hashed password | Authentication (bcrypt, never stored in plaintext) | Until deletion |
| Account creation date | Fraud prevention, support | Until deletion |

### 2.2 Subscription and Billing Data
| Data | Purpose | Retention |
|------|---------|-----------|
| Subscription plan, status, start/end dates | Service provisioning | Until deletion |
| Invoice records (amount, currency, status) | Legal / accounting requirements | 7 years (legal) |
| Stripe customer ID (production) | Payment processing via Stripe | Until deletion |

> **Note:** Full payment card details are never stored on our servers. All payment processing is handled by Stripe, Inc. under their own Privacy Policy.

### 2.3 Device Data
| Data | Purpose | Retention |
|------|---------|-----------|
| Device identifier (user-supplied) | Multi-device management | Until device removal |
| Platform (Android / iOS) | App compatibility | Until deletion |
| WireGuard public key | Cryptographic tunnel setup | Until device removal |

### 2.4 VPN Session Data
| Data | Purpose | Retention |
|------|---------|-----------|
| Session ID, assigned region, endpoint | Tunnel provisioning | 30 days |
| Session start time | Service quality monitoring | 30 days |

> **No-Logs Policy:** We do **not** log the websites you visit, your DNS queries, or the content of your traffic. IP addresses are not associated with user accounts in session records.

### 2.5 Beta Feedback
| Data | Purpose | Retention |
|------|---------|-----------|
| Feedback text, category, rating | Product improvement | Until beta phase ends |
| Linked user ID | Deduplication | Until deletion |

### 2.6 Operational / Security Logs
Structured application logs (startup, errors, security events) may transiently contain:
- Request IDs (random UUIDs, no PII)
- Action types and outcomes (e.g., "auth.sign_in: success")
- Client IP addresses (security / abuse prevention)

**Retention:** 30 days rolling. Logs are not sold or shared with third parties.

---

## 3. Legal Basis for Processing (GDPR)

| Processing Activity | Legal Basis |
|--------------------|-------------|
| Account creation and authentication | Contract performance (Art. 6(1)(b)) |
| Subscription and billing | Contract performance + legal obligation (Art. 6(1)(b)(c)) |
| Security monitoring / audit logs | Legitimate interests (Art. 6(1)(f)) |
| Marketing communications (if any) | Consent (Art. 6(1)(a)) |

---

## 4. Data Sharing

We do **not** sell your personal data.

We share data only with:
- **Stripe, Inc.** — payment processing (Production). [Stripe Privacy Policy](https://stripe.com/privacy)
- **Hosting providers** — infrastructure only (data processors under DPA)
- **Law enforcement** — only when legally compelled by a valid court order

---

## 5. International Transfers

Your data may be stored or processed in the European Union or the United States. Where applicable, we rely on Standard Contractual Clauses (SCCs) or other approved transfer mechanisms under GDPR Chapter V.

---

## 6. Your Rights

Depending on your location, you may have the following rights:

### GDPR Rights (EU/UK residents)
- **Access:** Request a copy of your personal data (`GET /v1/me`)
- **Deletion:** Request deletion of your account and all associated data (`DELETE /v1/me`)
- **Rectification:** Correct inaccurate personal data
- **Restriction:** Restrict processing in certain circumstances
- **Portability:** Receive your data in a machine-readable format
- **Objection:** Object to legitimate-interest processing
- **Withdraw Consent:** Withdraw consent at any time (for consent-based processing)

### CCPA Rights (California residents)
- **Know:** Know what personal data we collect and how it is used
- **Delete:** Request deletion of your personal data
- **Opt-Out:** We do not sell personal data
- **Non-Discrimination:** We will not discriminate for exercising your rights

### How to Exercise Your Rights
- **In-app deletion:** Use the account deletion feature in the app (`DELETE /v1/me`)
- **Email:** privacy@anubisshield.vpn
- We will respond within **30 days** (GDPR) or **45 days** (CCPA)

---

## 7. Data Security

We implement the following controls:
- Passwords hashed using bcrypt (minimum 12 rounds)
- All communications encrypted via TLS 1.2+
- WireGuard tunnels use Curve25519 / ChaCha20-Poly1305
- Refresh tokens are single-use and hashed in the database
- Role-based access control for administrative functions
- Regular dependency vulnerability scanning

---

## 8. Children's Privacy

The Service is not directed to persons under 16. We do not knowingly collect personal data from children. If you believe a child has provided us data, contact us at privacy@anubisshield.vpn.

---

## 9. Data Retention

| Data Category | Retention Period |
|--------------|-----------------|
| Account data | Until account deletion request |
| Session records | 30 days |
| Invoices | 7 years (legal / accounting) |
| Security / audit logs | 30 days rolling |
| Beta feedback | Until beta phase closure |

Upon account deletion:
- All user data is deleted within **30 days** via cascading foreign key deletion
- Anonymised aggregate analytics may be retained indefinitely

---

## 10. Cookies and Tracking

The VPN mobile app does **not** use advertising cookies or third-party trackers.

The landing page (anubisshield.vpn) may use essential cookies only (session, CSRF). Analytics, if used, are privacy-preserving (no cross-site tracking).

---

## 11. Changes to This Policy

We will notify you of material changes by email or in-app notification at least **14 days** before the change takes effect. Continued use of the Service constitutes acceptance.

---

## 12. Contact Us

**Data Controller:**
AnubisShield VPN
Email: privacy@anubisshield.vpn

**Supervisory Authority:**
If you are in the EU and believe we have not addressed your concerns, you have the right to lodge a complaint with your local Data Protection Authority.
