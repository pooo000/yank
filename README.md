# yank

Watches the unread badge on the apps you choose. When one goes up, it drags that app
to the front of your screen, whatever you were doing. A notification you cannot ignore.

One file, Python 3, standard library only. No app APIs, no tokens, no logins, no pip.

**macOS only.** It reads badges from `lsappinfo`, which no other OS has. Every number
below was read off a real machine.

## Run it

```
python3 yank.py
```

Leave the terminal open. Stop it with ctrl-c.

## Pick your apps first

yank does not guess app names. Ask it what is running:

```
python3 yank.py --list
```

That prints every app that has a badge, or could have one, with its live count and its
bundle id:

```
    0  Claude                     com.anthropic.claudefordesktop
    0  Google Chrome              com.google.Chrome
    1  Slack                      com.tinyspeck.slackmacgap
 4241  Microsoft Outlook          com.microsoft.Outlook
    1  Microsoft Teams            com.microsoft.teams2
    0  Discord                    com.hnc.Discord
    0  OneDrive                   com.microsoft.OneDrive
```

Then put the ones you want in `~/.yank`, one per line:

```
# ~/.yank
Slack
Microsoft Teams
Discord          # anything after a # is ignored
```

Blank lines and `#` comments are skipped, whether the `#` starts the line or follows a
name. Names are case-insensitive, so `slack` finds `Slack`, and writing the same app
twice watches it once. You can write a bundle id instead of a name, and you have to if
two rows in `--list` share a name - Chrome, Siri and a few others run a helper process
with the same display name, and a name that matches two apps reads as unreadable rather
than guessing.

Check it read what you expect:

```
python3 yank.py --probe
```

```
slack: 1
Microsoft Teams: 1
com.hnc.Discord: 0
Microsoft Outlook: 4241
NotAnApp: not running or unreadable
```

Open one DM so you have exactly one unread, run `--probe`, and confirm the number
matches the red badge on the icon. If it says `0` while the badge shows a number, stop
and fix that before trusting the tool. `not running or unreadable` means the app is not
running, it launched in the last 30 seconds, the name matched nothing, it matched two
apps, or `lsappinfo` keeps no record for that id - a few helper bundle ids are in
`--list`'s own output and still have no record, and those can never be watched. Use a
different name for the app itself.

`--probe` does not test the yank itself. For that, start yank, switch to another app,
and have someone message you. The app should come to the front, not just bounce.

## `--all`

```
python3 yank.py --all
```

Watches everything running that could have a badge, ignoring `~/.yank`, and rechecks the
list every poll so an app you launch later is picked up too. It prints bundle ids rather
than names, because names collide and a collision would make an app silently
unwatchable.

This is usually a bad idea. If your Outlook sits at 4241 unread, every single email
yanks you. Use it to find out which of your apps actually move their count, then write
the two or three you meant into `~/.yank`.

## Terminal agents: `--now`

Claude Code and Codex have no dock icon and no badge, so polling cannot see them. They
can push instead: both fire hooks on events, and a hook can call

```
python3 ~/Projects/yank/yank.py --now
```

With no argument, `--now` yanks whichever terminal the caller is running in, read from
`TERM_PROGRAM` (Terminal, iTerm2, Ghostty, VS Code, Warp, WezTerm, Hyper, kitty). Pass an
app name or bundle id to aim it somewhere specific: `--now Slack`, `--now com.hnc.Discord`.

This fires the instant the agent wants you, with no 2 second poll delay.

Wire it by appending to the hook arrays, keeping anything already there:

```json
{"hooks": {"Notification": [{"hooks": [
  {"type": "command", "command": "python3 /path/to/yank.py --now", "timeout": 5}]}]}}
```

- Claude Code: `~/.claude/settings.json`, under `Notification` (it needs you) and `Stop`
  (it finished). `Stop` fires every turn, so drop that one if you sit at the keyboard.
- Codex: `~/.codex/hooks.json`, under `Stop`. Do NOT use `notify` in `config.toml` - that
  key holds a single value, so writing to it silently replaces whatever is already there.

`--now` on an app that is not running does nothing unless you pass a bundle id, which
launches it. Inside tmux, `TERM_PROGRAM` is `tmux` and is not in the map, so pass the app
name explicitly.

## What it costs

Nothing to install, no permissions. Badges come from `lsappinfo`, focus from `open -b`.
One `lsappinfo list` plus one batched `lsappinfo -all info` per poll - two subprocesses
however many apps you watch, though the batched call does get slower with the number of
ids. Measured here: 51 ms per poll for three apps, which is 2.5% of one core at a
2-second poll. `--all` rechecks the app list as well, so it is four subprocesses and
138 ms, nearer 7%.

Both calls are redone every poll on purpose, so an app you launch after yank starts
becomes watched with no restart.

## Coverage

| works | how |
| --- | --- |
| Slack, Microsoft Outlook, Microsoft Teams, Discord, OneDrive | real badge, exact number |
| Messages, Music, Finder, Chrome | no badge key right now, read as 0; when one appears the rise yanks |

A badge of `kCFNULL`, `""`, a bullet, or anything that is not a plain number means
"unread, nothing worth a number" and reads as 0. `99+` reads as 99.

An app that is not running reads as unreadable, never as 0. Nor does one that launched
in the last 30 seconds: a launching app is listed with a full record about 10 ms in but
sets its badge much later, so reading it as 0 in between would turn the unreads it
started with into a rise and yank you. For those 30 seconds the old count is held and
nothing fires, so quitting and relaunching an app cannot yank you.

## Run it on login

Save as `~/Library/LaunchAgents/com.local.yank.plist`, then
`launchctl load ~/Library/LaunchAgents/com.local.yank.plist`:

```xml
<plist version="1.0"><dict>
  <key>Label</key><string>com.local.yank</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/python3</string><string>/FULL/PATH/TO/yank.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
```

Add the login entry only once `--list`, `--probe` and a real yank have worked by hand.

## Stopping it

ctrl-c in the terminal it is running in. If you detached it or it started on login:

```
pkill -f yank.py
launchctl unload ~/Library/LaunchAgents/com.local.yank.plist   # login entry
```

## Known limits

Read these before you blame the tool.

- **It counts mentions, not just DMs.** The badge is whatever the app decided to put
  there: DMs, @-mentions, keywords, followed threads, and on Outlook every unread email.
  Plain channel chatter usually shows as a dot with no number, which reads as 0 and
  never yanks.
- **The focus steal can be refused.** macOS decides, not this tool. If a yank only
  bounces the Dock icon, that is the refusal, and nothing in userspace overrides it.
- **A minimised window may not come back.** An app minimised to the Dock can activate
  behind the window you were in.
- **Messages that arrive while an app is down still yank you once.** The relaunch
  itself is quiet, but if the count really did go up while the app was closed, the first
  reading after it settles is higher than the old one and that is a real rise.
- **It polls every 2 seconds.** Not instant, and a message that arrives and gets read
  inside the same 2 seconds never yanks. Change the `time.sleep(2)` in the loop if you
  want.
- **A badge that is not a count is read as 0.** An app that puts a clock or a word in
  its badge reads 0 forever rather than inventing a number out of it.
- **Two copies of one app make it unwatchable.** The bundle id becomes ambiguous and
  reads as unreadable forever - quiet, rather than yanking on the wrong thing.
- **Nothing is written anywhere.** No state file, no log. `~/.yank` is read, never
  written. Kill it and it forgets every baseline, so the first read after a restart is
  just a baseline and never yanks.
