"""The default registry: every tool the agent can call."""

from tools.registry import CONFIRM, ToolRegistry
from tools.executor import ActionExecutor

from tools import (
    agenda,
    apps,
    browser,
    browser_control,
    card,
    clipboard,
    clock,
    companion,
    desktop,
    files,
    media,
    messaging,
    image_gen,
    mail,
    reverse_engineer,
    screen_agent,
    screen_area,
    screen_reader,
    screen_watch,
    screenshot,
    shell,
    timer,
    typing,
    power,
    windows,
)


OBJECT = "object"


def _schema(properties, required=None):

    return {
        "type": OBJECT,
        "properties": properties,
        "required": required or [],
    }


def build_registry():

    registry = ToolRegistry()

    # -----------------------------
    # Files (sandboxed)
    # -----------------------------

    registry.register(
        "list_files",
        files.list_files,
        description="List files and folders inside the JARVIS workspace.",
        schema=_schema(
            {
                "path": {
                    "type": "string",
                    "description": "Folder relative to the workspace root.",
                },
                "limit": {"type": "integer", "description": "Max entries."},
            },
        ),
        category="files",
        examples=["list files in backend", "what's in the workspace"],
    )

    registry.register(
        "read_file",
        files.read_file,
        description="Read a UTF-8 text file from inside the workspace.",
        schema=_schema(
            {
                "path": {"type": "string", "description": "File path."},
                "max_chars": {"type": "integer", "description": "Max characters."},
            },
            ["path"],
        ),
        category="files",
        examples=["read backend/main.py"],
    )

    registry.register(
        "write_file",
        files.write_file,
        description="Create or overwrite a text file inside the workspace.",
        schema=_schema(
            {
                "path": {"type": "string", "description": "File path."},
                "content": {"type": "string", "description": "Full file content."},
                "append": {"type": "boolean", "description": "Append instead of overwrite."},
            },
            ["path", "content"],
        ),
        permission=CONFIRM,
        category="files",
        examples=["write notes.txt with my plan"],
    )

    # -----------------------------
    # Shell
    # -----------------------------

    registry.register(
        "run_command",
        shell.run_command,
        description=(
            "Run one allowlisted shell command in the workspace and return its "
            "output. Destructive commands are refused."
        ),
        schema=_schema(
            {
                "command": {"type": "string", "description": "Command to run."},
                "timeout": {"type": "integer", "description": "Seconds, max 30."},
            },
            ["command"],
        ),
        permission=CONFIRM,
        category="shell",
        examples=["run git status", "run python --version"],
    )

    # -----------------------------
    # Clipboard
    # -----------------------------

    registry.register(
        "get_clipboard",
        clipboard.get_clipboard,
        description="Read the current clipboard text.",
        schema=_schema({}),
        category="clipboard",
        examples=["what's in my clipboard"],
    )

    registry.register(
        "set_clipboard",
        clipboard.set_clipboard,
        description="Replace the clipboard contents with text.",
        schema=_schema(
            {"text": {"type": "string", "description": "Text to copy."}},
            ["text"],
        ),
        category="clipboard",
        examples=["copy my email address"],
    )

    # -----------------------------
    # Screen
    # -----------------------------

    registry.register(
        "screenshot",
        screenshot.capture_screen,
        description=(
            "Capture the primary screen to a PNG file and return its path. Only"
            " when the user asks for a screenshot themselves; never take one"
            " on your own."
        ),
        schema=_schema(
            {"label": {"type": "string", "description": "Optional short label."}},
        ),
        permission=CONFIRM,
        category="screen",
        examples=["take a screenshot"],
    )

    registry.register(
        "read_screen",
        screen_reader.read_screen,
        description=(
            "Look at the user screen and explain it. Only when the user asks to"
            " summarise or explain an open page, article or window; never look"
            " at the screen on your own."
        ),
        schema=_schema(
            {
                "question": {
                    "type": "string",
                    "description": "What the user wants to know about the screen.",
                },
            },
        ),
        permission=CONFIRM,
        category="screen",
        examples=["summarize this page", "screen dekho kya hai"],
    )

    registry.register(
        "screen_task",
        screen_agent.run_task,
        description=(
            "Take control of the screen for one small goal: look, point at the"
            " target, click, type and check the result, narrating each step."
        ),
        schema=_schema(
            {
                "goal": {
                    "type": "string",
                    "description": "What to do on screen, in the user's words.",
                },
                "guided": {
                    "type": "boolean",
                    "description": (
                        "True to only point at each step and wait for the user's"
                        " own click, instead of clicking for them."
                    ),
                },
            },
            ["goal"],
        ),
        permission=CONFIRM,
        category="screen",
        examples=["search python on this page", "dikhao kaise export karte hain"],
    )

    registry.register(
        "ask_area",
        screen_area.ask_area,
        description=(
            "Ask about one part of the screen: the user drags a box, then the"
            " vision model explains just that area."
        ),
        schema=_schema(
            {
                "question": {
                    "type": "string",
                    "description": "What to know about the selected area.",
                },
            },
        ),
        permission=CONFIRM,
        category="screen",
        examples=["yeh area samjhao", "explain this part"],
    )

    registry.register(
        "show_card",
        card.show_card,
        description=(
            "Show a small always-on-top answer card beside what the user is"
            " reading, with a title and short text."
        ),
        schema=_schema(
            {
                "title": {"type": "string", "description": "Card heading."},
                "text": {"type": "string", "description": "Card body."},
                "seconds": {
                    "type": "integer",
                    "description": "How long the card stays, in seconds.",
                },
            },
            ["text"],
        ),
        category="screen",
        examples=["card me dikhao"],
    )

    registry.register(
        "companion_start",
        companion.start,
        description=(
            "Turn on push-to-talk: hold Ctrl+Alt in any app and speak, Ctrl+Shift+A"
            " asks about a dragged screen area. It listens and reads the screen,"
            " so ask the user first."
        ),
        permission=CONFIRM,
        category="screen",
        examples=["push to talk on karo"],
    )

    registry.register(
        "companion_stop",
        companion.stop,
        description="Turn push-to-talk off.",
        category="screen",
        examples=["push to talk band karo"],
    )

    registry.register(
        "companion_status",
        companion.status,
        description="Report whether push-to-talk is running.",
        category="screen",
        examples=["push to talk status"],
    )

    registry.register(
        "screen_watch_start",
        screen_watch.start,
        description=(
            "Keep watching the screen in the background: explain new pages and"
            " anything the user points at with the cursor. It reads the screen"
            " constantly, so only after the user agrees."
        ),
        permission=CONFIRM,
        category="screen",
        examples=["watch my screen"],
    )

    registry.register(
        "screen_watch_stop",
        screen_watch.stop,
        description="Stop watching the screen.",
        category="screen",
        examples=["stop watching my screen"],
    )

    registry.register(
        "screen_watch_status",
        screen_watch.status,
        description="Report whether the screen watcher is running.",
        category="screen",
        examples=["is screen watch on"],
    )

    registry.register(
        "type_here",
        typing.type_here,
        description=(
            "Type the given text into whichever window has focus, for dictation."
        ),
        schema=_schema(
            {
                "text": {
                    "type": "string",
                    "description": "Exactly what should be typed.",
                },
            },
            ["text"],
        ),
        category="desktop",
        examples=["write hello here"],
    )

    # -----------------------------
    # Reverse engineering (REA)
    # -----------------------------

    registry.register(
        "reverse_engineer",
        reverse_engineer.reverse_engineer,
        description=(
            "Reverse engineer a website URL: capture its bundles and report chunks,"
            " routes, endpoints and source maps. Also reads one local file."
        ),
        schema=_schema(
            {
                "target": {
                    "type": "string",
                    "description": "Website URL, domain, or a local file path.",
                },
            },
            ["target"],
        ),
        category="analysis",
        examples=["reverse engineer https://www.igloo.inc/"],
    )

    # -----------------------------
    # Email (the user's own mailbox)
    # -----------------------------

    registry.register(
        "send_email",
        mail.send_email,
        description=(
            "Send a plain-text email from the user's mailbox. Ask before using"
            " it; nothing is sent without their approval."
        ),
        schema=_schema(
            {
                "to": {"type": "string", "description": "Recipient address."},
                "subject": {"type": "string", "description": "Subject line."},
                "body": {"type": "string", "description": "Message text."},
                "cc": {"type": "string", "description": "Optional cc address."},
            },
            ["to", "body"],
        ),
        permission=CONFIRM,
        category="email",
        examples=["mail mom about dinner", "email the report to my teacher"],
    )

    registry.register(
        "read_inbox",
        mail.read_inbox,
        description=(
            "List the newest emails in the inbox: sender, subject and date. Only"
            " when the user asks what is in their mail."
        ),
        schema=_schema(
            {
                "limit": {"type": "integer", "description": "How many, max 25."},
                "unread_only": {"type": "boolean", "description": "Only unread mail."},
            },
        ),
        permission=CONFIRM,
        category="email",
        examples=["any new mail", "check my inbox"],
    )

    # -----------------------------
    # Calendar (standard .ics files)
    # -----------------------------

    registry.register(
        "add_event",
        agenda.add_event,
        description=(
            "Add a calendar event and save it as an .ics file the user can open"
            " in any calendar app."
        ),
        schema=_schema(
            {
                "title": {"type": "string", "description": "Event title."},
                "when": {
                    "type": "string",
                    "description": "Like \"tomorrow at 9\" or \"in 2 hours\".",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "How long, default 60.",
                },
                "location": {"type": "string", "description": "Optional place."},
            },
            ["title", "when"],
        ),
        category="calendar",
        examples=["add a meeting tomorrow at 9", "calendar me dentist 5 baje"],
    )

    registry.register(
        "list_events",
        agenda.list_events,
        description="Show the upcoming calendar events.",
        schema=_schema(
            {"days": {"type": "integer", "description": "Look ahead this many days."}},
        ),
        category="calendar",
        examples=["what's on my calendar this week"],
    )

    # -----------------------------
    # Images (OpenRouter)
    # -----------------------------

    registry.register(
        "generate_image",
        image_gen.generate_image,
        description="Draw a picture from a text description and save the PNG.",
        schema=_schema(
            {
                "prompt": {
                    "type": "string",
                    "description": "What the picture should show.",
                },
                "model": {"type": "string", "description": "Optional model id."},
            },
            ["prompt"],
        ),
        category="images",
        examples=["generate an image of a sunset over mountains"],
    )

    # -----------------------------
    # Windows
    # -----------------------------

    registry.register(
        "list_windows",
        windows.list_windows,
        description="List open windows with their titles.",
        schema=_schema({"limit": {"type": "integer"}}),
        category="windows",
        examples=["which windows are open"],
    )

    registry.register(
        "focus_window",
        windows.focus_window,
        description="Bring an open window to the foreground by (partial) title.",
        schema=_schema(
            {"title": {"type": "string", "description": "Window title or part of it."}},
            ["title"],
        ),
        category="windows",
        examples=["focus chrome"],
    )

    registry.register(
        "minimize_window",
        windows.minimize_window,
        description="Minimize an open window by (partial) title.",
        schema=_schema(
            {"title": {"type": "string", "description": "Window title or part of it."}},
            ["title"],
        ),
        category="windows",
        examples=["minimize notepad"],
    )

    registry.register(
        "minimize_all",
        windows.minimize_all,
        description="Minimize every window (show the desktop).",
        schema=_schema({}),
        category="windows",
        examples=["show my desktop"],
    )

    # -----------------------------
    # Media
    # -----------------------------

    registry.register(
        "media_control",
        media.control,
        description="Play/pause, skip tracks, mute or change the volume.",
        schema=_schema(
            {
                "action": {
                    "type": "string",
                    "enum": [
                        "play_pause", "next", "previous", "stop",
                        "mute", "volume_up", "volume_down",
                    ],
                },
                "steps": {
                    "type": "integer",
                    "description": "How many volume steps (default 1).",
                },
            },
            ["action"],
        ),
        category="media",
        examples=["pause the music", "volume up"],
    )

    # -----------------------------
    # Timers
    # -----------------------------

    registry.register(
        "set_timer",
        lambda seconds, label="": timer.TIMERS.set(seconds, label),
        description="Set a timer that beeps when it finishes.",
        schema=_schema(
            {
                "seconds": {"type": "integer", "description": "Duration in seconds."},
                "label": {"type": "string", "description": "What it is for."},
            },
            ["seconds"],
        ),
        category="timer",
        examples=["set a timer for 5 minutes", "remind me in 10 minutes"],
    )

    registry.register(
        "list_timers",
        timer.TIMERS.list,
        description="List the timers that are still running.",
        schema=_schema({}),
        category="timer",
        examples=["which timers are running"],
    )

    registry.register(
        "cancel_timer",
        lambda timer_id="": timer.TIMERS.cancel(timer_id),
        description="Cancel a running timer (the newest one when no id is given).",
        schema=_schema({"timer_id": {"type": "string"}}),
        category="timer",
        examples=["cancel the timer"],
    )

    # -----------------------------
    # Browser control
    # -----------------------------

    registry.register(
        "browser_control",
        browser_control.control,
        description=(
            "Control the running browser: open a new tab or window, close a tab "
            "by its position, reopen, switch tabs or reload."
        ),
        schema=_schema(
            {
                "action": {
                    "type": "string",
                    "enum": list(browser_control.ACTIONS),
                },
                "index": {
                    "type": "integer",
                    "description": "Tab position 1-8, or 9 for the last tab.",
                },
                "browser": {
                    "type": "string",
                    "description": "chrome, edge or firefox.",
                },
            },
            ["action"],
        ),
        category="browser",
        examples=["open new tab", "open new window", "close the 2nd tab"],
    )

    # -----------------------------
    # Volume
    # -----------------------------

    registry.register(
        "set_volume",
        media.set_volume,
        description="Set the system volume to an exact percentage (0-100).",
        schema=_schema(
            {"percent": {"type": "integer", "description": "Target volume 0-100."}},
            ["percent"],
        ),
        category="media",
        examples=["volume up to 85", "volume down to 10"],
    )

    registry.register(
        "get_volume",
        media.get_volume,
        description="Report the current system volume percentage.",
        schema=_schema({}),
        category="media",
        examples=["what is the volume"],
    )

    # -----------------------------
    # Local clock
    # -----------------------------

    registry.register(
        "get_datetime",
        clock.get_datetime,
        description=(
            "Read the machine clock: date, day, month, year, week, "
            "time or timezone. Works offline."
        ),
        schema=_schema(
            {
                "part": {
                    "type": "string",
                    "enum": [
                        "now", "date", "time", "weekday", "day",
                        "month", "year", "week", "timezone", "iso",
                    ],
                }
            },
        ),
        category="clock",
        examples=["what is the current month", "what day is it"],
    )

    # -----------------------------
    # Folders, files and system apps
    # -----------------------------

    registry.register(
        "open_path",
        desktop.open_path,
        description=(
            "Open a folder or file with the default Windows program. "
            "Accepts downloads/desktop/documents and full paths."
        ),
        schema=_schema(
            {"path": {"type": "string", "description": "Folder or file."}},
            ["path"],
        ),
        category="desktop",
        examples=["open downloads folder", "open backend/main.py"],
    )

    registry.register(
        "open_special",
        desktop.open_special,
        description=(
            "Open a built-in Windows app such as alarm, clock, "
            "settings, calculator, camera, photos or store."
        ),
        schema=_schema(
            {"app": {"type": "string", "description": "App name."}},
            ["app"],
        ),
        category="desktop",
        examples=["open the alarm app", "open windows settings"],
    )

    registry.register(
        "open_site",
        browser.open_site,
        description=(
            "Open a well-known site by short name, like youtube, gmail, "
            "github or chatgpt."
        ),
        schema=_schema(
            {"name": {"type": "string", "description": "Site name."}},
            ["name"],
        ),
        category="web",
        examples=["visit youtube", "open gmail"],
    )

    registry.register(
        "search_site",
        browser.search_site,
        description="Search on a specific site, such as YouTube or Google.",
        schema=_schema(
            {
                "query": {"type": "string", "description": "What to search."},
                "site": {"type": "string", "description": "youtube, google, ..."},
            },
            ["query"],
        ),
        category="web",
        examples=["search free fire in youtube"],
    )

    from tools import web_commands

    registry.register(
        "web_command",
        web_commands.run,
        description=(
            "Open a site, search it, and play the first result (YouTube, "
            "Spotify) in one command. Also continues the last search with "
            "action=play_first."
        ),
        schema=_schema(
            {
                "action": {
                    "type": "string",
                    "enum": ["search", "play_first"],
                    "description": "search or play_first.",
                },
                "site": {"type": "string", "description": "Site name or domain."},
                "query": {"type": "string", "description": "What to search."},
                "play": {"type": "boolean", "description": "Play the first result."},
            },
        ),
        category="web",
        examples=[
            "open youtube and search freefire live",
            "open spotify search blue eye and play it",
        ],
    )

    # -----------------------------
    # Applications
    # -----------------------------

    registry.register(
        "open_app",
        apps.open_app,
        description=(
            "Open a desktop or Store app by name. Brings back the window when "
            "the app is already running but minimized."
        ),
        schema=_schema(
            {"app_name": {"type": "string", "description": "App name."}},
            ["app_name"],
        ),
        category="desktop",
        examples=["open chrome", "open whatsapp", "open telegram"],
    )

    registry.register(
        "send_message",
        messaging.send_message,
        description=(
            "Send a message to a contact on a chat app: whatsapp, telegram, "
            "instagram, messenger, facebook, discord, slack, linkedin, x, reddit, "
            "sms or email. Anything else opens its website and finds the chat there. "
            "Opens the chat, types the text and reports the chat name it matched "
            "and the draft; it does NOT send until confirm_send is called. Ask the "
            "user for any content you do not have (what the party is for, the date, "
            "the place) before drafting, and never invent those details."
        ),
        schema=_schema(
            {
                "platform": {"type": "string", "description": "whatsapp, telegram, instagram, ..."},
                "contact": {"type": "string", "description": "Chat or contact name."},
                "text": {"type": "string", "description": "What the message should say."},
                "confirm": {"type": "boolean", "description": "Press send. Default false."},
            },
            ["platform", "contact", "text"],
        ),
        category="desktop",
        examples=[
            "message hey to mumma on whatsapp",
            "send hi to rahul on telegram",
        ],
    )

    registry.register(
        "confirm_send",
        messaging.confirm_send,
        description=(
            "Press send on the message that is waiting in the chat, after the user "
            "has seen the draft and said to send it."
        ),
        schema=_schema({}),
        category="desktop",
        examples=["send it", "haan bhej do"],
    )

    registry.register(
        "cancel_send",
        messaging.cancel_send,
        description="Clear the drafted message out of the chat without sending it.",
        schema=_schema({}),
        category="desktop",
        examples=["cancel message", "mat bhejo"],
    )

    registry.register(
        "close_app",
        apps.close_app,
        description="Close one running application.",
        schema=_schema(
            {"app_name": {"type": "string", "description": "App name."}},
            ["app_name"],
        ),
        category="desktop",
        examples=["close chrome"],
    )

    registry.register(
        "close_all_windows",
        apps.close_all_apps,
        description="Close every open window at once, from one command.",
        schema=_schema({}),
        permission=CONFIRM,
        category="desktop",
        examples=["close all apps"],
    )

    # -----------------------------
    # Reminders + notifications
    # -----------------------------

    def _scheduler():

        from reminders.scheduler import SCHEDULER

        return SCHEDULER

    registry.register(
        "set_reminder",
        lambda text, when="", seconds=None: _scheduler().add(
            text, when, seconds
        ),
        description=(
            "Set a reminder or alarm; it fires a Windows toast. "
            "Use when=\"in 10 minutes\" or when=\"at 7:30 am\"."
        ),
        schema=_schema(
            {
                "text": {"type": "string", "description": "What to remind."},
                "when": {"type": "string", "description": "When it fires."},
                "seconds": {"type": "integer", "description": "Seconds from now."},
            },
            ["text"],
        ),
        category="reminder",
        examples=["remind me to drink water in 20 minutes"],
    )

    registry.register(
        "list_reminders",
        lambda: {"success": True, "reminders": _scheduler().list()},
        description="List the reminders that are still waiting.",
        schema=_schema({}),
        category="reminder",
        examples=["which reminders do I have"],
    )

    registry.register(
        "cancel_reminder",
        lambda reminder_id="": _scheduler().cancel(reminder_id),
        description="Cancel one reminder, or the newest when no id is given.",
        schema=_schema({"reminder_id": {"type": "string"}}),
        category="reminder",
        examples=["cancel my reminder"],
    )

    registry.register(
        "notify",
        lambda title="JARVIS", message="", app="JARVIS": _toast(
            title, message, app
        ),
        description="Show a Windows toast notification.",
        schema=_schema(
            {
                "title": {"type": "string"},
                "message": {"type": "string"},
                "app": {"type": "string"},
            },
            ["message"],
        ),
        category="notification",
        examples=["notify me that the build finished"],
    )

    # -----------------------------
    # Web
    # -----------------------------

    registry.register(
        "open_website",
        browser.open_website,
        description="Open a website in the default browser.",
        schema=_schema({"url": {"type": "string"}}, ["url"]),
        category="web",
        examples=["open youtube.com"],
    )

    registry.register(
        "search_web",
        browser.google_search,
        description="Search Google in the default browser.",
        schema=_schema({"query": {"type": "string"}}, ["query"]),
        category="web",
        examples=["search for python decorators"],
    )

    from web_research import research_agent

    registry.register(
        "web_research",
        research_agent.research,
        description=(
            "Research the live web: search current facts, read the best pages "
            "and return numbered sources to cite."
        ),
        schema=_schema(
            {"query": {"type": "string", "description": "What to research."}},
            ["query"],
        ),
        category="web",
        examples=["latest news about ISRO", "compare the newest iPhone prices"],
    )

    # -----------------------------
    # Lock / power
    # -----------------------------

    registry.register(
        "lock_screen",
        power.lock_screen,
        description="Lock the Windows session.",
        schema=_schema({}),
        category="power",
        examples=["lock the screen"],
    )

    registry.register(
        "power_action",
        power.power_action,
        description="Lock, sleep, sign out, shut down or restart this computer.",
        schema=_schema(
            {
                "action": {
                    "type": "string",
                    "enum": ["lock", "sleep", "signout", "shutdown", "restart"],
                }
            },
            ["action"],
        ),
        permission=CONFIRM,
        category="power",
        examples=["shut down the computer", "restart"],
    )

    return registry


REGISTRY = build_registry()

EXECUTOR = ActionExecutor(REGISTRY)


def _toast(title, message, app="JARVIS"):

    from notify.toast import notify

    return notify(title, message, app)
