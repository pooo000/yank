#!/usr/bin/env python3
# yank - when a watched app's unread badge goes up, drag that app to the front.
import os
import re
import subprocess
import sys
import time

CONFIG = os.path.expanduser("~/.yank")
GRACE = 30
# --now with no app yanks whichever terminal the caller is running in, so one
# hook line works from any of them.
TERMS = {"Apple_Terminal": "com.apple.Terminal", "iTerm.app": "com.googlecode.iterm2",
         "ghostty": "com.mitchellh.ghostty", "vscode": "com.microsoft.VSCode",
         "WarpTerminal": "dev.warp.Warp-Stable", "WezTerm": "com.github.wez.wezterm",
         "Hyper": "co.zeit.hyper", "kitty": "net.kovidgoyal.kitty"}

MAC_HEAD = re.compile(r'^\s*\d+\)\s+"(.*?)"\s+ASN:')
MAC_BID = re.compile(r'bundleID="([^"]*)"')
MAC_TYPE = re.compile(r'\btype="([^"]*)"')
BLOCK_BID = re.compile(r'"CFBundleIdentifier"="([^"]*)"')
BLOCK_LABEL = re.compile(r'"StatusLabel"=\{[^}]*?"label"="([^"]*)"')
BLOCK_LAUNCH = re.compile(r'"LSLaunchTime"=\D*(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)')
BADGE_NUM = re.compile(r"^(\d[\d,]*)\+?$")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def describe(count):
    return "not running or unreadable" if count is None else count


def mac_apps():
    # lsappinfo list is record-based: a numbered header line opens an entry,
    # the lines under it carry its bundle id and type.
    apps = []
    for line in run(["/usr/bin/lsappinfo", "list"]).stdout.splitlines():
        head = MAC_HEAD.match(line)
        if head:
            apps.append([head.group(1), "", ""])
        elif apps:
            bid = MAC_BID.search(line)
            if bid:
                apps[-1][1] = bid.group(1)
            kind = MAC_TYPE.search(line)
            if kind:
                apps[-1][2] = kind.group(1)
    return [a for a in apps if a[1]]


def mac_badges(ids):
    # One subprocess for every app. Blocks come back in lsappinfo's own order and a
    # closed app emits none, so key each block by the bundle id inside it.
    counts, labelled = {}, set()
    settled = time.time() - GRACE
    for block in run(["/usr/bin/lsappinfo", "-all", "info"] + ids).stdout.split("\n---"):
        found = BLOCK_BID.search(block)
        if not found:
            continue
        # An app gets a full block within 10 ms of launch but sets its badge much later,
        # so a just-launched app is left out: unreadable, which holds the old baseline.
        # Reading it as 0 would make its pre-existing unreads look like a rise.
        when = BLOCK_LAUNCH.search(block)
        if when and time.mktime(time.strptime(when.group(1), "%Y/%m/%d %H:%M:%S")) > settled:
            continue
        label = BLOCK_LABEL.search(block)
        number = BADGE_NUM.match(label.group(1)) if label else None
        # A label of "", a bullet or anything that is not a plain count means "unread,
        # no number worth showing" and is a real 0. "99+" is 99.
        count = int(number.group(1).replace(",", "")) if number else 0
        counts[found.group(1)] = max(count, counts.get(found.group(1), 0))
        if '"StatusLabel"=' in block:
            labelled.add(found.group(1))
    return counts, labelled


def mac_read(names):
    # Re-resolved every poll, so an app launched later becomes watched for free.
    apps = mac_apps()
    chosen = {}
    for name in names:
        want = name.lower()
        hits = [a for a in apps if want in (a[0].lower(), a[1].lower())]
        front = [a for a in hits if a[2] == "Foreground"]
        hits = front or hits
        if len(set(a[1] for a in hits)) == 1:
            chosen[name] = hits[0][1]
    badges = mac_badges(sorted(set(chosen.values())))[0]
    counts = dict((n, badges.get(chosen[n]) if n in chosen else None) for n in names)
    return counts, chosen


def mac_list():
    apps = mac_apps()
    counts, labelled = mac_badges(sorted(set(a[1] for a in apps)))
    for name, bid, kind in apps:
        if kind == "Foreground" or bid in labelled:
            print("%5s  %-26s %s" % (counts.get(bid, "?"), name, bid))
    print("\nPut a name, or the bundle id if two rows share a name, in %s, one per line."
          % CONFIG)


def mac_all():
    apps = mac_apps()
    labelled = mac_badges(sorted(set(a[1] for a in apps)))[1]
    return sorted(set(a[1] for a in apps if a[2] == "Foreground" or a[1] in labelled))


def mac_focus(bid):
    run(["/usr/bin/open", "-b", bid])


def config_names():
    # Keyed by lowercased name: the same app written twice would otherwise be watched
    # twice and yank twice for one message.
    names = {}
    if os.path.isfile(CONFIG):
        for line in open(CONFIG, encoding="utf-8-sig"):
            line = line.split("#", 1)[0].strip()
            if line:
                names.setdefault(line.lower(), line)
    if not names:
        sys.exit("yank: put one app name per line in %s, then run it again. Run "
                 "`python3 yank.py --list` to see your running apps." % CONFIG)
    return list(names.values())


def main():
    if sys.platform != "darwin":
        sys.exit("yank: macOS only. It reads badges from lsappinfo, which no other OS has.")
    if "--list" in sys.argv:
        mac_list()
        return
    if "--now" in sys.argv:
        # For tools that know when they need you, instead of being polled: Claude Code
        # and Codex hooks call this and the yank happens at once.
        rest = sys.argv[sys.argv.index("--now") + 1:]
        app = rest[0] if rest else TERMS.get(os.environ.get("TERM_PROGRAM", ""))
        if not app:
            sys.exit("yank: --now needs an app name, or a TERM_PROGRAM it knows.")
        mac_focus(mac_read([app])[1].get(app, app))
        return
    everything = "--all" in sys.argv
    watch = mac_all() if everything else config_names()
    last = mac_read(watch)[0]
    if "--probe" in sys.argv:
        for name in watch:
            print("%s: %s" % (name, describe(last[name])))
        return
    print("yank: watching " + ", ".join("%s (%s)" % (n, describe(last[n])) for n in watch)
          + ". ctrl-c to stop.", flush=True)
    while True:
        time.sleep(2)
        if everything:
            watch = mac_all()
        counts, keys = mac_read(watch)
        for name in watch:
            count = counts[name]
            if count is None:
                continue
            # No baseline yet means the app was down or unreadable last poll. Adopt its
            # count quietly: whatever is in the badge now was there before we looked.
            if last.get(name) is not None and count > last[name]:
                print("yank: %s %s -> %s" % (name, last[name], count), flush=True)
                mac_focus(keys[name])
            last[name] = count


try:
    main()
except KeyboardInterrupt:
    print()
