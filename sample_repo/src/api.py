"""API configuration and client setup."""

import requests

# BUG 2 (Security/Critical): Hardcoded API key in source code
API_KEY = "sk-live-abc123def456ghi789jkl012mno345pqr678"
API_BASE_URL = "https://api.paymentprocessor.com/v2"


def make_api_request(endpoint: str, data: dict) -> dict:
    """Make an authenticated API request."""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    response = requests.post(
        f"{API_BASE_URL}/{endpoint}",
        json=data,
        headers=headers,
        timeout=30,
    )
    return response.json()


def process_payment(amount: float, currency: str, card_token: str) -> dict:
    """Process a payment through the API."""
    return make_api_request("charges", {
        "amount": int(amount * 100),
        "currency": currency,
        "source": card_token,
    })


def get_balance() -> dict:
    """Get the current account balance."""
    return make_api_request("balance", {})
