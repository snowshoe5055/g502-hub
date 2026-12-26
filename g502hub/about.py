"""Who made this, and where to find it. Shown on the About page."""

import sys

from . import __version__

APP_NAME = "G502 Hub"
TAGLINE = "An unofficial G HUB alternative for Logitech G502 mice, on Linux"
VERSION = __version__
WINDOWS = sys.platform == "win32"
# The Windows version has its own number; VERSION is the G502 Hub it is based on. Its updates don't come from the
# Linux app's releases, so it doesn't check for any until it has a home of its own.
WINDOWS_VERSION = "1.0"
DISPLAY_VERSION = f"for Windows {WINDOWS_VERSION} (based on {VERSION})" if WINDOWS else VERSION
if WINDOWS:
    TAGLINE = "An unofficial G HUB alternative for Logitech G502 mice, on Windows"
AUTHOR = "Ahmed Saad"

# Links on the About page; empty ones are hidden.
GITHUB = "Ahmedxsaad"   # GitHub username that hosts the g502-hub repository
REDDIT = ""   # Reddit username, without u/
DONATE = ""   # a Ko-fi, PayPal or GitHub Sponsors link
SITE = "https://g502hub.ahmedxsaad.me"      # the project website
AUTHOR_SITE = "https://ahmedxsaad.me"
LINKEDIN = "https://www.linkedin.com/in/ahmedsaad0/"

DISCLAIMER = ("An unofficial, independent project. Not affiliated with, endorsed or supported by "
              "Logitech. Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are trademarks of "
              "Logitech Europe S.A.; Counter-Strike 2, Dota 2 and Steam are trademarks of Valve "
              "Corporation. The mouse photo is Logitech's, downloaded from logitechg.com on first start.")

# Projects whose public code and notes on Logitech's HID++ protocol helped map the mouse
# (see docs/protocol.md for the exact references)
CREDITS = [
    ("libratbag", "https://github.com/libratbag/libratbag"),
    ("Solaar", "https://github.com/pwr-Solaar/Solaar"),
    ("cvuchener/hidpp", "https://github.com/cvuchener/hidpp"),
    ("OpenRGB", "https://gitlab.com/CalcProgrammer1/OpenRGB"),
    ("Linux hid-logitech-hidpp", "https://github.com/torvalds/linux"),
    *([("g502-hub-windows by mtaelp (first Windows port)", "https://github.com/mtaelp/g502-hub-windows")] if WINDOWS else []),
    ("pxmouse (Lua engine)", "https://github.com/Gianlz/pxmouse"),
]


def repo_url():
    return f"https://github.com/{GITHUB}/g502-hub" if GITHUB else ""


def links():
    """(label, url) for the About page, only the ones that are set."""
    out = [("Website", SITE)] if SITE else []
    if WINDOWS:  # bugs of this version aren't the original project's
        win = "https://github.com/snowshoe5055/g502-hub"
        out += [("Source code", win), ("Report a bug", win + "/issues"), ("Original project (Linux)", repo_url())]
    elif GITHUB:
        out += [("Source code", repo_url()), ("Report a bug", repo_url() + "/issues")]
    if REDDIT:
        out.append(("Reddit", f"https://www.reddit.com/user/{REDDIT}"))
    if DONATE:
        out.append(("Support the project", DONATE))
    return out


def author_links():
    """(label, url) for the person who made it."""
    return [(label, url) for label, url in (("ahmedxsaad.me", AUTHOR_SITE),
                                            (f"github.com/{GITHUB}", f"https://github.com/{GITHUB}" if GITHUB else ""),
                                            ("LinkedIn", LINKEDIN)) if url]
