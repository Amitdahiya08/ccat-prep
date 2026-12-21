# Screen lock

The mock-test screen lock is a web page's best effort. It makes leaving the exam deliberate and leaves a record. It does not make cheating, or accidental leaving, impossible.

## What it does

When you start a mock, the page asks for fullscreen (this needs your click) and then watches for:

| Violation kind | Trigger |
|---|---|
| `fullscreen_exit` | Leaving fullscreen (Esc, the browser's exit control) |
| `tab_hidden` | Switching tab or minimising the window |
| `window_blur` | The exam window loses focus |
| `copy_paste` | Copy, cut or paste (the action is also blocked) |
| `context_menu` | Right-click (also blocked) |
| `devtools_key` | Developer-tool, view-source, save, print and tab shortcuts the page still receives |
| `nav_attempt` | Navigating away inside the app mid-exam (you are bounced back) |
| `reload_attempt` | Reloading the page |

Also blocked: text selection and dragging in the exam area. Where the browser supports the Keyboard Lock API (Chrome, Edge) the Esc key is captured so it does not leave fullscreen by itself.

## How violations work

- One incident counts once, even when the browser fires several events for it.
- An overlay covers the exam until you click back into fullscreen. The clock keeps running meanwhile.
- Each violation is stored on the server with its kind and time, and shown on the result page.
- The limit is `max_violations` in Settings (default 3). At the limit the whole attempt is submitted automatically, both sections are scored, and further answers are refused.
- Refreshing the page never resets or extends the timer: deadlines are held by the server.

## What it cannot do

A browser page cannot control your computer. These get through:

- OS shortcuts: Alt+Tab, Cmd+Tab, the Windows key, Ctrl+Alt+Del, Mission Control, screenshots. At most the page notices afterwards, when the window loses focus.
- Browser shortcuts the browser keeps for itself (such as opening a new tab or window), and developer tools opened from the browser menu.
- A second monitor, a phone, a book or another person in the room.
- Anything done before or after the exam, or while the page is closed.

This is a practice aid for building exam discipline, not proctoring.

## Browser support

| Browser | Fullscreen | Esc captured | Notes |
|---|---|---|---|
| Chrome, Edge (desktop) | Yes | Yes | Recommended |
| Firefox (desktop) | Yes | No | Not tested here; Esc is expected to exit fullscreen and count one violation |
| Safari (macOS) | Yes | No | Not tested here; expect the same as Firefox |
| iPhone / iPad browsers | Usually not | No | Fullscreen is generally unavailable to web pages there; use a desktop browser |

If fullscreen is unavailable the lock gate says so, and focus and tab-visibility checks still apply.

## Tips

- Close chat apps and turn on Do Not Disturb before a mock; notifications that steal focus can count as violations.
- If you hit the limit by accident, the attempt is kept and reviewable; start a new attempt from the Mocks page.
- Raise or lower the limit in Settings (1 to 10).
