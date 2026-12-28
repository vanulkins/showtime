# showtime

Create app demo videos with your AI agent

[![Example: Telegram attachment menu](assets/examples/attach-menu-duck.gif)](assets/examples/attach-menu-duck.mp4)

[Full-quality video](assets/examples/attach-menu-duck.mp4)

## How it works

showtime combines instructions for your AI agent with scripts for rendering and editing video.

The agent uses your app’s code and assets to recreate the screens and animate your scenario. The scripts render the video on the CPU, add the phone frame and tap indicators, and export the MP4. This works on Linux without a simulator.

## How to use

1. [Install showtime](docs/install.md).
2. Open your app project in your AI agent. For example, ask “Use `~/showtime/SKILL.md` to show how I save a note.”
3. Optionally, choose whether to show the whole phone or just the top or bottom of the screen.
4. The agent prepares, renders, and checks your demo, then sends the finished MP4.
