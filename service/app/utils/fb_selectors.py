"""
Centralized DOM Selectors and URL helpers for mbasic.facebook.com
Designed for maximum resilience against internationalization (EN/PL) and mobile basic layouts.
"""

# Cookie Consent Selectors
COOKIE_SUBMIT_SELECTORS = [
    'input[type="submit"][value*="Zezwól na wszystkie"]',
    'input[type="submit"][value*="Accept all"]',
    'input[type="submit"][value*="Zaakceptuj"]',
    'input[type="submit"][value*="Zezwól"]',
    'input[type="submit"][value*="Allow all"]',
    'input[type="submit"][value*="Zezwól na opcjonalne"]',
    'input[type="submit"][value*="Tylko wymagane"]',
    'form[action*="/cookie/consent/"] input[type="submit"]',
    'form[action*="/cookie/"] input[type="submit"]',
    'button[data-cookiebanner="accept_button"]',
    'button[data-cookiebanner="accept_only_essential_button"]',
    'input[type="submit"]',
]

# Login & Checkpoint Indicators
LOGIN_INDICATORS = [
    'input[name="email"]',
    'input[name="pass"]',
    'form[action*="/login/"]',
    'input[value*="Log In"]',
    'input[value*="Zaloguj się"]',
]

# Message Compose Textarea Selectors
COMPOSER_SELECTORS = [
    'textarea[name="body"]',
    '#composerInput',
    'form[action*="/messages/send/"] textarea',
    'textarea',
]

# Message Send Button Selectors
SEND_BUTTON_SELECTORS = [
    'input[type="submit"][name="send"]',
    'form[action*="/messages/send/"] input[type="submit"]',
    'input[type="submit"][value="Wyślij"]',
    'input[type="submit"][value="Send"]',
    'input[type="submit"][value*="Wyślij"]',
    'input[type="submit"][value*="Send"]',
    'form[action*="/messages/send/"] button[type="submit"]',
]

def format_mbasic_thread_url(base_url: str, group_chat_id: str) -> str:
    """
    Normalizes thread ID and returns mbasic message read URL.
    Handles:
    - Pure numeric ID -> 'cid.g.{id}'
    - Existing 'cid.g.xxx' or 'cid.c.xxx'
    - Direct URLs
    """
    clean_id = group_chat_id.strip()
    if clean_id.startswith("http://") or clean_id.startswith("https://"):
        return clean_id

    # If it's a numeric ID or doesn't have prefix, prefix with cid.g. (group chat)
    if clean_id.isdigit():
        tid = f"cid.g.{clean_id}"
    elif clean_id.startswith("cid.") or clean_id.startswith("mid."):
        tid = clean_id
    else:
        tid = clean_id

    return f"{base_url.rstrip('/')}/messages/read/?tid={tid}"
