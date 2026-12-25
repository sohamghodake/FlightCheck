"""FC-SEC-002 good: a token limit is a number, not a credential (ADR-042)."""

RETRY_TOKEN_LIMIT = 5000


def report_retry(token_count):
    print(f"Retrying with {RETRY_TOKEN_LIMIT} tokens instead of {token_count}")
