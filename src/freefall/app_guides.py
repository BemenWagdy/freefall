"""Built-in guides for apps people use a lot: how the app is laid out and the
reliable way to do common things in it. A guide reaches the model while its
app is in front, or when the task names the app. Guides are Freefall's own
text, shipped with the code, and change no safety rule: sends, deletes and
the rest still go through the gate and the user's confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_GUIDE_CHARS = 2400


@dataclass(frozen=True)
class Guide:
    app: str
    names: tuple[str, ...]  # lowercase pieces of the app's name, any matches
    task_words: tuple[str, ...]  # lowercase words in a task that name the app
    lines: tuple[str, ...]


ZOHO_MAIL = Guide(
    app="Zoho Mail",
    names=("zoho mail",),
    task_words=("zoho",),
    lines=(
        "The app 'Zoho Mail - Desktop' (open \"Zoho Mail - Desktop\") shows the same interface as mail.zoho.com.",
        "Layout: a dark left rail switches apps (Mail, Calendar, ToDo, Notes, Contacts, Bookmarks); next to it the "
        "blue 'New Mail' button and the folder list (Inbox, Drafts, Templates, Snoozed, Sent, Spam, Trash, Archive, "
        "then the user's folders and Tags); then the message list; the open message reads on the right or below.",
        "Search: the search box at the top of the mail view; type and press Return. 'from:name', 'subject:word' "
        "and the filter options in the box narrow it. The '/' key also jumps to search.",
        "Write: click 'New Mail' (or press c). The compose window opens as a tab or pane: click To, type a name or "
        "address and pick the suggestion with Return; then Subject; then click into the body and type. Cc/Bcc are "
        "links at the right of the To row. Attach: the paperclip in the compose toolbar.",
        "Send: the blue 'Send' button at the bottom-left of the compose window. Sending needs the user's "
        "confirmation; when the user only asked to draft, leave it unsent (Zoho saves drafts by itself).",
        "Reply: open the message, then use the Reply, Reply all or Forward buttons in the bar above the message "
        "(r also replies). The reply opens below or in a compose tab with the recipients filled in.",
        "Organise: with a message open or selected, the toolbar above it has Archive, Move to (folder), Tag, "
        "Flag, Mark as read/unread, Delete, and More (…) for print, spam and rules. Hover a row in the list for "
        "quick actions. Select several with the checkboxes at the left of each row.",
        "Other shortcuts vary by account (Settings > Mail > Keyboard Shortcuts can change them or turn them off): "
        "use the buttons for anything but c, r and /.",
        "Zoho opens tabs inside the window for each compose or opened message: check which tab is active before "
        "typing, and close finished compose tabs with their x.",
        "Read what is on screen from the elements list or the screenshot; do not guess message content. "
        "Slow loads: wait for the list or message to appear instead of clicking again.",
    ),
)

GUIDES = (ZOHO_MAIL,)


def for_context(app: str | None, task: str = "") -> tuple[str, list[str]] | None:
    """The guide for the app in front, else for an app the task names."""
    name = (app or "").lower()
    words = set(task.lower().replace(",", " ").split())
    for g in GUIDES:
        if any(n in name for n in g.names) or any(w in words for w in g.task_words):
            out, size = [], 0
            for line in g.lines:
                size += len(line)
                if size > MAX_GUIDE_CHARS:
                    break
                out.append(line)
            return g.app, out
    return None
