# Security and limitations

- Fictional fixed incidents only. No uploads, user-entered commands, real monitoring integrations, credentials, customer information, or infrastructure mutation.
- Model output is untrusted. Only five known tool names with empty JSON arguments are accepted. Duplicate, malformed and unknown calls trigger local fallback. The LLM never selects or executes recovery actions.
- All evidence checks are mandatory; a hypothesis requires corroborating signals. Ambiguous and unsupported cases only recommend escalation.
- User consent is required before sending the fictional service name and symptom to Groq. No diagnostic logs are sent. Provider errors use generic messages; secrets are not included in reports.
- One attempt per investigation, no retries; bounded model completion, timeout and response size; process-local rolling admission control. No guarantee of unlimited free AI or availability.
- Public Streamlit uses per-session state with no database. Reports are downloadable; reset removes report and decision from that session. There is no long-term incident retention.
- Private API uses a bounded in-memory store (64 investigations, 30-minute expiry), cryptographically random review tokens, constant-time verification and single-use decision state. It is not designed for public network exposure.
- Review approves a dry run or escalation only, not actual recovery. Real deployments would need hardened authentication, authorization, tenant isolation, input validation, integrations, independent evaluation, persistent audit logs, and capacity controls.
