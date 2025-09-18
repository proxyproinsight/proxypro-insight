def get_reputation(ip: str) -> dict:
    return {
        "IPQS": {"fraud_score": 0, "tor": False},
        "AbuseIPDB": {"abuseConfidenceScore": 0}
    }
