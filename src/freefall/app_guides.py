"""Built-in guides for apps people use a lot: how the app is laid out and the
reliable way to do common things in it. A guide reaches the model while its
app is in front, or when the task names the app. Guides are Freefall's own
text, shipped with the code, and change no safety rule: sends, deletes and
the rest still go through the gate and the user's confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_GUIDE_CHARS = 6000  # about 1,500 tokens, sent only while the app is in use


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
        # Layout
        "App: 'Zoho Mail - Desktop' (open \"Zoho Mail - Desktop\"), the same interface as mail.zoho.com.",
        "Layout: dark left rail (Mail, Calendar, ToDo, Notes, Contacts, Bookmarks); the blue 'New Mail' button "
        "and the folders (Inbox, Drafts, Templates, Snoozed, Sent, Outbox, Spam, Trash, Archive, the user's "
        "folders, Tags); the message list; the open message on the right or below. Opened messages and compose "
        "windows appear as tabs along the top: check which tab is active before typing.",
        "Search: the box at the top; type, press Return; 'from:', 'subject:' and the box's filters narrow it.",
        # Compose
        "New email: click 'New Mail' (or press c). Fields top to bottom: From (drop-down of the user's "
        "addresses), To, then Cc and Bcc (links at the right of the To row), Subject, then the body. In To, type "
        "a name or address and press Return on the suggestion; repeat for more. Click into the body before typing.",
        "Send: the blue 'Send' button at the TOP LEFT of the composer. Never send unless the user asked to; "
        "sending always needs the user's confirmation.",
        # Drafts
        "Draft only: write the email and do not click Send. Zoho keeps it in Drafts as you type; to finish, close "
        "the compose tab with its x and choose Save if Zoho asks. To continue a draft: Drafts folder, open it, "
        "edit, then Send or close again.",
        # Reply
        "Reply: open the message; the Reply, Reply all and Forward icons are in the bar above it (next to its "
        "drop-down menu); r also replies. The composer opens inline below the message, or in a new tab, as the "
        "user set it; recipients and subject are filled in. In the composer the mode can still be switched "
        "between Reply, Reply all and Forward. Type the reply ABOVE the quoted original.",
        "Reply with the original attachments: in the composer, More Options (the icon at the top) > Include "
        "attachments. Forward several emails: select them in the list, More Options > Forward Multiple Emails.",
        # Schedule
        "Schedule: when the email is ready, click 'Send Later' at the top of the composer, open the Schedule tab, "
        "pick a preset or a custom date and time, then 'Schedule and Send'. It waits in Outbox. Recurring: Send "
        "Later > Recurring tab, choose Daily/Weekly/Monthly/Yearly, every N, end (count, date or never), time "
        "zone, then Save. Both still need the user's confirmation, as a send does.",
        "Scheduled emails: Outbox folder. Opening one to edit removes its schedule and moves it to Drafts "
        "(schedule it again after); 'Send right now' sends it at once.",
        # Rich text
        "Rich text is the default editor. The formatting toolbar sits above the body: bold, italic, underline, "
        "strikethrough, font, size, text colour, highlight, alignment, bulleted and numbered lists, indent, line "
        "spacing, quote, remove formatting, format painter, and insert buttons for link, image, table, horizontal "
        "line, signature and HTML. To format: type the text, select it (drag, or shift+arrows), then click the "
        "toolbar button; cmd+b, cmd+i and cmd+u usually work too. For a list, click the list button and type "
        "one item per line (Return between items). Link: select the words, click the link icon, paste the URL, OK.",
        # HTML
        "HTML: in the composer's insert options choose HTML, paste or type the HTML code in the box that opens, "
        "then insert it; it shows rendered in the body. Never type HTML tags straight into the body: they would "
        "be sent as visible text.",
        "Plain text: the drop-down at the top right of the composer > Plain text, then confirm. It removes all "
        "formatting, images and tables, and switching back to Rich text does not restore them, so ask first.",
        # More
        "More Options (icon at the top of the composer): Priority (High/Medium/Low), Signature (Insert), "
        "Template (Insert), read receipt, encoding, tags. Templates can also be made from the Templates folder.",
        "Undo Send, when the user turned it on in Settings > Mail > Compose: right after Send a banner shows Undo "
        "for a few seconds; clicking Undo keeps the email unsent.",
        "Organise: with a message open or selected, the toolbar has Archive, Move to, Tag, Flag, Mark read or "
        "unread, Delete, and More actions. Select several with the checkboxes at the left of each row.",
        "Keys: c (new email), r (reply) and / (search) always work; others differ per account, so use the buttons.",
        "Read what is on screen (elements list or screenshot); never guess an email's content. On slow loads, "
        "wait for the list or message to appear instead of clicking again.",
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
