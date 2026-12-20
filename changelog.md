# Changelog — Super Mouse Gestures

> What changed, by version (newest first; the last 10 are kept).

## 0.1.0 - 2026-12-20 15:00
---
- [new] Hold the right mouse button, draw a gesture anywhere on the desktop and release to run an action. Gestures are sequences of directions (↑ ↓ ← →, e.g. ↓→), so a short stroke and a long one are the same gesture
- [new] A plain right click still opens the app's menu, exactly once; small movements count as a click, never as a gesture
- [new] Rules in `~/.config/omarchy/super-mouse-gestures/gestures.json`, reloaded on change: a rule for the app under the cursor wins over a global one with the same gesture. Actions are built-ins (minimize the window, previous/next workspace) or your own commands, run without a shell
- [new] While you draw, the gesture shows as arrow keys next to the cursor with the action it will run; they turn red when no rule matches
- [new] Bar icon to turn gestures on and off, and SUPER+CTRL+ALT+G to turn them off at once. If the engine stops, the mouse is released as it was and gestures stay off until turned on again
- [new] Only the chosen mouse is captured (by name and USB port); every other button, the wheel and the pointer pass through untouched
