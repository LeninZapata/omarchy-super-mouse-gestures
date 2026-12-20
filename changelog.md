# Changelog — Super Mouse Gestures

> What changed, by version (newest first; the last 10 are kept).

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
