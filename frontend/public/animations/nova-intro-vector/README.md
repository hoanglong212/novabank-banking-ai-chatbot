# NovaBank mark and introduction

Run `node frontend/scripts/build-vector-intro.mjs` from the repository root to generate both `frontend/public/novabank.svg` and the Lottie `animation.json` here. The mark uses four quarter turns of a folded ribbon. Each piece has a silk face and a contrasting fold. The same artwork appears on the browser tab, sign-in screen and navigation bar.

The 1280 x 720 vector animation plays 69 frames at 30 fps (2.3 seconds). A point of light circles the mark as it assembles. IntroGate reveals the wordmark beneath it and IntroSky renders the background independently.

The intro plays once per tab session. Escape and a fallback timer keep sign-in accessible. Reduced motion and recovery links bypass playback.
