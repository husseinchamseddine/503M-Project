# Security development policy

This is a course-project scaffold, not production-ready software.

- Treat all web and service inputs as untrusted.
- Keep credentials, tokens, gateway signing keys, and passwords out of source control.
- Never use real card numbers. The simulator must eventually recognize the exact test card labels `TEST-APPROVE` and `TEST-DECLINE`.
- New endpoints must use central authorization once implemented; no route is exempt except explicitly permitted public actions.
- Include allowed **and** denied tests, plus tests for concurrent checkouts and replayed requests.
- Use SQLAlchemy parameterization, safe output rendering, secure authentication and CSRF protection as appropriate to the chosen session strategy.
- Do not claim security completeness until live adversarial scenarios are exercised.
