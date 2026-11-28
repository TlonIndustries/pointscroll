# PointScroll

Scroll your Mac by pointing at it. Make a finger gun, point up to scroll up, down to scroll down, left or right to scroll sideways. Hold your open palm up to the camera for 4 seconds to switch it on or off. Everything runs on your Mac: no cloud, no account.

![PointScroll demo: a 3D hand points up, down, left and right while a window scrolls](docs/media/demo.gif)

**[Website, live demo and setup guide →](https://tlonindustries.github.io/pointscroll)**  ·  by [T'lon Industries](https://github.com/TlonIndustries)

## Quick start

You need a Mac with [Homebrew](https://brew.sh) (Apple silicon recommended) and a camera. An iPhone as a webcam (Continuity Camera) is best; the built-in camera works too.

```sh
git clone https://github.com/TlonIndustries/pointscroll.git
cd pointscroll
./install.sh
./pointscroll.sh
```

Then open **http://127.0.0.1:8795** and follow the guided setup.

## Setup guide

1. **Install** with the commands above. `install.sh` installs ffmpeg and the Python packages into a local `venv`, and downloads Google's hand model (about 8 MB).
2. **Allow two things** when macOS asks on behalf of Terminal: **Camera** (to see your hand) and **Accessibility** (to send scroll events). Missed a prompt? System Settings › Privacy & Security, turn Terminal on under both, then run `./pointscroll.sh` again.
3. **Place the camera** where it will stay, with light on your hand. It can sit across the desk; PointScroll zooms in on your hand by itself.
4. **Follow the Studio** at http://127.0.0.1:8795. It checks the camera and permissions, then records a 5-second clip per step:

   | Step | What you do |
   |---|---|
   | Pick your hand | Hold up one hand or both, and choose |
   | Straight ahead | Finger gun pointed at the screen: the "no scroll" position |
   | Up, Down | Point that way and hold |
   | Left, Right | Optional: for sideways scrolling |
   | Moving hand, Resting hand | Two clips of your normal hand: it learns what to ignore |
   | Results | Shows how well each direction is recognised; redo any weak one, then test |

   ![PointScroll Studio](docs/media/studio.png)

5. **Use it.** Hover the mouse over any window, make the finger gun and point.

Settings are saved in `scroll-cal.json` on your Mac. If you move the camera, choose **Run setup again** in the Studio.

## Gestures

| Gesture | Does |
|---|---|
| Finger gun (index out, thumb up, other fingers curled) | Scrolling active |
| Point up / down | Scroll up / down (further = faster) |
| Point left / right | Scroll sideways |
| Drop the gun | Stop |
| Open palm held up to the camera, still, 4 s | Turn PointScroll on / off (a sound confirms it) |

**Use & settings** in the Studio adjusts speed, the still zone around "straight ahead", sideways scrolling, direction and the on/off hold time. Two other gestures are built in, each with its own guided setup: **pinch and hold** and a Quest-style **thumb slide**.

### Voice (optional)

```sh
venv/bin/python make_shortcuts.py
```

Click **Add Shortcut** twice, and turn on *Shortcuts › Settings › Advanced › Allow Running Scripts*. Then: "Hey Siri, I want to go handsfree now" / "Hey Siri, hands-free off". `./handsfree.sh on|off|toggle|status` does the same from Terminal.

## How it works

- The camera is read through `ffmpeg`, at up to 1920×1440 and 60 fps from an iPhone, 30 fps from built-in cameras.
- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) runs twice per frame: once on the whole picture to find both hands and tell them apart, and once on a full-resolution zoom box that follows your scrolling hand.
- A small logistic model over 13 hand-shape measurements is trained on your own setup clips to tell your finger gun from any other hand shape; setup reports its error rate on a held-back part of the clips.
- The pointing direction is measured in 3D, so pointing at the camera doesn't distort it, and matched against the directions you recorded.
- Smoothing (One Euro filter), start/stop hysteresis, a still zone and an axis lock keep it steady. Scrolling is sent as normal scroll-wheel events, so it works in every app.

## Privacy and security

- Nothing leaves your Mac. The Studio page loads nothing from the internet.
- The camera is only used while PointScroll runs (`./handsfree.sh off` or Ctrl+C releases it).
- Setup recordings (camera stills of you and your room) are saved in `recordings/` on your Mac only, are excluded from git, and can be deleted from the Studio.
- The Studio server listens on 127.0.0.1 only and rejects requests from other websites.

## Troubleshooting

- **Black picture**: Terminal doesn't have camera permission: *System Settings › Privacy & Security › Camera*. Quit Terminal fully and start again.
- **Nothing scrolls**: Terminal needs *Accessibility* permission. Also check the Studio says ON and "TRACKING" on your scrolling hand. Scrolling goes to the window under the mouse pointer.
- **Scrolls when you don't mean to**: raise **Still zone** in the Studio.
- **iPhone camera keeps dropping**: connect the iPhone with a USB cable, keep it locked and charging. PointScroll reconnects by itself.
- **Wrong hand tracked** or **camera moved**: run setup again.
- **Another camera**: `./pointscroll.sh --camera "FaceTime"` (part of the name is enough).

## Sponsor

PointScroll is free and open source. If it's useful to you, you can sponsor it on Cash App: **[$lassiezfaire](https://cash.app/$lassiezfaire)**.

## Feedback and contributing

Ideas for improvements or new gestures: email **claw@tlonluxe.com**. Bug reports and pull requests are welcome in [Issues](https://github.com/TlonIndustries/pointscroll/issues). For a bug, include your Mac model, macOS version, camera, and what the Studio's "Quick checks" step shows.

## Credits

Made by [T'lon Industries](https://github.com/TlonIndustries). Inspired by and built alongside [barehands](https://github.com/jaredrhod/barehands) by Jared Rhodenizer. Hand tracking by Google MediaPipe. The website's 3D demo uses [three.js](https://threejs.org).

## License

AGPL-3.0, the same as barehands. See [LICENSE](LICENSE).
