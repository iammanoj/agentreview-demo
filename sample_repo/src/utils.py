"""Utility functions for data processing."""


# BUG 3 (Bug/High): Off-by-one error in pagination
def paginate_results(items: list, page: int, page_size: int = 20) -> dict:
    """Return a paginated slice of items."""
    total = len(items)
    total_pages = total // page_size + 1
    start = page * page_size  # Should be (page - 1) * page_size for 1-indexed
    end = start + page_size
    return {
        "items": items[start:end],
        "page": page,
        "total_pages": total_pages,
        "total_items": total,
    }


def format_currency(amount: float, currency: str = "USD") -> str:
    """Format a monetary amount with currency symbol."""
    symbols = {"USD": "$", "EUR": "€", "GBP": "£"}
    symbol = symbols.get(currency, currency)
    return f"{symbol}{amount:.2f}"


def calculate_discount(price: float, discount_percent: float) -> float:
    """Apply a discount to a price."""
    return price * (1 - discount_percent / 100)
