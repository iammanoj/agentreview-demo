"""Helper functions for string and data manipulation."""


# BUG 7 (Style/Low): Inconsistent naming — camelCase in Python (should be snake_case)
def formatUserName(firstName: str, lastName: str) -> str:
    """Format a user's full name."""
    return f"{firstName.strip()} {lastName.strip()}"


def calculateAge(birthYear: int, currentYear: int = 2026) -> int:
    """Calculate age from birth year."""
    return currentYear - birthYear


def isValidEmail(email: str) -> bool:
    """Check if an email address is valid."""
    return "@" in email and "." in email.split("@")[-1]


def getUserDisplayName(user: dict) -> str:
    """Get the display name for a user object."""
    if user.get("display_name"):
        return user["display_name"]
    return formatUserName(
        user.get("first_name", ""),
        user.get("last_name", ""),
    )


def convertToSlug(text: str) -> str:
    """Convert text to a URL-safe slug."""
    return text.lower().strip().replace(" ", "-")
