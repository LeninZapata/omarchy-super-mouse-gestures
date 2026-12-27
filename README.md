<p align="center"><img src="docs/hero.jpg" alt="Three shots with the right button held: a down stroke over Chrome shows ↓ Reload, a down-then-right stroke over Chrome shows ↓ → Close tab, and the same down stroke over a notes window shows ↓ Minimize" width="900"></p>

# Super Mouse Gestures

Hold the right mouse button, draw a gesture anywhere on the desktop and let go: the action you gave
that gesture runs. A gesture can belong to one app (Chrome, your terminal) or work everywhere, and
the app under the pointer wins. A plain right click, without moving, still opens the app's menu.

**Status: v0.5.7.** Gestures in four directions and four diagonals, global and per-app rules,
system actions or keyboard shortcuts sent to the window under the pointer, a settings window to
record gestures by drawing them, keys or a trail on screen while you draw, apps where the right
button is left alone, and an emergency shortcut that turns everything off.

> **It takes your mouse.** While gestures are on, the plugin reads the mouse you chose and passes
> its clicks and movement on through a virtual mouse. If anything goes wrong, the emergency
> shortcut (Super + Ctrl + Alt + G) or the bar icon turns gestures off and the mouse works as
> usual. If the plugin stops, the system gives the mouse back by itself.

## See it

**Draw a gesture, run an action.** Hold the right button and draw down over a window: a key for
each stroke shows where you started, and the window is minimized when you let go.

![A down stroke over a notes window shows the key ↓ Minimize and the window is minimized; then a plain right click over Chrome opens its usual menu](docs/demo/gesture.gif)

**The app under the pointer wins.** The same gesture can do something else in one app: down
reloads the page in Chrome and still minimizes everywhere else.

![Down over Chrome shows ↓ Reload and the page counter starts again from zero; down over the notes window minimizes it](docs/demo/per-app.gif)

**Record a gesture by drawing it.** In the settings window press **New gesture**, then **Record**,
and draw it anywhere. Pick the app (or Global), a system action or a keyboard shortcut you press
once, and save.

![New gesture, Record, a down-then-right stroke drawn; Google Chrome picked as the app, Keyboard shortcut, Capture and Ctrl+W, the description Close tab, and the rule saved under Google Chrome](docs/demo/record.gif)

**See what you draw.** Show the keys, the trail of the pointer, or both. When a gesture matches
nothing, it turns red and nothing runs.

![Keys and trail while drawing down; an up-right diagonal goes to the next workspace; an up-then-right stroke with no rule turns red](docs/demo/show.gif)

## What it does

<p align="center"><img src="docs/screenshots/settings.png" alt="The settings window, Gestures tab: global rules (minimize, previous and next workspace, ↗ next workspace) and two Google Chrome rules (↓ Reload with F5, ↓→ Close tab with Ctrl+W), each with On/Off, Edit and Delete" width="640"></p>

- **Gestures are directions.** Up, down, left and right, and the four diagonals ↗ ↖ ↘ ↙ (they can
  be turned off). A gesture is up to six strokes: down, down then right, up then ↗. A short stroke
  and a long one are the same stroke.
- **A right click is still a right click.** If the mouse barely moves, the app gets exactly one
  right click when you let go. If you drew a gesture, the app gets no click at all.
- **Global and per-app rules.** A rule can work everywhere or only over one app, picked from the
  apps you have installed (it does not need to be open). The app under the pointer when you press
  the button wins over a global rule with the same gesture.
- **Two kinds of action.**
  - **System actions:** minimize the window, previous workspace, next workspace.
  - **Keyboard shortcuts:** keys sent to the window under the pointer (Ctrl+W, F5, Ctrl+Shift+Tab…),
    recorded by pressing them once. This is how browser gestures are rebuilt: back, reload, close
    the tab.
- **A settings window.** Every rule grouped by app, each with a switch and a two-step delete; a
  description for each rule (optional); the mouse to use, found by moving it; and every setting
  below with − and + buttons. It works with the keyboard too.
- **Apps without gestures.** Over the apps you pick (games, apps that drag with the right button)
  the right button goes through untouched.
- **Only the mouse you chose.** Gestures never start until you pick a mouse with **Detect**, and
  only that mouse is read. If it is unplugged, gestures wait and come back when it returns.
- **An emergency shortcut.** Super + Ctrl + Alt + G turns gestures off at once; you can record
  another one. It only turns them off: turning them on is from the bar icon.
