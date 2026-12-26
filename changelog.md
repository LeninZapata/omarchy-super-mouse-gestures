# Changelog — Super Mouse Gestures

> What changed, by version (newest first; the last 10 are kept).

## 0.5.5 - 2026-12-26 10:06
---
- [fix] `bin/setup-access` now records which user received access to each device, by user id, and takes away only that user's access, whoever runs it. On a shared computer, an administrator who changes the mouse or runs `--remove` keeps their own access, and the user who had received it loses it. The user is not assumed: the script compares who has access before and after the rule is applied
- [fix] A rule written by 0.5.4 or older does not say which user it gave access to, so nothing is taken away for it (the script says so); what it gave ends at the next reboot

## 0.5.4 - 2026-12-26 07:28
---
- [fix] `bin/setup-access` only takes away access it can show it gave. The rule now records each device it grants and whether you already had access there before; changing the mouse or `--remove` looks only at those devices (never at every mouse), and keeps an access you had before or that another rule still grants. A rule written by 0.5.3 or older has no such record, so nothing is taken away from it (the script says so)

## 0.5.3 - 2026-12-25 21:29
---
- [fix] The access rule from `bin/setup-access` now matches one mouse by its name, the port it is plugged into, its vendor and product (and its serial for Bluetooth), not by name alone: a second mouse with the same name in another port is no longer opened, and a device that also types keys never is. When two connected mice share a name, it asks for the device (`--device event4`)
- [fix] Running `bin/setup-access` again with another mouse takes the access away from the one you leave right away, instead of at the next reboot
- [update] If you are still in the `input` group from an older version, `bin/setup-access` says so and asks before taking you out (`--leave-input-group` does it without asking). The README explains how to leave it by hand

## 0.5.2 - 2026-12-24 13:05
---
- [update] Access to the mouse no longer needs the `input` group, which opens every keyboard and mouse to every program you run. `bin/setup-access` (run once with sudo) writes a udev rule that gives the user at the active seat access to the chosen mouse and to `/dev/uinput` only (`uaccess`); `--print` shows it first and `--remove` takes it away
- [new] Without that access, Detect and the notification say so and show the command to run, instead of a generic error
- [fix] Settings and gestures are loaded only from private folders and files that belong to you, with no symlinks; if a check fails, nothing is loaded, gestures stay off, and you are told why. The engine checks gestures.json the same way before running any rule
- [fix] engine.log is now private (600) like the other files
- [fix] Theme colors in the settings window are always read from Omarchy (`Commons.Color`): a bare `Color` can resolve to a Qt type of the same name on Qt 6.12

## 0.5.1 - 2026-12-21 13:39
---
- [fix] The right click could stop reaching apps after the gestures came back from a pause (for example when Super Keyboard Lock unlocks on the press of the fifth click). The mouse was taken while a button was still held, so the desktop never saw that button released. The gestures now wait until every mouse button is up before taking the mouse
- [update] The settings window has an Advanced tab with Edit JSON and the engine log; the bar menu keeps only on/off, what to show, the key size and Settings
- [update] New gesture, Record, Capture and Save use the theme accent so they are easy to find
- [update] Keys while drawing are 120% by default (was 100%)
- [update] A fresh gestures.json has only the three ready-made gestures (minimize, previous and next workspace)
- [fix] Rules for an app stopped working after a window had been minimized: Hyprland lists minimized windows without a workspace id, and the whole window lookup failed (the action then went to the focused window)
- [new] README with demos, MIT license and the marketplace preview

## 0.5.0 - 2026-12-20 23:50
---
- [new] Gestures pause while Super Keyboard Lock (0.1.3 or later) has anything locked, so a gesture cannot send keyboard shortcuts then. They come back by themselves when everything is unlocked, and your on/off setting is never changed. The bar icon dims and says why
- [new] Other plugins can pause and resume the gestures over IPC (`pause <owner>`, `resume <owner>`); they come back only when every owner has resumed

