# remote-control-your-pc

**English** · [Türkçe](README.tr.md)

Control your Windows PC from your phone: watch the screen live, move the pointer, click, type, scroll.
It works at the gym, on mobile data, away from home. The PC is never exposed to the internet, and the picture never passes through or is stored on anyone's server.

<p>
  <img src="docs/phone-landscape-en.png" alt="Live view on the phone, landscape" width="640">
  <img src="docs/phone-en.png" alt="Live view on the phone, portrait" width="200">
</p>

## Why

I wanted to check on a download, a render or a window left open on my home PC while I was out. Off-the-shelf remote desktop apps either open the PC to the internet or route the picture through their own servers and want an account. This project does neither: the phone and the PC only talk over your own Tailscale network, encrypted end to end.

## What it does

- Streams the screen live as H.264 video (fast capture with dxcam, hardware NVENC or software x264 encoding, decoded with WebCodecs on the phone). It stays smooth on mobile data and quality adapts on its own. On a phone that can't decode it, the stream falls back to JPEG by itself; you can also pick one under **Settings → Display transfer**.
- Plays the PC's audio on the phone: tap the speaker button in the top bar (Opus; raw PCM on iOS before 26). While it listens, the bar on the PC shows "listening to audio".
- Moves files both ways: phone to PC (into the Downloads folder, marked as downloaded from the internet) and PC to phone (folder browser). Full-control role only.
- Turns touches on the phone into mouse and keyboard input: click, drag, two-finger scroll and right click, typing with the iOS keyboard, shortcut keys. A three-finger swipe right/left is Alt+Tab, up is Win+Tab.
- Quick buttons on the right edge of the screen: brightness up/down (laptop panel and DDC/CI capable monitors), left click, right click, scroll up/down.
- Zoom, rotate (works even with the phone's rotation lock on), switch between monitors.
- You decide who gets in from an admin panel: single-use code or QR, "Full control" or "View only", time limits, instant revoke. After scanning a QR, the phone shows a confirmation screen with the computer's name, its permanent ID code and the address; compare the code with the one in the admin panel. **No** cancels the code and no session is opened; **Yes** connects.
- While someone is connected, a bar on the PC screen shows who it is and has a "Disconnect" button.
- The interface is in English and Turkish.

## What it doesn't do

- It can't capture the screen or send input while the PC is locked or a UAC prompt is open. Windows blocks this on purpose.
- It can't wake a sleeping PC. While the agent runs, it keeps the PC from going to sleep.
- Audio and files only go to the phone's own session: nothing is recorded on the PC, and "View only" devices get no file access.
- It doesn't work without Tailscale. The phone and the PC must be on the same Tailscale network.
- It only controls Windows PCs. The phone side is a web page in the browser (iPhone Safari, Android Chrome).

<p>
  <img src="docs/qr-confirm-en.png" alt="Connection confirmation after scanning the QR" width="200">
  <img src="docs/files-en.png" alt="File panel: send to the PC, browse the PC" width="200">
</p>

<img src="docs/panel-en.png" alt="Admin panel (sample data)" width="720">

*Names, addresses and the desktop in these screenshots are made up.*

## Setup

### 1. Tailscale

1. Install Tailscale on the PC and on the phone and sign in with the same account on both: https://tailscale.com/download
2. In the Tailscale admin console, turn on **DNS → MagicDNS** and **HTTPS Certificates**.

### 2. PC: RemotePC.exe

1. Download `RemotePC.exe` from [Releases](../../releases) (or build it yourself, see below) and put it in a folder.
2. Run it. An icon appears at the right end of the taskbar (next to the clock) and the admin panel opens in your browser.
3. The app sets up `tailscale serve` by itself. The icon's menu shows the phone address as `https://<pc>.<tailnet>.ts.net`. If Tailscale asks you to allow serve the first time, the menu and the panel say so.

Right-click the icon for its menu:

| Item | What it does |
|---|---|
| Phone: https://… | The address to open on the phone (info) |
| Open admin panel | Create codes, manage devices. Left-clicking the icon does the same |
| Copy phone address | Copies the address to the clipboard |
| Disconnect everyone | Drops every connection right away |
| Start with Windows | Starts in the background when you sign in. Runs with normal user rights, so no UAC prompt. Windows opened as administrator (such as Task Manager) can't be controlled remotely. If you set this up with v1.1.0 or older, turn it off and on once to move to the new setting |
| Quit | Stops the agent |

An orange dot appears on the icon while someone is connected.

### 3. Phone

1. In the panel, use **Create an access code**. The code is shown only once.
2. With Tailscale on, scan the QR with the phone camera. A confirmation screen shows the computer's name, its ID code and the address: check that the code matches the admin panel, then tap **Yes, connect** (**No** cancels the code). Give the device a name and tap **Verify code**. Without the QR, open the address in Safari and type the code.
3. In Safari, **Share → Add to Home Screen**. From now on it opens full screen like an app and doesn't ask for a code again (until the session expires).
4. Keep Tailscale connected on the phone: iOS can switch the VPN off on its own (network change, low power, the app being closed). In the Tailscale app, turn on **VPN On Demand** so it reconnects by itself. If the computer can't be reached, the page says so and reconnects once Tailscale is back.

## Using it on the phone

| Mouse mode | Touch mode |
|---|---|
| Slide: move the pointer | Tap: click there |
| Tap: left click | Press and hold: right click |
| Press and hold + slide: drag | Drag: drag and drop |
| Two-finger tap: right click | Two-finger tap: right click |
| Two-finger slide: scroll wheel | Two-finger slide: scroll wheel |

In both modes: pinch or use `−`/`+` to zoom, **Fit** to go back, **Rotate** to read the screen sideways. A three-finger tap hides the toolbar; a three-finger swipe right/left is Alt+Tab, up is Win+Tab. The language follows the browser; change it in **Settings → Dil · Language**.

## Giving someone else access

They first need to reach your PC over Tailscale. In the Tailscale admin console, **Share** the machine with their account, then give them a code. In your Tailscale access rules (ACL), it's a good idea to allow them only port 443 on this machine, so they can't see other services on the PC.

## Security

1. **Agent closed to the network.** The agent listens on `127.0.0.1` only (47800 phone, 47801 admin). Not even your home network can reach it directly. The only way in is `tailscale serve`: your Tailscale network only, with a valid HTTPS certificate.
2. **No Funnel.** Requests through Tailscale Funnel (open to the internet) are rejected, and the icon warns if Funnel is on.
3. **Host and Origin checks.** Requests for unknown host names (DNS rebinding) and requests from other sites are rejected.
4. **PC info only for a valid code.** The computer's name and ID code are given only in reply to a valid, unused code (the QR confirmation screen); nobody else learns them.
5. **Access codes.** 80-bit random, single use, time limited. Only an HMAC of each code is stored on disk. In the QR the code sits in the `#` part of the address, so it never reaches the server, and the page removes it from the address right away. A used code gives the device a 256-bit key (HttpOnly, Secure, SameSite=Strict cookie).
6. **Permissions.** "Full control" or "View only". Input from a view-only device is ignored on the server.
7. **Brute-force lock.** 5 wrong codes from one source means a 60 s wait, doubling on each repeat (up to 64 min). 20 wrong codes in total locks pairing for everyone.
8. **Instant revoke.** A device removed in the panel is dropped at once. Idle connections close after 30 min.
9. **Visible connection.** The bar on the PC screen is left out of the remote stream.
10. **No leaks from the page.** Everything, fonts included, is served locally. Not a single request goes to an outside server. Strict CSP, `no-referrer`, `no-store`, no framing.
11. **Audit log.** Pairing, connections, wrong codes and rejected requests are logged. Codes and keys are never logged. The settings folder (`%APPDATA%\RemoteControlYourPC`) is readable only by your Windows user.
12. **Connection limits.** At most 2 connections per device and 6 in total.
13. **Admin panel.** The admin link is single use, and the panel session lives in the tab's memory, not in a cookie.
14. **Tailscale account allow list.** Optionally, only the Tailscale accounts you list (`izinli_tailscale_hesaplari` in the settings file) can connect.
15. **Bounded pairing penalty.** The penalty for wrong codes is capped so that nobody can lock you out of pairing.
16. **Safe file names and paths.** Direction and control characters are stripped from file names; UNC, alternate data stream and device paths are rejected.
17. **Full System32 paths.** Windows tools are called by their full System32 path, never looked up through PATH.
18. **Pinned dependencies.** Dependency versions are pinned.

## Running from source and building

```powershell
python -m pip install -r requirements.txt   # includes av, dxcam, PyAudioWPatch, screen-brightness-control
python agent\uygulama.py          # the app with the taskbar icon
python agent\rcp.py --panel       # or without the icon, in a console (Başlat.bat)
```

Without the icon app, `kurulum\tailscale-ac.ps1` opens the phone address and `kurulum\otomatik-baslat.ps1` starts the agent when you sign in.

To build the exe:

```powershell
python -m pip install pyinstaller
python araclar\exe_derle.py       # output: dist\RemotePC.exe
```

Layout: `agent/` the Python agent (aiohttp server, screen capture, input, security, taskbar icon), `web/` the phone interface and the admin panel (plain JS, no framework), `kurulum/` scripts for running without the icon app, `araclar/` build helpers. Source names and comments are in Turkish.

## License

MIT