- **Works with [Super Keyboard Lock](https://github.com/LeninZapata/omarchy-super-keyboard-lock).**
  While that plugin has a keyboard or mouse locked, gestures pause, so a gesture cannot send keys
  then. They come back by themselves when everything is unlocked; your on/off setting is never
  changed.
- **A bar icon.** Left click turns gestures on and off; right click opens a small menu: on/off,
  what to show while drawing, the size of the keys, and the settings window. The icon dims when
  gestures are off or paused.
- English and Spanish, following Omarchy's language.

## What it touches

- **Your mouse, exclusively.** While gestures are on, the chosen mouse is grabbed (`EVIOCGRAB`) so
  the right button can be held back until the plugin knows whether you drew a gesture. Everything
  else (movement, the other buttons, the wheel, plain right clicks) goes back out at once through a
  virtual mouse named `super-mouse-gestures-virtual-mouse`. It waits until no button is held
  before taking the mouse.
- **One mouse and `/dev/uinput`, nothing else.** Reading the mouse and creating the virtual one
  need access that you give once with `bin/setup-access`: a udev rule that tags `/dev/uinput` and
  the one mouse you pick (by name and port) for the user at the active seat (`uaccess`), no group
  and no other device;
  see [Requirements](#requirements). The plugin reads only mouse events from the
  mouse you chose; it never reads a keyboard.
- **Hyprland.** Asks Hyprland's socket for the pointer position and the windows on screen (to
  know the app under the pointer). Sends keyboard shortcuts to that window with `hyprctl eval`,
  and registers the emergency shortcut the same way, only if no other binding uses it. Your
  `bindings.lua` is never touched.
- **Commands it runs:** `omarchy-hyprland-window-minimize` and `hyprctl dispatch` for the system
  actions; nothing through a shell.
- **Installed apps:** reads the `.desktop` files of your applications folders to list them in the
  settings window.
- **No root, no network.** Files it writes are listed under [Data](#data).

## Install

```bash
omarchy plugin add https://github.com/LeninZapata/omarchy-super-mouse-gestures.git --enable
```

Give it access to your mouse once (see [Requirements](#requirements)):

```bash
sudo ~/.config/omarchy/plugins/leninzapata.super-mouse-gestures/bin/setup-access
```

The gesture icon appears on the right of the bar. Right click it, open **Settings**, go to
**General**, press **Detect** and move the mouse you want to use. Then turn gestures on with a
left click on the icon. Three gestures come ready: down minimizes the window, left and right
change workspace.

### Uninstall

Turn gestures off first (left click on the icon), then:

```bash
omarchy plugin remove leninzapata.super-mouse-gestures
```

Remove the access rule **before** that command (the script lives in the plugin folder):

```bash
sudo ~/.config/omarchy/plugins/leninzapata.super-mouse-gestures/bin/setup-access --remove
```

Your settings and gestures are kept, so a reinstall picks them up. To erase them:

```bash
rm -rf ~/.config/omarchy/super-mouse-gestures ~/.local/state/omarchy/super-mouse-gestures
```

### Requirements

- Omarchy with Hyprland's Lua config (tested on Omarchy 4.6 with Hyprland 0.57) and `python3`
  (standard library only).
- **Access to one mouse and to `/dev/uinput`, given once.** `bin/setup-access` lists your mice,
  asks which one gets gestures and writes `/etc/udev/rules.d/70-super-mouse-gestures.rules`. The
  rule adds the `uaccess` tag to `/dev/uinput` and to that mouse only, so systemd-logind gives the
  user at the active seat access to those two device nodes and to nothing else: no group, no
  keyboard. The mouse is matched by its name, the port it is plugged into, its vendor and product
  (and its serial, for Bluetooth), so a second mouse with the same name in another port is not
  opened, and a device that also types keys never is. Read it first with `--print`:

  ```bash
  ~/.config/omarchy/plugins/leninzapata.super-mouse-gestures/bin/setup-access --print                 # pick, show the rule, write nothing
  sudo ~/.config/omarchy/plugins/leninzapata.super-mouse-gestures/bin/setup-access                    # pick the mouse, write the rule
  sudo ~/.config/omarchy/plugins/leninzapata.super-mouse-gestures/bin/setup-access --device event4    # or name the device (repeat for more than one)
  ```

  `--mouse "NAME"` also works when only one connected mouse has that name. Run it again to change
  the mouse: the one you leave loses the access this script gave it, at once. The rule records
  which user received access to which device (only the access logind gives to the user at the active
seat when the rule is applied; anything else that changes at that moment is not counted as its own),
so the script only takes away that, whoever runs it:
  access that a user already had, that belongs to another user, or that another rule still grants is
  left as it was (`--remove` works the same way). A rule written by 0.5.5 or older does not prove which
  user it was, so nothing is taken away for it; what it gave ends at the next reboot. If you plug the
  mouse into another port, run it again too. Without that access, **Detect** says so and shows the command, gestures cannot
  start, and the mouse keeps working as usual.

- **Upgrading from 0.5.1 or earlier.** Those versions asked you to join the `input` group, which
  opens every keyboard and mouse to every program you run. Gestures do not need it any more, and
  `bin/setup-access` tells you if you are still in it and asks before taking you out (or pass
  `--leave-input-group`). Other tools may still rely on it, so check before you leave. To do it by
  hand (it takes effect at the next login):

  ```bash
  sudo gpasswd -d "$USER" input
  ```

## Data

| Path | What |
|---|---|
| **`~/.config/omarchy/super-mouse-gestures/gestures.json`** | your gestures |
| `~/.config/omarchy/super-mouse-gestures/settings.json` | the settings above |
| `~/.local/state/omarchy/super-mouse-gestures/engine.log` | what the engine wrote since it last started (Advanced tab → Open log) |

Both folders are owner-only (`700`, files `600`), checked at every start: if a folder or file is
not yours, is open to others or is a symlink, nothing is loaded and gestures stay off (gestures
can run commands). Nothing you click or draw is saved.

## Known limits

- **One mouse.** Gestures work on the mouse you chose; another mouse works as usual, without them.
- The right button reaches the app when you let go, not when you press it: an app that needs the
  right button held (dragging, games) belongs in **Apps without gestures**.
- The app is the one under the pointer when you press the button, by its window class.
- Keyboard shortcuts go to the window under the pointer; an app that ignores sent keys will not
  react to them.
- Programs that read `/dev/input` directly see the real mouse go quiet and the virtual one instead.

## Scripting

```bash
omarchy-shell leninzapata.super-mouse-gestures state                # JSON: on, mouse, engine, …
omarchy-shell leninzapata.super-mouse-gestures toggle               # on ↔ off
omarchy-shell leninzapata.super-mouse-gestures setEnabled false
omarchy-shell leninzapata.super-mouse-gestures rules                # the rules, as the window shows them
omarchy-shell leninzapata.super-mouse-gestures ruleEnabled 2 false  # turn one rule off
omarchy-shell leninzapata.super-mouse-gestures openSettings
omarchy-shell leninzapata.super-mouse-gestures pause my-script      # pause until resume my-script
omarchy-shell leninzapata.super-mouse-gestures resume my-script
```

`pause` and `resume` take an owner name (`a-z`, `0-9`, `.`, `_`, `-`): gestures come back only when
every owner has resumed. The pause is not saved.

## Changelog

What changed in each version is in [changelog.md](changelog.md).

## Development

```
├── manifest.json        # plugin manifest: a service and a bar widget
├── Service.qml          # runs the engine, owns settings.json, IPC, pause
├── Settings.js          # keys, defaults and ranges of settings.json
├── Rules.js             # pure: reads, groups and edits gestures.json
├── Shortcut.js          # the emergency shortcut, through hyprctl eval
├── BarWidget.qml        # the bar icon and its menu
├── SettingsWindow.qml   # the settings window: Gestures, General, Advanced
├── RuleEditor.qml       # record and edit one rule
├── Hud.qml              # the keys shown while drawing
├── Trail.qml            # the trail shown while drawing
├── Chip.qml, SettingCard.qml, SettingGroup.qml
├── engine/
│   ├── main.py          # the engine: grabs the mouse, recognizes, runs the action
│   ├── devices.py       # finds mice, grab, the virtual mouse (ioctl, no dependencies)
│   ├── recognizer.py    # movement → U/D/L/R and diagonals
│   ├── rules.py         # gestures.json: validate, choose, built-in actions
│   ├── hypr.py          # Hyprland socket: pointer, windows, the one under the pointer
│   └── apps.py          # installed apps from .desktop files
├── bin/
│   ├── setup-access     # sudo, once: the udev uaccess rule for one mouse and /dev/uinput
│   └── prepare-storage  # private folders and files at start, or nothing is loaded
├── i18n/                # en.json, es.json
└── tests/               # python and node tests, a fake mouse through uinput
```

- Run the tests: `python3 -m unittest discover tests`
- Validate the manifest: `omarchy plugin validate .`
- After editing QML, reload the shell: `omarchy restart shell`

## License

[MIT](LICENSE).