## 0.4.0 - 2026-12-20 23:24
---
- [new] Pick the app of a rule from every installed app, even if it is not open, with a search box. Global stays the default and the open apps come first. The list of rules shows the app's name (Google Chrome) instead of its window class
- [new] An optional description for each rule, shown in the list and next to the arrows while you draw. It is the only text field in the window: one line, up to 60 characters, always shown as plain text
- [update] Apps are matched without regard to case, in rules and in the apps without gestures, so `google-chrome` and `Google-chrome` are the same app
- [fix] A warning the on-screen keys logged on every gesture is gone

## 0.3.0 - 2026-12-20 22:27
---
- [new] A settings window, opened from the bar icon's menu: a Gestures tab with the rules grouped by app (global ones first), and a General tab with every setting. It works with the mouse or entirely with the keyboard, and has no free-text fields
- [new] Create and edit rules without touching the JSON: record the gesture by drawing it (it is not run while recording), pick the app from the windows open now or Global, and choose a system action or capture a keyboard shortcut by pressing it. A rule with the same gesture for the same app is refused
- [new] Turn a rule off or on, and delete it in two steps, from the list. Fields the window does not know are kept, and rules with commands (`argv`) are shown but still edited in `gestures.json`
- [new] Diagonal strokes ↗ ↖ ↘ ↙ (written `9 7 3 1` in `gestures.json`, as on a numeric keypad), on by default and switchable in General. The rounded corner of an L still reads as two straight strokes
- [new] Choose the mouse by moving it (Detect), pick the apps where the right button is left alone from the open windows, and capture the emergency shortcut by pressing it. A shortcut Hyprland already uses for something else is refused and the previous one stays
- [fix] Detecting the mouse no longer fails when a mouse is unplugged while it listens

## 0.2.0 - 2026-12-20 15:56
---
- [new] Rules can send a keyboard shortcut to the window under the cursor, e.g. `{"shortcut": "CTRL + W"}`, so browser gestures (close, new or restore a tab, reload, previous and next tab) work without a browser extension. The focus stays where it was
- [new] The gesture can be drawn on screen as a line that follows the cursor, with an arrow at its tip pointing along the last stroke. `hudStyle` chooses what shows while drawing: `none`, `keys`, `trail` or `both`
- [new] Press Escape while holding the right button to drop the gesture: no click and no action. Escape is only taken while a gesture is being drawn
- [new] Right-click the bar icon for a menu: turn gestures on or off, choose what shows while drawing, set the key size, and open `gestures.json` or the engine log
- [new] `passthroughApps` in the settings: on those windows the right button goes straight through (games, apps that drag with it)
- [new] A rule with `"enabled": false` stays in `gestures.json` but is ignored
- [update] A mouse that is unplugged no longer turns gestures off: they resume on their own when it is plugged back in, with a notification each way
- [fix] The window lookup when a gesture starts waits up to 1 s and retries once, so a gesture right after minimizing still finds the window under the cursor

## 0.1.0 - 2026-12-20 15:00
---
- [new] Hold the right mouse button, draw a gesture anywhere on the desktop and release to run an action. Gestures are sequences of directions (↑ ↓ ← →, e.g. ↓→), so a short stroke and a long one are the same gesture
- [new] A plain right click still opens the app's menu, exactly once; small movements count as a click, never as a gesture
- [new] Rules in `~/.config/omarchy/super-mouse-gestures/gestures.json`, reloaded on change: a rule for the app under the cursor wins over a global one with the same gesture. Actions are built-ins (minimize the window, previous/next workspace) or your own commands, run without a shell
- [new] While you draw, the gesture shows as arrow keys next to the cursor with the action it will run; they turn red when no rule matches
- [new] Bar icon to turn gestures on and off, and SUPER+CTRL+ALT+G to turn them off at once. If the engine stops, the mouse is released as it was and gestures stay off until turned on again
- [new] Only the chosen mouse is captured (by name and USB port); every other button, the wheel and the pointer pass through untouched
