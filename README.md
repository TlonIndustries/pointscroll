# PointScroll

Scroll your Mac by pointing at it. Make a finger gun, point up to scroll up, down to scroll down, left or right to scroll sideways. Hold your hand open for 4 seconds to switch it on or off. Everything runs on your Mac: no cloud, no account.

![PointScroll demo: a 3D hand points up, down, left and right while a window scrolls](docs/media/demo.gif)

**[Website and live demo →](https://tlonindustries.github.io/pointscroll)**  ·  by [T'lon Industries](https://github.com/TlonIndustries)

## What you need

- A Mac (Apple silicon recommended) with [Homebrew](https://brew.sh)
- A camera: an iPhone as a webcam (Continuity Camera) works best; the built-in FaceTime camera works too
- About 5 minutes for setup

## Install

```sh
git clone https://github.com/TlonIndustries/pointscroll.git
cd pointscroll
./install.sh
./pointscroll.sh
```

The first time, macOS asks to let **Terminal** use the camera and control your computer (Accessibility). Allow both, then run `./pointscroll.sh` again.

Open **http://127.0.0.1:8795** for the live view and setup.

## Setup (about 5 minutes)

The studio page walks you through it. Each step is a 3-second countdown and a 5-second recording:

1. **Hand**: show only the hand you'll scroll with.
2. **Straight ahead**: finger gun pointed at your screen, held still. This is "no scroll".
3. **Up**, 4. **Down**, 5. **Left**, 6. **Right**: point that way and hold.
7. **Normal hand**: move naturally (typing, reaching) so it learns what to ignore.
8. **Fit & test**: it learns your own directions and shows how well each is recognised. Try the test box.

Settings are saved locally (`scroll-cal.json`, never committed).

## Using it

| Gesture | Does |
|---|---|
| Finger gun (index out, thumb up, other fingers curled) | Scrolling active |
| Point up / down | Scroll up / down (further = faster) |
| Point left / right | Scroll sideways |
| Drop the gun | Stop |
| Open hand, still, 4 s | Turn PointScroll on / off |

The **Feel** panel adjusts speed, the still zone around "straight ahead", sideways scrolling and direction.

Two other gestures are built in, if you prefer: **pinch and hold** (pinch, move your hand up or down) and **thumb slide** (Quest-style thumb along the index finger).

### Voice (optional)

```sh
venv/bin/python make_shortcuts.py
```

Click **Add Shortcut** twice, and turn on *Shortcuts > Settings > Advanced > Allow Running Scripts*. Then: "Hey Siri, I want to go handsfree now" / "Hey Siri, hands-free off".

## How it works

- The camera is read through `ffmpeg` at up to 1920×1440 (60 fps).
- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) runs twice per frame: once on the whole picture to find both hands and tell them apart, and once on a full-resolution zoom box that follows your scrolling hand.
- The pointing direction is measured in 3D, so pointing at the camera doesn't distort it, and is matched against the four directions you recorded.
- Smoothing (One Euro filter), start/stop hysteresis, a still zone and an axis lock keep it steady. Scrolling is sent as normal scroll-wheel events, so it works in every app.

## Privacy

Nothing leaves your Mac. The camera is only used while PointScroll runs (`./handsfree.sh off` or Ctrl+C releases it). Setup recordings (camera stills of your hand and the room) are saved in `recordings/` on your Mac only, and are excluded from git.

## Troubleshooting

- **Black picture**: Terminal doesn't have camera permission: *System Settings > Privacy & Security > Camera*.
- **Nothing scrolls**: Terminal needs *Accessibility* permission; also check the page says "TRACKING" on your scrolling hand and that it's switched on.
- **iPhone camera keeps dropping**: connect the iPhone with a USB cable, keep it locked and charged.
- **Wrong hand tracked**: redo setup step 1 with only that hand in view.
- Choose another camera: `./pointscroll.sh --camera "FaceTime"`.

## Credits

Made by [T'lon Industries](https://github.com/TlonIndustries). Inspired by and built alongside [barehands](https://github.com/jaredrhod/barehands) by Jared Rhodenizer. Hand tracking by Google MediaPipe.

## License

AGPL-3.0, the same as barehands. See [LICENSE](LICENSE).
