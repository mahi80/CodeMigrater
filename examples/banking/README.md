# Synthetic banking application fixture

This small fixture is intentionally synthetic. It demonstrates source discovery and graph provenance; it is not a production banking design.

- `api/main.py` imports the payment service.
- `services/payment.py` imports account and customer modules.
- The architecture policy example can flag an explicitly forbidden external dependency prefix.
